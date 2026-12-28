"""How long a batch will take, and how it uses the cores: the estimate and ``--split auto``.

A run costs, per coordinate set, a part every process pays before its first trajectory and a
part proportional to the trajectories of the trajectory method. The first is the reader, the
asymmetry scan, in helium the projection and hard-sphere pass (``inum`` trajectories), the
orientation, the velocity grid and the b2max search; the second is ``itn * inp * imp``
trajectories at a cost per trajectory that grows with the atom count. A serial run pays
``prologue + trajectories``. A run split across W processes pays the prologue but for the
b2max search in every worker and once more in the combining run; the search its processes make
once, between them (``Cost.search``, ``Cost.shared``); and its workers, claiming blocks slowest
velocity point first, end within a fraction of a block of each other unless one block outlasts
the even share. Its wall is therefore ``2 * (prologue - search) + shared(W) + max(trajectories
/ W, floor)``, the floor being the costliest block (the slowest velocity point's, ``SLOWEST``
times the mean block, summed over the sets) or, where the workers take the blocks in chunks,
the costliest chunk, and ``shared(W)`` the search divided among W
processes, ``search * (1 / W + SEARCH_SERIAL) + SEARCH_FILES * W``: the steps of one velocity
point run at once, the points one after another, and the files that carry them cost each
process a tenth of a second for each process there is. Measured on the 433-atom protein ion
in nitrogen (lab record, task 91; one workstation, quiet), the search of 331 s took 59, 41 and
44 to 46 s among 10, 20 and 40 processes, the walls fell from 3,371, 2,205 and 2,237 to 2,256 s
to 2,729, 1,565 and 1,628 to 1,713 s, and this model is within -6 to +5 % of the five walls after.

The processes share the search through a file per step, which costs more than the steps of
a small ion in helium: choline in helium, a search of half a second, took 23.5 s among 10
processes and 13.2 s among 40 sharing it, against 22.5 and 10.2 s with each process making its
own. So a run shares the search only where one coordinate set's is ``SHARE_MIN`` seconds or
more by this model (``mobcal.run.shares_search``); below that ``Cost.search`` is 0 and the wall
is what it was before the search could be shared, ``2 * prologue + max(trajectories / W,
floor)``. Measured (lab record, task 47: the claimed dealing on one workstation, choline in
helium and nitrogen at W = 10, 20 and 40 and a 433-atom protein ion in nitrogen at W = 20 and
40) this is within -14 to +4 % of every wall given each run's own costs; without the floor the
protein ion at W = 40 was 39 % under. All these walls are of whole blocks. Splitting therefore
pays when the trajectories dominate and not when the prologue does (the 2000 release's example
at ``imp`` 25 is the latter), and not past ``trajectories / floor`` processes.

Under the claimed dealing a run whose costliest block is above the even share takes its blocks
in chunks (``chunk_size``): of the size that keeps the costliest chunk within ``CHUNK_SHARE``
of that share, at most ``CHUNKS_MAX`` to a block. Its floor is then the costliest chunk
(``chunk_part``), which holds the wall only past ``CHUNKS_MAX`` times as many processes. Whole
blocks remain where the costliest is within the share, and under the static dealing.
Measured on that protein ion in nitrogen (lab record, task 93; the same workstation, quiet, one
run of each): 1,561 s in whole blocks and 1,380 s in chunks of 446 trajectories among 20
processes, 1,681 and 796 s (chunks of 223) among 40, and 816 s (chunks of 248) among 36, where
this model gives 1,451, 742 and 820 s in chunks, +5, -7 and +0.4 % of the walls. Among 40, four
of the workstation's 36 cores hold two processes each, which the model leaves out.

``COSTS`` holds the measured points per gas: atoms, the prologue per set at the 2012 ``inum``,
and seconds per trajectory, on one workstation (Windows 11, 2 x 18 cores, 72 threads, MSYS2
gfortran 16.2.0, the recorded flags) with 36 runs at once, every physical core busy. Helium
rests on choline, carbon globules of 30 to 300 atoms and protein ions of 433, 1,236 and 5,220
atoms (4+, 5+ and 12+); nitrogen on choline and the two smaller protein ions. Between points
the model interpolates on log-log axes and beyond them, past 5,220 atoms in helium and 1,236 in
nitrogen, extrapolates with the end slope; a gas with fewer points borrows helium's slopes. In
helium ``PROJECTION_SHARE`` of the prologue scales with ``inum``, and a run that leaves the pass
out (``mobcal.run.Job.tm_only``) does not pay that share.

The curve reads atoms only, so one curve per gas costs every input, whatever its charge. In
helium the protein ions sit near the globules and every point predicted from the others is
within 15 %; past the last point the end slope runs high, a 10,000-atom globule 36 % in the
prologue and 53 % per trajectory. In nitrogen a protein ion's prologue is 3.7 times a 300-atom
globule's at 1.44 times the atoms, and the curve follows the protein ions: a singly charged
input between 100 and 1,000 atoms is costed 1.7 to 2.3 times its prologue and 1.25 to 1.65
times its trajectories, and the 1,236-atom ion predicted from the other two is 33 % high in
the prologue. ``COSTS``' comment gives every point's error (lab record, task 52).

The exp-6 potential has points of its own, under ``he-exp6`` and ``n2-exp6`` (``model_of``): an
exponential per atom and no projection pass, so a trajectory costs 1.3 to 1.7 times a 12-6 one and
helium's prologue does not follow ``inum``. They rest on choline, fluoxetine H+ (41 atoms) and the
433-atom protein ion, and follow the last above 41 atoms: a singly charged carbon globule of 100
or 300 atoms is costed 1.35 and 2.3 times its prologue and 1.2 and 1.5 times its trajectories in
nitrogen, and 1.5 times its prologue and within 5 % of its trajectories in helium. Nothing above
433 atoms is measured but a 1,000-atom globule in helium, whose trajectories the end slope gives
7 % high. The points are of the program the Windows installer carries, compiled by MSYS2's UCRT64
gfortran, which takes ``exp`` from Windows; MINGW64's links one that costs seven times as much, and
its exp-6 runs take 1.6 to 1.9 times as long (lab record, tasks 87, 104, 105).

A machine slower or faster than that workstation scales every number, which is why the estimate
is printed as "about". With fewer runs at once than cores a trajectory costs less (11 to 30 %
between a quarter and every core busy on an earlier 40-core workstation), and with every
hyperthread busy as well each run takes about 1.5 times as long.

``allocate`` is ``--split auto`` and the window's default, in one of three ``MODES``, counting
physical cores (``mobcal.run.cores``). A run is split only when the model says that saves at
least a fifth of its wall (``MIN_GAIN``), and across at most ``MAX_SPLIT`` processes, the
blocks it has, and ``trajectories / floor`` rounded up, the floor a block's or, for a run that
may take chunks, the smallest chunk's.

- ``throughput``: with at least as many runs as cores, one process per run; with fewer, every
  run at once, each split across its share of the cores. Nothing finishes before the first
  wave, which on a long batch is hours.
- ``in-order``: one run at a time across every core it can use; cores it cannot use (its
  blocks, or the floor cap) take further runs at the same split.
- ``balanced`` (the default): the fewest runs at once whose share of the cores keeps every
  run's efficiency, serial wall / (W * split wall), at least ``BALANCE``; a batch of no more
  runs than that is run as ``throughput`` runs it. On 40 cores choline in helium goes two at a
  time across 20 processes, in nitrogen one at a time across 40, as does the 433-atom ion in
  nitrogen; on 8 cores each goes one at a time across 8.

Split equals serial to the bit, so the rule moves time and never a number.

    from mobcal import estimate
    plan = estimate.allocate(jobs, mode="balanced")
    print(estimate.describe(plan))
"""

