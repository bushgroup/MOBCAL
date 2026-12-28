"""In a divided run the b2max search is made once, its processes sharing the steps.

MOBIL2 finds b2max at each velocity point by one trajectory per step of b², and a serial run
makes those trajectories itself. A trajectory of the search draws no random number and depends
on the velocity and the impact parameter alone, so the processes of a divided run keep each one
in a file of the run directory, ``b2max-<set>-<point>-u<step>.dat`` for a step of ro² and
``-t<k>.dat`` for the k-th tenth after them (``fortran/mobcal_b2max.inc``). A process claims a
step by creating the file under ``.tmp``, evaluates it with ``gsang`` silent, and renames it; a
process that finds a step claimed evaluates one further on, and the loop of 2012 then runs in
every process over what the files hold, printing and counting for each step it reads what
``gsang`` would have. So every process prints the serial run's lines down to the Monte Carlo,
and the combining run prints the serial output.

Here, in helium on choline: the output of a divided run against the serial one, down to the
Monte Carlo line for line with the diagnostics of the search included, under both dealings and
both generators; choline with every charge times 37, whose search fails energy conservation
some twenty times, so that what a step read from a file prints and counts is held to the serial
run; a process that stopped holding a step, which costs the others one evaluation of it and
nothing else; step files left by another ion, which are neither read nor replaced; and the
combining run with no step file at all, which makes the search itself. Nitrogen, where a
trajectory of the search can be lost, is behind the ``nitrogen`` marker.
"""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

import gate
from mobcal import fortran, parameters
from mobcal.io.infile import InFile
from mobcal.io.outfile import OutFile
from mobcal.run import OUTPUT_NAME, SEARCH_MARKER, Job, run_many, shares_search
from mobcal.settings import DEFAULTS
from test_split import diagnostics, failed_count, shared

STEP = struct.Struct("<i5i7d3ii")
"""One step as the program writes it, an unformatted record between its two length markers:
the set, the kind (1 a step of ro², 2 a tenth), the velocity point, the index, the atom count;
v, b and the well depth along x, y and z; the angle and the energy ratio; whether the
trajectory was lost, whether it failed energy conservation, and the process that evaluated it."""
MONTE_CARLO = " number of complete cycles (itn) ="
SMALL = DEFAULTS.replace(itn=2, inp=10, imp=50, inum=1000)
SEED = 5013489
STEPS = "b2max-[0-9]*"  # the files of the steps, and not the one that says they are shared


def steps(d: Path) -> dict[str, tuple]:
    out = {}
    for p in sorted(d.glob(STEPS + ".dat")):
        raw = p.read_bytes()
        assert len(raw) == STEP.size, p.name
        f = STEP.unpack(raw)
        assert f[0] == f[-1] == STEP.size - 8, p.name
        out[p.name] = f[1:-1]
    return out


def prologue(lines: list[str]) -> list[str]:
    """An output down to the Monte Carlo: the projection and hard-sphere pass, the orientation,
    the velocity grid and the b2max search with every line its trajectories print."""
    return lines[:next(i for i, s in enumerate(lines) if s.startswith(MONTE_CARLO))]


def with_the_pass_left(lines: list[str]) -> list[str]:
    """The prologue of one coordinate set with its projection and hard-sphere section as a worker
    prints it that left the pass to another process: one line."""
    i = lines.index(" mobility calculation by MOBIL4 (HS scattering)")
    j = next(k for k in range(i, len(lines)) if lines[k].startswith(" average EHS cross section"))
    return [*lines[:i], " projection and hard-sphere pass (MOBIL4) left to another process",
            *lines[j + 1:]]


def scaled_choline(path: Path, z: int) -> Path:
    """``fortran/Choline.mfj`` with every charge multiplied by ``z``."""
    lines = gate.CHOLINE.read_text(encoding="latin-1").splitlines()
    rows = [f" {f[0]} {f[1]} {f[2]} {f[3]} {float(f[4]) * z:.8f}"
            for f in (s.split() for s in lines[6:]) if f]
    path.write_text("\n".join([f"Choline x{z}", *lines[1:6], *rows]) + "\n",
                    encoding="latin-1", newline="\n")
    return path


