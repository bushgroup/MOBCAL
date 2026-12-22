"""Build the installable mobcal folder: PyInstaller, then the Fortran binaries beside it.

    uv run tools/build_bundle.py [--bin-dir DIR] [--archive] [--skip-pyinstaller]

1. Checks the binaries in ``--bin-dir`` (default ``build/fortran/``, where ``mobcal build`` writes
   and where CI downloads its build artifact) against their ``build.json`` and the 2012 pins,
   and checks that each one needs no gfortran runtime: no program interpreter on Linux (a
   static binary), nothing outside ``/usr/lib`` and ``/System`` on macOS, no MinGW runtime DLL
   on Windows.
2. Runs PyInstaller on ``packaging/mobcal.spec``, giving ``dist/mobcal/`` with the console
   ``mobcal``, ``ccs-ion`` and ``ccs-result`` and the windowed ``mobcal-gui`` in it, and on macOS
   ``dist/MOBCAL.app``, whose ``Contents/MacOS/`` holds all four.
3. Copies the binaries and ``build.json`` to ``fortran/`` beside the executables (executable,
   since an artifact download loses the mode), ``Choline.mfj``, the two 2012 outputs and one
   ORCA and one Gaussian output of the choline cation (``tests/data/qm/``) to ``examples/``,
   ``LICENSE`` and ``commit.txt`` (the commit the bundle is built at, which ``mobcal version``
   prints); on macOS into the ``.app``'s ``Contents/Resources``, after which the bundle is sealed
   again, ad hoc, since adding files breaks the seal PyInstaller's ad-hoc signature put on it.
4. Runs the built program's ``self-check`` with ``PATH`` cut to the operating system's own
   directories and no ``MOBCAL_BIN_DIR``, writing ``build/self-check.log``, times two
   ``mobcal version`` starts, has the built ``ccs-ion`` import the ORCA example's CHELPG
   charges and the Gaussian example's MK charges as ion files and export each as a ``.mfj``,
   each of which must hold what the source tree's import gives, and the ``.mfj`` its bytes
   (cclib and everything under it are in the bundle and work), has it assign the MMFF94 types of
   the first of them from a SMILES as the source tree does (RDKit is in the bundle and works), has
   the built ``mobcal`` run a
   short calculation of ``Choline.mfj`` and the built ``ccs-result`` unpack its result file,
   which must write the files and the seed the source tree's unpack does, and opens and closes
   the window
   with ``mobcal gui --check`` on Qt's offscreen platform (Qt and its plugins are in the bundle
   and start).
5. With ``--archive`` (macOS and Linux), writes ``dist/mobcal-<version>-<os>-<arch>.tar.gz``,
   whose top folder is ``mobcal-<version>/`` on Linux and ``MOBCAL.app`` on macOS. Windows
   packages the folder with Inno Setup instead (``tools/build_exe.ps1``).

The binaries are built in CI, not on the machine that runs this; a local ``mobcal build`` is
for trying the chain, and its ``build.json`` says where it came from either way.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import mobcal  # noqa: E402
from mobcal import fortran  # noqa: E402

DIST = ROOT / "dist"
APP = DIST / "MOBCAL.app"  # macOS only
# Where the executables are; and where fortran/, examples/ and LICENSE go: beside them, except
# in the macOS app, where codesign would take them for unsigned code in Contents/MacOS
# (mobcal.fortran.payload_dir finds them in Contents/Resources).
BUNDLE = APP / "Contents" / "MacOS" if sys.platform == "darwin" else DIST / "mobcal"
PAYLOAD = APP / "Contents" / "Resources" if sys.platform == "darwin" else BUNDLE
_SUFFIX = ".exe" if sys.platform == "win32" else ""
EXE, ION_EXE, RESULT_EXE, GUI_EXE = (f"{n}{_SUFFIX}" for n in ("mobcal", "ccs-ion", "ccs-result",
                                                                "mobcal-gui"))
# The settings of the unpack check's run: the 2012 helium method cut to a second's work.
SHORT_RUN = ("--method", "2012-he", "--itn", "1", "--inp", "4", "--imp", "10", "--inum", "2000",
             "--inor", "4")
WORK = ROOT / "build" / "pyinstaller"
SELF_CHECK_LOG = ROOT / "build" / "self-check.log"

# The outputs the bundle carries as examples, and the charges the import check takes.
QM = ROOT / "tests" / "data" / "qm"
EXAMPLES = {QM / "orca" / "choline_sp" / "choline_sp.out": "chelpg",
            QM / "gaussian" / "choline_2012_mk" / "choline_2012_mk.log": "mk"}

CHOLINE = "C[N+](C)(C)CCO"  # the SMILES the type check takes

# MinGW's runtime, which a dynamically linked MSYS2 binary imports and a clean Windows lacks.
_MINGW_DLL = re.compile(rb"(?i)(libgfortran|libgcc_s|libquadmath|libwinpthread)[\w.-]*\.dll")


def _elf_interpreter(path: Path) -> bool:
    """True if a 64-bit little-endian ELF file asks for a program interpreter (is dynamic)."""
    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise ValueError(f"{path.name} is not a 64-bit little-endian ELF file")
    phoff, = struct.unpack_from("<Q", data, 0x20)
    phentsize, phnum = struct.unpack_from("<HH", data, 0x36)
    return any(struct.unpack_from("<I", data, phoff + i * phentsize)[0] == 3  # PT_INTERP
               for i in range(phnum))


def runtime_problems(binary: Path) -> list[str]:
    """What a machine without gfortran would be missing to run this binary; empty if nothing."""
    if sys.platform == "linux":
        return [f"{binary.name} is dynamically linked"] if _elf_interpreter(binary) else []
    if sys.platform == "darwin":
        out = subprocess.run(["otool", "-L", str(binary)], capture_output=True, text=True,
                             check=True).stdout.splitlines()[1:]
        libs = [line.split()[0] for line in out if line.strip()]
        return [f"{binary.name} links {lib}" for lib in libs
                if not lib.startswith(("/usr/lib/", "/System/"))]
    if sys.platform == "win32":
        found = sorted({m.group(0).decode() for m in _MINGW_DLL.finditer(binary.read_bytes())})
        return [f"{binary.name} imports {dll}" for dll in found]
    return []


def check_binaries(bin_dir: Path) -> None:
    for gas in fortran.GASES:
        p = bin_dir / fortran.binary_name(gas)
        if p.is_file():
            p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    problems = fortran.verify_binaries(bin_dir)
    for gas in fortran.GASES:
        p = bin_dir / fortran.binary_name(gas)
        if p.is_file():
            problems += runtime_problems(p)
    if problems:
        raise SystemExit("refusing to bundle the binaries in {}:\n  {}".format(
            bin_dir, "\n  ".join(problems)))
    rec = fortran.read_manifest(bin_dir)["binaries"][fortran.binary_name("he")]
    print(f"binaries: {bin_dir}, {rec.get('compiler')}, {' '.join(rec.get('flags', []))}, "
          f"commit {fortran.short_commit(rec.get('commit', '')) or 'unrecorded'}")


def pyinstaller() -> None:
    cmd = [sys.executable, "-m", "PyInstaller", str(ROOT / "packaging" / "mobcal.spec"),
           "--distpath", str(DIST), "--workpath", str(WORK), "--noconfirm", "--clean"]
    print("+ " + " ".join(cmd), flush=True)
    # A PYTHONPATH left by some other software puts its directory on the Analysis's search path.
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONPATH", "PYTHONHOME")}
    subprocess.run(cmd, check=True, cwd=ROOT, env=env)


def assemble(bin_dir: Path) -> None:
    for name in (EXE, GUI_EXE):
        if not (BUNDLE / name).is_file():
            raise SystemExit(f"no {BUNDLE / name}: run without --skip-pyinstaller first")
    for sub in ("fortran", "examples"):
        shutil.rmtree(PAYLOAD / sub, ignore_errors=True)
    (PAYLOAD / "fortran").mkdir()
    for name in [fortran.binary_name(g) for g in fortran.GASES] + [fortran.MANIFEST]:
        shutil.copy2(bin_dir / name, PAYLOAD / "fortran" / name)
        if name != fortran.MANIFEST:
            (PAYLOAD / "fortran" / name).chmod(0o755)
    (PAYLOAD / "examples" / "sample-output").mkdir(parents=True)
    for rel in ("Choline.mfj", "sample-output/Choline_He.out", "sample-output/Choline_N2.out"):
        shutil.copy2(fortran.FORTRAN_DIR / rel, PAYLOAD / "examples" / rel)
    for example in EXAMPLES:
        shutil.copy2(example, PAYLOAD / "examples" / example.name)
    shutil.copy2(ROOT / "LICENSE", PAYLOAD / "LICENSE")
    (PAYLOAD / fortran.COMMIT_FILE).write_text(fortran._commit() + "\n", encoding="utf-8",
                                               newline="\n")
    if sys.platform == "darwin":
        # Not --deep: that would re-sign the Fortran binaries, changing the bytes build.json
        # records. They are already signed (the arm64 linker signs ad hoc), as is everything
        # PyInstaller wrote; only the bundle's seal needs renewing.
        subprocess.run(["codesign", "--force", "--sign", "-", str(APP)], check=True)
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(APP)], check=True)


def clean_env() -> dict[str, str]:
    """The environment of a machine with nothing installed: the OS's own PATH and no hints."""
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("PATH", "MOBCAL_BIN_DIR", "FC", "PYTHONPATH", "PYTHONHOME",
                                "VIRTUAL_ENV")}
    if sys.platform == "win32":
        sr = os.environ.get("SystemRoot", r"C:\Windows")
        env["PATH"] = os.pathsep.join([rf"{sr}\System32", sr, rf"{sr}\System32\Wbem"])
    else:
        env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
    return env


