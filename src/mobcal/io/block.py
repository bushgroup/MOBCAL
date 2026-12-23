"""The block file a split calculation's worker writes for each block it integrated.

A block is one (cycle, velocity point) pair of ``imp`` trajectories in ``mobil2``: ``itn``
cycles by ``inp`` points, 400 blocks per coordinate set at the 2012 settings (``itn = 10``,
``inp = 40``, ``mobcal.settings.DEFAULTS``), indexed ``k = (ig - 1) * itn + ic``,
velocity-major. The random stream reaches the blocks cycle-major, but the shares are dealt by
this index so that a worker's blocks mix velocity points: a block's cost rises steeply at low
velocity, and dealing in stream order pinned each worker to fixed points whenever W divided the
40. A worker writes ``block-<set>-<k>.dat`` for each block it integrated, as one Fortran 77
unformatted sequential record: the set, the cycle, the point, the seed and the generator (1
RANLUX, 2 Philox4x32-10) as default integers; the five sampling counts ``imp itn inp inum
inor`` as default integers and the temperature as the REAL*8 the run read, the settings the
block was integrated under (the reader in the program checks all of these before it accepts
the block: a block drawn from another stream, or integrated with other settings, is not this
block); the block's two sums ``temp1`` and ``temp2`` as the REAL*8 they were accumulated in;
and the number of energy-conservation failures among its trajectories. gfortran frames the
record with a 4-byte length before and after, so the file is 76 bytes, little-endian on every
platform the package runs on.

The driver reads these for progress and never does arithmetic on them: the combination of the
blocks is done by the program itself, so that it is the serial calculation's own statements that
make the sums.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

from mobcal.io.infile import DEFAULT_GENERATOR, GENERATORS
from mobcal.settings import DEFAULTS, Settings

CYCLES = DEFAULTS.itn  # itn, 2012
POINTS = DEFAULTS.inp  # inp, 2012
BLOCKS_PER_SET = CYCLES * POINTS  # at the 2012 settings; a run's is Settings.blocks_per_set

# length; set/cycle/point/seed/generator; imp/itn/inp/inum/inor; t; temp1/temp2; failures; length
_RECORD = struct.Struct("<i5i5id2di i")
PAYLOAD = _RECORD.size - 8
GENERATOR_CODE = {name: i + 1 for i, name in enumerate(GENERATORS)}  # i5 in the program


class BlockError(ValueError):
    pass


def block_name(coordinate_set: int, k: int) -> str:
    return f"block-{coordinate_set:03d}-{k:05d}.dat"


def owned(k: int, total: int, me: int) -> bool:
    """Whether block ``k`` is worker ``me``'s share of ``total`` (``me == 0`` owns none)."""
    return me > 0 and (k - 1) % total == me - 1


def expected_names(coordinate_sets: int, total: int, me: int,
                   blocks_per_set: int = BLOCKS_PER_SET) -> list[str]:
    """The block files worker ``me`` of ``total`` writes for an input with this many sets,
    under the static dealing."""
    return [block_name(s, k) for s in range(1, coordinate_sets + 1)
            for k in range(1, blocks_per_set + 1) if owned(k, total, me)]


def all_names(coordinate_sets: int, blocks_per_set: int = BLOCKS_PER_SET) -> list[str]:
    """Every block file of a run with this many sets: what the workers together must write."""
    return [block_name(s, k) for s in range(1, coordinate_sets + 1)
            for k in range(1, blocks_per_set + 1)]


def claim_name(coordinate_set: int, k: int) -> str:
    """The claim file a claiming worker creates for block ``k`` of a set, in the run directory
    (``..`` from the worker's own); its content is the worker number that won it."""
    return f"claim-{coordinate_set:03d}-{k:05d}"


def block_of_claim(name: str) -> str:
    """The block file a claim file stands for."""
    return "block-" + name[len("claim-"):] + ".dat"


