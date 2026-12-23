"""Trajectories lost at the step limit: counted alike for a serial and a divided run, harvested
from a divided run's workers before their folders go, in the record and the result file, and
warned of when the Monte Carlo lost any. Through the stand-in, and through the real programs on
choline in a gas so cold that trajectories run out of steps within seconds."""

from __future__ import annotations

import json
from collections import Counter

import pytest

import gate
from mobcal import batch, cli, fortran
from mobcal.io.outfile import OutFile
from mobcal.run import CSV_COLUMNS, OUTPUT_NAME, Job, run_many, run_one
from mobcal.settings import DEFAULTS
from test_result import result, valid, validator  # noqa: F401
from test_run import launcher, write_input


def record(job: Job) -> dict:
    return json.loads((job.run_dir / "record.json").read_text(encoding="utf-8"))


def counts(total, search, monte_carlo) -> dict:
    return {"total": total, "search": search, "monte_carlo": monte_carlo}


@pytest.mark.parametrize("scratch", ["delete", "zip", "keep"])
@pytest.mark.parametrize("dealing", ["claimed", "static"])
def test_a_divided_run_counts_what_the_serial_run_does(tmp_path, validator,  # noqa: F811
                                                       scratch, dealing):
    inp = write_input(tmp_path / "x.mfj", "lost 4 7")
    serial = Job(inp, "n2", 7, tmp_path / "serial")
    split = Job(inp, "n2", 7, tmp_path / "split", split=3, scratch=scratch, dealing=dealing)
    a, b = run_one(serial, launcher), run_one(split, launcher)
    assert a.ok and b.ok, (a.message, b.message)
    assert a.lost == b.lost == counts(11, 4, 7)
    for job in (serial, split):
        doc = result(job)
        valid(validator, doc)
        assert doc["mobcal"]["lost_trajectories"] == record(job)["lost_trajectories"] == a.lost
    harvested = record(split)["split"]["lost"]
    printed = OutFile.read(a.output).lost_lines[0]
    assert Counter(e["line"] for e in harvested) == Counter(printed[4:])
    assert {e["set"] for e in harvested} == {1} and {e["worker"] for e in harvested} <= {1, 2, 3}
    assert OutFile.read(b.output).lost_lines == [printed[:4]]  # the search's stay in the output


def test_a_serial_run_of_several_sets_says_what_it_cannot_tell(tmp_path, validator):  # noqa: F811
    # The program opens the Monte Carlo of the first set alone, so a later set's lines may be
    # either's; the divided run of the same input knows.
    inp = write_input(tmp_path / "x.mfj", "lost 2 3 2")
    lines = inp.read_text(encoding="latin-1").splitlines()
    atoms = lines[6:6 + int(lines[2])]
    inp.write_text("\n".join([lines[0], "2", *lines[2:6], *atoms, "", *atoms]) + "\n",
                   encoding="latin-1", newline="\n")
    serial, split = (Job(inp, "n2", 7, tmp_path / n, split=w) for n, w in (("a", None), ("b", 2)))
    a, b = run_one(serial, launcher), run_one(split, launcher)
    assert a.ok and b.ok, (a.message, b.message)
    assert a.lost == counts(10, None, None) and b.lost == counts(10, 4, 6)
    assert Counter(e["set"] for e in record(split)["split"]["lost"]) == {1: 3, 2: 3}
    valid(validator, result(serial))
    assert a.warning.startswith("10 trajectories lost, in the search") and "which" in a.warning
    assert b.warning.startswith("6 trajectories lost in the Monte Carlo")
    # with none lost after the first set, both counts are known
    text = " coordinate set =    1\n trajectory lost: b\n number of complete cycles (itn) = 1\n" \
           " trajectory lost: b\n coordinate set =    2\n SUMMARY\n trajectory lost: b\n"
    assert OutFile(text).lost_trajectories == counts(2, 1, 1)


@pytest.mark.parametrize("label, lost, said", [
    ("ok", counts(0, 0, 0), ""),
    ("lost 5 0", counts(5, 5, 0), ""),  # the search's alone are recorded and not warned of
    ("lost 0 1", counts(1, 0, 1),
     "1 trajectory lost in the Monte Carlo, counted with a deflection of 90°"),
    ("lost 2 6", counts(8, 2, 6),
     "6 trajectories lost in the Monte Carlo, each counted with a deflection of 90°")])
