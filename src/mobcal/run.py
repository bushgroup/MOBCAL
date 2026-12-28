"""The driver: independent calculations one process each, and one calculation across W processes.

The binary is a black box with a working directory. It reads ``mobcal.in`` from the directory
it is started in, takes no arguments, writes its output where that file says, and exits 0 when
it computed a cross section and 1 when it refused its input. So every run gets a directory of
its own, parallelism is one process per directory, and what the package knows about a run it
learns from the exit status and the output file: a nonzero exit is a failure, and so is an
output without the SUMMARY block that is the evidence the calculation completed, each with the
last line the file holds as its message (``type not defined for atom number``, ``units not
specified``, ``masses do not add up``).

A ``Job`` is one calculation: an input file (a ``.mfj``, or an ion file, ``X.ion.json``,
``mobcal.io.ion``), a gas and a seed, the element table to use, the
package's own for the gas unless the job names another (a TOML file, or a table a method
document carried, which needs no file), the random number generator,
Philox4x32-10 unless the job says ``ranlux``, the 2012 generator, which is what reproduces a
2012 number, and the run settings (``mobcal.settings``: the temperature and the five sampling
counts), the 2012 values unless the job says otherwise. The run directory's name carries
``-ranlux`` when the job does, the table when it is not the gas's default (``-lj2000`` or
``-exp6`` for a shipped set, ``-lj`` or ``-exp6-`` and the first eight hex digits of its SHA-256
for any other file), and each
setting that differs from 2012 (``-t298-imp25``), so the same input and seed under another
method never share a directory, and one results folder can hold a whole study.
A job with ``tm_only`` leaves out the projection and hard-sphere pass of a helium run on an
element table and reports ``TM`` alone, to the digit the value it has beside ``PA`` and ``EHS``
(``Job.skips_pass``; its directory's name ends in ``-tm``). Where the program makes no such pass,
in nitrogen and on an exp-6 table, ``tm_only`` changes nothing.
``run_one`` checks the table (``mobcal.parameters``) and gives the job the directory
``<out_dir>/<name>/`` holding the ``.mfj`` the program reads (``stage``: a ``.mfj`` input
copied as it is, an ion file's written for the job's table, which gives each element its key;
under the name the output will echo, ``<stem>.mfj`` for ``<stem>.ion.json``), its
``mobcal.in``, the table rendered as ``parameters.tab``, the settings rendered as
``settings.tab``, the binary's ``mobcal.out`` and ``stdout.log``, so a serial run's directory
is a complete record that reruns by itself; when the run ends it adds ``record.json``, the run's own
account of itself: the package, the binary and its build, the input and its hash (an ion
file's and the staged ``.mfj``'s), the seed, the
parameter set and its hash, the settings and where they came from, the method they make
(``mobcal.methods``: a shipped method's key such as ``2012-philox-he``, the name of the method
file the job was made from with that file's path and SHA-256, or ``custom``), the times, the
verdict and the cross sections. ``run_many`` runs a list of jobs with a cap on how many are in
flight, calls back as each lands, and returns a ``Summary`` that writes ``summary.csv`` and
``summary.json`` beside the run directories, covering every run the folder holds: the batch's
own results and every earlier run's ``record.json``. A ``Stop`` handed to ``run_many`` ends the
batch from another thread: no run starts after it, every process running is killed with its
whole process tree, and the runs it ended report ``stopped`` and keep their directories as
partial records. ``Stop.drain`` is the gentler half: no run starts after it, the runs in flight
finish as usual, and every job not yet started comes back ``waiting``, without a directory or a
record, so the caller knows exactly which runs are left (the window's Pause queue).
``stop_on_signals`` makes the first SIGINT or SIGTERM a ``Stop`` (``mobcal run`` under Ctrl+C,
``kill``, or a batch scheduler's time limit or cancel). A scheduler signals every process of the
job, so a binary may die of the signal before the stop is set; a run whose binary died of a
signal waits ``SIGNALLED_GRACE`` seconds for a stop and reports stopped if one comes.

A job with ``split=W`` is one calculation across W processes, with the serial result exactly.
Each worker runs in ``<run_dir>/wNN/`` with a ``mobcal.in`` naming it worker ``w`` of ``W``;
it integrates its share of the ``itn * inp`` trajectory blocks per coordinate set (400 at the
2012 settings), draws the random stream through the rest (or, at ``philox``, moves the draw
count past them), and writes a file per block it integrated. The share is dealt one of two
ways (``Job.dealing``): ``static``, a fixed round-robin share of the blocks, or ``claimed``,
where each worker takes the next block no worker has taken, claiming it by creating
``claim-<set>-<k>`` in the run directory (an exclusive create, so one worker wins each), so
that early finishers keep integrating and a slowed worker does not set the wall. Where the
estimate puts the costliest block above the even share, a claimed run takes each block in
chunks of its trajectories (``Job.chunk``, ``chunk_of``): the driver writes the size to
``block-chunks`` in the run directory, a worker claims ``claim-<set>-<k>-<j>`` and writes
``chunk-<set>-<k>-<j>.dat``, and what follows holds of the chunks as of the blocks. When every
worker has landed and every block of the run is on disk (each worker's own share under
``static``; every block exactly once across the workers under ``claimed``), the block files are
moved into the run directory (copied under ``scratch="keep"``) and the program runs there once
more as the combining run
(``W 0``): it integrates nothing, reads the blocks back, and makes the sums, the averages and
the SUMMARY with its own statements. That output is the run's output, read exactly as a serial
one. A block missing is a failure, with the worker that owed or claimed it and its output's
last line as the reason, and the combining run never starts. Stale block, chunk and claim files
are removed before any start.

What a split run that succeeds leaves is ``Job.scratch``: ``delete`` (the default) writes
``record.json`` with ``split``, what only the worker folders hold (``harvest_split``: each
worker's times, blocks, chunks and exit status, the claim map, the ``energy not conserved``
diagnostics and the Monte Carlo's ``trajectory lost`` lines the workers printed), and then removes
the worker folders, the claim files, the block files, the files of a shared b2max search, those
of a projection pass made once (``Job.projection``) and ``block-chunks`` (``clear_scratch``),
adding to the record's ``scratch`` what went; ``zip`` packs all but the first two into
``blocks.zip`` instead of deleting them, so that unpacked into the folder they let the combining
run be repeated; ``keep`` leaves every file, for measurement. A
failed, stopped or refused run keeps everything. The removal's time is outside
``Result.seconds``, and a file it cannot remove is logged and left, never a failure;
``mobcal.clean`` removes it later, and applies the same rule to runs written before.

How many runs go at once by default is ``cores()``: the physical processor cores, psutil's
count, not the logical processors that hyperthreading doubles (measured on a 40-core
workstation, 80 serial runs at once give 1.28 to 1.36 times the trajectories per second of 40,
and each run then takes half as long again). On Apple Silicon the count includes the
efficiency cores. ``processors()`` is the logical count, the most a user may ask for. On Linux
both count within the process's CPU affinity set when it is narrower than the machine
(``cpu_set``), so a batch job confined to its allocation, as Slurm's cgroup cpuset confines it,
starts one run per physical core it holds; the cores come from the kernel's topology files
(``cores_in``). No scheduler's environment variables are read: where a scheduler does not
confine the job, ``--workers`` sets the count.

No Qt here. The window calls ``run_many`` from a worker thread and draws from the callbacks.

    from mobcal.run import Job, run_many
    jobs = [Job(Path("choline.mfj"), gas, 5013489, Path("runs")) for gas in ("he", "n2")]
    summary = run_many(jobs, workers=2, progress=print)
    split = run_one(Job(Path("choline.mfj"), "he", 5013489, Path("runs"), split=8))
    as_2012 = run_one(Job(Path("choline.mfj"), "he", 5013489, Path("runs"), generator="ranlux"))
    from_ion = run_one(Job(Path("choline.ion.json"), "n2", 5013489, Path("runs")))
"""

from __future__ import annotations

import csv
import dataclasses
import datetime as dt
import functools
import hashlib
import json
import logging
import os
import platform
import shutil
import signal
import subprocess
import sys
import threading
import time
import zipfile
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

import psutil

import mobcal
from mobcal import fortran, methods, parameters, settings
from mobcal.io import exp6, ion, mobcalmpi
from mobcal.io import result as result_file
from mobcal.io.block import (
    CHUNK_MARKER,
    all_chunk_names,
    all_names,
    block_name,
    block_of_claim,
    chunk_name,
    chunk_of_claim,
    chunks_per_block,
    expected_names,
)
from mobcal.io.infile import (
    DEALINGS,
    DEFAULT_DEALING,
    FIELD_WIDTH,
    GENERATORS,
    RECORD_DEFAULT_DEALING,
    InFile,
    InFileError,
)
from mobcal.io.ion import IonError
from mobcal.io.mfj import Mfj, MfjError
from mobcal.io.outfile import OutFile
from mobcal.parameters import ParameterError, tables
from mobcal.settings import Settings

log = logging.getLogger(__name__)

OUTPUT_NAME = "mobcal.out"
LOG_NAME = "stdout.log"
RECORD_JSON = "record.json"
# NAME.result.json, NAME the run directory's: the published result (docs/result-file.md)
RESULT_SUFFIX = result_file.SUFFIX
RESULT_FORMAT = result_file.FORMAT  # mobcal.io.result reads it back
# The format as a JSON Schema, and the schemas of the two inputs it embeds by $ref: what
# a validator needs to check a whole result file offline, and what the installer ships.
RESULT_SCHEMA = Path(__file__).resolve().parent / "io" / "result.schema.json"
SCHEMAS = (RESULT_SCHEMA, ion.SCHEMA, methods.SCHEMA)
RESULT_VERSION = result_file.VERSION
# Whether a result file carries the ion document (embed) or names the file alone (reference)
RESULT_ION_MODES = ("embed", "reference")
DEFAULT_RESULT_ION = "embed"
FALLBACK_STAGED_NAME = "input.mfj"  # for an input whose name would not fit the a30 field
SUMMARY_CSV = "summary.csv"
SUMMARY_JSON = "summary.json"
CSV_COLUMNS = ("name", "input", "gas", "seed", "rng", "method", *settings.NAMES, "status", "PA",
               "EHS", "TM", "sets", "seconds", "output", "message")