from __future__ import annotations

import dataclasses
import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass

from mobcal.io.ion import IonError
from mobcal.io.mfj import MfjError
from mobcal.run import Job, cores
from mobcal.run import size as input_size
from mobcal.settings import DEFAULTS, Settings

# (atoms, prologue seconds per coordinate set at inum 250,000, seconds per trajectory). Measured
# 2026-11-11 and -12 as serial runs at two values of imp, two repeats, minimum wall, with 36 runs
# at once throughout on the 36 physical cores (lab record, task 52): choline (21 atoms), carbon
# globules of 30 to 300 atoms (tests/synthetic.py, helium only), and protein ions from PDB 2MLT
# (433 atoms, 4+), 1UBQ (1,236, 5+) and 1BSY (5,220, 12+, helium only). Each point predicted
# from the others (leave one out), prologue / per trajectory: helium within 15 % (the 5,220-atom
# ion -15 / +9 %); nitrogen choline +128 / -8 %, the 433-atom ion -19 / +2 %, the 1,236-atom ion
# +33 / -3 %. Out of sample: the 2000 release's 104-atom example -21 / +21 % in helium and
# +83 / +41 % in nitrogen; the 1,000-atom globule +10 / +19 % and +129 / +65 %; the 10,000-atom
# helium globule +36 / +53 %, past the last point.
# The exp-6 points: 2026-12-27, the same protocol and load, under the methods 2018-he and 2018-n2,
# in programs built by UCRT64's gfortran: two copies of each run, minimum wall, and four of the two
# small ions in helium (imp 5 and 1,000). The 12-6 choline runs beside them gave 1.31 s and
# 4.20e-4 s in helium, 6.40 s and 9.38e-3 s in nitrogen. The 12-6 points above are MINGW64's, kept.
COSTS: dict[str, tuple[tuple[int, float, float], ...]] = {
    "he": ((21, 1.81, 4.17e-4), (30, 2.65, 5.54e-4), (100, 7.68, 1.81e-3),
           (300, 23.2, 5.76e-3), (433, 36.3, 8.82e-3), (1236, 106.0, 3.21e-2),
           (5220, 552.0, 0.174)),
    "n2": ((21, 6.80, 1.01e-2), (433, 359.0, 0.351), (1236, 1070.0, 1.24)),
    "he-exp6": ((21, 0.61, 6.64e-4), (41, 1.03, 1.11e-3), (433, 14.1, 1.47e-2)),
    "n2-exp6": ((21, 8.46, 1.29e-2), (41, 16.3, 2.33e-2), (433, 447.0, 0.449)),
}
# (atoms, the slowest velocity point's block over the mean block). Measured 2026-11-11 and -12
# from the block files of one split run per ion at 36 processes, 2/40/1000, on the same machine
# (lab record, task 52; choline in helium the mean of four runs, 1.66 to 2.06).
# The exp-6 ones from one run each divided among 4 processes, imp 100 to 250, but choline's in
# helium the mean of four at imp 4,000, 1.90 to 2.18 (task 105).
SLOWEST: dict[str, tuple[tuple[int, float], ...]] = {
    "he": ((21, 1.827), (433, 2.419), (1236, 2.366), (5220, 2.9)),
    "n2": ((21, 3.615), (433, 4.475), (1236, 4.32)),
    "he-exp6": ((21, 2.04), (433, 2.83)),
    "n2-exp6": ((21, 3.97), (433, 5.16)),
}
EXP6 = "-exp6"  # after the gas, the points of the exp-6 potential
PROJECTION_SHARE = 0.73  # of the helium prologue that scales with inum: 0.59 to 0.84 measured
SHARE_MIN = 5.0  # seconds of search per coordinate set from which a divided run shares it
SEARCH_SERIAL = 0.075  # of the b2max search that W processes cannot divide, measured at 10 and 20
SEARCH_FILES = 0.1  # seconds per process that the files of a shared search cost: 0.1 measured
MAX_SPLIT = 40  # past this the shares are under ten blocks and the prologue paid twice dominates
MIN_GAIN = 0.8  # split only when the split wall is at most this fraction of the serial wall
BALANCE = 0.7  # the balanced mode's least efficiency, serial wall / (W * split wall)
CHUNKS_MAX = 20  # the most chunks a divided run takes a block in
CHUNK_SHARE = 0.5  # of the even share that the costliest chunk may be