def check_divided(serial: OutFile, r, W: int) -> dict[str, tuple]:
    """What every divided run must show: the serial lines, the serial prologue in the combining
    run and in every worker, no step left half written, and no step made by the combining run."""
    assert r.ok, r.message
    combined = OutFile.read(r.output)
    assert shared(combined.lines) == shared(serial.lines)
    assert combined.cross_sections == serial.cross_sections
    assert failed_count(combined) == failed_count(serial)
    d = r.job.run_dir
    assert prologue(combined.lines) == prologue(serial.lines)
    # the projection and hard-sphere pass is made by one worker, which the record names
    made = json.loads((d / "record.json").read_text(encoding="utf-8"))["split"]["projection"]
    for w in range(1, W + 1):
        worker = OutFile.read(r.job.worker_dir(w) / OUTPUT_NAME)
        want = prologue(serial.lines)
        if r.job.gas == "he" and w not in made:
            want = with_the_pass_left(want)
        assert prologue(worker.lines) == want, w
    found = steps(d)
    assert found and len(found) == len(list(d.glob(STEPS))), sorted(d.glob("b2max-*.[!d]*"))
    assert {f[-1] for f in found.values()} <= set(range(1, W + 1))
    assert {f[0] for f in found.values()} == {1} and {f[1] for f in found.values()} == {1, 2}
    return found


def _pair(tmp_path, launcher, input_, W: int, generator: str, dealing: str, s=SMALL,
          gas: str = "he"):
    jobs = [Job(input_, gas, SEED, tmp_path, name="serial", generator=generator, settings=s),
            Job(input_, gas, SEED, tmp_path, name="divided", generator=generator, settings=s,
                split=W, dealing=dealing, scratch="keep", search="shared")]
    serial, divided = run_many(jobs, workers=2, launcher=launcher).results
    assert serial.ok, serial.message
    assert not list(serial.job.run_dir.glob(STEPS))  # a serial run keeps no step
    return OutFile.read(serial.output), divided


@pytest.mark.parametrize("dealing", ["claimed", "static"])
@pytest.mark.parametrize("generator", ["philox", "ranlux"])
def test_a_divided_run_prints_the_serial_search(pool, tmp_path, generator, dealing):
    serial, r = _pair(tmp_path, pool.launcher, gate.CHOLINE, 4, generator, dealing)
    found = check_divided(serial, r, 4)
    # every velocity point has its steps of ro2 and its tenths
    assert {(f[1], f[2]) for f in found.values()} == {(k, g) for k in (1, 2) for g in range(1, 11)}


def test_what_a_step_read_from_a_file_prints_and_counts(pool, tmp_path):
    # Choline at 37+: tens of e on 21 atoms, where trajectories of the search at small b fail
    # energy conservation. One trajectory per block, so the search is most of the run.
    ion = scaled_choline(tmp_path / "x37.mfj", 37)
    s = DEFAULTS.replace(itn=1, imp=1, inum=1000)
    serial, r = _pair(tmp_path, pool.launcher, ion, 4, "philox", "claimed", s)
    found = check_divided(serial, r, 4)
    in_search = diagnostics(prologue(serial.lines))
    assert sum(in_search.values()) >= 5, "the search of this ion no longer fails: pick another"
    # a step that failed and that the loop never read is in a file and nowhere else
    assert sum(f[-2] for f in found.values()) >= sum(in_search.values())
    assert not any(f[-3] for f in found.values())  # helium at this charge loses none


def _stage(d: Path, input_: Path, split: tuple[int, int], s=SMALL, gas: str = "he",
           generator: str = "philox") -> None:
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(input_, d / "ion.mfj")
    InFile("ion.mfj", OUTPUT_NAME, SEED, split, generator).write(d)
    parameters.shipped(gas).render(d)
    s.render(d)