BLOCK_GLOB = "block-*.dat"
CLAIM_GLOB = "claim-*"  # a claiming worker's claim files, in the run directory
SEARCH_GLOB = "b2max-*"  # the steps of the b2max search a split run's processes share, there too
SEARCH_MARKER = "b2max-shared"  # the file there that tells the processes to share the search
# Whether a split run's processes share the b2max search (Job.search): each making its own, as
# before the search could be shared; sharing it; or, the default, sharing it where the
# estimate says the search is long enough to repay the files (mobcal.estimate.SHARE_MIN).
SEARCH_MODES = ("auto", "shared", "own")
PASS_GLOB = "hspass-*"  # the projection and hard-sphere pass one worker makes for the run, there
PASS_MARKER = "hspass-shared"  # the file there that tells the processes to make it once
PASS_NONE = "hspass-none"  # the file there, a serial run's too, that says no process makes it
# Whether a split helium run on an element table makes that pass once per coordinate set
# (Job.projection): one worker for all, or each process its own.
PROJECTION_MODES = ("once", "own")
# Where a claimed split run takes its blocks in chunks (Job.chunk), each worker writes a file
# per chunk it integrated; CHUNK_MARKER, in the run directory, tells the processes the size.
CHUNK_GLOB = "chunk-*.dat"
CHUNK_STALE = "chunk-*"  # those and the .tmp a stopped worker leaves
POLL_SECONDS = 0.25  # how often a split run counts its workers' block files
SIGNALLED_GRACE = 5.0  # how long a run whose binary died of a signal waits for the batch's stop
STOP_SIGNALS = tuple(getattr(signal, n) for n in ("SIGINT", "SIGTERM") if hasattr(signal, n))
# What a successful split run does with its scratch (the worker folders and, in the run
# directory, the claim files, the block files, the files of a shared b2max search and
# CHUNK_MARKER): ``delete`` removes them all; ``zip`` removes the first two and packs the rest,
# what the combining run reads, into BLOCKS_ZIP; ``keep`` leaves everything, for measurement.
SCRATCH_MODES = ("delete", "zip", "keep")
DEFAULT_SCRATCH = "delete"
BLOCKS_ZIP = "blocks.zip"
UNLINK_THREADS = 16  # how many files the cleanup removes at once
# The driver's generator. It differs from the run file's on purpose: a mobcal.in without the
# word is the 2012 run (ranlux), so a file written by hand or shipped means what it meant in
# 2012; a job the driver writes draws from Philox, whose split runs are exact by construction.
# The default method, 2012-philox-he (mobcal.methods.DEFAULT), carries the same choice.
DEFAULT_RNG = "philox"

Launcher = Callable[["Job"], Sequence[str]]
"""The command line to run for a job, in the job's directory. The default is the built binary
for the job's gas; a test passes one that runs a stand-in."""


@dataclass(frozen=True)
class Job:
    input: Path
    gas: str
    seed: int
    out_dir: Path
    name: str | None = None  # the run directory's name; default <stem>-<gas>-<seed>[-ranlux]
    staged_name: str | None = None  # the input's name inside the run directory
    split: int | None = None  # W: run this one calculation across W processes
    # the table, an element table or an exp-6 one (mobcal.parameters.tables): None, the
    # package's element table for the gas; a TOML file; or a table already read,
    # as a method of one's own carries it (mobcal.methods.Method.job_table)
    parameters: Path | tables.Table | None = None
    generator: str = DEFAULT_RNG  # the random number generator: philox, or ranlux (2012)
    settings: Settings = settings.DEFAULTS  # the temperature and the sampling counts
    dealing: str = DEFAULT_DEALING  # how a split run's blocks are shared: claimed, or static
    # what a successful split run leaves of its scratch (SCRATCH_MODES); not a setting of the
    # calculation, so never in the label, the method or the comparison of two jobs
    scratch: str = field(default=DEFAULT_SCRATCH, compare=False)
    # whether a split run's processes share the b2max search (SEARCH_MODES); it moves time and
    # no number, so it is not a setting of the calculation either
    search: str = field(default="auto", compare=False)
    # whether one worker of a split helium run makes the projection and hard-sphere pass for all
    # its processes (PROJECTION_MODES); it moves time and no number
    projection: str = field(default="once", compare=False)
    # whether a helium run on an element table leaves that pass out and reports TM alone
    # (skips_pass). It moves no number, but it does change what is reported, so it is compared
    tm_only: bool = False
    # whether a claimed split run's workers take each block in chunks of its trajectories, and
    # of how many: "auto", where the estimate puts the costliest block above the even share, at
    # the size it gives (mobcal.estimate.chunk_size); 0, whole blocks; or a size. It moves time
    # and no number.
    chunk: int | str = field(default="auto", compare=False)
    # whether the result file embeds the ion document (RESULT_ION_MODES); like scratch, not a
    # setting of the calculation
    result_ion: str = field(default=DEFAULT_RESULT_ION, compare=False)
    # why the program does not check, when it runs all the same (mobcal.fortran.Programs); the
    # record names them, and they are no setting of the calculation either
    program_problems: tuple[str, ...] = field(default=(), compare=False)
    # the method the job was made from, which its record names while the job's fields are the
    # method's; None: the record names the shipped method the fields make, or custom
    method_from: methods.Method | None = field(default=None, compare=False, repr=False)
    # the shipped set the table is by its pin (None for any other file), its SHA-256 and the
    # label's part for it, all from the file's bytes when the job is made
    set_name: str | None = field(default=None, init=False, compare=False, repr=False)
    table_sha256: str | None = field(default=None, init=False, compare=False, repr=False)
    table_tag: str = field(default="", init=False, compare=False, repr=False)
    # whether the table is an exp-6 one, whose input carries each atom's parameters
    exp6: bool = field(default=False, init=False, compare=False, repr=False)

    def __post_init__(self) -> None:
        if self.gas not in fortran.GASES:
            raise ValueError(f"gas must be one of {fortran.GASES}, not {self.gas!r}")
        if self.generator not in GENERATORS:
            raise ValueError(f"generator must be one of {GENERATORS}, not {self.generator!r}")
        if self.dealing not in DEALINGS:
            raise ValueError(f"dealing must be one of {DEALINGS}, not {self.dealing!r}")
        if self.search not in SEARCH_MODES:
            raise ValueError(f"search must be one of {SEARCH_MODES}, not {self.search!r}")
        if self.projection not in PROJECTION_MODES:
            raise ValueError(f"projection must be one of {PROJECTION_MODES}, not "
                             f"{self.projection!r}")
        if self.chunk != "auto" and not (isinstance(self.chunk, int) and self.chunk >= 0):
            raise ValueError(f"chunk must be auto, 0 or a number of trajectories, not "
                             f"{self.chunk!r}")
        if self.scratch not in SCRATCH_MODES:
            raise ValueError(f"scratch must be one of {SCRATCH_MODES}, not {self.scratch!r}")
        if self.result_ion not in RESULT_ION_MODES:
            raise ValueError(f"result_ion must be one of {RESULT_ION_MODES}, not "
                             f"{self.result_ion!r}")
        if not isinstance(self.settings, Settings):
            raise ValueError(f"settings must be a mobcal.settings.Settings, not "
                             f"{self.settings!r}")
        blocks = self.settings.blocks_per_set
        if self.split is not None and not (isinstance(self.split, int)
                                           and 1 <= self.split <= blocks):
            raise ValueError(f"split must be a worker count from 1 to {blocks} (itn * inp), "
                             f"not {self.split!r}")
        object.__setattr__(self, "input", Path(self.input))
        object.__setattr__(self, "out_dir", Path(self.out_dir))
        if self.parameters is not None and not isinstance(self.parameters, tables.Table):
            object.__setattr__(self, "parameters", Path(self.parameters))
        set_name, sha, tag, is_exp6 = _table(self.gas, self.parameters)
        object.__setattr__(self, "set_name", set_name)
        object.__setattr__(self, "table_sha256", sha)
        object.__setattr__(self, "table_tag", tag)
        object.__setattr__(self, "exp6", is_exp6)

    def _from_file(self) -> methods.Method | None:
        """The method file the job was made from, while its fields are the file's."""
        m = self.method_from
        if m is None or m.shipped or not m.matches(self.gas, self.table_sha256,
                                                   self.generator, self.settings):
            return None
        return m

    @property
    def method(self) -> str:
        """The method the record names (``mobcal.methods``): the method file's name while the
        job's gas, table, generator and settings are the file's, else the shipped method they
        make, else custom."""
        m = self._from_file()
        if m is not None:
            return m.key
        return methods.identify(self.gas, self.table_sha256, self.generator, self.settings)

    @property
    def method_file(self) -> dict | None:
        """The method file's path and SHA-256 when the record names one, else None."""
        m = self._from_file()
        return m.record() if m is not None else None

    @property
    def is_ion(self) -> bool:
        """Whether the input is an ion file, whose ``.mfj`` the run writes, not a ``.mfj``."""
        return ion.is_ion(self.input)

    @property
    def label(self) -> str:
        if self.name:
            return self.name
        rng = "" if self.generator == DEFAULT_RNG else f"-{self.generator}"
        return (f"{ion.stem(self.input)}-{self.gas}-{self.seed}{rng}{self.table_tag}"
                f"{self.settings.suffix()}{'-tm' if self.skips_pass else ''}")

    @property
    def has_pass(self) -> bool:
        """Whether the program makes the projection and hard-sphere pass for such a job unless
        told not to: helium on an element table."""
        return self.gas == "he" and not self.exp6

    @property
    def skips_pass(self) -> bool:
        """Whether ``tm_only`` has an effect: the run would make the pass, and does not."""
        return self.tm_only and self.has_pass

    @property
    def run_dir(self) -> Path:
        return self.out_dir / self.label

    @property
    def result_path(self) -> Path:
        """``NAME.result.json`` in the run directory, NAME the directory's."""
        return self.run_dir / f"{self.label}{RESULT_SUFFIX}"

    @property
    def staged(self) -> str:
        """The name the ``.mfj`` is staged under, and the name the output echoes: a ``.mfj``
        input's own name, ``<stem>.mfj`` for an ion file."""
        if self.staged_name:
            return self.staged_name
        name = f"{ion.stem(self.input)}.mfj" if self.is_ion else self.input.name
        return name if len(name) <= FIELD_WIDTH else FALLBACK_STAGED_NAME

    def worker_dir(self, w: int) -> Path:
        return self.run_dir / f"w{w:02d}"

    @property
    def parameters_path(self) -> Path | None:
        """The table's file: the package's for the gas, or the one named; None for a table a
        method document carried."""
        if isinstance(self.parameters, tables.Table):
            return self.parameters.path
        return self.parameters or parameters.default_path(self.gas)

    def table(self) -> tables.Table:
        """The table, read and checked: from its file, or as the method carried it.
        Raises ParameterError."""
        if isinstance(self.parameters, tables.Table):
            if self.parameters.gas != self.gas:
                raise ParameterError(f"{self.parameters.where}: is a table for "
                                     f"{parameters.GAS[self.parameters.gas]}, not "
                                     f"{parameters.GAS[self.gas]}")
            return self.parameters
        return tables.load(self.parameters_path, gas=self.gas)