def self_check() -> None:
    exe = BUNDLE / EXE
    SELF_CHECK_LOG.unlink(missing_ok=True)
    env = clean_env()
    rc = subprocess.run([str(exe), "self-check", "--report", str(SELF_CHECK_LOG)], env=env,
                        cwd=DIST).returncode
    if rc != 0:
        raise SystemExit(f"the built program's self-check failed (exit {rc}); "
                         f"report in {SELF_CHECK_LOG}")
    for label in ("cold", "warm"):
        t0 = time.perf_counter()
        out = subprocess.run([str(exe), "version"], env=env, capture_output=True, text=True,
                             check=True).stdout.strip()
        print(f"{label} start: mobcal version -> {out} in {time.perf_counter() - t0:.2f} s")
        commit = fortran.short_commit(fortran._commit())
        want = f"{mobcal.__version__} ({commit})" if commit else mobcal.__version__
        if out != want:
            raise SystemExit(f"the built program says {out!r}, the source {want!r}")


def import_check() -> None:
    from mobcal import parameters
    from mobcal.io import ion, structure
    exe = BUNDLE / ION_EXE
    work = ROOT / "build" / "import-check"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    for example, charges in EXAMPLES.items():
        out = work / f"{example.stem}_{charges}.ion.json"
        t0 = time.perf_counter()
        steps = (["import", str(PAYLOAD / "examples" / example.name), "--charges", charges,
                  "-o", str(out)], ["export", str(out)])
        for step in steps:
            proc = subprocess.run([str(exe), *step], env=clean_env(), capture_output=True,
                                  text=True)
            if proc.returncode != 0:
                raise SystemExit(f"the built program's {step[0]} failed (exit "
                                 f"{proc.returncode}):\n{proc.stdout}{proc.stderr}")
        seconds = time.perf_counter() - t0
        # The ion file differs from the source tree's in when, by what and from which path it
        # was written; what it holds, and the .mfj written from it, may not.
        want = structure.convert(structure.read(example), charges)
        got = ion.Ion.read(out)
        mfj = work / f"{example.stem}_{charges}.mfj"
        same = (got.mfj(parameters.shipped("he")) == want.mfj
                and mfj.read_text(encoding="latin-1") == want.mfj.text()
                and got.columns == want.ion.columns
                and got.import_record["charges"] == want.record["charges"]
                and got.import_record["source"]["sha256"] == want.record["source"]["sha256"])
        if not same:
            raise SystemExit(f"the built program's import wrote {out}, or its export {mfj}, "
                             "which differs from the source tree's")
        print(f"import and export: {example.name} --charges {charges} in {seconds:.2f} s, the "
              "source tree's ion file and .mfj")


