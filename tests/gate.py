"""The regression gate's two list files, its tier-1 filter, and the shared run pool's types.

The choline runs themselves go through ``mobcal.run`` from the session fixture in
``conftest.py``; what lives here is what the comparison needs beyond that: the stochastic-lines
list and the filter that applies it, the strict-platforms list, the key this platform is listed
under, where the references are (``tests/reference/``, derived from the 2012 originals under
``fortran/sample-output/`` by two changes of print format that ``test_reference.py`` checks,
and from the 2000 release's example output by those two and the exponent letter), how the 2000
example is cut to its first sets, the line a split run's worker adds to its output, and the
dataclasses the pool fixture hands the tests.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from mobcal import fortran
from mobcal.io.outfile import OutFile
from mobcal.run import Job, Result

HERE = Path(__file__).resolve().parent
STOCHASTIC_LINES = HERE / "stochastic-lines.txt"
STRICT_PLATFORMS = HERE / "strict-platforms.txt"
PLATFORMS = ("linux", "macos", "windows")

ORIGINALS = fortran.FORTRAN_DIR / "sample-output"
"""The 2012 outputs, never edited."""
REFS = HERE / "reference"
"""What the gate compares with: the 2012 outputs as the current programs print them, tied to
``ORIGINALS`` line by line by ``test_reference.py``."""
REFERENCE = {"he": "Choline_He.out", "n2": "Choline_N2.out"}
CHOLINE = fortran.FORTRAN_DIR / "Choline.mfj"

MOBCAL_2000 = HERE / "data" / "mobcal-2000"
"""The example of the Jarrold group's 2000 helium release, as distributed and never edited:
``a10A1.mfj`` (Ala10Na+, 50 coordinate sets of 104 atoms), its output ``a10A1.out.orig`` and its
run file ``mobcal.run``."""
A10A1 = MOBCAL_2000 / "a10A1.mfj"
A10A1_ORIG = MOBCAL_2000 / "a10A1.out.orig"
A10A1_REF = REFS / "a10A1.out"
"""``a10A1.out.orig`` as the shipped helium program prints it under ``METHOD_2000``, tied to the
original line by line by ``test_reference.py``."""
METHOD_2000 = "2000-he"
A10A1_SETS = 50
SLICE_2000 = 5
"""The coordinate sets of ``a10A1.mfj`` run in every session; the whole example carries the
``mobcal2000`` marker."""
MASS_LINE = " mass of ion ="
SET_COUNT = re.compile(r"^ number of coordinate sets =\s*(\d+)$")


def a10A1_sets(k: int) -> str:
    """The first ``k`` coordinate sets of ``a10A1.mfj``, its set count line saying ``k``.

    The file is six header lines, then each set's atom lines, each set followed by the atom
    count. The program treats the sets one after another on one RANLUX stream (``mobil4``,
    ``mobil2``, then ``ncoord`` reads the next set), so a run of the first k sets prints the
    lines a run of all of them prints for those sets (``first_sets``)."""
    if not 2 <= k <= A10A1_SETS:
        raise ValueError(f"k = {k}: one set takes the program's single-set path")
    lines = A10A1.read_text(encoding="ascii").split("\n")
    per = int(lines[2]) + 1
    out = lines[:6] + lines[6:6 + k * per]
    out[1] = str(k)
    return "\n".join(out) + "\n"


def first_sets(ref: list[str], new: list[str], k: int) -> tuple[list[str], list[str]]:
    """What a run of the first ``k`` sets of ``a10A1.mfj`` (``new``) shares with a run of all
    50 (``ref``): the lines of the whole run from the top to the blank lines before ``coordinate
    set = k+1``, and as many lines of ``new``, each without its set-count line. Both whole and
    unchanged for the whole example."""
    if k == A10A1_SETS:
        return ref, new
    end = ref.index(f" coordinate set ={k + 1:5d}")
    while ref[end - 1] == "":
        end -= 1
    return ([s for s in ref[:end] if not SET_COUNT.match(s)],
            [s for s in new[:end] if not SET_COUNT.match(s)])


def underived_2000(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """``underived`` against a 2000 output, whose ``mass of ion`` line prints the exponent
    letter ``D`` where format 604 has printed ``E`` since 2012 (``mobcal.io.outfile``)."""
    old = [s.replace("D", "E") if s.startswith(MASS_LINE) else s for s in old]
    return underived(old, new)


MOBCAL_2018 = HERE / "data" / "mobcal-2018"
"""Outputs of the two MMFF94/exp-6 programs of bushgroup/MOBCAL-2018 at ``v1.0``, built unedited,
for choline in its nine-column layout (``CHOLINE_2018``) at ``SEED_2018``, never edited."""
CHOLINE_2018 = HERE / "data" / "ion" / "choline_2018.mfj"
REFERENCE_2018 = {"he": "choline_He_1000.out", "n2": "choline_N2_1000.out"}
SEED_2018 = 1000
SETTINGS_2018 = {"he": {"temperature": 298, "imp": 100}, "n2": {"temperature": 298, "imp": 50}}
"""What those programs compiled in where the 2012 programs had 301 K and 1,000."""
_CHARGE_PAIR = (" total charge =", " total absolute charge =")


def underived_2018(old: list[str], new: list[str], gas: str) -> list[tuple[str, str]]:
    """``underived_2000`` against an output of a 2018 program: the ``mass of ion`` exponent
    letter, and in nitrogen the total charge and total absolute charge, which that program
    prints twice in ``calc`` mode and the current one once."""
    if gas == "n2":
        i = next(k for k, s in enumerate(old) if s.startswith(_CHARGE_PAIR[0]))
        pair = old[i:i + 2]
        assert pair[1].startswith(_CHARGE_PAIR[1]) and old[i + 2:i + 4] == pair, old[i:i + 4]
        old = old[:i + 2] + old[i + 4:]
    return underived_2000(old, new)


PROVENANCE = re.compile(r"^ (blocks of imp trajectories: |chunks of +\d+ trajectories: )")
CYCLE = (10, 10)
"""The one-cycle check's worker, (W, w). A split deals block k = (ig - 1)*itn + ic to worker
(k - 1) mod W + 1, so at the 2012 ``itn = 10`` worker w of 10 integrates exactly cycle w."""


@dataclass(frozen=True)
class GateRun:
    gas: str
    ref: OutFile
    new: OutFile
    result: Path | None = None  # the run's result file, NAME.result.json


@dataclass(frozen=True)
class WorkerRun:
    """One worker of a split choline run, run alone: the reference it answers to, its exit
    status, the binary's wall time, its output (None if it wrote none) and its console."""
    gas: str
    ref: OutFile
    returncode: int
    seconds: float
    out: OutFile | None
    log: str