@dataclass(frozen=True)
class Result:
    job: Job
    ok: bool
    message: str  # empty when ok; otherwise why not, with the exit status
    returncode: int | None  # None when the binary was never started
    seconds: float  # wall time of the binary alone (of workers and combining run, split)
    output: Path | None  # the output file, whether or not it holds a SUMMARY
    cross_sections: dict[str, float]  # the run's reported values (the mean over sets)
    conformers: list[dict[str, float]]  # per coordinate set
    parameters: dict = dataclasses.field(default_factory=dict)  # the set's record; {} if unread
    # the table the run rendered, None when it was not read; what the result file embeds
    table: tables.Table | None = dataclasses.field(default=None, compare=False, repr=False)
    stopped: bool = False  # ended by a Stop, not by itself
    waiting: bool = False  # never started: the batch was drained first (Stop.drain)
    # the trajectories abandoned at the step limit (lost_trajectories); None without a SUMMARY
    lost: dict[str, int | None] | None = None

    @property
    def warning(self) -> str:
        """What a completed run's user should hear about its numbers, empty for nothing: the
        trajectories lost in the Monte Carlo, each of which enters the cross section at 90
        degrees. Losses known to be the b2max search's alone are recorded and not said here."""
        if not self.lost:
            return ""
        n = self.lost["monte_carlo"]
        if n is None:
            n = self.lost["total"]
            return (f"{n} {'trajectory' if n == 1 else 'trajectories'} lost, in the search for "
                    "b_max or in the Monte Carlo; the output does not say which")
        if n == 0:
            return ""
        return (f"{n} {'trajectory' if n == 1 else 'trajectories'} lost in the Monte Carlo, "
                f"{'' if n == 1 else 'each '}counted with a deflection of 90°")

    @property
    def status(self) -> str:
        return ("ok" if self.ok else "stopped" if self.stopped else "waiting" if self.waiting
                else "failed")

    def record(self) -> dict:
        j = self.job
        return {"name": j.label, "input": str(j.input), "gas": j.gas, "seed": j.seed,
                "rng": j.generator, "method": j.method, "method_file": j.method_file,
                "split": j.split,
                "settings": j.settings.record(), "tm_only": j.tm_only,
                "status": self.status,
                "message": self.message, "returncode": self.returncode,
                "seconds": round(self.seconds, 2), "output": str(self.output or ""),
                "cross_sections": self.cross_sections,
                "conformers": self.conformers, "parameters": self.parameters.get("name"),
                "parameters_sha256": self.parameters.get("sha256")}

    def row(self) -> dict[str, object]:
        return row(self.record())

    def __str__(self) -> str:
        split = f"  ({self.job.split} processes)" if self.job.split else ""
        if not self.ok:
            return f"{self.job.label}  {self.status.upper()}  {self.message}{split}"
        cs = "  ".join(f"{k} {v:g}" for k, v in self.cross_sections.items())
        sets = f"  ({len(self.conformers)} sets)" if len(self.conformers) > 1 else ""
        note = f"  ({self.message})" if self.message else ""
        return f"{self.job.label}  ok  {cs} A^2{sets}  {self.seconds:.0f} s{split}{note}"


@dataclass(frozen=True)
class Staged:
    """An input as the run stages it: the ``.mfj`` the program reads, its bytes, and the
    SHA-256 of the input file and of those bytes (one hash for a ``.mfj``, which is staged as
    it is)."""
    mfj: Mfj
    data: bytes
    sha256: str  # the input file's
    staged_sha256: str  # the staged .mfj's
    charges: dict | None = None  # an ion file's charge mode and import summary, for the record
    ion_text: str | None = None  # an ion file's text as read, for the result file to embed


ion_charges = ion.charges_record  # record.json's account of an ion file's charges


def stage(path: Path, table: tables.Table) -> Staged:
    """The ``.mfj`` a run on ``table`` stages from ``path``: a ``.mfj`` byte for byte, an ion
    file written for that table (``mobcal.io.exp6.staged``: by ``Ion.mfj`` for an element
    table, in nine columns for an exp-6 one, which needs the mass and MMFF94 parameters of
    every atom in either kind of input and refuses one without them; under an element table a
    ``.mfj`` whose atom lines carry those nine columns is refused, as the program refuses it).
    The file is read once, so
    the hashes are of the bytes the run used. Raises OSError, MfjError (a ``.mfj`` the program
    would stop on, or MobCal-MPI's nine-column layout, which the 2012 program misreads as an
    atom per field line) or IonError (an ion file the reader refuses, or one the table
    cannot write)."""
    path = Path(path)
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if ion.is_ion(path):
        try:
            i = ion.Ion.parse(data.decode("utf-8-sig"))
            written = exp6.staged(i, table)
        except UnicodeDecodeError as e:
            raise IonError(f"{path.name}: not UTF-8: {e}") from None
        except IonError as e:
            raise IonError(f"{path.name}: {e}") from None
        staged = written.encode("latin-1")
        return Staged(Mfj.parse(written), staged, sha, hashlib.sha256(staged).hexdigest(),
                      ion_charges(i), data.decode("utf-8-sig"))
    text = data.decode("latin-1")
    if mobcalmpi.detect(text):
        raise MfjError(f"{path.name} is in the nine-column layout of MobCal-MPI, which the 2012 "
                       "program would misread; `ccs-ion import` it into an ion file and run that")
    if tables.is_exp6(table):
        try:
            return Staged(exp6.read_mfj(text), data, sha, sha)
        except MfjError as e:
            raise MfjError(f"{path.name}: {e}") from None
    m = Mfj.parse(text)
    nine = exp6.lj_problem(text, m)
    if nine:
        raise MfjError(f"{path.name}: {nine}")
    return Staged(m, data, sha, sha)


def size(path: Path) -> tuple[int, int]:
    """An input's atoms and coordinate sets, without an element table. Raises OSError,
    MfjError or IonError."""
    if ion.is_ion(path):
        i = ion.Ion.read(path)
        return i.atoms, len(i.conformers)
    m = Mfj.read(path)
    return m.atoms, m.coordinate_sets


def _table(gas: str, path: Path | tables.Table | None) \
        -> tuple[str | None, str | None, str, bool]:
    """The shipped set a table file is by its pin, its SHA-256, the label's part for it, and
    whether it is an exp-6 table. The label's part is ``""`` for the gas's default set,
    ``-lj2000`` for another shipped element table, ``-exp6`` for the shipped exp-6 table, ``-lj``
    or ``-exp6-`` and eight hex digits of the SHA-256 for any other file, ``-lj-<stem>`` for one
    that cannot be read (the run says why). A table a method carried is named by the SHA-256 of
    the TOML file it was taken from, so its runs land where the runs of that file do."""
    if path is None:
        return parameters.DEFAULT, parameters.SHA256[parameters.FILES[gas]], "", False
    if isinstance(path, tables.Table):
        sha, is_exp6 = path.sha256, tables.is_exp6(path)
    else:
        try:
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            return None, None, f"-lj-{path.stem}", False
        is_exp6 = _is_exp6(path, sha)
    name = next((n for n in tables.names(gas) if tables.pin(gas, n) == sha), None)
    if name == parameters.DEFAULT:
        return name, sha, "", False
    if is_exp6:
        return name, sha, "-exp6" if name else f"-exp6-{sha[:8]}", True
    return name, sha, f"-lj{name}" if name else f"-lj{sha[:8]}", False


@functools.lru_cache(maxsize=256)
def _is_exp6(path: Path, sha256: str) -> bool:
    """Whether a table file of this SHA-256 is an exp-6 table; False for one no reader takes,
    whose run says why."""
    try:
        return tables.is_exp6(tables.load(path))
    except ParameterError:
        return False


def row(run: dict) -> dict[str, object]:
    """A summary.csv row from a run's entry in summary.json."""
    cs, ok = run["cross_sections"], run["status"] == "ok"
    return {"name": run["name"], "input": run["input"], "gas": run["gas"], "seed": run["seed"],
            "rng": run["rng"], "method": run.get("method", ""),
            **{k: (f"{run['settings'][k]:g}" if k == "temperature" else run["settings"][k])
               for k in settings.NAMES},
            "status": run["status"],
            "PA": cs.get("PA", ""), "EHS": cs.get("EHS", ""), "TM": cs.get("TM", ""),
            "sets": len(run["conformers"]) if ok else "",
            "seconds": round(run["seconds"], 1), "output": run["output"],
            "message": run["message"]}


