"""Locate, verify and build the 2012 Fortran.

The files under ``fortran/`` are the 2012 release of MOBCAL plus the changes that
``fortran/README.md`` lists, each counted line by line, and this module is where that claim is
made checkable: ``SHA256`` pins each file as committed and ``verify_sources`` compares. A change
to any of them is a decision taken in the lab record, lands with new pins in the same commit,
and counts its diff in the commit message. The 2012 numbers are untouched: no change alters a
value the program computes, and the regression gate reproduces both 2012 outputs byte for byte.
Both sources include ``mobcal_ljread.inc``, the reader of the element table that ``mobcal.run``
renders into every run directory as ``parameters.tab``, ``mobcal_rng.inc``, the
counter-based generator the seed record of ``mobcal.in`` can select, ``mobcal_arrays.inc``,
the atom bound ``len`` with the four common blocks it dimensions, and ``mobcal_settings.inc``,
the reader of the run settings (the temperature and the five sampling counts) that the driver
renders as ``settings.tab``; all four are pinned and recorded like them.

The build recipe is also stated here and nowhere else. ``-fno-automatic`` is mandatory: the code
relies on local variables keeping their values between calls, which g77 gave it by default. An
optimized gfortran build without the flag runs to completion and loses every trajectory, loudly
(zero completed), so this is not the kind of defect that quietly moves a published number. With
the flag, optimized builds reproduce the 2012 reference outputs byte for byte on Windows, macOS
and Linux. ``-std=legacy`` silences the Fortran 2018 deleted-feature diagnostics (DO loops ending
on a non-CONTINUE statement, arithmetic IF, and the like) and changes no generated code; the
warning count it leaves is expected to be zero, so a nonzero count is worth reading.

The link flags in ``LINK_FLAGS`` make a binary that runs on a machine with no gfortran runtime,
which is what the installers ship. ``-static`` on Windows, where a dynamically linked MSYS2
binary also dies silently when launched from PowerShell, and on Linux, where it removes the
dependence on the build machine's glibc as well. Apple's linker has no fully static mode, so on
macOS the three gfortran runtime libraries are linked statically and the binary needs only
``libSystem``. None of these flags changes the numbers: the regression gate runs under them.

``build`` captures what the compiler writes and counts its warnings; the self-check and CI fail on
any. Without ``-std=legacy`` each source draws 64. It also records what it built in
``build.json`` beside the binaries: the compiler, the flags, and the SHA-256 of each source and
binary, which the installed program's self-check compares against the binaries it finds.

    uv run mobcal build            # both gases into build/fortran/
    uv run mobcal build --gas he   # one
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from mobcal import ROOT, __version__

FORTRAN_DIR = ROOT / "fortran"

GASES = ("he", "n2")
SOURCE = {"he": "mobcal_He.f", "n2": "mobcal_N2.f"}
# Included by both sources: the element-table reader, the Philox4x32-10 generator, the atom
# bound with the four common blocks it dimensions, the run-settings reader, the b2max
# search of a divided run, and the blocks of one in chunks. Included by the helium source
# alone: the projection and hard-sphere pass of a divided run, and of a run that leaves it out.
INCLUDES = ("mobcal_ljread.inc", "mobcal_rng.inc", "mobcal_arrays.inc", "mobcal_settings.inc",
            "mobcal_b2max.inc", "mobcal_chunk.inc", "mobcal_hspass.inc")

# The 2012 files, as committed at bushgroup/MOBCAL-2012 tag v1.0 (commit 4f3be72) and copied
# here from those blobs on 2026-10-21, LF line endings (see .gitattributes); the two sources
# with the changes fortran/README.md lists under Changes, and the includes they share.
SHA256 = {
    "mobcal_He.f": "dc2836a67739ebca65b247afb7e786d58083ca41b08342f86fc444f720b8ed23",
    "mobcal_N2.f": "bf62a51c194b84ad288d823456239bb92eaea6d2ea04c7b9a6252b1fe7d254b1",
    "mobcal_ljread.inc": "12fb363a194049ae65f5fc3dd66d7e524b91cf7adb4d96c015f55fb1d7c11b4e",
    "mobcal_rng.inc": "242d6da6e9b406623da9d1af050217613e724fc8fd1dbb3c2b005ae003c90202",
    "mobcal_arrays.inc": "6cfa5f8378315b1193dd154c9228f2b891165ee2437bef27f87833c2a9c6878a",
    "mobcal_settings.inc": "bbf0cc80941b277e31b4bd0e6d5108a0c260c56d38804365d5e16f4fc928f3bd",
    "mobcal_b2max.inc": "ea83b350be9bf97bad5d40831e7997bb58b9b9ce263927a13b695895b1e3b647",
    "mobcal_chunk.inc": "27e2454fc308ab1eab3a86c4a500edaa8f2948a4f7ddfb11b3d28e3e8de2381a",
    "mobcal_hspass.inc": "e6a2990530faf5f97668df2073db331bc58a5bb92006a78da3fe70574b92f4d0",
    "Choline.mfj": "a4cf1c4a14a2a84c49eb9b369df81070f6978c6d9ecd320ea521dc094499d8db",
    "mobcal.in": "5b7804c2fe64b28b1466f9d5df473014d8b623d44efb5674ca3ad78203bc3ecb",
    "sample-output/Choline_He.out":
        "9712d7065c477373c5ddffdb59fd6b5df5f4dc413b0d34af1322c9c9cb2cd427",
    "sample-output/Choline_N2.out":
        "1da0eddc492d95282c5707a3c7f83489b9dcac8f5048453e533216da54a58e99",
}

FFLAGS = ["-O3", "-fno-automatic", "-std=legacy"]
LINK_FLAGS = {
    "win32": ["-static"],
    "linux": ["-static"],
    "darwin": ["-static-libgfortran", "-static-libgcc", "-static-libquadmath"],
}

MANIFEST = "build.json"
# Beside ``fortran/`` in an installed program: the commit it was packaged from, written by
# tools/build_bundle.py from ``_commit()`` run on the source tree.
COMMIT_FILE = "commit.txt"

# Where MSYS2 puts gfortran on Windows, in the order they are tried: UCRT64, and MINGW64, for
# which MSYS2 stopped serving gcc-fortran in December 2026 but where older installs have it.
# Without its directory on PATH, a gfortran invocation fails with exit 1 and no output at all,
# which reads like a source error rather than a missing compiler.
MSYS2_BINS = (Path(r"C:\msys64\ucrt64\bin"), Path(r"C:\msys64\mingw64\bin"))

# A diagnostic gfortran classes as a warning ("Warning: ..." on a line of its own, after the
# source excerpt), or one the linker passes back through it ("ld: warning: ...").
_WARNING = re.compile(r"^(?:Warning: |\S*\bld(?:\.exe)?: warning: )", re.M)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sources(fortran_dir: Path = FORTRAN_DIR) -> list[str]:
    """Return one line per pinned file that is missing or differs. Empty means byte-identical."""
    problems = []
    for rel, want in SHA256.items():
        p = fortran_dir / rel
        if not p.is_file():
            problems.append(f"{rel}: missing")
            continue
        got = _sha256(p)
        if got != want:
            problems.append(f"{rel}: sha256 {got[:12]}... differs from the pinned {want[:12]}...")
    return problems


def find_gfortran() -> str | None:
    """The gfortran to use, or None. Honours ``$FC`` first, then PATH, then MSYS2's
    directories."""
    fc = os.environ.get("FC")
    if fc and shutil.which(fc):
        return shutil.which(fc)
    found = shutil.which("gfortran")
    if found:
        return found
    if sys.platform == "win32":
        for d in MSYS2_BINS:
            if (d / "gfortran.exe").is_file():
                return str(d / "gfortran.exe")
    return None


def flags() -> list[str]:
    return FFLAGS + LINK_FLAGS.get(sys.platform, [])


def frozen() -> bool:
    """True in an installed (PyInstaller-built) program, False in a source checkout."""
    return bool(getattr(sys, "frozen", False))


def install_dir() -> Path:
    """The installed program's own directory: where the executable is. Frozen only."""
    return Path(sys.executable).resolve().parent


