"""In a divided helium run the projection and hard-sphere pass is made once per coordinate set.

MOBIL4 (PA and EHS) comes before the trajectories and draws five random numbers for each of its
own, so every process of a divided run made the whole pass to reach the stream where MOBIL2
starts, and the combining run made it once more. Where the run directory holds
``hspass-shared`` one worker makes it, having created ``hspass-<set>.clm`` first, and leaves its
result in ``hspass-<set>.dat``; the others print one line and skip the draws, and the combining
run prints from the result what MOBIL4 printed (``fortran/mobcal_hspass.inc``).

Here, on choline, with no tolerance anywhere: the combining run's output against the serial run's
under both generators and both dealings, at 3 and 12 processes, with two coordinate sets, and
with the b2max search shared and the blocks in chunks; a worker that stopped holding the pass, a
result of another calculation and a result cut short, in each of which the combining run makes
the pass itself; and an exp-6 table and nitrogen, which have no pass.

Where the directory holds ``hspass-none`` (``Job.tm_only``) no process makes the pass, a serial run
included, and the output is the output with the pass but for the pass: ``without_the_pass`` takes
it out of the one, and what is left is the other, line for line.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import gate
from mobcal import fortran
from mobcal.io.outfile import OutFile
from mobcal.parameters import exp6, tables
from mobcal.run import (
    OUTPUT_NAME,
    PASS_MARKER,
    PASS_NONE,
    Job,
    _prepare,
    passes_once,
    run_many,
    run_one,
    stage,
)
from mobcal.settings import DEFAULTS
from test_b2max_divided import _by_hand, _stage, prologue, with_the_pass_left
from test_split import failed_count, shared

SMALL = DEFAULTS.replace(itn=2, inp=10, imp=50, inum=1000)
SEED = 5013489
MARKER = (PASS_MARKER, b"")
LEFT = " projection and hard-sphere pass (MOBIL4) left to another process"
NOT_MADE = " projection and hard-sphere pass (MOBIL4) not made"
RESULT = "hspass-001.dat"


def text(p: Path) -> bytes:
    return p.read_bytes().replace(b"\r", b"")


def two_sets(path: Path) -> Path:
    """Choline twice, the second time stretched along x, so that no number of set 2 is set 1's."""
    lines = gate.CHOLINE.read_text(encoding="latin-1").splitlines()
    atoms = [s.split() for s in lines[6:6 + int(lines[2])]]
    second = [" ".join([f"{1.1 * float(f[0]):.5f}", *f[1:]]) for f in atoms]
    path.write_text("\n".join([lines[0], "2", *lines[2:6], *lines[6:6 + len(atoms)], "",
                               *second]) + "\n", encoding="latin-1", newline="\n")
    return path


def pair(tmp_path, launcher, input_=gate.CHOLINE, **kw):
    jobs = [Job(input_, "he", SEED, tmp_path, name="serial", settings=SMALL,
                generator=kw.get("generator", "philox")),
            Job(input_, "he", SEED, tmp_path, name="divided", settings=SMALL, scratch="keep",
                **kw)]
    serial, divided = run_many(jobs, workers=2, launcher=launcher).results
    assert serial.ok, serial.message
    assert not list(serial.job.run_dir.glob("hspass-*"))
    return OutFile.read(serial.output), divided


def check(serial: OutFile, r, W: int, sets: int = 1) -> list[int]:
    """The combining run is the serial run on every shared line, its projection section among
    them, and each set's pass was made by one worker, which the record names."""
    assert r.ok, r.message
    combined = OutFile.read(r.output)
    assert shared(combined.lines) == shared(serial.lines)
    assert prologue(combined.lines) == prologue(serial.lines)
    assert combined.cross_sections == serial.cross_sections
    assert {"PA", "EHS", "TM"} <= set(combined.cross_sections)
    if sets == 1:
        assert failed_count(combined) == failed_count(serial)
    d = r.job.run_dir
    assert {p.name for p in d.glob("hspass-*")} == {
        PASS_MARKER, *(f"hspass-{s:03d}.{e}" for s in range(1, sets + 1) for e in ("clm", "dat"))}
    made = json.loads((d / "record.json").read_text(encoding="utf-8"))["split"]["projection"]
    assert len(made) == sets and set(made) <= set(range(1, W + 1))
    outs = {w: OutFile.read(r.job.worker_dir(w) / OUTPUT_NAME).lines for w in range(1, W + 1)}
    for w, lines in outs.items():
        assert lines.count(LEFT) == sets - made.count(w), w
    assert LEFT not in combined.lines
    return made