@dataclass(frozen=True)
class Pool:
    """What the session built and ran: one binary per gas a selected test needs, the serial
    choline run per selected gas, the split choline runs in helium per selected worker count,
    the one-cycle worker run per gas checked that way, the choline runs in helium under
    Philox per selected worker count (0 is the serial run), and the runs of the 2000 example
    per number of its coordinate sets run."""
    binaries: dict[str, Path]
    runs: dict[str, GateRun] = field(default_factory=dict)
    splits: dict[int, Result] = field(default_factory=dict)
    cycles: dict[str, WorkerRun] = field(default_factory=dict)
    philox: dict[int, Result] = field(default_factory=dict)
    mobcal_2000: dict[int, GateRun] = field(default_factory=dict)

    def launcher(self, job: Job) -> list[str]:
        return [str(self.binaries[job.gas])]


def _entries(path: Path) -> list[str]:
    """Non-blank lines of a list file that are not ``#`` comments."""
    return [s for s in path.read_text(encoding="utf-8").splitlines()
            if s.strip() and not s.lstrip().startswith("#")]


def stochastic_patterns(path: Path = STOCHASTIC_LINES) -> list[re.Pattern[str]]:
    return [re.compile(s) for s in _entries(path)]


def deterministic(lines: list[str], patterns: list[re.Pattern[str]]) -> list[str]:
    """The lines no stochastic pattern matches, in order.

    A blank line directly before a matched line goes with it: the energy-conservation
    diagnostics each open with one, and how many of them a run prints depends on the stream.
    """
    drop = [any(p.search(x) for p in patterns) for x in lines]
    for i in range(len(lines) - 1):
        if not lines[i].strip() and drop[i + 1]:
            drop[i] = True
    return [x for x, d in zip(lines, drop, strict=True) if not d]