def payload_dir() -> Path:
    """Where an installed program's ``fortran/`` and ``examples/`` are: beside the executable,
    except inside a macOS app bundle, where they are in ``Contents/Resources`` (codesign takes
    every file in ``Contents/MacOS`` for code, and the Fortran binaries must keep the bytes
    their build.json records). Frozen only."""
    d = install_dir()
    if d.name == "MacOS" and d.parent.name == "Contents" and (d.parent / "Resources").is_dir():
        return d.parent / "Resources"
    return d


def binary_name(gas: str) -> str:
    return f"mobcal_{gas}" + (".exe" if sys.platform == "win32" else "")


def binary_dir() -> Path:
    """Where the built binaries are looked for, and never on PATH.

    ``$MOBCAL_BIN_DIR`` first; then, in a frozen (installed) program, the ``fortran`` directory
    beside the executable (in ``Contents/Resources`` of the macOS app), where the installer puts
    the binaries built in CI; otherwise
    ``build/fortran/`` under this checkout, where ``mobcal build`` writes them.
    """
    env = os.environ.get("MOBCAL_BIN_DIR")
    if env:
        return Path(env)
    if frozen():
        return payload_dir() / "fortran"
    return ROOT / "build" / "fortran"


def examples_dir() -> Path:
    """Where ``Choline.mfj`` and ``sample-output/`` are: ``examples/`` beside an installed
    program, which carries copies of them, and ``fortran/`` in a source checkout."""
    return payload_dir() / "examples" if frozen() else FORTRAN_DIR