def type_check() -> None:
    """``ccs-ion type`` on the ion file ``import_check`` left."""
    from mobcal.io import ion, smiles
    source = ROOT / "build" / "import-check" / "choline_sp_chelpg.ion.json"
    t0 = time.perf_counter()
    proc = subprocess.run([str(BUNDLE / ION_EXE), "type", str(source), "--smiles", CHOLINE],
                          env=clean_env(), capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"the built program's type failed (exit {proc.returncode}):\n"
                         f"{proc.stdout}{proc.stderr}")
    want = smiles.assign(ion.Ion.read(source), CHOLINE)
    got = ion.Ion.read(source.with_name("choline_sp_chelpg_mmff94.ion.json"))
    if (got.columns, got.per_atom) != (want.ion.columns, want.ion.per_atom):
        raise SystemExit("the built program's MMFF94 types differ from the source tree's:\n"
                         + proc.stdout)
    print(f"type: choline by {want.program} in {time.perf_counter() - t0:.2f} s, the source "
          "tree's types")


def unpack_check() -> None:
    from mobcal.io import result
    work = ROOT / "build" / "unpack-check"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    t0 = time.perf_counter()
    proc = subprocess.run([str(BUNDLE / EXE), "run", str(PAYLOAD / "examples" / "Choline.mfj"),
                           *SHORT_RUN, "--out", str(work / "runs")], env=clean_env(), cwd=work,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"the built program's run failed (exit {proc.returncode}):\n"
                         f"{proc.stdout}{proc.stderr}")
    found = sorted((work / "runs").rglob(f"*{result.SUFFIX}"))
    if len(found) != 1:
        raise SystemExit(f"the built program's run wrote {len(found)} result files, not one")
    proc = subprocess.run([str(BUNDLE / RESULT_EXE), "unpack", str(found[0]), "-o",
                           str(work / "built")], env=clean_env(), cwd=work, capture_output=True,
                          text=True)
    if proc.returncode != 0:
        raise SystemExit(f"the built program's unpack failed (exit {proc.returncode}):\n"
                         f"{proc.stdout}{proc.stderr}")
    want = result.unpack(result.Result.read(found[0]), work / "source")
    got = [work / "built" / w.path.name for w in (want.ion, want.method)]
    same = (all(g.is_file() and g.read_bytes() == w.path.read_bytes()
                for g, w in zip(got, (want.ion, want.method), strict=True))
            and f"\nseed: {want.seed}, " in proc.stdout)
    if not same:
        raise SystemExit(f"the built program's unpack of {found[0]} wrote other files or another "
                         f"seed than the source tree's:\n{proc.stdout}")
    print(f"run and unpack: Choline.mfj, seed {want.seed}, in "
          f"{time.perf_counter() - t0:.2f} s, the source tree's ion and method files")