@pytest.mark.parametrize("W", [3, 12])
@pytest.mark.parametrize("dealing", ["claimed", "static"])
@pytest.mark.parametrize("generator", ["philox", "ranlux"])
def test_a_divided_run_makes_the_pass_once(pool, tmp_path, generator, dealing, W):
    serial, r = pair(tmp_path, pool.launcher, generator=generator, dealing=dealing, split=W)
    (maker,) = check(serial, r, W)
    for w in range(1, W + 1):
        worker = OutFile.read(r.job.worker_dir(w) / OUTPUT_NAME)
        want = prologue(serial.lines)
        assert prologue(worker.lines) == (want if w == maker else with_the_pass_left(want)), w


@pytest.mark.parametrize("dealing", ["claimed", "static"])
@pytest.mark.parametrize("generator", ["philox", "ranlux"])
def test_two_coordinate_sets(pool, tmp_path, generator, dealing):
    # set 2's pass follows set 1's trajectories on the stream
    serial, r = pair(tmp_path, pool.launcher, two_sets(tmp_path / "two.mfj"),
                     generator=generator, dealing=dealing, split=4)
    check(serial, r, 4, sets=2)
    a, b = r.conformers
    assert a["PA"] != b["PA"] and a["EHS"] != b["EHS"]
    # a worker prints no table with a set it did not make: no 1/0 in it
    for w in range(1, 5):
        assert "Infinity" not in OutFile.read(r.job.worker_dir(w) / OUTPUT_NAME).text


@pytest.mark.parametrize("generator", ["philox", "ranlux"])
def test_with_the_search_shared_and_the_blocks_in_chunks(pool, tmp_path, generator):
    serial, r = pair(tmp_path, pool.launcher, generator=generator, split=4, search="shared",
                     chunk=20)
    check(serial, r, 4)


def test_each_process_makes_its_own_where_told_to(pool, tmp_path):
    jobs = [Job(gate.CHOLINE, "he", SEED, tmp_path, name=how, settings=SMALL, split=3,
                scratch="keep", projection=how) for how in ("own", "once")]
    own, once = run_many(jobs, workers=2, launcher=pool.launcher).results
    assert own.ok and once.ok, (own.message, once.message)
    assert text(own.output) == text(once.output)
    assert not list(own.job.run_dir.glob("hspass-*"))
    record = json.loads((own.job.run_dir / "record.json").read_text(encoding="utf-8"))
    assert record["split"]["projection"] == "own"
    for w in (1, 2, 3):
        assert LEFT not in OutFile.read(own.job.worker_dir(w) / OUTPUT_NAME).lines
    with pytest.raises(ValueError, match="projection must be one of"):
        Job(gate.CHOLINE, "he", SEED, tmp_path, split=3, projection="twice")


@pytest.fixture(scope="module")
def by_hand(pool, tmp_path_factory):
    """Choline serial, and divided by hand among three processes with the pass made once: the
    serial output and the divided run's directory."""
    d = tmp_path_factory.mktemp("pass-by-hand")
    _stage(d / "serial", gate.CHOLINE, None)
    subprocess.run([str(pool.binaries["he"])], cwd=d / "serial", check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=600)
    codes, rc = _by_hand(pool.binaries["he"], d / "run", gate.CHOLINE, 3, [MARKER], share=False)
    assert codes == [0, 0, 0] and rc == 0
    assert (d / "run" / RESULT).is_file()
    return OutFile.read(d / "serial" / OUTPUT_NAME), d / "run"


def test_a_worker_that_stopped_holding_the_pass(pool, tmp_path, by_hand):
    # its claim stands and no worker makes the pass: the combining run does
    serial, run = by_hand
    d = tmp_path / "run"
    codes, rc = _by_hand(pool.binaries["he"], d, gate.CHOLINE, 3,
                         [MARKER, ("hspass-001.clm", b"    2\n"), ("hspass-001.tmp", b"half")],
                         share=False)
    assert codes == [0, 0, 0] and rc == 0
    assert not (d / RESULT).exists()
    for w in (1, 2, 3):
        assert LEFT in OutFile.read(d / f"w{w:02d}" / OUTPUT_NAME).lines
    assert text(d / OUTPUT_NAME) == text(run / OUTPUT_NAME)
    assert prologue(OutFile.read(d / OUTPUT_NAME).lines) == prologue(serial.lines)


# where the header of a result file holds what: 4 bytes of length, eight-byte reals after six
# integers (set, atoms, seed, generator, inum, inor); t, mconst, and the four sums over the atoms
FIELDS = {"set": 4, "atoms": 8, "seed": 12, "generator": 16, "inum": 20, "inor": 24, "t": 28,
          "mconst": 36, "x": 44, "y": 52, "z": 60, "radii": 68}