@dataclass(frozen=True)
class Block:
    coordinate_set: int
    cycle: int
    point: int
    seed: int
    temp1: float
    temp2: float
    failures: int
    generator: str = DEFAULT_GENERATOR
    settings: Settings = field(default=DEFAULTS)

    def __post_init__(self) -> None:
        if self.generator not in GENERATOR_CODE:
            raise BlockError(f"generator {self.generator!r}: one of {' or '.join(GENERATORS)}")

    @property
    def k(self) -> int:
        return (self.point - 1) * self.settings.itn + self.cycle

    @staticmethod
    def cycle_point(k: int, cycles: int = CYCLES) -> tuple[int, int]:
        """The (cycle, velocity point) of block ``k`` at ``cycles`` cycles per point."""
        return (k - 1) % cycles + 1, (k - 1) // cycles + 1

    @property
    def name(self) -> str:
        return block_name(self.coordinate_set, self.k)

    def write(self, directory: Path) -> Path:
        """Write the record as the program would (for the stand-in binary and for tests)."""
        s = self.settings
        path = Path(directory) / self.name
        path.write_bytes(_RECORD.pack(PAYLOAD, self.coordinate_set, self.cycle, self.point,
                                      self.seed, GENERATOR_CODE[self.generator],
                                      s.imp, s.itn, s.inp, s.inum, s.inor, s.temperature,
                                      self.temp1, self.temp2, self.failures, PAYLOAD))
        return path

    @classmethod
    def read(cls, path: Path) -> Block:
        data = Path(path).read_bytes()
        if len(data) != _RECORD.size:
            raise BlockError(f"{path}: {len(data)} bytes, not {_RECORD.size}")
        (head, s, c, p, seed, gen, imp, itn, inp, inum, inor, t, t1, t2, nf,
         tail) = _RECORD.unpack(data)
        if head != PAYLOAD or tail != PAYLOAD:
            raise BlockError(f"{path}: record markers {head}, {tail}; expected {PAYLOAD}")
        names = {code: name for name, code in GENERATOR_CODE.items()}
        if gen not in names:
            raise BlockError(f"{path}: generator code {gen}; expected one of {sorted(names)}")
        try:
            settings = Settings(t, imp, itn, inp, inum, inor)
        except ValueError as e:
            raise BlockError(f"{path}: {e}") from None
        return cls(s, c, p, seed, t1, t2, nf, names[gen], settings)


# --- a block in chunks ----------------------------------------------------------------------
#
# Where a divided run's directory holds CHUNK_MARKER, a file of one integer, its claiming
# workers take each block in chunks of that many trajectories (the last chunk of a block is
# what is left) and write ``chunk-<set>-<k>-<j>.dat`` for each chunk they win: a header record
# (the block file's ten integers and temperature, then the chunk size, the chunk's number, its
# first and last trajectory and the worker), one record of ``1 - cos X`` and ``sin^2 X`` per
# trajectory, and a last record of the chunk's energy-conservation failures and its trajectory
# count. The combining run makes a block's two sums from those values in trajectory order.

CHUNK_MARKER = "block-chunks"
_CHUNK_HEAD = struct.Struct("<i5i5id5ii")
_CHUNK_VALUES = struct.Struct("<i2di")
_CHUNK_TAIL = struct.Struct("<i2ii")
REPEAT = -1.0  # a trajectory's first value when the program's angle was left as it was found


def chunk_size(marker: Path) -> int:
    """The chunk size a marker file holds. Raises BlockError."""
    try:
        m = int(Path(marker).read_text(encoding="ascii").split()[0])
    except (OSError, ValueError, IndexError) as e:
        raise BlockError(f"{marker}: no chunk size ({e})") from None
    if m < 1:
        raise BlockError(f"{marker}: chunk size {m}")
    return m