def _by_hand(binary: Path, run: Path, input_: Path, W: int, plant=(),
             share: bool = True) -> tuple[list[int], int]:
    """A divided run made as the driver makes one, static dealing, with ``plant`` files written
    into the run directory before any process starts, and the file that tells the processes
    to share the search unless ``share`` is false: the workers' exit statuses and the
    combining run's."""
    _stage(run, input_, (W, 0))
    for w in range(1, W + 1):
        _stage(run / f"w{w:02d}", input_, (W, w))
    if share:
        (run / SEARCH_MARKER).write_bytes(b"")
    for name, data in plant:
        (run / name).write_bytes(data)
    procs = [subprocess.Popen([str(binary)], cwd=run / f"w{w:02d}", stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
             for w in range(1, W + 1)]
    codes = [p.wait(timeout=600) for p in procs]
    for p in run.glob("w*/block-*.dat"):
        shutil.copyfile(p, run / p.name)
    done = subprocess.run([str(binary)], cwd=run, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=600)
    return codes, done.returncode


@pytest.fixture(scope="module")
def reference(pool, tmp_path_factory):
    """Choline at the small settings, serial and divided by hand among three processes: the
    serial output, the divided run's directory and the steps it left."""
    d = tmp_path_factory.mktemp("divided-by-hand")
    _stage(d / "serial", gate.CHOLINE, None)
    subprocess.run([str(pool.binaries["he"])], cwd=d / "serial", check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=600)
    serial = OutFile.read(d / "serial" / OUTPUT_NAME)
    codes, rc = _by_hand(pool.binaries["he"], d / "run", gate.CHOLINE, 3)
    assert codes == [0, 0, 0] and rc == 0
    assert shared(OutFile.read(d / "run" / OUTPUT_NAME).lines) == shared(serial.lines)
    assert not list((d / "serial").glob(STEPS))  # a serial run keeps no step
    return serial, d / "run", steps(d / "run")


@pytest.fixture(scope="module")
def alone(pool, tmp_path_factory, reference):
    """The combining run of ``reference`` started again with no step file in its directory:
    the directory, where it then made the search itself."""
    _, run, _ = reference
    d = tmp_path_factory.mktemp("combining-alone") / "run"
    shutil.copytree(run, d)
    for p in d.glob(STEPS):
        p.unlink()
    (d / OUTPUT_NAME).unlink()
    subprocess.run([str(pool.binaries["he"])], cwd=d, check=True, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, timeout=600)
    return d


def test_a_process_that_stopped_holding_a_step_costs_one_evaluation(pool, tmp_path, reference,
                                                                    alone):
    serial, _, found = reference
    # the claim of a process that never finished, on three steps the loop reads: the first of
    # the search, one in the middle of it, and a tenth
    read = steps(alone)
    units = sorted((n for n, f in read.items() if f[1] == 1), reverse=True)
    tenths = sorted(n for n, f in read.items() if f[1] == 2)
    held = [min(n for n in units if "-010-u" in n), units[len(units) // 2], tenths[0]]
    plant = [(n.replace(".dat", ".tmp"), b"") for n in held]
    codes, rc = _by_hand(pool.binaries["he"], tmp_path / "run", gate.CHOLINE, 3, plant)
    assert codes == [0, 0, 0] and rc == 0
    combined = OutFile.read(tmp_path / "run" / OUTPUT_NAME)
    assert shared(combined.lines) == shared(serial.lines)
    assert prologue(combined.lines) == prologue(serial.lines)
    again = steps(tmp_path / "run")
    for n in held:
        assert (tmp_path / "run" / n.replace(".dat", ".tmp")).is_file()  # the claim stands
        assert again[n][:-1] == found[n][:-1]  # and the step was made all the same
    assert not list((tmp_path / "run").glob("b2max-*.p*"))


def test_a_step_left_by_another_ion_is_left_alone(pool, tmp_path, reference):
    # Processes started by hand in directories with one parent share that parent whatever they
    # compute. A file that is not the step asked for, by its velocity, its impact parameter,
    # its atom count or the potential minima of its ion, is neither read nor replaced.
    _, run, found = reference
    ion = scaled_choline(tmp_path / "x2.mfj", 2)
    _stage(tmp_path / "serial", ion, None)
    subprocess.run([str(pool.binaries["he"])], cwd=tmp_path / "serial", check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=600)
    serial = OutFile.read(tmp_path / "serial" / OUTPUT_NAME)
    plant = [(n, (run / n).read_bytes()) for n in found]
    codes, rc = _by_hand(pool.binaries["he"], tmp_path / "run", ion, 2, plant)
    assert codes == [0, 0] and rc == 0
    combined = OutFile.read(tmp_path / "run" / OUTPUT_NAME)
    assert shared(combined.lines) == shared(serial.lines)
    assert prologue(combined.lines) == prologue(serial.lines)
    assert combined.cross_sections != reference[0].cross_sections
    after = steps(tmp_path / "run")
    assert all(after[n] == found[n] for n in found)  # the other ion's files, as they were
    assert any(f[-1] in (1, 2) for n, f in after.items() if n not in found)  # and this ion's


def test_the_combining_run_makes_the_search_if_no_step_is_on_disk(reference, alone):
    _, run, found = reference
    assert (alone / OUTPUT_NAME).read_bytes() == (run / OUTPUT_NAME).read_bytes()
    made = steps(alone)
    assert {f[-1] for f in made.values()} == {0}
    # alone it makes exactly the steps the loop reads, each as the three processes had it
    assert set(made) <= set(found)
    assert all(made[n][:-1] == found[n][:-1] for n in made)


@pytest.mark.parametrize("gas", fortran.GASES)
def test_a_serial_run_does_not_reach_the_divided_search(gas):
    text = (fortran.FORTRAN_DIR / fortran.SOURCE[gas]).read_text(encoding="latin-1")
    i = text.index("c     determine b2max\n")
    j = text.index(" 3031 continue\n")
    guard = ("      ish=0\n      if(iwtot.gt.0) call b2ask(ish)\n      if(ish.eq.1) then\n"
             "      call b2div(inp,pgst,b2max,cosx,ibstmx,rmaxx,dbst2,"
             "dbst22,\n     ?mu,ro,eo,cang,iic,inatom,emaxx,emaxy,emaxz,ang)\n      goto 3031\n"
             "      endif\n      do 3030 ig=inp,1,-1\n")
    assert text[i:j].count(guard) == 1 and text.count("call b2div") == 1
    assert text.count("call b2step") == 0 and text.count("iqsr=1") == 0
    assert text.count("ish") == 4  # set nowhere else


def test_processes_not_told_to_share_make_the_search_themselves(pool, tmp_path, reference):
    # Without the file in the directory they share, each process runs the loop of mobil2, as
    # before the search could be shared, and no step is written.
    serial, _, _ = reference
    codes, rc = _by_hand(pool.binaries["he"], tmp_path / "run", gate.CHOLINE, 3, share=False)
    assert codes == [0, 0, 0] and rc == 0
    combined = OutFile.read(tmp_path / "run" / OUTPUT_NAME)
    assert shared(combined.lines) == shared(serial.lines)
    assert prologue(combined.lines) == prologue(serial.lines)
    assert not list((tmp_path / "run").glob("b2max-*"))


def test_the_driver_shares_the_search_where_it_is_long(pool, tmp_path):
    # Choline in helium, a search of half a second: the files would cost more than they save.
    # In nitrogen, and for a 433-atom ion in either gas, the estimate puts it past SHARE_MIN.
    def job(gas, **kw):
        return Job(gate.CHOLINE, gas, SEED, tmp_path, split=4, settings=SMALL, **kw)
    assert not shares_search(job("he"), 21, 1) and shares_search(job("n2"), 21, 1)
    assert shares_search(job("he"), 433, 1) and shares_search(job("he"), 433, 3)
    assert shares_search(job("he", search="shared"), 21, 1)
    assert not shares_search(job("n2", search="own"), 21, 1)
    with pytest.raises(ValueError, match="search must be one of"):
        job("he", search="sometimes")
    # and a run says in its record which it was, with the steps on disk only when shared
    jobs = [Job(gate.CHOLINE, "he", SEED, tmp_path, name=n, split=3, settings=SMALL,
                scratch="keep", search=how) for n, how in (("auto", "auto"), ("yes", "shared"))]
    auto, yes = run_many(jobs, workers=2, launcher=pool.launcher).results
    assert auto.ok and yes.ok, (auto.message, yes.message)
    assert (auto.output.read_bytes().replace(b"\r", b"")
            == yes.output.read_bytes().replace(b"\r", b""))
    for r, how in ((auto, "own"), (yes, "shared")):
        record = json.loads((r.job.run_dir / "record.json").read_text(encoding="utf-8"))
        assert record["split"]["search"] == how
        assert (r.job.run_dir / SEARCH_MARKER).is_file() == (how == "shared")
        assert bool(list(r.job.run_dir.glob(STEPS))) == (how == "shared")


LOST = " trajectory lost:"


@pytest.mark.nitrogen
def test_a_trajectory_lost_in_the_search_is_printed_where_the_serial_run_prints_it(
        gfortran, tmp_path, tmp_path_factory):
    # Choline at 50+ in nitrogen: at the slowest velocity point trajectories of the search run
    # out of steps (``trajectory lost``, the angle set to pi/2) and the walk goes on through
    # them, over a hundred of them. One trajectory per block; minutes, most of them the serial
    # run's search.
    binary = fortran.build("n2", tmp_path_factory.mktemp("bin-n2"), gfortran).binary
    ion = scaled_choline(tmp_path / "x50.mfj", 50)
    s = DEFAULTS.replace(itn=1, imp=1, inum=1000)
    W = 8
    jobs = [Job(ion, "n2", SEED, tmp_path, name="serial", settings=s),
            Job(ion, "n2", SEED, tmp_path, name="divided", settings=s, split=W, scratch="keep",
                search="shared")]
    one, r = run_many(jobs, workers=2, launcher=lambda job: [str(binary)]).results
    assert one.ok and r.ok, (one.message, r.message)
    serial, combined = OutFile.read(one.output).lines, OutFile.read(r.output).lines
    lost = [x for x in prologue(serial) if x.startswith(LOST)]
    assert len(lost) >= 50, "the search of this ion no longer loses trajectories: pick another"
    assert prologue(combined) == prologue(serial)
    # a trajectory lost in the Monte Carlo prints in the process that integrated it, as an
    # ``energy not conserved`` pair does in helium, so the combining run has none of those
    n = len(prologue(serial))
    assert not [x for x in combined[n:] if x.startswith(LOST)]
    assert shared(combined) == shared(serial[:n] + [x for x in serial[n:]
                                                    if not x.startswith(LOST)])
    for w in range(1, W + 1):
        worker = OutFile.read(r.job.worker_dir(w) / OUTPUT_NAME)
        assert prologue(worker.lines) == prologue(serial), w
    found = steps(r.job.run_dir)
    assert len(found) == len(list(r.job.run_dir.glob(STEPS)))
    assert sum(f[-3] for f in found.values()) >= len(lost)
