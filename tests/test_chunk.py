"""Blocks in chunks through the real binaries: a claimed split run whose workers take each block
in chunks of its trajectories gives the serial output to the byte.

Where the run directory holds ``block-chunks`` a claiming worker claims each block's chunks one
by one, ``../claim-<set>-<k>-<j>``, integrates those it wins and writes for each a file of every
trajectory's ``1 - cos X`` and ``sin^2 X``; the combining run puts those values through the two
accumulation statements of the serial loop in trajectory order, so the block's sums are a whole
block's and the output equals the serial run's on every line but the per-process ones
(``test_split.shared``, with the ``chunks of`` line).

Choline in helium at small settings runs in every session with gfortran: 21 blocks of 100
trajectories on four workers under both generators, at chunk sizes that divide 100 and do not,
at 1 and at one above ``imp``; two coordinate sets; an ion that reaches ``ifail`` across the
chunks of several workers; and the combining run's three refusals and its repeat of a
trajectory whose angle the program left as it found it. Nitrogen is behind its marker.
"""

from __future__ import annotations

import dataclasses
import difflib
import json
import subprocess
import sys
import threading
import zipfile
from collections import Counter
from pathlib import Path

import pytest

import gate
from mobcal.io.block import (
    CHUNK_MARKER,
    REPEAT,
    Block,
    Chunk,
    all_chunk_names,
    chunk_of_claim,
    chunk_range,
    chunks_per_block,
)
from mobcal.io.outfile import OutFile
from mobcal.run import BLOCKS_ZIP, OUTPUT_NAME, Job, run_many, run_one
from mobcal.settings import DEFAULTS
from test_split import diagnostics, failed_count, shared

SMALL = DEFAULTS.replace(itn=3, inp=7, imp=100)  # 21 blocks of 100 trajectories: seconds


def chunk_line(size: int, integrated: int, read: int) -> str:
    return f" chunks of{size:7d} trajectories: integrated{integrated:8d}, read from files{read:8d}"


def chunk_counts(lines: list[str], size: int) -> tuple[int, int]:
    """Chunks integrated and read, summed over the line each coordinate set prints."""
    head = f" chunks of{size:7d} trajectories: integrated"
    rows = [x[len(head):].replace(", read from files", " ").split() for x in lines
            if x.startswith(head)]
    return sum(int(a) for a, _ in rows), sum(int(b) for _, b in rows)


def _diff(a: list[str], b: list[str]) -> str:
    return "\n".join(difflib.unified_diff(a, b, "serial", "chunked", lineterm=""))