# What takes the time before the first trajectory, as ``describe`` says it. Only the helium
# program runs the projection pass (MOBIL4); in nitrogen the b2max search is nearly all of it.
PROLOGUE_WORK = {
    "he": "reading the ion and the projection pass, repeated by every process of a divided run",
    "n2": ("mostly the search for the largest impact parameter at each velocity, which the "
           "processes of a divided run share"),
}
PROLOGUE_WORK |= {g + EXP6: PROLOGUE_WORK["n2"] for g in ("he", "n2")}  # no projection pass
TM_ONLY = "-tm"  # after helium's key, a run that leaves the pass out (Job.skips_pass)
PROLOGUE_WORK["he" + TM_ONLY] = PROLOGUE_WORK["n2"]

IN_ORDER, BALANCED, THROUGHPUT = "in-order", "balanced", "throughput"
MODES = (IN_ORDER, BALANCED, THROUGHPUT)
DEFAULT_MODE = BALANCED
MODE_TITLES = {IN_ORDER: "Finish in order", BALANCED: "Balanced", THROUGHPUT: "Most throughput"}


def _interp(points: Sequence[tuple[float, float]], x: float) -> float:
    """Piecewise log-log interpolation through ``points`` (sorted by x), end slopes outside."""
    if len(points) == 1:
        return points[0][1]
    i = max([k for k in range(len(points) - 1) if points[k][0] <= x], default=0)
    (x0, y0), (x1, y1) = points[i], points[i + 1]
    k = (math.log(y1) - math.log(y0)) / (math.log(x1) - math.log(x0))
    return math.exp(math.log(y0) + k * (math.log(x) - math.log(x0)))