def find_binary(gas: str) -> Path:
    """The built binary for one gas. Raises FileNotFoundError, naming where it looked."""
    if gas not in GASES:
        raise ValueError(f"gas must be one of {GASES}, not {gas!r}")
    p = binary_dir() / binary_name(gas)
    if not p.is_file():
        raise FileNotFoundError(f"no {p.name} in {p.parent}: run `mobcal build`, or point "
                                f"MOBCAL_BIN_DIR at a directory that holds it")
    return p


def count_warnings(log: str) -> int:
    """The number of warnings in what gfortran wrote to stdout and stderr."""
    return len(_WARNING.findall(log))


@dataclass(frozen=True)
class Build:
    binary: Path
    log: str  # the compiler's stdout and stderr, interleaved as it wrote them

    @property
    def warnings(self) -> int:
        return count_warnings(self.log)


def build(gas: str, out_dir: Path, gfortran: str | None = None) -> Build:
    """Compile one gas's source into ``out_dir``; return the binary's path and the compiler's log.

    Raises FileNotFoundError when no gfortran is found and CalledProcessError when the compile
    fails. The compiler's output is captured, so that its warnings can be counted, and echoed to
    stderr unchanged; ``LC_ALL=C`` keeps it in the language the count expects.
    """
    if gas not in GASES:
        raise ValueError(f"gas must be one of {GASES}, not {gas!r}")
    gfortran = gfortran or find_gfortran()
    if gfortran is None:
        raise FileNotFoundError("no gfortran found ($FC, PATH, or on Windows "
                                f"{' or '.join(map(str, MSYS2_BINS))})")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / binary_name(gas)
    src = FORTRAN_DIR / SOURCE[gas]
    cmd = [gfortran, *flags(), "-o", str(out), str(src)]
    proc = subprocess.run(cmd, env=_env(gfortran), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace")
    sys.stderr.write(proc.stdout)
    if proc.returncode != 0:
        raise subprocess.CalledProcessError(proc.returncode, cmd, output=proc.stdout)
    _record(out_dir, gas, out, gfortran)
    return Build(out, proc.stdout)


def _env(gfortran: str) -> dict[str, str]:
    """The environment a gfortran subprocess runs in: messages in English, and on Windows the
    compiler's own directory first on PATH, where MSYS2's gfortran finds its tools."""
    env = dict(os.environ, LC_ALL="C")
    if sys.platform == "win32":
        env["PATH"] = str(Path(gfortran).parent) + os.pathsep + env.get("PATH", "")
    return env


def compiler_version(gfortran: str) -> str:
    """The first line of ``gfortran --version``, or an empty string if it will not say."""
    try:
        proc = subprocess.run([gfortran, "--version"], env=_env(gfortran), capture_output=True,
                              text=True, errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout.splitlines()[0].strip() if proc.stdout else ""


# git started from the window, or during a run, as the driver starts the program
# (run._POPEN_EXTRA): no console window on Windows, its own session elsewhere, so a terminal's
# Ctrl+C reaches the driver and not a lookup it is waiting on
_DETACHED = ({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt"
             else {"start_new_session": True})


def _git(root: Path, *args: str) -> str | None:
    try:
        git = os.environ.get("MOBCAL_GIT", "git")
        proc = subprocess.run([git, "-C", str(root), *args], capture_output=True, text=True,
                              timeout=30, **_DETACHED)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _commit(root: Path = ROOT) -> str:
    """The commit this program is: the one lookup, whoever stamps it into a file.

    In an installed (frozen) program, the commit packaging stamped in ``commit.txt`` beside
    ``fortran/``, else empty; never git, since an install sits in whatever directory the user
    chose, which may be inside some other checkout. From a source tree, the checkout's HEAD,
    with ``-dirty`` appended when the tree has changes or untracked files that HEAD does not (as
    ``git describe --dirty`` marks it), since the binaries then came from code no commit
    holds. Without git, CI's ``$GITHUB_SHA``; else empty."""
    if frozen():
        try:
            return (payload_dir() / COMMIT_FILE).read_text(encoding="utf-8").strip()
        except OSError:
            return ""
    head = _git(root, "rev-parse", "HEAD")
    if head is None:
        return os.environ.get("GITHUB_SHA", "")
    status = _git(root, "status", "--porcelain")
    return head.strip() + ("-dirty" if status is None or status.strip() else "")


def short_commit(commit: str) -> str:
    """A recorded commit for a report: twelve hex digits, keeping a ``-dirty`` mark."""
    sha, dirty, _ = commit.partition("-dirty")
    return sha[:12] + dirty


def read_manifest(bin_dir: Path) -> dict:
    """``build.json`` in ``bin_dir``, or an empty record if there is none or it does not parse."""
    try:
        m = json.loads((bin_dir / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return m if isinstance(m, dict) and isinstance(m.get("binaries"), dict) else {}


def _record(out_dir: Path, gas: str, binary: Path, gfortran: str) -> None:
    """Add (or replace) one binary's entry in ``out_dir/build.json``."""
    m = read_manifest(out_dir) or {"binaries": {}}
    m["binaries"][binary.name] = {
        "gas": gas,
        "source": SOURCE[gas],
        "source_sha256": _sha256(FORTRAN_DIR / SOURCE[gas]),
        "includes": {inc: _sha256(FORTRAN_DIR / inc) for inc in INCLUDES},
        "sha256": _sha256(binary),
        "compiler": compiler_version(gfortran),
        "flags": flags(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "mobcal": __version__,
        "commit": _commit(),
        "built": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out_dir / MANIFEST).write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")


def verify_binaries(bin_dir: Path | None = None,
                    gases: tuple[str, ...] = GASES) -> list[str]:
    """One line per problem with the binaries in ``bin_dir`` (default ``binary_dir()``), checked
    against the ``build.json`` written when they were built. Empty means the binaries of
    ``gases`` (default both) are
    there, are the files that were built, were built from the pinned source and includes, and
    were built with ``-fno-automatic``."""
    d = bin_dir or binary_dir()
    m = read_manifest(d)
    if not m:
        return [f"no readable {MANIFEST} in {d}"]
    problems = []
    for gas in gases:
        name = binary_name(gas)
        rec = m["binaries"].get(name)
        if not (d / name).is_file():
            problems.append(f"{name}: missing from {d}")
        elif not isinstance(rec, dict):
            problems.append(f"{name}: not recorded in {MANIFEST}")
        elif _sha256(d / name) != rec.get("sha256"):
            problems.append(f"{name}: sha256 differs from the one recorded when it was built")
        elif rec.get("source_sha256") != SHA256[SOURCE[gas]]:
            problems.append(f"{name}: built from a {SOURCE[gas]} that is not the pinned file")
        elif any(rec.get("includes", {}).get(inc) != SHA256[inc] for inc in INCLUDES):
            inc = next(i for i in INCLUDES if rec.get("includes", {}).get(i) != SHA256[i])
            problems.append(f"{name}: built from a {inc} that is not the pinned file")
        elif "-fno-automatic" not in rec.get("flags", []):
            problems.append(f"{name}: built without -fno-automatic")
    return problems


@dataclass(frozen=True)
class Programs:
    """What the program a batch would run checks as, and what ``mobcal run`` and the window do
    about it. One that does not check is refused, unless ``MOBCAL_BIN_DIR`` names it: setting
    the variable says which program to run, so it runs, with a warning and the problems in each
    run's record."""

    gas: str
    directory: Path
    problems: tuple[str, ...]  # verify_binaries' lines for this gas
    named: bool  # MOBCAL_BIN_DIR chose the directory

    @property
    def refused(self) -> bool:
        return bool(self.problems) and not self.named

    @property
    def message(self) -> str:
        """Empty when the program checks."""
        if not self.problems:
            return ""
        what = (f"the {'helium' if self.gas == 'he' else 'nitrogen'} program in "
                f"{self.directory} does not check ({'; '.join(self.problems)})")
        if self.named:
            return f"{what}; it runs all the same, since MOBCAL_BIN_DIR names it"
        return f"{what}; " + ("reinstall MOBCAL" if frozen() else "run `mobcal build`")


def check_programs(gas: str) -> Programs:
    """``verify_binaries`` for the one gas a batch computes, where ``binary_dir()`` finds it:
    made once, before the batch starts."""
    d = binary_dir()
    return Programs(gas, d, tuple(verify_binaries(d, (gas,))),
                    bool(os.environ.get("MOBCAL_BIN_DIR")))


def describe() -> str:
    """One line for a banner or a log: compiler, flags, platform."""
    gf = find_gfortran() or "no gfortran"
    return f"{gf} {' '.join(flags())} on {platform.platform()}"