def check_chunked(r, serial: OutFile, size: int, sets: int = 1) -> None:
    """What every chunked run must show: the serial lines; every chunk claimed and written
    exactly once by the worker that claimed it, with its trajectories; the record saying so;
    the diagnostics and the failure count conserved."""
    assert r.ok, r.message
    combined = OutFile.read(r.output)
    a, b = shared(serial.lines), shared(combined.lines)
    assert a == b, _diff(a, b)
    assert combined.cross_sections == serial.cross_sections
    job, d = r.job, r.job.run_dir
    s = job.settings
    per_block = chunks_per_block(s.imp, size)
    every = all_chunk_names(sets, s.blocks_per_set, s.imp, size)
    assert len(every) == sets * s.blocks_per_set * per_block
    assert int((d / CHUNK_MARKER).read_text(encoding="ascii")) == size
    assert not any(d.glob("block-*.dat"))
    claims = sorted(p.name for p in d.glob("claim-*"))
    assert [chunk_of_claim(c) for c in claims] == every
    owners = {chunk_of_claim(c): int((d / c).read_text(encoding="ascii")) for c in claims}
    shown = min(size, s.imp)
    assert combined.lines.count(chunk_line(shown, 0, len(every) // sets)) == sets
    assert combined.lines.count(gate.provenance(0, s.blocks_per_set, 0, 0, job.split)) == sets
    written: Counter[str] = Counter()
    seen = diagnostics(combined.lines)
    conserved = Counter(seen)
    for w in range(1, job.split + 1):
        wd = job.worker_dir(w)
        mine = [p.name for p in wd.glob("chunk-*.dat")]
        written.update(mine)
        assert all(owners[n] == w for n in mine), (w, mine[:3])
        assert not any(wd.glob("chunk-*.tmp")) and not any(wd.glob("block-*.dat"))
        worker = OutFile.read(wd / OUTPUT_NAME)
        assert chunk_counts(worker.lines, shown) == (len(mine), 0)
        assert worker.lines.count(gate.provenance(0, 0, s.blocks_per_set, w, job.split)) == sets
        conserved += diagnostics(worker.lines) - seen
    assert written == Counter(every)
    assert conserved == diagnostics(serial.lines)
    chunks = [Chunk.read(p) for p in sorted(d.glob("chunk-*.dat"))]
    assert [c.name for c in chunks] == every
    for c in chunks:
        first, last = chunk_range(s.imp, size, c.number)
        assert (c.first, len(c.values)) == (first, last - first + 1)
        assert c.worker == owners[c.name] and c.size == shown and c.settings == s
        assert all(0 <= a <= 2 and 0 <= b <= 1 for a, b in c.values)
    failed = failed_count(serial) if sets == 1 else int(
        [x for x in serial.lines if x.startswith(" total number of failed trajectories =")][-1]
        .split("=")[1])
    assert sum(c.failures for c in chunks) == failed - len(list(seen.elements()))
    split = json.loads((d / "record.json").read_text(encoding="utf-8"))["split"]
    assert split["chunk"] == {"size": size, "per_block": per_block}
    harvested = {n: int(w) for s_, row in enumerate(split["claims"], 1)
                 for n, w in zip([n for n in every if n.startswith(f"chunk-{s_:03d}-")],
                                 row.split(), strict=True)}
    assert harvested == owners
    assert [e["chunks"] for e in split["workers"]] == [
        len(list(job.worker_dir(w).glob("chunk-*.dat"))) for w in range(1, job.split + 1)]
    assert sum(e["blocks"] for e in split["workers"]) == pytest.approx(
        sets * s.blocks_per_set, abs=0.01 * job.split)


def _pair(tmp_path, generator: str, settings, W: int, size: int, launcher, gas: str = "he",
          inp=gate.CHOLINE):
    jobs = [Job(inp, gas, 5013489, tmp_path, name="serial", generator=generator,
                settings=settings),
            Job(inp, gas, 5013489, tmp_path, name="chunked", generator=generator,
                settings=settings, split=W, dealing="claimed", scratch="keep", chunk=size)]
    serial, chunked = run_many(jobs, workers=2, launcher=launcher).results
    assert serial.ok, serial.message
    return OutFile.read(serial.output), chunked


@pytest.mark.parametrize("generator", ["ranlux", "philox"])
@pytest.mark.parametrize("size", [25, 30, 1, 100, 250])
def test_a_chunked_run_reproduces_the_serial_run(pool, tmp_path, generator, size):
    # 25 divides imp; 30 leaves a last chunk of 10; 1 is a file per trajectory; 100 and 250 are
    # one chunk per block, the second printed and named as the program bounds it
    serial, r = _pair(tmp_path, generator, SMALL, 4, size, pool.launcher)
    check_chunked(r, serial, size)


@pytest.mark.parametrize("generator", ["ranlux", "philox"])
def test_a_chunked_run_of_two_coordinate_sets(pool, tmp_path, generator):
    lines = gate.CHOLINE.read_text(encoding="latin-1").splitlines()
    atoms = lines[6:6 + int(lines[2])]
    two = tmp_path / "two.mfj"
    two.write_text("\n".join([lines[0], "2", *lines[2:6], *atoms, "", *atoms]) + "\n",
                   encoding="latin-1", newline="\n")
    serial, r = _pair(tmp_path, generator, SMALL, 3, 40, pool.launcher, inp=two)
    check_chunked(r, serial, 40, sets=2)
    assert len(r.conformers) == 2


def test_more_workers_than_blocks_have_chunks_for(pool, tmp_path):
    # 6 blocks of 50 in chunks of 10 on six workers: every worker finds chunks to take
    s = DEFAULTS.replace(itn=2, inp=3, imp=50)
    serial, r = _pair(tmp_path, "philox", s, 6, 10, pool.launcher)
    check_chunked(r, serial, 10)


def test_whole_blocks_without_the_marker(pool, tmp_path):
    # chunk=0: no marker, no chunk file, the program's lines of a run of whole blocks
    serial, r = _pair(tmp_path, "philox", SMALL, 4, 0, pool.launcher)
    assert r.ok, r.message
    d = r.job.run_dir
    assert not (d / CHUNK_MARKER).exists() and not any(d.glob("chunk-*"))
    assert len(list(d.glob("block-*.dat"))) == 21
    combined = OutFile.read(r.output)
    assert shared(combined.lines) == shared(serial.lines)
    assert not any(x.startswith(" chunks of") for x in combined.lines)
    split = json.loads((d / "record.json").read_text(encoding="utf-8"))["split"]
    assert split["chunk"] is None and len(split["claims"][0].split()) == 21


def test_the_static_dealing_takes_whole_blocks(pool, tmp_path):
    # the driver asks for chunks under the claimed dealing only
    job = Job(gate.CHOLINE, "he", 5013489, tmp_path, name="static", settings=SMALL, split=2,
              dealing="static", scratch="keep", chunk=25)
    r = run_one(job, pool.launcher)
    assert r.ok, r.message
    assert not (job.run_dir / CHUNK_MARKER).exists()
    assert len(list(job.run_dir.glob("block-*.dat"))) == 21


IN_TURN = Path(__file__).resolve().parent / "in_turn.py"
WATER = ("H2O+\n1\n3\nang\ncalc\n1.0000\n 0.0000  0.0000  0.1173 16 0.0\n"
         " 0.0000  0.7572 -0.4692  1 0.5\n 0.0000 -0.7572 -0.4692  1 0.5\n")


def test_the_failure_cap_is_reached_across_the_chunks_of_several_workers(pool, tmp_path):
    # Water fails energy conservation on about one trajectory in a hundred. 14,400 of them on
    # four workers, in whole blocks and in chunks of 10: no worker reaches the hundredth
    # failure, the combining run's sum does, and the two runs stop at the same block with the
    # same count. A worker that took most of the run would reach the hundredth failure itself
    # and the combining run would never start, so each worker is held to every fourth block or
    # chunk (in_turn.py) whatever the speed of the others.
    water = tmp_path / "water.mfj"
    water.write_text(WATER, encoding="latin-1", newline="\n")
    s = DEFAULTS.replace(itn=3, imp=120)
    sizes = {"whole": 0, "chunked": 10}
    jobs = [Job(water, "he", 5013489, tmp_path, name=name, settings=s, split=4,
                dealing="claimed", scratch="keep", chunk=size) for name, size in sizes.items()]
    jobs.append(Job(water, "he", 5013489, tmp_path, name="serial", settings=s))

    def in_turn(job: Job) -> list[str]:
        per_block = chunks_per_block(s.imp, sizes[job.name]) if sizes.get(job.name) else 0
        return [sys.executable, str(IN_TURN), "1", str(s.blocks_per_set), str(per_block),
                *pool.launcher(job)]

    whole, chunked, serial = run_many(jobs, workers=3, launcher=in_turn).results
    assert not serial.ok and not whole.ok and not chunked.ok
    assert serial.returncode == 1 and whole.returncode == 1 and chunked.returncode == 1
    reached = "number of failed trajectories reached ifail:"
    failures = {}
    for r, unit in ((whole, Block), (chunked, Chunk)):
        glob = f"{unit.__name__.lower()}-*.dat"
        per_worker = []
        for w in range(1, 5):
            wd = r.job.worker_dir(w)
            files = sorted(wd.glob(glob))
            assert len(files) == len(list(r.job.run_dir.glob(glob))) // 4  # its share, no more
            assert not OutFile.read(wd / OUTPUT_NAME).last_line.startswith(reached)
            per_worker.append(sum(unit.read(p).failures for p in files))
        assert max(per_worker) < 100 <= sum(per_worker), per_worker
        failures[r.job.name] = sum(per_worker)
    assert failures["whole"] == failures["chunked"]
    last = [OutFile.read(r.job.run_dir / OUTPUT_NAME).last_line for r in (whole, chunked)]
    assert last[0].startswith(reached), last
    assert last[0] == last[1]
    assert len(list(whole.job.run_dir.glob("block-*.dat"))) == 120
    assert len(list(chunked.job.run_dir.glob("chunk-*.dat"))) == 120 * 12


def _combine_again(r, pool) -> tuple[int, OutFile]:
    d = r.job.run_dir
    (d / OUTPUT_NAME).unlink()
    proc = subprocess.run(pool.launcher(r.job), cwd=d, stdout=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, timeout=300)
    return proc.returncode, OutFile.read(d / OUTPUT_NAME)


def test_the_combining_run_refuses_a_chunk_it_cannot_take(pool, tmp_path):
    serial, r = _pair(tmp_path, "philox", SMALL, 3, 30, pool.launcher)
    check_chunked(r, serial, 30)
    d = r.job.run_dir
    first = (d / OUTPUT_NAME).read_bytes()
    rc, out = _combine_again(r, pool)
    assert rc == 0 and (d / OUTPUT_NAME).read_bytes() == first  # the repeat is the same file

    name = "chunk-001-00002-000003.dat"
    whole = (d / name).read_bytes()
    # a trajectory short
    (d / name).write_bytes(whole[:-40])
    rc, out = _combine_again(r, pool)
    assert rc == 1 and out.last_line == f"file {name} cannot be read as a chunk file"
    # another seed's
    c = Chunk.read(d / "chunk-001-00002-000002.dat")
    (d / name).write_bytes(whole)
    dataclasses.replace(c, number=3, seed=7).write(d)
    rc, out = _combine_again(r, pool)
    assert rc == 1 and out.last_line == (
        f"file {name} is not this chunk: set   1 cycle  2 point  1 seed         7 generator 2 "
        "imp    100 itn   3 inp   7 inum  250000 inor  30 t 3.0100E+02 size     30 chunk      3 "
        "from     61 to     90")
    # the second chunk under the third's name
    (d / name).write_bytes((d / "chunk-001-00002-000002.dat").read_bytes())
    rc, out = _combine_again(r, pool)
    assert rc == 1 and " is not this chunk: " in out.last_line and "from     31 to     60" in (
        out.last_line)
    # none
    (d / name).unlink()
    rc, out = _combine_again(r, pool)
    assert rc == 1 and out.last_line == f"combining run: no file {name} for this chunk"
    assert not out.ok
    # and a marker that holds no size
    (d / name).write_bytes(whole)
    (d / CHUNK_MARKER).write_text("many\n", encoding="ascii")
    rc, out = _combine_again(r, pool)
    assert rc == 1 and out.last_line == "the file block-chunks does not hold a chunk size"


@pytest.mark.parametrize("freed", [True, False])
def test_a_chunk_file_that_cannot_be_named_is_tried_again_and_then_stops_the_worker(
        pool, tmp_path, freed):
    """A worker whose finished chunk file cannot take its name tries again, so that a file
    another program holds for a moment costs seconds, and otherwise stops with status 1 and says
    which file. A folder of that name stands for the hold."""
    _, r = _pair(tmp_path, "philox", SMALL, 2, 30, pool.launcher)
    assert r.ok, r.message
    wd, name = r.job.worker_dir(1), "chunk-001-00002-000003.dat"
    want = (r.job.run_dir / name).read_bytes()
    for w in (1, 2):
        (r.job.worker_dir(w) / name).unlink(missing_ok=True)
    (r.job.run_dir / "claim-001-00002-000003").unlink()  # the one chunk left to claim
    (wd / OUTPUT_NAME).unlink()
    (wd / name).mkdir()
    if freed:
        threading.Timer(2.5, (wd / name).rmdir).start()
    proc = subprocess.run(pool.launcher(r.job), cwd=wd, stdout=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, timeout=300)
    out = OutFile.read(wd / OUTPUT_NAME)
    if freed:
        assert proc.returncode == 0, out.last_line
        assert Chunk.read(wd / name).values == Chunk.read(r.job.run_dir / name).values
        assert len((wd / name).read_bytes()) == len(want)
    else:
        assert proc.returncode == 1
        assert out.last_line == f"cannot rename {name[:-4]}.tmp to {name}"


@pytest.mark.parametrize("search", ["shared", "own"])
def test_the_archive_of_a_chunked_run_lets_it_be_combined_again(pool, tmp_path, search):
    # blocks.zip holds the size with the chunks, and the search where the processes shared it
    job = Job(gate.CHOLINE, "he", 5013489, tmp_path, settings=SMALL, split=4, scratch="zip",
              chunk=30, search=search)
    r = run_one(job, pool.launcher)
    assert r.ok, r.message
    d = job.run_dir
    left = {p.name for p in d.iterdir()}
    assert not any(n.startswith(("w0", "claim-", "chunk-", "block-", "b2max-")) for n in left)
    with zipfile.ZipFile(d / BLOCKS_ZIP) as z:
        z.extractall(d)
    assert (d / CHUNK_MARKER).is_file()
    steps = {p.name for p in d.glob("b2max-*")}
    assert bool(steps) == (search == "shared")
    first = r.output.read_bytes()
    rc, out = _combine_again(r, pool)
    assert rc == 0 and out.ok and r.output.read_bytes() == first
    assert {p.name for p in d.glob("b2max-*")} == steps  # read, none made again


def test_a_trajectory_marked_to_repeat_takes_the_values_of_the_one_before(pool, tmp_path):
    # The program writes -1 for a trajectory whose angle it left as it found it, and the
    # combining run then uses the trajectory before, across a chunk's start as well. So a
    # file with the mark where a trajectory's values were copied from the one before gives the
    # output of the file with the copy.
    serial, r = _pair(tmp_path, "philox", SMALL, 3, 30, pool.launcher)
    assert r.ok, r.message
    d = r.job.run_dir
    untouched = (d / OUTPUT_NAME).read_bytes()
    a = Chunk.read(d / "chunk-001-00005-000002.dat")
    b = Chunk.read(d / "chunk-001-00005-000003.dat")
    va, vb = list(a.values), list(b.values)
    va[7] = va[6]
    vb[0] = va[-1]
    outputs = []
    for mark in (False, True):
        if mark:
            va[7] = vb[0] = (REPEAT, 0.0)
        dataclasses.replace(a, values=tuple(va)).write(d)
        dataclasses.replace(b, values=tuple(vb)).write(d)
        rc, out = _combine_again(r, pool)
        assert rc == 0 and out.ok
        outputs.append((d / OUTPUT_NAME).read_bytes())
    assert outputs[0] == outputs[1] != untouched


@pytest.mark.nitrogen
@pytest.mark.parametrize("choline", ["n2"])  # asks the pool for the nitrogen program
@pytest.mark.parametrize("generator", ["ranlux", "philox"])
def test_a_chunked_nitrogen_run_reproduces_the_serial_run(pool, tmp_path, generator, choline):
    s = DEFAULTS.replace(itn=2, inp=5, imp=60)
    serial, r = _pair(tmp_path, generator, s, 4, 25, pool.launcher, gas="n2")
    check_chunked(r, serial, 25)