def from_record(doc: dict, run_dir: Path) -> dict:
    """A run's entry in summary.json from the ``record.json`` it left in ``run_dir``: the same
    fields ``Result.record`` gives a run of this batch."""
    out = run_dir / doc.get("output", OUTPUT_NAME)
    p = doc.get("parameters") or {}
    return {"name": doc["name"], "input": doc["input"]["path"], "gas": doc["binary"]["gas"],
            "seed": doc["mobcal_in"]["seed"], "rng": doc["mobcal_in"]["generator"],
            "method": methods.record_method(doc), "method_file": doc.get("method_file"),
            "split": doc["mobcal_in"]["split"],
            "settings": doc["settings"], "tm_only": doc.get("tm_only", False),
            "status": doc["status"], "message": doc["message"],
            "returncode": doc["returncode"], "seconds": doc["seconds"],
            "output": str(out) if out.is_file() else "",
            "cross_sections": doc["cross_sections"], "conformers": doc["conformers"],
            "parameters": p.get("name"), "parameters_sha256": p.get("sha256")}


def read_records(out_dir: Path) -> dict[str, dict]:
    """Every run directory's record in ``out_dir`` as summary.json entries, by name. A record
    that cannot be read or parsed is skipped: the folder may hold anything else besides."""
    found = {}
    for f in sorted(Path(out_dir).glob(f"*/{RECORD_JSON}")):
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
            found[doc["name"]] = from_record(doc, f.parent)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return found


class Stop:
    """Ends a ``run_many`` batch from any thread: once called, no run starts, every process
    running is killed with its whole tree, and the runs it ended report stopped. ``drain``
    only refuses new starts: the runs in flight finish, and the rest report waiting."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._drain = threading.Event()
        self._lock = threading.Lock()
        self._procs: set[subprocess.Popen] = set()

    def __call__(self) -> None:
        self._event.set()
        with self._lock:
            procs = list(self._procs)
        for p in procs:
            _kill_tree(p)

    stop = __call__

    def is_set(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the stop; whether it came."""
        return self._event.wait(timeout)

    def drain(self) -> None:
        """Start nothing more; let what is running finish."""
        self._drain.set()

    def draining(self) -> bool:
        return self._drain.is_set()

    def add(self, proc: subprocess.Popen) -> None:
        with self._lock:
            self._procs.add(proc)
        if self._event.is_set():  # started as the stop came: end it too
            _kill_tree(proc)

    def discard(self, proc: subprocess.Popen) -> None:
        with self._lock:
            self._procs.discard(proc)