@pytest.mark.parametrize("field", [*FIELDS, "cut short"])
def test_a_result_that_is_not_this_calculations(pool, tmp_path, by_hand, field):
    # A result that differs in any one thing it was made from, by its last bit, or that ends
    # early, is neither read nor replaced, and the combining run makes the pass itself.
    _, run = by_hand
    raw = bytearray((run / RESULT).read_bytes())
    # wrong cross sections in it, so that reading it would show
    start = 4 + 24 + 48 + 4 + 4 + 4 + 4  # the header record, the next length, imm
    raw[start + 6] ^= 1
    if field == "cut short":
        raw = raw[:-40]
    else:
        raw[FIELDS[field]] ^= 1
    d = tmp_path / "run"
    codes, rc = _by_hand(pool.binaries["he"], d, gate.CHOLINE, 2, [MARKER, (RESULT, bytes(raw))],
                         share=False)
    assert codes == [0, 0] and rc == 0
    assert (d / RESULT).read_bytes() == bytes(raw) and not (d / "hspass-001.tmp").exists()
    want = (run / OUTPUT_NAME).read_text(encoding="latin-1").replace("of  3)", "of  2)")
    assert (d / OUTPUT_NAME).read_text(encoding="latin-1") == want


def test_the_combining_run_reads_the_result(pool, tmp_path, by_hand):
    # the same planted change of a cross section with a header that is right does show, so the
    # test above and the equality tests are of a result that is read
    _, run = by_hand
    raw = bytearray((run / RESULT).read_bytes())
    raw[4 + 24 + 48 + 4 + 4 + 4 + 4 + 6] ^= 1
    d = tmp_path / "run"
    codes, rc = _by_hand(pool.binaries["he"], d, gate.CHOLINE, 2, [MARKER, (RESULT, bytes(raw))],
                         share=False)
    assert codes == [0, 0] and rc == 0
    a, b = OutFile.read(d / OUTPUT_NAME), OutFile.read(run / OUTPUT_NAME)
    assert a.cross_sections["PA"] != b.cross_sections["PA"]
    assert a.cross_sections["TM"] == b.cross_sections["TM"]


def test_an_exp6_table_has_no_pass(pool, tmp_path):
    job = Job(gate.CHOLINE_2018, "he", SEED, tmp_path, split=2, settings=SMALL,
              parameters=exp6.shipped_path("he"), scratch="keep")
    assert not passes_once(job)
    r = run_one(job, pool.launcher)
    assert r.ok, r.message
    record = json.loads((job.run_dir / "record.json").read_text(encoding="utf-8"))
    assert record["split"]["projection"] is None and not list(job.run_dir.glob("hspass-*"))


def test_nitrogen_has_no_pass(tmp_path):
    assert not passes_once(Job(gate.CHOLINE, "n2", SEED, tmp_path, split=2))
    assert not passes_once(Job(gate.CHOLINE, "he", SEED, tmp_path))  # nor is a serial run told
    source = (fortran.FORTRAN_DIR / fortran.SOURCE["n2"]).read_text(encoding="latin-1")
    assert "hspass" not in source and "hsask" not in source


def test_a_serial_run_does_not_reach_the_shared_pass():
    source = (fortran.FORTRAN_DIR / fortran.SOURCE["he"]).read_text(encoding="latin-1")
    guard = ("      ihs=0\n      if(ipot.ne.2) call hsask(ihs)\n"
             "      if(ihs.gt.0) call hsdiv(ihs,t,ehsc,ehsm,pac,pam,imm)\n"
             "      if(ipot.ne.2.and.ihs.eq.0) call mobil4(t,inum,inor,ehsc(iic),\n"
             "     ?ehsm(iic),pac(iic),pam(iic),imm)\n      call mobil2(")
    assert source.count(guard) == 1 and source.count("ihs") == 5
    assert source.count("call hsdiv") == source.count("call hsask") == 1
    # without hspass-none a run with no fourth record leaves HSASK with ihs = 0
    include = (fortran.FORTRAN_DIR / "mobcal_hspass.inc").read_text(encoding="latin-1")
    assert include.count("      ihs=0\n      if(iwtot.eq.0) return\n") == 1


# --- no process makes the pass ------------------------------------------------------------

HS = " mobility calculation by MOBIL4 (HS scattering)"


def without_the_pass(lines: list[str]) -> list[str]:
    """An output with its pass taken out: the section of each coordinate set, from MOBIL4's
    header (a later set prints none, and opens with its PA mobility) to the EHS cross section,
    replaced by the line a process prints that does not make the pass; and the block of the
    SUMMARY, from the blank line above its header to the one above MOBIL2's."""
    end = lines.index(" SUMMARY")
    out, i = [], 0
    while i < end:
        if lines[i] == HS or lines[i].startswith(" average PA mobility ="):
            while not lines[i].startswith(" average EHS cross section ="):
                i += 1
            while out[-1] == "":
                out.pop()
            out += ["", "", NOT_MADE]
        else:
            out.append(lines[i])
        i += 1
    block = lines.index(HS, end) - 1
    after = lines.index(" mobility calculation by MOBIL2 (trajectory method)", end) - 1
    return [*out, *lines[end:block], *lines[after:]]