def provenance(integrated: int, read: int, empty: int, me: int, total: int,
               width: int = 5) -> str:
    """The line a split run's worker (``me`` >= 1) or combining run (0) prints after the cycle
    loop, once per coordinate set. The counts print ``i5`` since the block count became a
    setting (up to 10,000 blocks per set); ``width=4`` is the line as the all-elements fixtures
    captured it."""
    return (f" blocks of imp trajectories: integrated{integrated:{width}d}, read from files"
            f"{read:{width}d}, empty{empty:{width}d} (worker{me:3d} of{total:3d})")


_PROVENANCE_COUNTS = re.compile(r"^ blocks of imp trajectories: integrated *(\d+), read from "
                                r"files *(\d+), empty *(\d+) \(worker *(\d+) of *(\d+)\)$")


def _provenance_derives(old: str, new: str) -> bool:
    a, b = _PROVENANCE_COUNTS.match(old), _PROVENANCE_COUNTS.match(new)
    if not (a and b) or a.groups() != b.groups():
        return False
    n = [int(x) for x in a.groups()]
    return old == provenance(*n, width=4) and new == provenance(*n)


ATOMS = re.compile(r"^ number of atoms =\s*(\d+)$")
Q1ST_HEADER = " average values for q1st"
Q1ST_FACTOR = 4
"""inp / itn at the shipped settings: what the q1st column gained when its divisor was fixed."""


def ulp(token: str) -> float:
    """The unit in the last place of a value printed ``1pe11.4``: one in the fourth decimal of
    the mantissa."""
    return 10.0 ** (int(token[-3:]) - 4)


def q1st_bound(old: str) -> float:
    """How far a correctly rounded 4x-the-true value may print from 4x a 2012-format value.

    The old token is the true quarter rounded, so the true value is 4x it within 4 x half its
    unit; the new token is that true value rounded, within half its own unit. Where 4x keeps the
    exponent the sum is two and a half units of the new last digit; where it carries, under one.
    """
    return Q1ST_FACTOR * ulp(old) / 2 + ulp(f"{Q1ST_FACTOR * float(old):.4E}") / 2


def q1st_rows(lines: list[str]) -> list[int]:
    """The indices of the rows of every q1st table (gst2, wgst, q1st), one table per set."""
    rows = []
    for i, s in enumerate(lines):
        if s == Q1ST_HEADER:
            assert lines[i + 1] == "" and lines[i + 2].split() == ["gst2", "wgst", "q1st"]
            j = i + 3
            while j < len(lines) and lines[j].strip():
                rows.append(j)
                j += 1
    return rows


def _q1st_derives(old: str, new: str) -> bool:
    a, b = old.split(), new.split()
    return (len(a) == len(b) == 3 and a[:2] == b[:2]
            and abs(float(b[2]) - Q1ST_FACTOR * float(a[2])) <= q1st_bound(a[2]) * (1 + 1e-9))


def underived(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """The lines of an output in the 2012 print format and of the current programs' output of
    the same run that differ other than by the changes of print format made since.

    The changes: the atom count printed ``i7`` where 2012 printed ``i4``; the q1st column
    divided by ``itn`` where 2012 divided by ``inp``, so ``Q1ST_FACTOR`` times larger, within
    ``q1st_bound``; and, on the split runs' own ``blocks of imp trajectories`` line, which no
    2012 output has, the three counts printed ``i5`` where they were printed ``i4``. Empty
    means the two are the same run printed two ways.
    """
    assert len(new) == len(old), (len(old), len(new))
    rows = q1st_rows(old)
    assert q1st_rows(new) == rows
    out = []
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        if a == b:
            continue
        m = ATOMS.match(a)
        if m and a == f" number of atoms ={int(m.group(1)):4d}" and \
                b == f" number of atoms ={int(m.group(1)):7d}":
            continue
        if i in rows and _q1st_derives(a, b):
            continue
        if _provenance_derives(a, b):
            continue
        out.append((a, b))
    return out


def strict_platforms(path: Path = STRICT_PLATFORMS) -> set[str]:
    return {s.strip() for s in _entries(path)}


def platform_key() -> str:
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)
