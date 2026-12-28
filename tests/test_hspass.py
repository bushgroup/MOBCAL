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
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import gate
from mobcal import fortran
from mobcal.io.outfile import OutFile
from mobcal.parameters import exp6
from mobcal.run import OUTPUT_NAME, PASS_MARKER, Job, passes_once, run_many, run_one
from mobcal.settings import DEFAULTS
from test_b2max_divided import _by_hand, _stage, prologue, with_the_pass_left
from test_split import failed_count, shared

SMALL = DEFAULTS.replace(itn=2, inp=10, imp=50, inum=1000)
SEED = 5013489
MARKER = (PASS_MARKER, b"")
LEFT = " projection and hard-sphere pass (MOBIL4) left to another process"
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
    guard = ("      ihs=0\n      if(iwtot.gt.0.and.ipot.ne.2) call hsask(ihs)\n"
             "      if(ihs.eq.1) call hsdiv(t,ehsc,ehsm,pac,pam,imm)\n"
             "      if(ipot.ne.2.and.ihs.eq.0) call mobil4(t,inum,inor,ehsc(iic),\n"
             "     ?ehsm(iic),pac(iic),pam(iic),imm)\n      call mobil2(")
    assert source.count(guard) == 1 and source.count("ihs") == 4
    assert source.count("call hsdiv") == source.count("call hsask") == 1