@pytest.mark.parametrize("table", ["2012", "2000"])
@pytest.mark.parametrize("sets", [1, 2])
@pytest.mark.parametrize("generator", ["philox", "ranlux"])
def test_tm_only_is_the_run_with_the_pass_but_for_the_pass(pool, tmp_path, generator, sets,
                                                          table):
    ion = gate.CHOLINE if sets == 1 else two_sets(tmp_path / "two.mfj")
    kw = dict(settings=SMALL, generator=generator, parameters=tables.path_for(table, "he"))
    jobs = [Job(ion, "he", SEED, tmp_path, name="with", **kw),
            Job(ion, "he", SEED, tmp_path, name="serial", tm_only=True, **kw),
            *(Job(ion, "he", SEED, tmp_path, name=dealing, tm_only=True, split=3, dealing=dealing,
                  scratch="keep", **kw) for dealing in ("claimed", "static"))]
    full, serial, *divided = run_many(jobs, workers=4, launcher=pool.launcher).results
    for r in (full, serial, *divided):
        assert r.ok, r.message
    alone = OutFile.read(serial.output)
    assert alone.lines == without_the_pass(OutFile.read(full.output).lines)
    assert alone.lines.count(NOT_MADE) == sets
    assert "Infinity" not in alone.text and "NaN" not in alone.text
    assert set(full.cross_sections) == {"PA", "EHS", "TM"}
    assert serial.cross_sections == {"TM": full.cross_sections["TM"]}
    assert serial.conformers == [{"TM": c["TM"]} for c in full.conformers]
    for r in divided:
        o, d = OutFile.read(r.output), r.job.run_dir
        assert shared(o.lines) == shared(alone.lines)
        assert r.conformers == serial.conformers
        assert {p.name for p in d.glob("hspass-*")} == {PASS_NONE}  # nothing claimed or left
        record = json.loads((d / "record.json").read_text(encoding="utf-8"))
        assert record["split"]["projection"] == record["projection_pass"] == "skipped"
        for w in (1, 2, 3):
            worker = OutFile.read(r.job.worker_dir(w) / OUTPUT_NAME)
            assert worker.lines.count(NOT_MADE) == sets and LEFT not in worker.lines
            assert HS not in worker.lines and "Infinity" not in worker.text


def test_hspass_none_goes_before_hspass_shared(pool, tmp_path):
    d = tmp_path / "run"
    codes, rc = _by_hand(pool.binaries["he"], d, gate.CHOLINE, 2, [MARKER, (PASS_NONE, b"")],
                         share=False)
    assert codes == [0, 0] and rc == 0
    assert {p.name for p in d.glob("hspass-*")} == {PASS_MARKER, PASS_NONE}
    o = OutFile.read(d / OUTPUT_NAME)
    assert NOT_MADE in o.lines and set(o.cross_sections) == {"TM"}


def test_tm_only_changes_nothing_under_an_exp6_table(pool, tmp_path):
    # the driver writes no hspass-none, and the program does not look for one put there by hand
    a, b = run_many([Job(gate.CHOLINE_2018, "he", SEED, tmp_path, name=f"tm_only-{on}",
                         settings=SMALL, parameters=exp6.shipped_path("he"), tm_only=on)
                     for on in (False, True)], workers=2, launcher=pool.launcher).results
    assert a.ok and b.ok, (a.message, b.message)
    assert text(a.output) == text(b.output)
    assert not list(b.job.run_dir.glob("hspass-*"))
    record = json.loads((b.job.run_dir / "record.json").read_text(encoding="utf-8"))
    assert record["tm_only"] is True and record["projection_pass"] == "none"
    d = tmp_path / "by-hand"
    shutil.copytree(b.job.run_dir, d)
    (d / OUTPUT_NAME).unlink()
    (d / PASS_NONE).write_bytes(b"")
    subprocess.run([str(pool.binaries["he"])], cwd=d, check=True, timeout=600,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    assert text(d / OUTPUT_NAME) == text(a.output)


def test_tm_only_changes_nothing_in_nitrogen(tmp_path):
    # the files the program reads are the same, and it has no pass (test_nitrogen_has_no_pass)
    staged = []
    for on in (False, True):
        job = Job(gate.CHOLINE, "n2", SEED, tmp_path / str(on), tm_only=on)
        table = job.table()
        _prepare(job, job.run_dir, None, table, stage(job.input, table))
        staged.append({p.name: p.read_bytes() for p in job.run_dir.iterdir()})
    assert staged[0] == staged[1] and len(staged[0]) == 4