# A process group of its own on POSIX, so that killing the run kills whatever it started. On
# Windows no console window: a console program started by one that has none, as the window's
# mobcal-gui.exe has none, is given a console window of its own, one per run on the screen.
# The program's output goes to stdout.log, and a terminal's Ctrl+C, which reaches neither, is
# passed on by run_many and _wait, which kill the running binaries.
_POPEN_EXTRA = ({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt"
                else {"start_new_session": True})


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill a process and every process it started. On Windows ``taskkill /T`` walks the tree
    (a venv's python.exe, for one, is a launcher that starts the real interpreter as a child);
    elsewhere the run is its own process group."""
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                           **_POPEN_EXTRA)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        proc.kill()
    except OSError:
        pass


class stop_on_signals:
    """In the main thread, the first SIGINT or SIGTERM calls ``action`` (a ``Stop``) and is kept
    in ``signum``. After it, a SIGINT does what it did before the block (a second Ctrl+C, a
    KeyboardInterrupt), and a SIGTERM is ignored: a scheduler's signal can arrive twice (once
    from the scheduler, once forwarded by ``srun`` or a job script's ``trap``), and SIGKILL
    remains its end. Leaving the block puts the handlers back, except that after a signal
    SIGTERM stays ignored, since the program is ending: a copy that arrives just after the
    summary is written would otherwise kill it before it reports the stop and exits with 128
    plus the signal (seen on a macOS runner, the copy 50 ms after the first). Outside the main
    thread, where Python allows no handler, it does nothing.

        with stop_on_signals(stop) as signalled:
            summary = run_many(jobs, stop=stop)
        if signalled.signum: ...
    """

    def __init__(self, action: Callable[[], None]) -> None:
        self.action = action
        self.signum: int | None = None
        self._before: dict[int, object] = {}

    def __enter__(self) -> stop_on_signals:
        if threading.current_thread() is threading.main_thread():
            for s in STOP_SIGNALS:
                self._before[s] = signal.signal(s, self._handle)
        return self

    def _restore(self) -> None:
        for s, h in self._before.items():
            signal.signal(s, h if h is not None else signal.SIG_DFL)
        self._before = {}

    def _handle(self, signum: int, frame: object) -> None:
        if self.signum is not None:  # a SIGTERM after the stop began
            return
        self.signum = signum
        sigint = getattr(signal, "SIGINT", None)
        if sigint in self._before:
            h = self._before.pop(sigint)
            signal.signal(sigint, h if h is not None else signal.SIG_DFL)
        self.action()

    def __exit__(self, *exc: object) -> None:
        sigterm = getattr(signal, "SIGTERM", None)
        if self.signum is not None and sigterm in self._before:
            del self._before[sigterm]
            signal.signal(sigterm, signal.SIG_IGN)
        self._restore()


def default_launcher(job: Job) -> Sequence[str]:
    return [str(fortran.find_binary(job.gas))]


def _failed(job: Job, message: str, returncode: int | None = None, seconds: float = 0.0,
            output: Path | None = None) -> Result:
    return Result(job, False, message, returncode, seconds, output, {}, [])


def _prepare(job: Job, d: Path, split: tuple[int, int] | None, pset: tables.Table,
             staged: Staged, dealing: str = RECORD_DEFAULT_DEALING) -> None:
    """Make ``d`` ready for one start of the program: the staged ``.mfj`` written under its name,
    ``mobcal.in`` written, the element table and the settings rendered, and any output, record,
    block file, claim file, b2max search file or projection pass file of an earlier run removed, so
    that nothing stale is ever read as this run's (a stale claim would keep a block from every
    worker, or a step of the search or the pass from being shared). A run that leaves the pass
    out has ``PASS_NONE`` written in its own directory, where every process looks for it."""
    d.mkdir(parents=True, exist_ok=True)
    (d / OUTPUT_NAME).unlink(missing_ok=True)
    (d / RECORD_JSON).unlink(missing_ok=True)
    for p in d.glob(f"*{RESULT_SUFFIX}"):
        p.unlink()
    (d / BLOCKS_ZIP).unlink(missing_ok=True)
    (d / CHUNK_MARKER).unlink(missing_ok=True)
    for glob in (BLOCK_GLOB, CHUNK_STALE, CLAIM_GLOB, SEARCH_GLOB, PASS_GLOB):
        for p in d.glob(glob):
            p.unlink()
    (d / job.staged).write_bytes(staged.data)
    InFile(job.staged, OUTPUT_NAME, job.seed, split, job.generator, dealing).write(d)
    pset.render(d)
    job.settings.render(d)
    if job.skips_pass and d == job.run_dir:
        (d / PASS_NONE).write_text("no process of this run makes the projection pass\n",
                                   encoding="ascii", newline="\n")


def _start(command: Sequence[str], d: Path, running: Stop | None) -> subprocess.Popen:
    """Start the program in ``d``, its console output to ``stdout.log``. Raises OSError."""
    with open(d / LOG_NAME, "wb") as log:
        proc = subprocess.Popen(command, cwd=d, stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, **_POPEN_EXTRA)
    if running is not None:
        running.add(proc)
    return proc


def _wait(proc: subprocess.Popen) -> int:
    """Wait for the program; a KeyboardInterrupt while waiting kills it and is re-raised. Its
    own process group, or no console on Windows, keeps a terminal's Ctrl+C from reaching it."""
    try:
        return proc.wait()
    except BaseException:
        _kill_tree(proc)
        raise


def _finish(proc: subprocess.Popen, running: Stop | None) -> None:
    if running is not None:
        running.discard(proc)


def _collect(job: Job, d: Path, rc: int, seconds: float) -> Result:
    """The verdict on a run from what the program left in ``d``."""
    out = d / OUTPUT_NAME
    if not out.is_file():
        return _failed(job, f"no output file written (exit {rc})", rc, seconds)
    o = OutFile.read(out)
    if rc != 0:
        return _failed(job, f"exit {rc}: {o.last_line}" if o.last_line else f"exit {rc}",
                       rc, seconds, out)
    if not o.ok:
        return _failed(job, f"no SUMMARY: {o.last_line}", rc, seconds, out)
    return Result(job, True, "", rc, seconds, out, o.cross_sections, o.conformers)


BlocksProgress = Callable[[Job, int, int], None]
"""Called by a split run as its workers write block files: the job, blocks written, blocks
expected. Called at least once, when the workers have landed."""


def run_one(job: Job, launcher: Launcher | None = None, *,
            _running: Stop | None = None,
            blocks: BlocksProgress | None = None,
            on_start: Callable[[Job], None] | None = None) -> Result:
    """Stage one job in its own directory, run the binary there, and read what it wrote.

    The element table and the input are read first, and a table ``mobcal.parameters``
    refuses, a file the program would stop on, an ion file with an element the table lacks or
    a nine-column MobCal-MPI file is reported as failed without starting the binary or making
    the run directory. A stale ``mobcal.out`` in the directory is removed before the run,
    so that an output is never read from an earlier run. A job with ``split`` runs its workers
    and then the combining run; see the module docstring. Every run that got as far as its
    directory ends with ``record.json`` written there, failed or not. A KeyboardInterrupt
    stops the job's processes and is re-raised.
    """
    try:
        pset = job.table()
    except ParameterError as e:
        return _failed(job, f"parameters refused: {e}")
    try:
        staged = stage(job.input, pset)
    except OSError as e:
        return _failed(job, f"cannot read input: {e}")
    except (MfjError, IonError) as e:
        return _failed(job, f"input refused: {e}")
    try:
        InFile(job.staged, OUTPUT_NAME, job.seed, generator=job.generator)
    except InFileError as e:
        return _failed(job, str(e))
    try:
        command = list((launcher or default_launcher)(job))
    except (FileNotFoundError, ValueError) as e:
        return _failed(job, str(e))

    if _running is not None and _running.is_set():
        return dataclasses.replace(_failed(job, "not started: the batch was stopped"),
                                   stopped=True)
    if _running is not None and _running.draining():
        return dataclasses.replace(_failed(job, "not started: the batch was paused"),
                                   waiting=True)
    if on_start is not None:
        on_start(job)
    started = dt.datetime.now().astimezone().replace(microsecond=0)
    harvest: dict | None = None
    if job.split:
        r, harvest = _run_split(job, command, staged, pset, _running, blocks, started)
    else:
        r = _run_serial(job, command, staged, pset, _running)
    r = dataclasses.replace(r, parameters=pset.record(), table=pset,
                            lost=lost_trajectories(r, harvest))
    if (not r.ok and _running is not None and not _running.is_set()
            and r.returncode is not None and r.returncode < 0):
        _running.wait(SIGNALLED_GRACE)  # killed by the signal that is about to stop the batch?
    if not r.ok and _running is not None and _running.is_set():
        r = dataclasses.replace(r, stopped=True, message=f"stopped ({r.message})")
    extra = {}
    if harvest is not None:
        extra["split"] = harvest
    if job.split:
        extra["scratch"] = {"mode": job.scratch if r.ok else "keep"}
    path, doc = _write_record(r, command, staged, started, extra)
    try:
        write_result(r, staged, doc)
    except (OSError, ValueError) as e:  # reported with the run; the record stands as written
        log.warning("%s: result file not written: %s", job.label, e)
        r = dataclasses.replace(r, message=_join_message(r.message,
                                                         f"result file not written: {e}"))
    if r.ok and job.split and job.scratch != "keep":
        # The record, with the harvest, is on disk before anything is removed; a cleanup cut
        # short leaves a record that says the mode and not what went, which `clean` finishes.
        doc["scratch"] = clear_scratch(job.run_dir, job.split, job.scratch)
        dump_record(doc, path)
    return r


def _run_serial(job: Job, command: list[str], staged: Staged, pset: tables.Table,
                running: Stop | None) -> Result:
    d = job.run_dir
    _prepare(job, d, None, pset, staged)
    t0 = time.perf_counter()
    try:
        proc = _start(command, d, running)
    except OSError as e:
        return _failed(job, f"cannot start {command[0]}: {e}")
    try:
        rc = _wait(proc)
    finally:
        _finish(proc, running)
    return _collect(job, d, rc, time.perf_counter() - t0)


def _run_split(job: Job, command: list[str], staged: Staged, pset: tables.Table,
               running: Stop | None, blocks: BlocksProgress | None,
               started: dt.datetime) -> tuple[Result, dict | None]:
    """The workers, the judgement of their blocks and the combining run: the result, and the
    harvest of the worker folders (``harvest_split``) once the blocks are judged complete, None
    before that."""
    total, d = job.split, job.run_dir
    coordinate_sets = staged.mfj.coordinate_sets
    blocks_per_set = job.settings.blocks_per_set
    claimed = job.dealing == "claimed"
    chunk = chunk_of(job, staged.mfj.atoms, coordinate_sets)
    every = all_names(coordinate_sets, blocks_per_set)
    expected = {w: expected_names(coordinate_sets, total, w, blocks_per_set)
                for w in range(1, total + 1)}
    n_expected = len(every)
    if chunk:  # the files the workers owe are the chunks; progress stays in blocks
        every = all_chunk_names(coordinate_sets, blocks_per_set, job.settings.imp, chunk)
    per_block = len(every) // n_expected
    file_glob = CHUNK_GLOB if chunk else BLOCK_GLOB
    _prepare(job, d, (total, 0), pset, staged)  # the combining run, which never claims
    for w in expected:
        _prepare(job, job.worker_dir(w), (total, w), pset, staged, job.dealing)
    shared = shares_search(job, staged.mfj.atoms, coordinate_sets)
    if shared:  # after _prepare, which removes the marker of an earlier run with its steps
        (d / SEARCH_MARKER).write_text("the processes of this run share the b2max search\n",
                                       encoding="ascii", newline="\n")
    once = passes_once(job)
    if once:
        (d / PASS_MARKER).write_text("one process of this run makes the projection pass\n",
                                     encoding="ascii", newline="\n")
    if chunk:
        (d / CHUNK_MARKER).write_text(f"{chunk}\n", encoding="ascii", newline="\n")

    t0 = time.perf_counter()
    procs: dict[int, subprocess.Popen] = {}
    starts: dict[int, float] = {}
    try:
        for w in expected:
            starts[w] = time.time()
            procs[w] = _start(command, job.worker_dir(w), running)
    except OSError as e:
        for p in procs.values():
            p.terminate()
            _finish(p, running)
        return _failed(job, f"cannot start {command[0]}: {e}"), None

    written = -1
    try:
        while True:
            alive = [p for p in procs.values() if p.poll() is None]
            n = sum(1 for w in expected for _ in job.worker_dir(w).glob(file_glob)) // per_block
            if blocks is not None and n != written:
                blocks(job, n, n_expected)
                written = n
            if not alive or (running is not None and running.is_set()):
                break
            try:
                alive[0].wait(timeout=POLL_SECONDS)
            except subprocess.TimeoutExpired:
                pass
    except BaseException:  # a KeyboardInterrupt, which does not reach the workers themselves
        for p in procs.values():
            _kill_tree(p)
        raise
    finally:
        for p in procs.values():
            _finish(p, running)

    if running is not None and running.is_set():
        for p in procs.values():
            _kill_tree(p)
            p.wait()
        return _failed(job, "divided run ended before its combining run", None,
                       time.perf_counter() - t0), None

    def why(w: int) -> str:
        out = job.worker_dir(w) / OUTPUT_NAME
        last = OutFile.read(out).last_line if out.is_file() else ""
        return last or f"exit {procs[w].returncode}"

    problems = []
    if not claimed:
        for w, names in expected.items():
            missing = [n for n in names if not (job.worker_dir(w) / n).is_file()]
            if missing:
                problems.append(f"process {w}: {len(missing)} of {len(names)} blocks missing "
                                f"({why(w)})")
    else:
        problems = _judge_claimed(job, every, d, why, bool(chunk))
    if problems:
        rc = next((p.returncode for p in procs.values() if p.returncode), 0)
        return _failed(job, "; ".join(problems), rc, time.perf_counter() - t0), None

    # The blocks go to the run directory for the combining run: moved, unless the scratch is
    # kept, when they are copied so that each worker's folder still holds what it wrote (the
    # measurement scripts read the block files' times there).
    owners: dict[str, int] = {}
    move = os.replace if job.scratch != "keep" else shutil.copyfile
    for w in expected:
        for p in job.worker_dir(w).glob(file_glob):
            owners[p.name] = w
            move(p, d / p.name)
    try:
        proc = _start(command, d, running)
    except OSError as e:
        return _failed(job, f"cannot start the combining run: {e}", None,
                       time.perf_counter() - t0), None
    try:
        rc = _wait(proc)
    finally:
        _finish(proc, running)
    r = _collect(job, d, rc, time.perf_counter() - t0)
    harvest = harvest_split(d, total, job.dealing, coordinate_sets, blocks_per_set, started,
                            owners, starts, {w: p.returncode for w, p in procs.items()},
                            (job.settings.imp, chunk) if chunk else None)
    harvest["search"] = "shared" if shared else "own"
    harvest["projection"] = projection_of(job.gas, d, coordinate_sets)
    return r, harvest


def passes_once(job: Job) -> bool:
    """Whether one worker of a split run makes the projection and hard-sphere pass for all its
    processes: every split helium run on an element table, unless ``Job.projection`` is
    ``own`` or ``Job.tm_only`` leaves the pass out. Nitrogen and an exp-6 table have no such
    pass."""
    return (bool(job.split) and job.has_pass and not job.skips_pass
            and job.projection == "once")


def projection_of(gas: str, run_dir: Path, coordinate_sets: int) -> list[int] | str | None:
    """Who made the projection and hard-sphere pass of a split run that has ended, for its
    record: per coordinate set the worker whose result the combining run read, 0 where it found
    none and made the pass itself; ``own`` where every process made it; ``skipped`` where none
    did (``Job.tm_only``); None for a run with no such pass."""
    if gas != "he" or any("MOBCAL-EXP6" in s for s in _lines(run_dir / parameters.RENDERED)[:1]):
        return None
    if (run_dir / PASS_NONE).is_file():
        return "skipped"
    if not (run_dir / PASS_MARKER).is_file():
        return "own"
    makers = []
    for s in range(1, coordinate_sets + 1):
        result = run_dir / f"hspass-{s:03d}.dat"
        try:
            makers.append(int(result.with_suffix(".clm").read_text(encoding="ascii"))
                          if result.is_file() else 0)
        except (OSError, ValueError):
            makers.append(0)
    return makers


def shares_search(job: Job, atoms: int, coordinate_sets: int) -> bool:
    """Whether the processes of a split run share the b2max search: as ``Job.search`` says, and
    under ``auto`` where the estimate puts the search of one coordinate set at
    ``mobcal.estimate.SHARE_MIN`` seconds or more."""
    if job.search != "auto":
        return job.search == "shared"
    from mobcal import estimate  # here, since estimate imports this module
    return estimate.cost(atoms, coordinate_sets, job.gas, job.settings, job.exp6).search > 0


def chunk_of(job: Job, atoms: int, coordinate_sets: int) -> int:
    """The chunk size of a split run, 0 for whole blocks: as ``Job.chunk`` says, and under
    ``auto`` what ``mobcal.estimate.chunk_size`` gives. Only the claimed dealing takes chunks,
    and a size of ``imp`` or more is one chunk a block."""
    if not job.split or job.dealing != "claimed":
        return 0
    if job.chunk != "auto":
        return job.chunk
    from mobcal import estimate  # here, since estimate imports this module
    c = estimate.cost(atoms, coordinate_sets, job.gas, job.settings, job.exp6)
    return estimate.chunk_size(c, job.split, job.settings.imp)


# --- what a split run's workers leave, and its removal ------------------------------------

ENERGY_LINE = " energy not conserved"  # mobil2's diagnostic of a failed trajectory (helium only;
# the 2012 nitrogen program has it commented out), followed by its gst2/theta/phi/gamma line


def lost_trajectories(r: Result, harvest: dict | None) -> dict[str, int | None] | None:
    """How many trajectories a run lost, ``total``, ``search`` and ``monte_carlo``, or None
    without a SUMMARY. A serial run's are read from its output (``OutFile.lost_trajectories``,
    which cannot always tell the last two apart); a divided run's combined output holds the
    search's, and the harvest of its workers (``harvest_split``) the Monte Carlo's."""
    if not r.ok:
        return None
    lost = OutFile.read(r.output).lost_trajectories
    if harvest is None:
        return lost
    n = len(harvest["lost"])
    return {"total": lost["total"] + n, "search": lost["total"], "monte_carlo": n}


def _worker_dirs(run_dir: Path, total: int) -> list[tuple[int, Path]]:
    return [(w, run_dir / f"w{w:02d}") for w in range(1, total + 1)
            if (run_dir / f"w{w:02d}").is_dir()]


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="latin-1").replace("\r", "").splitlines()
    except OSError:
        return []