def _curve(gas: str, column: int, atoms: int) -> float:
    pts = COSTS[gas]
    if len(pts) >= 2:
        return _interp([(p[0], p[column]) for p in pts], atoms)
    # one point: helium's shape through this gas's point
    he = [(p[0], p[column]) for p in COSTS["he"]]
    return pts[0][column] * _interp(he, atoms) / _interp(he, pts[0][0])


@dataclass(frozen=True)
class Cost:
    """One run's cost on the reference workstation, all coordinate sets."""
    prologue: float  # seconds a serial run pays before its trajectories
    trajectories: float  # seconds of the trajectory method, serial
    floor: float = 0.0  # seconds of the costliest block, summed over the sets
    search: float = 0.0  # seconds of the prologue that are a b2max search the processes share

    def shared(self, split: int) -> float:
        """The b2max search made once by the ``split`` processes of a divided run."""
        if not self.search:
            return 0.0
        return self.search * (1 / split + SEARCH_SERIAL) + SEARCH_FILES * split

    def before(self, split: int | None = None) -> float:
        """What a process spends before its first trajectory."""
        if not split or split == 1:
            return self.prologue
        return self.prologue - self.search + self.shared(split)

    def wall(self, split: int | None = None, chunk: float = 1.0) -> float:
        """The wall of the run, serial or divided among ``split`` processes; ``chunk`` is the
        part of a block its workers take at a time (``chunk_part``), 1 for whole blocks."""
        if not split or split == 1:
            return self.prologue + self.trajectories
        return (2 * (self.prologue - self.search) + self.shared(split)
                + max(self.trajectories / split, self.floor * chunk))

    def efficiency(self, split: int, chunk: float = 1.0) -> float:
        """Serial wall / (W * split wall): 1 for a run that loses nothing to the split."""
        return self.wall() / (split * self.wall(split, chunk))

    @property
    def widest(self) -> float:
        """The split past which the floor holds the wall: trajectories / floor."""
        return self.trajectories / self.floor if self.floor else math.inf


def chunk_size(c: Cost, split: int, imp: int) -> int:
    """The trajectories per chunk for a run divided among ``split`` processes under the
    claimed dealing, 0 for whole blocks. A run takes its blocks in chunks only where its
    costliest block is more than the even share, ``trajectories / split``; the size is the
    largest that keeps the costliest chunk within ``CHUNK_SHARE`` of that share, and no
    smaller than gives ``CHUNKS_MAX`` chunks a block."""
    share = c.trajectories / split
    if split < 2 or imp < 2 or c.floor <= share:
        return 0
    size = int(imp * CHUNK_SHARE * share / c.floor)
    return min(max(size, math.ceil(imp / CHUNKS_MAX), 1), imp - 1)


def chunk_part(job: Job, c: Cost, split: int | None) -> float:
    """The part of a block the workers of ``job`` divided among ``split`` processes take at a
    time: 1 for whole blocks, else the chunk size over ``imp`` (``mobcal.run.chunk_of``'s rule,
    from the cost)."""
    imp = job.settings.imp
    if not split or split < 2 or job.dealing != "claimed":
        return 1.0
    size = chunk_size(c, split, imp) if job.chunk == "auto" else job.chunk
    return min(size, imp) / imp if size else 1.0


