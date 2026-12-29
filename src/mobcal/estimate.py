"""How long a batch will take, and how it uses the cores: the estimate and ``--split auto``.

A run costs, per coordinate set, a part every process pays before its first trajectory and a
part proportional to the trajectories of the trajectory method. The first is the reader, the
asymmetry scan, in helium the projection and hard-sphere pass (``inum`` trajectories), the
orientation, the velocity grid and the b2max search; the second is ``itn * inp * imp``
trajectories at a cost per trajectory that grows with the atom count. A serial run pays
``prologue + trajectories``. A run split across W processes makes the projection and hard-sphere
pass once, in one of its workers, which then takes fewer blocks (``Cost.once``), and the b2max
search once, between them all (``Cost.search``, ``Cost.shared``); the rest of the prologue it pays
in every worker and once more in the combining run. Its workers, claiming blocks slowest velocity
point first, end within a fraction of a block of each other unless one block outlasts the even
share. Its wall is therefore ``2 * (prologue - search - once) + shared(W) + max((trajectories +
once) / W, floor, once / sets)``: the passes of successive sets run at once, and no wall is shorter
than one of them. The floor is the costliest block (the slowest velocity point's, ``SLOWEST``
times the mean block, summed over the sets) or, where the workers take the blocks in chunks,
the costliest chunk, and ``shared(W)`` the search divided among W
processes, ``search * (1 / W + SEARCH_SERIAL) + SEARCH_FILES * W``: the steps of one velocity
point run at once, the points one after another, and the files that carry them cost each
process a tenth of a second for each process there is.

The processes share the search through a file per step, which costs more than the steps of a small
ion. So a run shares it only where one coordinate set's is ``SHARE_MIN`` seconds or more by this
model (``mobcal.run.shares_search``); below that ``Cost.search`` is 0 and every process makes its
own. Measured (lab record, task 113; four interleaved pairs, load not watched): sharing took 3 s
off a run of choline in nitrogen, a search of 2.7 s, and 0.5 s off one of a 100-atom globule in
helium, 1.5 s, among 10 and among 36 processes; for half a second of search it cost more than it
saved (task 91). Splitting pays when the trajectories dominate and not when the prologue does (the
2000 release's example at ``imp`` 25 is the latter), and not past ``trajectories / floor``
processes.

Measured with the program of 2.3.1rc1 (lab record, task 113; the workstation of ``COSTS``, one run
of each at 2/40/1000 or 2/40/250), the model is within -11 to +5 % of ten of thirteen walls among 4
to 36 processes, of choline and the 433-atom protein ion in both gases and the 5,220-atom one in
helium. The others are helium's: -20 % (433 atoms, W = 20) and -19 % (exp-6, W = 36), where whole
blocks or large chunks end unevenly, and +11 % (5,220 atoms), where the pass outlasts the
trajectories. The 1,236-atom ion, held back from ``SLOWEST``, took 64 s in helium and 275 s in
nitrogen among 36, -23 and -2 %. With the pass charged to every process the 12-6 helium walls came
out 24 to 146 % high. Other processes took under 1 % of the workstation over eight of the thirteen
and both of the 1,236-atom ion's. Over the five others, all of 27 s or less, they took more, mostly
the operating system in the first 10 s: 1.1 % for the 433-atom ion in helium among 36 and 1.0 %
under exp-6, 1.2 and 2.7 % for choline in helium among 10 and 36, and 4.8 % for choline in nitrogen
among 36, where the count includes processes of the run itself.

Under the claimed dealing a run whose costliest block is above the even share takes its blocks
in chunks (``chunk_size``): of the size that keeps the costliest chunk within ``CHUNK_SHARE``
of that share, at most ``CHUNKS_MAX`` to a block. Its floor is then the costliest chunk
(``chunk_part``), which holds the wall only past ``CHUNKS_MAX`` times as many processes. Whole
blocks remain where the costliest is within the share, and under the static dealing.
Where more processes run than there are cores, two of them share a core, which the model leaves out:
of the 433-atom ion's walls among 72 it gives about half in nitrogen.

``COSTS`` holds the measured points per gas: atoms, the prologue per set at the 2012 ``inum``,
and seconds per trajectory, on one workstation (Windows 11, 2 x 18 cores, 72 threads, MSYS2 UCRT64
gfortran 16.2.0, the recorded flags) with 36 runs at once, every physical core busy, all of the
program of 2.3.1. Helium rests on choline, carbon globules of 100 and 300 atoms and protein ions of
433, 1,236 and 5,220 atoms (4+, 5+ and 12+); nitrogen on choline and the two smaller protein ions.
Between points the model interpolates on log-log axes and beyond them, past 5,220 atoms in helium
and 1,236 in nitrogen, extrapolates with the end slope; a gas with fewer points borrows helium's
slopes. In helium ``PROJECTION_SHARE`` of the prologue scales with ``inum``, and a run that leaves
the pass out (``mobcal.run.Job.tm_only``) does not pay that share.

The curve reads atoms only, so one curve per gas costs every input, whatever its charge. In helium
the protein ions sit near the globules. In nitrogen the curve follows the protein ions, and a
singly charged input between 100 and 1,000 atoms is costed high: the 2000 release's 104-atom
example, held back, 2.0 times its prologue and 1.3 times its trajectories. ``COSTS``' comment gives
every point's error (lab record, task 113).

The exp-6 potential has points of its own, under ``he-exp6`` and ``n2-exp6`` (``model_of``): an
exponential per atom and no projection pass, so a trajectory costs 1.5 to 1.6 times a 12-6 one and
helium's prologue does not follow ``inum``. They rest on choline, fluoxetine H+ (41 atoms) and the
433-atom protein ion, and follow the last above 41 atoms: a singly charged carbon globule of 100 or
300 atoms is costed 1.2 and 2.2 times its prologue and 1.2 and 1.6 times its trajectories in
nitrogen, and in helium 0.6 and 1.5 times its prologue and within 7 % of its trajectories. Nothing
above 433 atoms is measured but a 1,000-atom globule in helium, held back, +23 % in the prologue
and +3 % per trajectory. The points are of UCRT64's gfortran, the one of the Windows installer,
which takes ``exp`` from Windows; MINGW64's links one that costs seven times as much, and its exp-6
runs take longer (lab record, tasks 104, 105).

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
  runs than that is run as ``throughput`` runs it. On 40 cores choline goes one at
  a time across 40 processes in either gas, as does the 433-atom ion, and at 2 cycles rather than
  10 choline in helium goes four at a time across 10; on 8 cores each goes one at a time across 8.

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
# 2026-12-28 with the program of 2.3.1rc1 as serial runs at two values of imp, two copies, minimum
# wall, with 36 runs at once throughout on the 36 physical cores (lab record, task 113): choline
# (21 atoms), carbon globules of 100 and 300 atoms (tests/synthetic.py, helium only), fluoxetine H+
# (41, exp-6 only), and protein ions from PDB 2MLT (433 atoms, 4+), 1UBQ (1,236, 5+) and 1BSY
# (5,220, 12+, helium only). Each point predicted from the others (leave one out), prologue / per
# trajectory: helium between the ends -3 to +9 / 0 to +16 %, the ends (extrapolated) -7 / -29 % for
# choline and -18 / -1 % for the 5,220-atom ion; nitrogen choline +59 / -16 %, the 433-atom ion -11
# / +4 %, the 1,236-atom ion +18 / -6 %; exp-6 fluoxetine +11 / +14 % in helium and +13 / +29 % in
# nitrogen, its ends up to -69 %. Held back: the 2000 release's 104-atom example +16 / +9 % in
# helium and +103 / +28 % in nitrogen, a 1,000-atom globule under exp-6 in helium +23 / +3 %. A
# 30-atom globule in helium is not used: its shortest runs, of 1 to 3 s, differed by 29 and 67 %
# between copies.
COSTS: dict[str, tuple[tuple[int, float, float], ...]] = {
    "he": ((21, 1.61, 2.69e-4), (100, 5.69, 1.01e-3), (300, 14.6, 3.26e-3), (433, 21.7, 5.00e-3),
           (1236, 60.6, 1.83e-2), (5220, 302.0, 0.109)),
    "n2": ((21, 2.72, 3.66e-3), (433, 119.0, 0.116), (1236, 375.0, 0.408)),
    "he-exp6": ((21, 0.37, 3.99e-4), (41, 0.68, 6.74e-4), (433, 9.38, 7.76e-3)),
    "n2-exp6": ((21, 3.46, 6.00e-3), (41, 7.37, 9.98e-3), (433, 181.0, 0.191)),
}
# (atoms, the slowest velocity point's block over the mean block). Measured 2026-12-28 on the same
# machine and program from the claim and block files of runs divided among 4 to 36 processes at
# 2/40/1000 (the 5,220-atom ion at imp 250), which agree within 6 % for one ion; exp-6 choline in
# helium the mean of three at imp 4,000, 2.06 to 2.25. At imp 250 and fewer trajectories the ratio
# scatters by 40 %, so the short runs beside COSTS' are not used. The 1,236-atom ion, held back,
# has 2.70 in helium and 4.45 in nitrogen where these give 3.01 and 4.80.
SLOWEST: dict[str, tuple[tuple[int, float], ...]] = {
    "he": ((21, 2.17), (433, 2.96), (5220, 3.09)),
    "n2": ((21, 3.96), (433, 4.57)),
    "he-exp6": ((21, 2.16), (433, 3.01)),
    "n2-exp6": ((21, 3.96), (433, 4.61)),
}
EXP6 = "-exp6"  # after the gas, the points of the exp-6 potential
PROJECTION_SHARE = 0.73  # of the helium prologue that scales with inum: 0.61 to 0.87 measured
SHARE_MIN = 2.0  # seconds of search per coordinate set from which a divided run shares it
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
    "he": ("reading the ion and the projection pass, which one process of a divided run "
           "makes for all of them"),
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
    once: float = 0.0  # seconds of the prologue that one process of a divided run spends for all
    sets: int = 1  # coordinate sets, whose passes different processes make at the same time

    def shared(self, split: int) -> float:
        """The b2max search made once by the ``split`` processes of a divided run."""
        if not self.search:
            return 0.0
        return self.search * (1 / split + SEARCH_SERIAL) + SEARCH_FILES * split

    def before(self, split: int | None = None) -> float:
        """What a process spends before its first trajectory, in a divided run the one that makes
        the projection and hard-sphere pass."""
        if not split or split == 1:
            return self.prologue
        return self.prologue - self.search + self.shared(split)

    def wall(self, split: int | None = None, chunk: float = 1.0) -> float:
        """The wall of the run, serial or divided among ``split`` processes; ``chunk`` is the
        part of a block its workers take at a time (``chunk_part``), 1 for whole blocks."""
        if not split or split == 1:
            return self.prologue + self.trajectories
        return (2 * (self.prologue - self.search - self.once) + self.shared(split)
                + max((self.trajectories + self.once) / split, self.floor * chunk,
                      self.once / self.sets))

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
    once = 0.0
    if gas == "he":
        search = (1 - PROJECTION_SHARE) * prologue
        inum = 0 if tm_only else settings.inum
        once = PROJECTION_SHARE * prologue * inum / DEFAULTS.inum
        prologue = search + once
    if search < SHARE_MIN:  # each process makes its own, and the combining run too
        search = 0.0
    tau = _curve(gas, 2, atoms)
    return Cost(sets * prologue, sets * settings.points * tau,
                sets * slowest(gas, atoms) * settings.imp * tau, sets * search, sets * once, sets)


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