def owners_on_disk(run_dir: Path, total: int) -> dict[str, int]:
    """Which worker folder holds each block file: who integrated it, for a run whose blocks
    were copied out (a run under ``keep``, or written before the blocks were moved)."""
    return {p.name: w for w, wd in _worker_dirs(run_dir, total)
            for glob in (BLOCK_GLOB, CHUNK_GLOB) for p in wd.glob(glob)}


def harvest_split(run_dir: Path, total: int, dealing: str, coordinate_sets: int,
                  blocks_per_set: int, started: dt.datetime, owners: dict[str, int],
                  starts: dict[int, float] | None = None,
                  returncodes: dict[int, int | None] | None = None,
                  chunks: tuple[int, int] | None = None) -> dict:
    """What ``record.json`` keeps of a split run's worker folders, for its ``split`` block.

    ``workers``: per worker, its start and end in seconds after the record's ``started`` (the
    start as the driver launched it, or the console log's creation time where the file system
    keeps one; the end is its ``mobcal.out``'s last write), the blocks it integrated, its exit
    status (None when not known), and ``console``, the lines of its ``stdout.log`` the run
    directory's lacks (gfortran's floating-point notes). ``claims``: under the claimed dealing,
    per coordinate set a string of the worker numbers that integrated blocks 1 to ``itn * inp``
    in order, space-separated (the static dealing's map is ``(k - 1) % W + 1``, so it is None).
    ``diagnostics``: each ``energy not conserved`` line of a worker's output and the line after
    it, with the worker, in worker order: the program prints them in the worker that integrated
    the trajectory, never in the combined output. ``lost``: the ``trajectory lost`` lines of
    the Monte Carlo likewise, each with its worker and coordinate set. A worker opens each set
    with the search's lost lines, which the combined output prints too, so its own are those
    after as many as the combined output has for the set.

    ``chunks``, ``(imp, size)`` for a run whose workers took the blocks in chunks: ``owners``
    then names chunk files, ``chunk`` is the size and the chunks per block, a worker's
    ``chunks`` is the number it integrated and its ``blocks`` that number over the chunks per
    block, and ``claims`` has one worker number per chunk, block by block. ``chunk`` is None
    for a run of whole blocks."""
    base = started.replace(microsecond=0).timestamp()
    own = _lines(run_dir / LOG_NAME)
    per: dict[int, int] = {}
    for w in owners.values():
        per[w] = per.get(w, 0) + 1
    workers, diagnostics, lost = [], [], []
    search = [len(x) for x in OutFile("\n".join(_lines(run_dir / OUTPUT_NAME))).lost_lines]
    for w in range(1, total + 1):
        wd = run_dir / f"w{w:02d}"
        start = (starts or {}).get(w)
        if start is None:
            try:
                st = (wd / LOG_NAME).stat()
                start = getattr(st, "st_birthtime", None)
            except OSError:
                pass
        try:
            end = (wd / OUTPUT_NAME).stat().st_mtime
        except OSError:
            end = None
        console = [ln for ln in _lines(wd / LOG_NAME) if ln.strip() and ln not in own]
        entry = {"worker": w,
                 "start": round(start - base, 2) if start is not None else None,
                 "end": round(end - base, 2) if end is not None else None,
                 "blocks": per.get(w, 0),
                 "returncode": (returncodes or {}).get(w)}
        if chunks:
            entry["chunks"] = per.get(w, 0)
            entry["blocks"] = round(per.get(w, 0) / chunks_per_block(*chunks), 2)
        if console:
            entry["console"] = console
        workers.append(entry)
        out = _lines(wd / OUTPUT_NAME)
        for i, ln in enumerate(out):
            if ln.startswith(ENERGY_LINE):
                diagnostics.append({"worker": w, "lines": out[i:i + 2]})
        for s, (n, mine) in enumerate(zip(search, OutFile("\n".join(out)).lost_lines,
                                          strict=False), 1):
            lost += [{"worker": w, "set": s, "line": ln} for ln in mine[n:]]
    claims = None
    if chunks:
        m = chunks_per_block(*chunks)
        claims = [" ".join(str(owners.get(chunk_name(s, k, j), 0))
                           for k in range(1, blocks_per_set + 1) for j in range(1, m + 1))
                  for s in range(1, coordinate_sets + 1)]
    elif dealing == "claimed":
        claims = [" ".join(str(owners.get(block_name(s, k), 0))
                           for k in range(1, blocks_per_set + 1))
                  for s in range(1, coordinate_sets + 1)]
    chunk = {"size": chunks[1], "per_block": chunks_per_block(*chunks)} if chunks else None
    return {"workers": workers, "claims": claims, "chunk": chunk, "diagnostics": diagnostics,
            "lost": lost}


def scratch_files(run_dir: Path, total: int) -> dict[str, list[Path]]:
    """A split run's scratch as it stands: its worker folders and, in the run directory, the
    claim files, the block files (the chunk files of a run that took its blocks in chunks among
    them), the files of a shared b2max search with their marker, those of a projection pass made
    once with theirs, and the chunk size's file."""
    return {"worker_folders": [wd for _, wd in _worker_dirs(run_dir, total)],
            "claim_files": sorted(run_dir.glob(CLAIM_GLOB)),
            "block_files": sorted([*run_dir.glob(BLOCK_GLOB), *run_dir.glob(CHUNK_GLOB)]),
            "search_files": sorted(run_dir.glob(SEARCH_GLOB)),
            "pass_files": sorted(run_dir.glob(PASS_GLOB)),
            "chunk_marker": [p for p in [run_dir / CHUNK_MARKER] if p.is_file()]}


def clear_scratch(run_dir: Path, total: int, mode: str) -> dict:
    """Remove a successful split run's scratch under ``mode`` (``delete`` or ``zip``) and say
    what went, for the record's ``scratch`` block: the mode, the count of each kind removed,
    under ``zip`` the archive and how many block files it holds, every path left (relative to the
    run directory) and the seconds it took. The archive takes what the combining run reads: the
    block files, ``block-chunks``, without which it looks for no chunk files, and the steps of
    the search and the result of the projection pass, without which it makes them again. An
    archive an earlier pass wrote without ``block-chunks`` is given it under either mode, before
    the file goes. A removal that fails,
    a file held open by a scanner or an Explorer window on Windows, is logged and left, never
    an error: ``clean`` takes it later."""
    if mode not in ("delete", "zip"):
        raise ValueError(f"scratch mode must be delete or zip, not {mode!r}")
    t0 = time.perf_counter()
    found = scratch_files(run_dir, total)
    left: list[str] = []
    removed = {k: 0 for k in found}
    lock = threading.Lock()

    def gone(p: Path, kind: str) -> None:
        try:
            p.unlink()
            with lock:
                removed[kind] += 1
        except OSError as e:
            log.warning("%s: could not delete %s: %s", run_dir.name, p.name, e)
            with lock:
                left.append(p.name)

    def folder(wd: Path) -> None:
        failed: list[str] = []
        shutil.rmtree(wd, onexc=lambda _f, path, _e: failed.append(str(path)))
        if failed or wd.exists():
            log.warning("%s: could not delete all of %s (%d left)", run_dir.name, wd.name,
                        len(failed))
            with lock:
                left.append(wd.name)
        else:
            with lock:
                removed["worker_folders"] += 1

    out = {"mode": mode}
    blocks, marker = found["block_files"], found["chunk_marker"]
    z = run_dir / BLOCKS_ZIP
    if mode == "zip" and (blocks or z.is_file()):  # a .tmp is a step no process finished
        pack = blocks + marker + [p for p in found["search_files"] + found["pass_files"]
                                  if p.suffix not in (".tmp", ".clm")]
    else:
        pack = marker if z.is_file() else []
    read = [(k, p) for k in ("block_files", "search_files", "pass_files", "chunk_marker")
            for p in found[k]]
    # A deletion on Windows waits mostly on the file system's filters (the virus scanner), so
    # files go from a pool of threads: 20,000 block files in 4 s against 12 s one at a time
    # (lab record, task 53).
    with ThreadPoolExecutor(max_workers=UNLINK_THREADS) as pool:
        jobs = [pool.submit(gone, p, "claim_files") for p in found["claim_files"]]
        jobs += [pool.submit(folder, wd) for wd in found["worker_folders"]]
        if pack:
            try:
                with zipfile.ZipFile(z, "a", zipfile.ZIP_DEFLATED) as zf:
                    have = set(zf.namelist())
                    for p in pack:
                        if p.name not in have:
                            zf.write(p, p.name)
                    n = sum(Path(x).match(g) for x in zf.namelist()
                            for g in (BLOCK_GLOB, CHUNK_GLOB))
                out |= {"zip": BLOCKS_ZIP, "zipped": n}
            except (OSError, zipfile.BadZipFile) as e:
                log.warning("%s: could not write %s, its files kept: %s", run_dir.name,
                            z.name, e)
                left += [z.name, *(p.name for p in pack)]  # what it was to hold stays
                held = set(pack)
                read = [(k, p) for k, p in read if p not in held]
        jobs += [pool.submit(gone, p, k) for k, p in read]
        for j in jobs:
            j.result()
    return out | {"removed": removed, "left": sorted(left),
                  "seconds": round(time.perf_counter() - t0, 2)}