def chunks_per_block(imp: int, size: int) -> int:
    return -(-imp // min(size, imp))


def chunk_range(imp: int, size: int, j: int) -> tuple[int, int]:
    """The first and last trajectory of chunk ``j`` (from 1) of a block of ``imp``."""
    size = min(size, imp)
    return (j - 1) * size + 1, min(j * size, imp)


def chunk_name(coordinate_set: int, k: int, j: int) -> str:
    return f"chunk-{coordinate_set:03d}-{k:05d}-{j:06d}.dat"


def chunk_claim_name(coordinate_set: int, k: int, j: int) -> str:
    """The claim file of chunk ``j`` of block ``k``, in the run directory."""
    return f"claim-{coordinate_set:03d}-{k:05d}-{j:06d}"


def chunk_of_claim(name: str) -> str:
    """The chunk file a chunk's claim file stands for."""
    return "chunk-" + name[len("claim-"):] + ".dat"


def all_chunk_names(coordinate_sets: int, blocks_per_set: int, imp: int, size: int) -> list[str]:
    """Every chunk file of a chunked run, set by set, block by block."""
    return [chunk_name(s, k, j) for s in range(1, coordinate_sets + 1)
            for k in range(1, blocks_per_set + 1)
            for j in range(1, chunks_per_block(imp, size) + 1)]


@dataclass(frozen=True)
class Chunk:
    coordinate_set: int
    cycle: int
    point: int
    seed: int
    size: int  # the run's chunk size, which the last chunk of a block may fall short of
    number: int  # j, from 1
    values: tuple[tuple[float, float], ...]  # (1 - cos X, sin^2 X) per trajectory
    failures: int
    worker: int = 1
    generator: str = DEFAULT_GENERATOR
    settings: Settings = field(default=DEFAULTS)

    @property
    def k(self) -> int:
        return (self.point - 1) * self.settings.itn + self.cycle

    @property
    def name(self) -> str:
        return chunk_name(self.coordinate_set, self.k, self.number)

    @property
    def first(self) -> int:
        return (self.number - 1) * self.size + 1

    def write(self, directory: Path) -> Path:
        """Write the file as the program would (for the stand-in binary and for tests)."""
        s = self.settings
        n = len(self.values)
        head = _CHUNK_HEAD.size - 8
        data = _CHUNK_HEAD.pack(head, self.coordinate_set, self.cycle, self.point, self.seed,
                                GENERATOR_CODE[self.generator], s.imp, s.itn, s.inp, s.inum,
                                s.inor, s.temperature, self.size, self.number, self.first,
                                self.first + n - 1, self.worker, head)
        data += b"".join(_CHUNK_VALUES.pack(16, a, b, 16) for a, b in self.values)
        data += _CHUNK_TAIL.pack(8, self.failures, n, 8)
        path = Path(directory) / self.name
        path.write_bytes(data)
        return path

    @classmethod
    def read(cls, path: Path) -> Chunk:
        data = Path(path).read_bytes()
        try:
            (head, s, c, p, seed, gen, imp, itn, inp, inum, inor, t, size, j, first, last, w,
             tail) = _CHUNK_HEAD.unpack_from(data)
            n = last - first + 1
            if head != tail or head != _CHUNK_HEAD.size - 8 or n < 1 or len(data) != (
                    _CHUNK_HEAD.size + n * _CHUNK_VALUES.size + _CHUNK_TAIL.size):
                raise BlockError(f"{path}: not a chunk file of {n} trajectories")
            values = tuple(v[1:3] for v in _CHUNK_VALUES.iter_unpack(
                data[_CHUNK_HEAD.size:-_CHUNK_TAIL.size]))
            _, nf, count, _ = _CHUNK_TAIL.unpack_from(data, len(data) - _CHUNK_TAIL.size)
        except struct.error as e:
            raise BlockError(f"{path}: {e}") from None
        names = {code: name for name, code in GENERATOR_CODE.items()}
        if gen not in names or count != n:
            raise BlockError(f"{path}: generator code {gen}, {count} trajectories counted")
        try:
            settings = Settings(t, imp, itn, inp, inum, inor)
        except ValueError as e:
            raise BlockError(f"{path}: {e}") from None
        return cls(s, c, p, seed, size, j, values, nf, w, names[gen], settings)