def window_check() -> None:
    env = {**clean_env(), "QT_QPA_PLATFORM": "offscreen"}
    t0 = time.perf_counter()
    proc = subprocess.run([str(BUNDLE / EXE), "gui", "--check"], env=env, capture_output=True,
                          text=True, timeout=300)
    if proc.returncode != 0:
        raise SystemExit(f"the built program's window did not open (exit {proc.returncode}):\n"
                         f"{proc.stdout}{proc.stderr}")
    print(f"window: {proc.stdout.strip()} in {time.perf_counter() - t0:.2f} s")


def archive_name() -> str:
    os_name = {"darwin": "macos", "linux": "linux", "win32": "windows"}.get(sys.platform,
                                                                         sys.platform)
    arch = {"amd64": "x86_64", "aarch64": "arm64"}.get(platform.machine().lower(),
                                                        platform.machine().lower())
    return f"mobcal-{mobcal.__version__}-{os_name}-{arch}.tar.gz"


def archive() -> Path:
    out = DIST / archive_name()
    with tarfile.open(out, "w:gz") as tf:
        if sys.platform == "darwin":
            tf.add(APP, arcname=APP.name)
        else:
            tf.add(BUNDLE, arcname=f"mobcal-{mobcal.__version__}")
    return out


def size(path: Path) -> float:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 2**20


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bin-dir", type=Path, default=ROOT / "build" / "fortran",
                    help="where the built binaries and their build.json are")
    ap.add_argument("--archive", action="store_true", help="also write the .tar.gz")
    ap.add_argument("--skip-pyinstaller", action="store_true",
                    help="reuse dist/mobcal/ and only redo the binaries, examples and checks")
    args = ap.parse_args()

    t0 = time.perf_counter()
    check_binaries(args.bin_dir.resolve())
    if not args.skip_pyinstaller:
        pyinstaller()
    assemble(args.bin_dir.resolve())
    top = APP if sys.platform == "darwin" else BUNDLE
    print(f"bundle: {top}, {size(top):.1f} MB")
    self_check()
    import_check()
    type_check()
    unpack_check()
    window_check()
    if args.archive:
        out = archive()
        print(f"archive: {out}, {out.stat().st_size / 2**20:.1f} MB")
    print(f"done in {time.perf_counter() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
