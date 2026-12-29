"""``mobcal run --tm-only``: a helium run without the projection and hard-sphere pass, through the
driver, the files it writes and the estimate, with the stand-in binary. ``test_hspass.py`` holds
the program's numbers to those of the run with the pass."""

import json

import pytest

from mobcal import batch, cli, estimate, methods, settings
from mobcal.clean import plan as clean_plan
from mobcal.io import result as result_file
from mobcal.run import PASS_GLOB, PASS_NONE, Job, passes_once, run_many, run_one
from test_methods import CHOLINE, CHOLINE_2018, from_cli
from test_result import result, valid, validator  # noqa: F401  (validator is a fixture)
from test_run import launcher, write_input
from test_unpack import again, ran, same_job


def record(job: Job) -> dict:
    return json.loads((job.run_dir / "record.json").read_text(encoding="utf-8"))


def markers(job: Job) -> set[str]:
    return {p.name for p in job.run_dir.glob(PASS_GLOB)}


@pytest.mark.parametrize("label", ["ok", "sets 3"])
def test_a_tm_only_run_reports_tm_alone_and_says_so(tmp_path, validator, label):  # noqa: F811
    inp = write_input(tmp_path / "x.mfj", label)
    full, alone = (Job(inp, "he", 7, tmp_path / "runs", tm_only=on) for on in (False, True))
    a, b = run_many([full, alone], 2, launcher=launcher).results
    assert a.ok and b.ok, (a.message, b.message)
    assert full.run_dir.name == "x-he-7" and alone.run_dir.name == "x-he-7-tm"
    assert b.cross_sections == {"TM": a.cross_sections["TM"]}
    # a serial run's directory runs again as it ran
    assert markers(alone) == {PASS_NONE} and markers(full) == set()
    assert (record(full)["tm_only"], record(full)["projection_pass"]) == (False, "made")
    assert (record(alone)["tm_only"], record(alone)["projection_pass"]) == (True, "skipped")

    doc, was = result(alone), result(full)
    valid(validator, doc)
    assert doc["mobcal"]["tm_only"] is True and "tm_only" not in was["mobcal"]
    assert doc["mobcal"]["summary"]["hard_sphere"] is None
    assert list(doc["results"]["cross_sections"]) == ["TM"]
    assert doc["inputs"]["method"] == was["inputs"]["method"]  # it is no part of the method
    doc["mobcal"]["summary"]["hard_sphere"] = was["mobcal"]["summary"]["hard_sphere"]
    assert not validator.is_valid(doc)


def test_the_marker_goes_when_the_directory_runs_without_the_setting(tmp_path):
    inp = write_input(tmp_path / "x.mfj", "ok")
    assert run_one(Job(inp, "he", 7, tmp_path, name="r", tm_only=True), launcher).ok
    again_ = Job(inp, "he", 7, tmp_path, name="r")
    r = run_one(again_, launcher)
    assert set(r.cross_sections) == {"PA", "EHS", "TM"} and markers(again_) == set()


def test_a_divided_run(tmp_path):
    inp = write_input(tmp_path / "x.mfj", "ok")
    kw = dict(split=2, settings=settings.resolve(itn=1, inp=4), tm_only=True)
    deleted, kept = (Job(inp, "he", 7, tmp_path, name=s, scratch=s, **kw)
                     for s in ("delete", "keep"))
    assert not passes_once(deleted)
    for job in (deleted, kept):
        r = run_one(job, launcher)
        assert r.ok and set(r.cross_sections) == {"TM"}, r.message
        assert record(job)["split"]["projection"] == "skipped"
    assert markers(deleted) == set() and record(deleted)["scratch"]["removed"]["pass_files"] == 1
    assert markers(kept) == {PASS_NONE}
    (c,) = clean_plan([kept.run_dir])
    assert c.pass_files == 1


@pytest.mark.parametrize("gas, method, inp", [("n2", "2012-philox-n2", CHOLINE),
                                              ("he", "2018-he", CHOLINE_2018)])
def test_it_changes_nothing_where_there_is_no_pass(tmp_path, gas, method, inp):
    (a,), (b,) = (from_cli(tmp_path, str(inp), "--method", method, *more).jobs()
                  for more in ((), ("--tm-only",)))
    assert b.tm_only and not b.skips_pass and a.gas == gas
    assert a.label == b.label and estimate.job_cost(a) == estimate.job_cost(b)