def test_the_warning_is_the_monte_carlos(tmp_path, label, lost, said):
    r = run_one(Job(write_input(tmp_path / "x.mfj", label), "n2", 7, tmp_path), launcher)
    assert r.ok and r.message == "" and (r.lost, r.warning) == (lost, said)
    (row,) = batch.rows([r])
    assert row.status == "ok" and row.warning == said


def test_a_run_without_a_summary_has_no_count(tmp_path, validator):  # noqa: F811
    job = Job(write_input(tmp_path / "x.mfj", "refuse"), "he", 7, tmp_path)
    r = run_one(job, launcher)
    assert not r.ok and r.lost is None and r.warning == ""
    assert result(job)["mobcal"]["lost_trajectories"] is None
    valid(validator, result(job))


def test_the_schema_takes_a_file_without_the_key_and_no_half_known_count(
        tmp_path, validator):  # noqa: F811
    job = Job(write_input(tmp_path / "x.mfj", "ok"), "n2", 7, tmp_path)
    run_one(job, launcher)
    doc = result(job)
    for lost, ok in ((counts(3, None, None), True), (counts(3, 1, None), False),
                     (counts(3, None, 2), False), ({"total": 3}, False)):
        doc["mobcal"]["lost_trajectories"] = lost
        assert validator.is_valid(doc) is ok, lost
    del doc["mobcal"]["lost_trajectories"]  # as every release to 2.2.1 wrote it
    valid(validator, doc)
    assert not any("lost" in c for c in CSV_COLUMNS)


def test_mobcal_run_warns_on_stderr(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("mobcal.run.default_launcher", launcher)
    # the stand-in runs, so a checkout with no built program passes
    monkeypatch.setattr(fortran, "find_binary", lambda gas: tmp_path / "unused")
    monkeypatch.setattr(fortran, "check_programs", lambda gas: fortran.Programs(
        gas, tmp_path, (), False))
    inputs = [str(write_input(tmp_path / f"{n}.mfj", label))
              for n, label in (("fine", "lost 3 0"), ("cold", "lost 0 2"))]
    rc = cli.main(["run", *inputs, "--method", "2012-philox-n2", "--seeds", "7",
                   "--out", str(tmp_path / "runs")])
    out, err = capsys.readouterr()
    assert rc == 0, err
    assert err.count("warning:") == 1
    assert "warning: cold-n2-7: 2 trajectories lost in the Monte Carlo" in err


@pytest.mark.parametrize("gas, temperature, imp", [
    ("he", 1.0, 5), pytest.param("n2", 20.0, 25, marks=pytest.mark.nitrogen)])
def test_the_real_program_serial_and_divided(gfortran, tmp_path, tmp_path_factory, gas,
                                             temperature, imp):
    # Helium at 1 K loses trajectories in the search and in the Monte Carlo. In nitrogen
    # choline is given 2+, which at 20 K loses them in the Monte Carlo.
    binary = fortran.build(gas, tmp_path_factory.mktemp(f"bin-{gas}"), gfortran).binary
    ion = gate.CHOLINE
    if gas == "n2":
        from test_b2max_divided import scaled_choline
        ion = scaled_choline(tmp_path / "x2.mfj", 2)
    s = DEFAULTS.replace(itn=1, inp=4, imp=imp, inum=1000, temperature=temperature)
    jobs = [Job(ion, gas, 5013489, tmp_path, name=n, settings=s, split=w, scratch=scratch)
            for n, w, scratch in (("serial", None, "delete"), ("kept", 4, "keep"),
                                  ("deleted", 4, "delete"))]
    serial, kept, deleted = run_many(jobs, workers=3, launcher=lambda job: [str(binary)]).results
    assert serial.ok and kept.ok and deleted.ok, (serial.message, kept.message, deleted.message)
    assert serial.lost == kept.lost == deleted.lost and serial.lost["monte_carlo"] > 0
    if gas == "he":
        assert serial.lost["search"] > 0
    printed = Counter(OutFile.read(serial.output).lost_lines[0])
    combined = Counter(OutFile.read(deleted.output).lost_lines[0])
    assert combined + Counter(e["line"] for e in record(deleted.job)["split"]["lost"]) == printed
    assert serial.cross_sections == deleted.cross_sections
    for w in range(1, 5):
        mine = OutFile.read(kept.job.worker_dir(w) / OUTPUT_NAME).lost_lines[0]
        assert mine[:combined.total()] == OutFile.read(kept.output).lost_lines[0]