def _widest(job: Job, c: Cost) -> float:
    """The split past which the costliest unit of work holds the wall: a block
    (``Cost.widest``), or the smallest chunk a run that takes chunks is given."""
    if job.dealing != "claimed" or job.chunk == 0 or job.settings.imp < 2:
        return c.widest
    if job.chunk != "auto":
        return c.widest * job.settings.imp / min(job.chunk, job.settings.imp)
    return c.widest * min(CHUNKS_MAX, job.settings.imp)


def model_of(gas: str, exp6: bool) -> str:
    """The key of a gas's points under a potential: ``he``, or ``he-exp6``."""
    return gas + EXP6 if exp6 else gas


def slowest(gas: str, atoms: int) -> float:
    """The slowest velocity point's block over the mean block (``SLOWEST``); ``gas`` a gas or
    a ``model_of`` one."""
    pts = SLOWEST[gas] if gas in SLOWEST else SLOWEST["he"]
    return _interp([(float(a), k) for a, k in pts], atoms)


def cost(atoms: int, sets: int, gas: str, settings: Settings = DEFAULTS,
         exp6: bool = False, tm_only: bool = False) -> Cost:
    """The cost of a run on an input of that size; ``tm_only``, without the projection pass."""
    gas = model_of(gas, exp6)
    prologue = search = _curve(gas, 1, atoms)
    if gas == "he":
        search = (1 - PROJECTION_SHARE) * prologue
        inum = 0 if tm_only else settings.inum
        prologue = search + PROJECTION_SHARE * prologue * inum / DEFAULTS.inum
    if search < SHARE_MIN:  # each process makes its own, which the prologue paid twice covers
        search = 0.0
    tau = _curve(gas, 2, atoms)
    return Cost(sets * prologue, sets * settings.points * tau,
                sets * slowest(gas, atoms) * settings.imp * tau, sets * search)


def job_cost(job: Job, sizes: dict | None = None) -> Cost | None:
    """The cost of a job from its input's size; None when the input cannot be read (the
    driver will report why). ``sizes`` caches (atoms, sets) by input path."""
    sizes = {} if sizes is None else sizes
    if job.input not in sizes:
        try:
            sizes[job.input] = input_size(job.input)
        except (OSError, MfjError, IonError):
            sizes[job.input] = None
    size = sizes[job.input]
    return None if size is None else cost(*size, job.gas, job.settings, job.exp6,
                                            job.skips_pass)


@dataclass(frozen=True)
class Plan:
    jobs: tuple[Job, ...]  # as they will run, each with its split
    workers: int  # runs in flight at once
    cpus: int
    walls: tuple[float | None, ...]  # each job's estimated wall, None if unknown
    seconds: float  # the batch's estimated wall
    prologue: float  # the longest any process of the batch spends before its first trajectory
    mode: str | None = None  # the mode that chose the allocation; None when set by hand
    prologue_gas: str = "he"  # the PROLOGUE_WORK key of the job with that prologue

    @property
    def processes(self) -> int:
        """The most processes the plan has running at once (a split job is W of them)."""
        widths = sorted((j.split or 1 for j in self.jobs), reverse=True)
        return sum(widths[: self.workers])


def _makespan(walls: Sequence[float], workers: int) -> float:
    """Jobs started in order, each when one of ``workers`` slots frees, as run_many does."""
    slots = [0.0] * max(1, workers)
    for w in walls:
        t = heapq.heappop(slots)
        heapq.heappush(slots, t + w)
    return max(slots)


def plan(jobs: Sequence[Job], workers: int, cpus: int | None = None,
         sizes: dict | None = None) -> Plan:
    """The estimate for jobs as given (each with its own split, or none) at ``workers``.
    ``sizes`` maps an input's path to its (atoms, sets) where the caller knows them already;
    any other input is read."""
    sizes = {} if sizes is None else sizes
    costs = [job_cost(j, sizes) for j in jobs]
    walls = tuple(None if c is None else c.wall(j.split, chunk_part(j, c, j.split))
                  for j, c in zip(jobs, costs, strict=True))
    seconds = _makespan([w or 0.0 for w in walls], workers)
    prologue, gas = max(((c.before(j.split), model_of(j.gas, j.exp6)
                          + (TM_ONLY if j.skips_pass else ""))
                         for j, c in zip(jobs, costs, strict=True) if c is not None),
                        default=(0.0, "he"))
    return Plan(tuple(jobs), workers, cpus or cores(), walls, seconds, prologue,
                prologue_gas=gas)