def test_it_travels_from_the_command_line_and_the_queue_file(tmp_path):
    full, alone = from_cli(tmp_path, str(CHOLINE)), from_cli(tmp_path, str(CHOLINE), "--tm-only")
    assert [j.tm_only for b in (full, alone) for j in b.jobs()] == [False, True]
    assert full.title() == alone.title() and full.jobs() != alone.jobs()
    path = batch.save([alone, full], tmp_path / "queue.json")
    assert batch.load(path) == ([alone, full], [])
    doc = json.loads(path.read_text(encoding="utf-8"))
    del doc["batches"][0]["tm_only"]  # a queue file written before the key
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert not batch.load(path)[0][0].tm_only


def test_a_run_with_the_pass_is_not_done_by_one_without(tmp_path):
    b = from_cli(tmp_path, str(CHOLINE), "--tm-only")
    run_many(b.jobs(), 1, launcher=launcher)
    assert [p.kind for p in batch.prior(b.jobs())] == [batch.DONE]
    assert batch.prior(from_cli(tmp_path, str(CHOLINE)).jobs()) == []


def test_the_estimate_leaves_the_pass_out():
    full, alone = (estimate.cost(433, 2, "he", tm_only=on) for on in (False, True))
    assert alone.prologue == pytest.approx((1 - estimate.PROJECTION_SHARE) * full.prologue)
    assert (alone.search, alone.trajectories, alone.floor) == (full.search, full.trajectories,
                                                               full.floor)
    assert "projection" not in estimate.PROLOGUE_WORK["he" + estimate.TM_ONLY]


def test_the_plan_names_no_pass(tmp_path):
    import synthetic
    big = synthetic.write(tmp_path / "big.mfj", synthetic.globule(5000), "globule")
    line, alone = (estimate.describe(estimate.plan([Job(big, "he", 1, tmp_path, tm_only=on)], 1))
                   for on in (False, True))
    assert "projection pass" in line
    assert "largest impact parameter" in alone and "projection" not in alone


def test_the_methods_text_describes_what_was_calculated(tmp_path):
    out = tmp_path / "runs"
    inp = write_input(tmp_path / "x.mfj", "ok")
    clause = "projection approximation and exact hard-sphere scattering"
    assert run_one(Job(inp, "he", 7, out, tm_only=True), launcher).ok
    from_record = methods.text(methods.read_records([out]))
    assert clause not in from_record and "trajectory method" in from_record
    (path,) = out.glob("*/*.result.json")
    assert clause not in methods.text([result_file.Result.read(path).record()])
    # beside a run with the pass, each is described as it was
    assert run_one(Job(inp, "he", 7, out), launcher).ok
    both = methods.text(methods.read_records([out]))
    assert both.count(clause) == 1 and both.count("The helium calculations used") == 2


def test_unpack_runs_it_again_without_the_pass(tmp_path):
    job = ran(tmp_path, write_input(tmp_path / "ok.mfj", "ok"), "--tm-only")
    u = result_file.unpack(result_file.Result.read(job.result_path), tmp_path / "u")
    assert "--tm-only" in u.rerun
    same_job(again(job, u), job)
    full = ran(tmp_path, write_input(tmp_path / "ok.mfj", "ok"))
    u = result_file.unpack(result_file.Result.read(full.result_path), tmp_path / "v")
    assert "--tm-only" not in u.rerun


def test_mobcal_run_says_so(tmp_path, monkeypatch, capsys):
    from mobcal import run
    monkeypatch.setattr(run, "default_launcher", launcher)
    monkeypatch.setattr(cli.fortran, "find_binary", lambda gas: CHOLINE)
    monkeypatch.setattr(cli.fortran, "check_programs",
                        lambda gas: cli.fortran.Programs(gas, CHOLINE.parent, (), False))
    argv = ["run", str(CHOLINE), "--out", str(tmp_path / "runs")]
    assert cli.main([*argv, "--tm-only"]) == 0
    assert "trajectory method only" in capsys.readouterr().out
    assert cli.main(argv) == 0
    assert "trajectory method only" not in capsys.readouterr().out