def _judge_claimed(job: Job, every: list[str], d: Path, why: Callable[[int], str],
                   chunked: bool = False) -> list[str]:
    """A claimed split run once every worker has exited: every block of the run must be on
    disk exactly once across the worker directories. A block that is missing was either
    claimed by a worker that never wrote it (the claim file names the worker) or never claimed
    at all (every worker stopped before reaching it); a block written twice means the exclusive
    create did not hold, which the platforms do not do, and is reported for what it is. In a
    run ``chunked``, ``every`` names the chunks and the same holds of them."""
    unit = "chunk" if chunked else "block"
    of_claim = chunk_of_claim if chunked else block_of_claim
    found: dict[str, list[int]] = {}
    for w in range(1, job.split + 1):
        for p in job.worker_dir(w).glob(CHUNK_GLOB if chunked else BLOCK_GLOB):
            found.setdefault(p.name, []).append(w)
    claimed_by: dict[str, int] = {}
    for p in d.glob(CLAIM_GLOB):
        try:
            claimed_by[of_claim(p.name)] = int(p.read_text(encoding="ascii").split()[0])
        except (OSError, ValueError, IndexError):
            claimed_by[of_claim(p.name)] = 0
    problems = []
    unwritten: dict[int, list[str]] = {}
    unclaimed = []
    owed = set(every)
    for n in every:
        if n in found:
            continue
        if n in claimed_by:
            unwritten.setdefault(claimed_by[n], []).append(n)
        else:
            unclaimed.append(n)
    for w, names in sorted(unwritten.items()):
        who = f"process {w}" if w else "a process"
        problems.append(f"{who}: {len(names)} claimed {unit if len(names) == 1 else unit + 's'}"
                        f" not written, {names[0]} first ({why(w) if w else 'claim unreadable'})")
    if unclaimed:
        problems.append(f"{len(unclaimed)} {unit if len(unclaimed) == 1 else unit + 's'} never "
                        f"claimed, {unclaimed[0]} first ({why(1)})")
    for n, ws in sorted(found.items()):
        if len(ws) > 1:
            problems.append(f"{n} written by processes {' and '.join(map(str, ws))}")
        elif n not in owed:
            problems.append(f"{n} is not a {unit} of this run")
    return problems


def _write_record(r: Result, command: list[str], staged: Staged, started: dt.datetime,
                  extra: dict | None = None) -> tuple[Path, dict]:
    """Write ``record.json`` into the run's directory: what ran, on what, with which table, and
    what came of it. Its numbers are the ``Result``'s; the output file stays the evidence.

    The ``input`` block names the file the job was given, its SHA-256, the staged name and the
    size. For an ion file it adds ``format`` (``ccs-ion``) and ``staged_sha256``, the hash of
    the ``.mfj`` written from it, which the table decides as much as the file does, and
    ``ion_charges``: the charge mode and what the import record says the charges are, for the
    methods text. A ``.mfj`` is staged as it is and its block is what it always was.

    The ``binary`` block holds the ``build.json`` entry of the program, and ``problems`` when
    that program does not check and ran all the same (``MOBCAL_BIN_DIR``).

    ``extra`` adds a split run's ``split`` block (``harvest_split``) and ``scratch`` block (the
    mode; ``clear_scratch`` adds what it removed). ``tm_only`` is what the job asked, and
    ``projection_pass`` what came of it: ``made``, ``skipped``, or ``none`` where the program
    has no such pass, in nitrogen and on an exp-6 table. ``lost_trajectories`` is the result file's
    (``lost_trajectories``). Returns the path and the document."""
    j, mfj = r.job, staged.mfj
    inp = {"path": str(j.input), "staged_name": j.staged, "sha256": staged.sha256,
           "atoms": mfj.atoms, "coordinate_sets": mfj.coordinate_sets}
    if j.is_ion:
        inp |= {"format": ion.FORMAT, "staged_sha256": staged.staged_sha256,
                **(staged.charges or {})}
    exe = Path(command[0])
    build = fortran.read_manifest(exe.parent).get("binaries", {}).get(exe.name)
    doc = {
        "mobcal_version": mobcal.__version__,
        "name": j.label,
        "binary": {"gas": j.gas, "path": str(exe), "command": list(command), "build": build,
                   **({"problems": list(j.program_problems)} if j.program_problems else {})},
        "input": inp,
        "mobcal_in": {"seed": j.seed, "generator": j.generator, "split": j.split,
                      "dealing": j.dealing if j.split else None},
        "method": j.method,
        "method_file": j.method_file,
        "parameters": r.parameters,
        "settings": j.settings.record(),
        "tm_only": j.tm_only,
        "projection_pass": ("none" if not j.has_pass else
                            "skipped" if j.skips_pass else "made"),
        "started": started.isoformat(timespec="seconds"),
        "seconds": round(r.seconds, 2),
        "returncode": r.returncode,
        "status": r.status,
        "message": r.message,
        "cross_sections": r.cross_sections,
        "conformers": r.conformers,
        "lost_trajectories": r.lost,
        "output": OUTPUT_NAME,
        "console_log": LOG_NAME,
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        **(extra or {}),
    }
    j.run_dir.mkdir(parents=True, exist_ok=True)
    out = j.run_dir / RECORD_JSON
    dump_record(doc, out)
    return out, doc


def _join_message(a: str, b: str) -> str:
    return f"{a}; {b}" if a else b


GAS_FORMULA = result_file.GAS_FORMULA
_A2, _INV = "angstrom^2", "V s m^-2"


@functools.cache
def _software_commit() -> str | None:
    """The commit of the program running, looked up once: the code a process runs is the code
    it loaded, whatever the tree does after (and git costs a process per run otherwise)."""
    return fortran._commit() or None


def _method_doc(m: methods.Method) -> dict:
    """A method as its document: the file's own JSON while its bytes are those the method was
    read from, else rendered from the fields read (the same calculation either way)."""
    try:
        data = m.path.read_bytes()
        if hashlib.sha256(data).hexdigest() == m.sha256:
            return json.loads(data.decode("utf-8-sig"))
    except (OSError, ValueError):
        pass
    return methods.document(m.name, m.gas, m.table, m.generator, m.settings, m.seed,
                            m.description)


# What a custom method overrides, as inputs.method.overrides keys it: the core's temperature
# and the block's keys by dotted path.
OVERRIDE_KEYS = ("temperature", *(f"{methods.BLOCK_NAME}.{k}" for k in methods.BLOCK))


def _overrides(doc: dict, was: dict) -> dict:
    """What a custom method's document changes from the method it was made from, keyed as
    ``OVERRIDE_KEYS`` (``temperature``, ``mobcal.imp``)."""
    def value(d: dict, key: str) -> object:
        for part in key.split("."):
            d = (d or {}).get(part)
        return d
    return {k: value(doc, k) for k in OVERRIDE_KEYS if value(doc, k) != value(was, k)}


def _result_method(j: Job, table: tables.Table | None = None) -> dict:
    """``inputs.method``: the run's method as a valid method document: shipped, from a file,
    or custom (the job's fields, named Custom, with what differs from the method it was made
    from)."""
    entry = {"format": methods.FORMAT}
    m = j._from_file()
    if m is None and j.method in methods.METHODS:
        m = methods.METHODS[j.method]
    if m is not None:
        return entry | {"source": "shipped" if m.shipped else "file", "name": j.method,
                        "file": {"name": m.path.name, "sha256": m.sha256}, "from": None,
                        "overrides": {}, "embedded": True, "document": _method_doc(m)}
    doc = methods.document("Custom", j.gas, table if table is not None else j.table(),
                           j.generator, j.settings)
    base = j.method_from
    overrides = _overrides(doc, _method_doc(base)) if base is not None else {}
    return entry | {"source": "custom", "name": j.method, "file": None,
                    "from": base.key if base is not None else None, "overrides": overrides,
                    "embedded": True, "document": doc}


def _result_ion(j: Job, staged: Staged) -> dict:
    """``inputs.ion``: the file by name and SHA-256, and its ion document unless the job says
    reference. A ``.mfj`` is embedded as the ion document reading it gives, its import block
    naming the file; from the bytes the run staged, without that block, if the file has
    changed or gone since; and by its file alone when it cannot be read into an ion document
    (a key no shipped table defines, which the program then refuses)."""
    embed = j.result_ion == "embed"
    doc = None
    if embed and j.is_ion:
        doc = json.loads(staged.ion_text)
    elif embed:
        try:
            made = ion.from_mfj(j.input)
            if (made.import_record or {}).get("source", {}).get("sha256") != staged.sha256:
                made = ion.from_mfj(staged.mfj)
        except (OSError, IonError, MfjError):
            try:
                made = ion.from_mfj(staged.mfj)
            except IonError:
                made = None
        if made is None:
            embed = False
        else:
            doc = json.loads(made.text())
    return {"format": ion.FORMAT, "file": {"name": j.input.name, "sha256": staged.sha256},
            "converted_from": None if j.is_ion else "mfj", "embedded": embed, "document": doc}


def _value(v: float, unit: str) -> dict:
    return {"value": v, "unit": unit}


def _sections(cs: dict[str, float], sd: float | None) -> dict:
    out = {k: _value(v, _A2) for k, v in cs.items()}
    if sd is not None and "TM" in out:
        out["TM"]["standard_deviation"] = _value(sd, "percent")
    return out


def _inverse(d: dict[str, float]) -> dict:
    return {k: _value(v, _INV) for k, v in d.items()}