def _split(job: Job, c: Cost | None, share: int) -> int | None:
    """The split a job takes on ``share`` cores, None for one process: at most ``MAX_SPLIT``,
    its blocks and the floor's widest split, and only when it saves ``1 - MIN_GAIN``."""
    if c is None:
        return None
    w = min(share, MAX_SPLIT, job.settings.blocks_per_set, math.ceil(_widest(job, c)))
    return w if (w > 1 and c.wall(w, chunk_part(job, c, w)) <= MIN_GAIN * c.wall()) else None


def _balanced_runs(jobs: Sequence[Job], costs: Sequence[Cost | None], cpus: int) -> int:
    """The fewest runs at once whose share of the cores keeps every job's efficiency at least
    ``BALANCE``; a job that would not split constrains nothing."""
    for n in range(1, cpus + 1):
        splits = [_split(j, c, cpus // n) for j, c in zip(jobs, costs, strict=True)]
        if all(w is None or c.efficiency(w, chunk_part(j, c, w)) >= BALANCE
               for j, w, c in zip(jobs, splits, costs, strict=True)):
            return n
    return cpus


def allocate(jobs: Sequence[Job], cpus: int | None = None, sizes: dict | None = None,
             mode: str = DEFAULT_MODE) -> Plan:
    """``--split auto``: how many runs at once and each one's split, with the estimate, in one
    of ``MODES``."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}, not {mode!r}")
    cpus = max(1, cpus or cores())
    jobs = list(jobs)
    if not jobs:
        return Plan((), 1, cpus, (), 0.0, 0.0, mode)
    sizes = {} if sizes is None else sizes
    costs = [job_cost(j, sizes) for j in jobs]
    runs = {IN_ORDER: lambda: 1, BALANCED: lambda: _balanced_runs(jobs, costs, cpus),
            THROUGHPUT: lambda: len(jobs)}[mode]()
    if mode != IN_ORDER and len(jobs) <= runs:  # throughput, or balanced with few runs
        if len(jobs) >= cpus:
            out = [dataclasses.replace(j, split=None) for j in jobs]
            return dataclasses.replace(plan(out, cpus, cpus, sizes), mode=mode)
        share = cpus // len(jobs)
        out = [dataclasses.replace(j, split=_split(j, c, share))
               for j, c in zip(jobs, costs, strict=True)]
        return dataclasses.replace(plan(out, len(out), cpus, sizes), mode=mode)
    out = [dataclasses.replace(j, split=_split(j, c, cpus // runs))
           for j, c in zip(jobs, costs, strict=True)]
    widest = max(j.split or 1 for j in out)
    workers = min(len(out), max(runs, cpus // widest))  # cores a run cannot use take another
    return dataclasses.replace(plan(out, workers, cpus, sizes), mode=mode)


def duration(seconds: float) -> str:
    """``40 s``, ``12 min``, ``3.5 h``, ``2.1 days``: two significant figures at most."""
    if seconds < 90:
        return f"{max(1, round(seconds, -1 if seconds >= 20 else 0)):.0f} s"
    if seconds < 90 * 60:
        return f"{round(seconds / 60):.0f} min"
    if seconds < 48 * 3600:
        h = seconds / 3600
        return f"{h:.1f} h" if h < 10 else f"{h:.0f} h"
    return f"{seconds / 86400:.1f} days"


def describe(p: Plan) -> str:
    """One line for the command line and the window: the allocation and the estimate."""
    n = len(p.jobs)
    splits = sorted({j.split for j in p.jobs if j.split})
    how = "1 run" if n == 1 else f"{n} runs, {p.workers} at once"
    if splits:
        among = splits[0] if len(splits) == 1 else f"{splits[0]} to {splits[-1]}"
        which = "" if n == 1 else "each " if all(j.split for j in p.jobs) else "some "
        how += f", {which}divided among {among} processes"
    if p.mode:
        how += f" ({MODE_TITLES[p.mode].lower()})"
    if any(w is None for w in p.walls):
        return how + "; no estimate for an input that cannot be read"
    line = f"{how}; about {duration(p.seconds)}"
    if p.prologue >= 60:
        line += (f", of which about {duration(p.prologue)} per process before its first "
                 f"trajectory ({PROLOGUE_WORK[p.prologue_gas]})")
    return line