def _result_results(o: OutFile) -> tuple[dict | None, dict | None]:
    """``results`` and ``mobcal.summary`` from the output: every value as printed, both None
    without a SUMMARY block."""
    if not o.ok:
        return None, None
    sd = o.tm_standard_deviation  # printed for one coordinate set only
    results = {
        "cross_sections": _sections(o.cross_sections, sd),
        "conformers": [{"set": i, **_sections(cs, sd)} for i, cs in enumerate(o.conformers, 1)],
        "trajectories": {"total": o.total_points, "failed": o.failed_trajectories},
    }
    hs = None
    if o.hard_sphere_trajectories is not None:
        hs = {"trajectories": o.hard_sphere_trajectories,
              "minimum_reflections": o.minimum_reflections,
              "maximum_reflections": o.maximum_reflections}
    per_set = zip(o.conformer_inverse_mobilities, o.conformer_asymmetry, strict=True)
    summary = {
        "program_version": o.program_version,
        "input_file_name": o.input_name,
        "input_label": o.input_label,
        "hard_sphere": hs,
        "trajectory_parameters": o.trajectory_parameters,
        "inverse_mobilities": _inverse(o.inverse_mobilities),
        "asymmetry_parameter": o.asymmetry_parameter,
        "conformers": [{"set": i, "inverse_mobilities": _inverse(inv), "asymmetry_parameter": a}
                       for i, (inv, a) in enumerate(per_set, 1)],
        "lines": o.summary_lines,
    }
    return results, summary


def result_document(r: Result, staged: Staged, record: dict,
                    finished: dt.datetime | None = None) -> dict:
    """The run's result file (``docs/result-file.md``, ccs-result version 1) from its
    ``Result``, its staged input and the ``record.json`` document written for it: the keys in
    the page's order, every reported value read from the output as printed, none computed."""
    j = r.job
    finished = finished or dt.datetime.now().astimezone().replace(microsecond=0)
    out = OutFile.read(r.output) if r.output is not None and r.output.is_file() else OutFile("")
    results, summary = _result_results(out)
    st = {k: methods.plain_number(v) if k == "temperature" else v
          for k, v in j.settings.values().items()}
    pset = r.parameters
    return {
        "format": RESULT_FORMAT,
        "version": RESULT_VERSION,
        "status": r.status,
        "message": r.message or None,
        "software": {"name": "mobcal", "version": mobcal.__version__,
                     "commit": _software_commit(),
                     "build": record["binary"]["build"]},
        "started": record["started"],
        "finished": finished.isoformat(timespec="seconds"),
        "seconds": record["seconds"],
        "gas": GAS_FORMULA[j.gas],
        "temperature": _value(st["temperature"], "K"),
        "seed": j.seed,
        "inputs": {"ion": _result_ion(j, staged), "method": _result_method(j, r.table)},
        "results": results,
        "mobcal": {
            "generator": j.generator,
            "split": j.split,
            "settings": {k: st[k] for k in settings.NAMES},
            # only where the pass was left out, so any other run's file is what it was
            **({"tm_only": True} if j.skips_pass else {}),
            "parameters": {"name": pset.get("name"), "sha256": pset.get("sha256"),
                           "shipped": pset.get("shipped")},
            "staged_input": {"name": j.staged, "sha256": staged.staged_sha256},
            "files": {"output": OUTPUT_NAME, "record": RECORD_JSON, "console_log": LOG_NAME},
            "lost_trajectories": r.lost,
            "summary": summary,
        },
    }


def write_result(r: Result, staged: Staged, record: dict) -> Path:
    """Write ``NAME.result.json`` into the run's directory (``result_document``), after
    ``record.json``, and return its path. Raises OSError, or ValueError for a value JSON cannot
    hold."""
    path = r.job.result_path
    text = json.dumps(result_document(r, staged, record), indent=2, ensure_ascii=False,
                      allow_nan=False)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    return path


def dump_record(doc: dict, path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")


CPU_TOPOLOGY = Path("/sys/devices/system/cpu")
"""Where Linux describes which logical CPUs are threads of one core; tests point it elsewhere."""


def cpu_set() -> frozenset[int] | None:
    """The logical CPUs this process may run on, where that is fewer than the machine has: a
    batch scheduler's allocation (Slurm's cgroup cpuset), ``taskset``, ``numactl``. None where
    the system has no such call (Windows, macOS) and where the set is the whole machine."""
    try:
        cpus = os.sched_getaffinity(0)
    except (AttributeError, OSError):
        return None
    machine = os.cpu_count()
    if not cpus or machine is None or len(cpus) >= machine:
        return None
    return frozenset(cpus)


def cores_in(cpus: Iterable[int]) -> int | None:
    """How many physical cores the logical CPUs belong to, a core counted once however many of
    its threads are in the set, read from ``CPU_TOPOLOGY`` (each CPU's ``core_cpus_list``, or
    ``thread_siblings_list`` on kernels before 5.7). None if any CPU's entry cannot be read."""
    seen = set()
    for cpu in cpus:
        topology = CPU_TOPOLOGY / f"cpu{cpu}" / "topology"
        for name in ("core_cpus_list", "thread_siblings_list"):
            try:
                seen.add((topology / name).read_text(encoding="ascii").strip())
                break
            except OSError:
                continue
        else:
            return None
    return len(seen)


def cores() -> int:
    """The physical processor cores, the default for every count of runs or processes: psutil's,
    or ``os.cpu_count()`` where psutil cannot tell. On Linux, in a set of CPUs narrower than the
    machine (``cpu_set``), the physical cores in that set; where the topology cannot be read,
    the set's size times the machine's ratio of cores to logical processors, rounded up."""
    physical = psutil.cpu_count(logical=False)
    cpus = cpu_set()
    if cpus is not None:
        n = cores_in(cpus)
        if n is not None:
            return max(1, n)
        logical = os.cpu_count() or len(cpus)
        return max(1, -(-len(cpus) * (physical or logical) // logical))
    return physical or os.cpu_count() or 1


def processors() -> int:
    """The logical processors, hyperthreads counted: the most runs at once a user may set. On
    Linux, in a set of CPUs narrower than the machine (``cpu_set``), the size of the set."""
    cpus = cpu_set()
    if cpus is not None:
        return len(cpus)
    return os.cpu_count() or 1


Progress = Callable[[Result, int, int], None]
"""Called as each run lands, with the result, how many have landed and how many there are."""


def run_many(jobs: Iterable[Job], workers: int | None = None, progress: Progress | None = None,
             launcher: Launcher | None = None, blocks: BlocksProgress | None = None,
             stop: Stop | None = None,
             on_start: Callable[[Job], None] | None = None) -> Summary:
    """Run the jobs with at most ``workers`` in flight (default: ``cores()``).

    Each job runs in its own directory from a supervising thread; results are returned in the
    jobs' order whatever order they land in. ``on_start`` is called as each job's program is
    about to start, once its input and table have been read. A split job counts as one job in
    flight and starts its own W processes. ``stop`` ends the batch from another thread: every
    job still to start returns at once as stopped, and every running one is killed and reports
    stopped; ``stop.drain()`` lets the running ones finish and returns the rest as waiting. A
    KeyboardInterrupt stops every running binary and is re-raised.
    """
    jobs = list(jobs)
    workers = max(1, min(workers or cores(), len(jobs) or 1))
    results: list[Result | None] = [None] * len(jobs)
    running = stop if stop is not None else Stop()
    lock = threading.Lock()

    def report_blocks(job: Job, n: int, total: int) -> None:
        if blocks is not None:
            with lock:
                blocks(job, n, total)

    def report_start(job: Job) -> None:
        if on_start is not None:
            with lock:
                on_start(job)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="mobcal-run") as pool:
        futures = {pool.submit(run_one, job, launcher, _running=running, blocks=report_blocks,
                               on_start=report_start): i
                   for i, job in enumerate(jobs)}
        done = 0
        try:
            for fut in as_completed(futures):
                r = fut.result()
                results[futures[fut]] = r
                done += 1
                if progress is not None:
                    with lock:
                        progress(r, done, len(jobs))
        except BaseException:
            running.stop()
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return Summary([r for r in results if r is not None], workers, time.perf_counter() - t0)


@dataclass(frozen=True)
class Summary:
    results: list[Result]
    workers: int
    seconds: float  # wall time of the whole batch

    @property
    def ok(self) -> list[Result]:
        return [r for r in self.results if r.ok]

    @property
    def failed(self) -> list[Result]:
        return [r for r in self.results if not r.ok and not r.stopped and not r.waiting]

    @property
    def stopped(self) -> list[Result]:
        return [r for r in self.results if r.stopped]

    @property
    def waiting(self) -> list[Result]:
        """The jobs a drain left unstarted."""
        return [r for r in self.results if r.waiting]

    def write(self, out_dir: Path) -> tuple[Path, Path]:
        """Write ``summary.csv`` (one row per run) and ``summary.json`` (the same, with the
        per-set values and the provenance) into ``out_dir`` and return the two paths. They
        cover every run the folder holds, in name order: this batch's results, and every other
        run directory's ``record.json``; ``summary.json`` also names this batch's runs, its
        workers and its wall time. A waiting job ran nowhere and is left out of both, so a
        drained batch's summary is the folder as it stands, and an earlier run of the same name
        keeps its row."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_path, json_path = out_dir / SUMMARY_CSV, out_dir / SUMMARY_JSON
        found = read_records(out_dir)
        ran = [r for r in self.results if not r.waiting]
        found.update((r.job.label, r.record()) for r in ran)
        runs = [found[k] for k in sorted(found)]
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            w.writeheader()
            for run in runs:
                w.writerow(row(run))
        doc = {
            "mobcal_version": mobcal.__version__,
            "date": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "workers": self.workers,
            "seconds": round(self.seconds, 1),
            "batch": [r.job.label for r in ran],
            "runs": runs,
        }
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2, ensure_ascii=False)
            f.write("\n")
        return csv_path, json_path

    def __str__(self) -> str:
        n, bad, stopped = len(self.results), len(self.failed), len(self.stopped)
        waiting, w = len(self.waiting), self.workers
        return (f"{n} run{'s' if n != 1 else ''}, {len(self.ok)} ok, {bad} failed, "
                + (f"{stopped} stopped, " if stopped else "")
                + (f"{waiting} waiting, " if waiting else "")
                + f"{self.seconds:.0f} s wall, {w} run{'s' if w != 1 else ''} at once")
