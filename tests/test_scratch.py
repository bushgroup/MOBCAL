"""What a split run leaves of its scratch, through the stand-in binary: ``Job.scratch``
(``delete``, ``zip``, ``keep``), the harvest into ``record.json`` before anything goes, a removal
that fails, the runs that keep everything, and ``mobcal clean`` on folders already on disk."""

from __future__ import annotations

import json
import shutil
import threading
import time
import zipfile
from pathlib import Path

import pytest

from mobcal import clean, cli, methods, run
from mobcal.io.block import BLOCKS_PER_SET, CHUNK_MARKER, all_chunk_names, block_name
from mobcal.run import Job, Stop, run_one
from mobcal.settings import DEFAULTS
from test_run import CHOLINE, launcher, write_input


def _record(job: Job) -> dict:
    return json.loads((job.run_dir / "record.json").read_text(encoding="utf-8"))


def _left(job: Job) -> set[str]:
    return {p.name for p in job.run_dir.iterdir()}


@pytest.mark.parametrize("dealing", ["claimed", "static"])
def test_delete_leaves_the_inputs_the_output_and_the_record(tmp_path, dealing):
    inp = write_input(tmp_path / "ok.mfj", "ok")
    serial = run_one(Job(inp, "he", 5013489, tmp_path / "serial"), launcher)
    job = Job(inp, "he", 5013489, tmp_path / "runs", split=3, dealing=dealing)
    assert job.scratch == "delete"  # the default
    r = run_one(job, launcher)
    assert r.ok, r.message
    assert r.cross_sections == serial.cross_sections
    assert _left(job) == {"ok.mfj", "mobcal.in", "mobcal.out", "stdout.log", "parameters.tab",
                          "settings.tab", "record.json", job.result_path.name}
    rec = _record(job)
    s = rec["scratch"]
    assert s["mode"] == "delete" and s["left"] == [] and "zip" not in s
    assert s["removed"] == {"worker_folders": 3, "claim_files": BLOCKS_PER_SET if dealing ==
                            "claimed" else 0, "block_files": BLOCKS_PER_SET,
                            "search_files": 0, "pass_files": 3, "chunk_marker": 0}
    h = rec["split"]
    assert [e["worker"] for e in h["workers"]] == [1, 2, 3]
    assert sum(e["blocks"] for e in h["workers"]) == BLOCKS_PER_SET
    assert all(e["returncode"] == 0 for e in h["workers"])
    assert all(0 <= e["start"] <= e["end"] for e in h["workers"])
    assert h["diagnostics"] == []  # the stand-in prints none; test_split has real ones
    if dealing == "claimed":
        (row,) = h["claims"]
        ws = [int(x) for x in row.split()]
        assert len(ws) == BLOCKS_PER_SET and set(ws) <= {1, 2, 3}
        assert [ws.count(w) for w in (1, 2, 3)] == [e["blocks"] for e in h["workers"]]
    else:
        assert h["claims"] is None
        assert [e["blocks"] for e in h["workers"]] == [134, 133, 133]
    # the scratch mode is no setting of the calculation
    assert rec["method"] == methods.DEFAULT and r.job.label == "ok-he-5013489"
    assert Job(inp, "he", 1, tmp_path, split=3, scratch="keep") == Job(inp, "he", 1, tmp_path,
                                                                        split=3)


def test_zip_packs_the_block_files(tmp_path):
    lines = CHOLINE.read_text(encoding="latin-1").splitlines()
    atoms = lines[6:6 + int(lines[2])]
    two = tmp_path / "x.mfj"
    two.write_text("\n".join(["sets 2", "2", *lines[2:6], *atoms, "", *atoms]) + "\n",
                   encoding="latin-1", newline="\n")
    job = Job(two, "he", 7, tmp_path, split=2, scratch="zip")
    r = run_one(job, launcher)
    assert r.ok, r.message
    assert not any(job.run_dir.glob("w0*")) and not any(job.run_dir.glob("claim-*"))
    assert not any(job.run_dir.glob("block-*.dat"))
    with zipfile.ZipFile(job.run_dir / run.BLOCKS_ZIP) as z:
        names = sorted(z.namelist())
    assert names == sorted([*(block_name(s, k) for s in (1, 2)
                              for k in range(1, BLOCKS_PER_SET + 1)), *PASS, "hspass-002.dat"])
    s = _record(job)["scratch"]
    assert s["zip"] == run.BLOCKS_ZIP and s["zipped"] == 2 * BLOCKS_PER_SET
    assert s["removed"]["block_files"] == 2 * BLOCKS_PER_SET
    assert len(_record(job)["split"]["claims"]) == 2  # one row per coordinate set


def test_keep_leaves_everything_and_copies_the_blocks(tmp_path):
    job = Job(write_input(tmp_path / "x.mfj", "ok"), "he", 7, tmp_path, split=2, scratch="keep")
    assert run_one(job, launcher).ok
    d = job.run_dir
    assert len(list(d.glob("block-*.dat"))) == BLOCKS_PER_SET
    assert len(list(d.glob("claim-*"))) == BLOCKS_PER_SET
    assert sum(len(list(job.worker_dir(w).glob("block-*.dat"))) for w in (1, 2)) == BLOCKS_PER_SET
    assert (job.worker_dir(1) / "x.mfj").is_file()  # keep keeps the staged copies too
    rec = _record(job)
    assert rec["scratch"] == {"mode": "keep"} and "split" in rec


SMALL = DEFAULTS.replace(itn=2, inp=5, imp=100)  # 10 blocks of 100 trajectories
SERIAL = {"mobcal.in", "mobcal.out", "stdout.log", "parameters.tab", "settings.tab",
          "record.json"}  # what a run as one process leaves, its input and result file aside
STEPS = [f"b2max-001-001-u{n}.dat" for n in range(1, 6)]  # the stand-in's shared search
PASS = [run.PASS_MARKER, "hspass-001.dat"]  # and its projection pass, which blocks.zip takes


@pytest.mark.parametrize("chunk", [0, 25])
@pytest.mark.parametrize("search", ["shared", "own"])
@pytest.mark.parametrize("scratch", ["delete", "zip", "keep"])
def test_the_shared_search_and_the_chunk_size_go_with_the_blocks(tmp_path, scratch, search,
                                                                 chunk):
    job = Job(write_input(tmp_path / "x.mfj", "ok"), "he", 7, tmp_path, split=2, settings=SMALL,
              scratch=scratch, search=search, chunk=chunk)
    r = run_one(job, launcher)
    assert r.ok, r.message
    d, rec = job.run_dir, _record(job)
    small = {*STEPS, run.SEARCH_MARKER} if search == "shared" else set()
    small |= {CHUNK_MARKER} if chunk else set()
    blocks = set(all_chunk_names(1, 10, 100, chunk) if chunk else
                 [block_name(1, k) for k in range(1, 11)])
    assert rec["split"]["search"] == search
    assert rec["split"]["chunk"] == ({"size": 25, "per_block": 4} if chunk else None)
    if scratch == "keep":
        assert small | blocks <= _left(job)
        assert {p.name for p in d.glob("b2max-*")} | {
            p.name for p in d.glob("block-chunks")} == small
        return
    serial = SERIAL | {"x.mfj", job.result_path.name}
    assert _left(job) == serial | ({run.BLOCKS_ZIP} if scratch == "zip" else set())
    s = rec["scratch"]
    assert s["left"] == [] and s["removed"] == {
        "worker_folders": 2, "claim_files": len(blocks), "block_files": len(blocks),
        "search_files": 6 if search == "shared" else 0, "pass_files": 3,
        "chunk_marker": 1 if chunk else 0}
    if scratch == "zip":
        with zipfile.ZipFile(d / run.BLOCKS_ZIP) as z:
            assert set(z.namelist()) == blocks | small | {*PASS}
        assert s["zipped"] == len(blocks)  # the blocks alone


def test_an_archive_that_cannot_be_written_keeps_what_it_was_to_hold(tmp_path, monkeypatch):
    def refuse(*a, **kw):
        raise PermissionError(13, "held open by another process")

    monkeypatch.setattr(run.zipfile, "ZipFile", refuse)
    job = Job(write_input(tmp_path / "x.mfj", "ok"), "he", 7, tmp_path, split=2, settings=SMALL,
              scratch="zip", search="shared", chunk=50)
    assert run_one(job, launcher).ok
    s = _record(job)["scratch"]
    held = {*STEPS, run.SEARCH_MARKER, CHUNK_MARKER, *PASS,
            *all_chunk_names(1, 10, 100, 50)}
    assert set(s["left"]) == held | {run.BLOCKS_ZIP} and "zip" not in s
    assert held <= _left(job) and not any(job.run_dir.glob("claim-*"))


def test_a_file_that_cannot_be_deleted_is_logged_and_left(tmp_path, monkeypatch, caplog):
    job = Job(write_input(tmp_path / "x.mfj", "ok"), "he", 7, tmp_path, split=2)
    held = job.run_dir / "claim-001-00001"
    real = Path.unlink

    def unlink(self, missing_ok=False):
        if self == held:
            raise PermissionError(13, "held open by another process")
        return real(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    r = run_one(job, launcher)
    assert r.ok and r.message == ""  # never a run failure
    s = _record(job)["scratch"]
    assert s["left"] == ["claim-001-00001"] and s["removed"]["claim_files"] == BLOCKS_PER_SET - 1
    assert "could not delete claim-001-00001" in caplog.text
    monkeypatch.undo()
    # what it left, clean takes later
    (c,) = clean.plan([tmp_path])
    assert (c.claim_files, c.worker_folders, c.block_files) == (1, 0, 0)
    clean.apply(c)
    assert not held.exists() and clean.plan([tmp_path]) == []


def test_failed_and_stopped_runs_keep_everything(tmp_path):
    lazy = Job(write_input(tmp_path / "lazy.mfj", "lazy"), "he", 1, tmp_path, split=2,
               settings=SMALL, search="shared", chunk=50)
    r = run_one(lazy, launcher)
    assert not r.ok
    assert {*STEPS, run.SEARCH_MARKER, CHUNK_MARKER} <= _left(lazy)
    assert all(lazy.worker_dir(w).is_dir() for w in (1, 2)) and any(lazy.run_dir.glob("claim-*"))
    rec = _record(lazy)
    assert rec["scratch"] == {"mode": "keep"} and "split" not in rec
    stop, started = Stop(), threading.Event()
    job = Job(write_input(tmp_path / "s.mfj", "sleep 30"), "he", 1, tmp_path, split=2)
    out: list = []
    t = threading.Thread(target=lambda: out.append(
        run_one(job, launcher, _running=stop, on_start=lambda j: started.set())))
    t.start()
    assert started.wait(30)
    time.sleep(1)
    stop()
    t.join(60)
    assert out[0].stopped
    assert all(job.worker_dir(w).is_dir() for w in (1, 2))
    assert _record(job)["scratch"] == {"mode": "keep"}


# --- mobcal clean -------------------------------------------------------------------------

def _old(tmp_path, name: str, label: str = "ok", **kw) -> Job:
    """A finished run as a version before cleanup left it: kept, without its harvest."""
    job = Job(write_input(tmp_path / f"{name}.mfj", label), "he", 3, tmp_path / "study",
              scratch="keep", **kw)
    run_one(job, launcher)
    rec = _record(job)
    rec.pop("split", None)
    rec.pop("scratch", None)
    run.dump_record(rec, job.run_dir / "record.json")
    return job


def test_clean_is_a_dry_run_until_applied_then_finds_nothing(tmp_path, capsys):
    ok = _old(tmp_path, "a", split=3)
    failed = _old(tmp_path, "b", "lazy", split=2)
    serial = _old(tmp_path, "c")
    running = _old(tmp_path, "d", split=2)
    (running.run_dir / "record.json").unlink()  # a run in flight has no record
    before = {j.label: sorted(p.relative_to(j.run_dir) for p in j.run_dir.rglob("*"))
              for j in (ok, failed, serial, running)}
    rec0 = _record(ok)

    assert cli.main(["clean", str(tmp_path / "study")]) == 0
    out = capsys.readouterr().out
    assert ok.label in out and failed.label not in out and "--apply" in out
    assert "3 worker folders, 400 claim files, 400 block files" in out
    for j in (ok, failed, serial, running):  # nothing moved
        assert sorted(p.relative_to(j.run_dir) for p in j.run_dir.rglob("*")) == before[j.label]

    assert cli.main(["clean", str(tmp_path / "study"), "--apply"]) == 0
    assert {p.name for p in ok.run_dir.iterdir()} == {"a.mfj", "mobcal.in", "mobcal.out",
                                                     "stdout.log", "parameters.tab",
                                                     "settings.tab", "record.json",
                                                     ok.result_path.name}
    rec = _record(ok)
    assert {k: rec[k] for k in rec0} == rec0  # no field changed, two added
    assert set(rec) - set(rec0) == {"split", "cleaned"}
    assert sum(e["blocks"] for e in rec["split"]["workers"]) == BLOCKS_PER_SET
    assert all(e["returncode"] is None for e in rec["split"]["workers"])
    assert len(rec["split"]["claims"][0].split()) == BLOCKS_PER_SET
    (entry,) = rec["cleaned"]
    assert entry["mode"] == "delete" and entry["removed"]["worker_folders"] == 3
    for j in (failed, serial, running):
        assert sorted(p.relative_to(j.run_dir) for p in j.run_dir.rglob("*")) == before[j.label]

    capsys.readouterr()
    assert cli.main(["clean", str(tmp_path / "study"), "--apply"]) == 0
    assert "nothing to clean" in capsys.readouterr().out
    assert _record(ok) == rec


def _chunked(tmp_path, **kw) -> Job:
    """A kept run of 10 blocks of 100 trajectories, each in 4 chunks, without its harvest."""
    return _old(tmp_path, "a", split=3, chunk=25,
                settings=DEFAULTS.replace(itn=2, inp=5, imp=100), **kw)


def test_clean_a_run_that_took_its_blocks_in_chunks(tmp_path, capsys):
    job = _chunked(tmp_path)
    d = job.run_dir
    assert len(list(d.glob("claim-*"))) == len(list(d.glob("chunk-*.dat"))) == 40
    claims = [p.read_text(encoding="ascii").split()[0] for p in sorted(d.glob("claim-*"))]
    assert cli.main(["clean", str(d)]) == 0
    assert "3 worker folders, 40 claim files, 40 chunk files" in capsys.readouterr().out
    assert cli.main(["clean", str(d), "--apply"]) == 0
    assert {p.name for p in d.iterdir()} == {"a.mfj", "mobcal.in", "mobcal.out", "stdout.log",
                                            "parameters.tab", "settings.tab", "record.json",
                                            job.result_path.name}
    rec = _record(job)
    assert rec["cleaned"][0]["removed"] == {"worker_folders": 3, "claim_files": 40,
                                            "block_files": 40, "search_files": 0, "pass_files": 3,
                                            "chunk_marker": 1}
    h = rec["split"]  # the harvest is the one a run makes of itself
    assert h["chunk"] == {"size": 25, "per_block": 4} and h["claims"] == [" ".join(claims)]
    assert [e["chunks"] for e in h["workers"]] == [claims.count(w) for w in "123"]
    capsys.readouterr()
    assert clean.plan([d]) == []
    assert cli.main(["clean", str(d), "--apply"]) == 0
    assert "nothing to clean" in capsys.readouterr().out and _record(job) == rec


def test_clean_reads_the_owners_of_chunks_from_the_claims(tmp_path):
    """With the chunk files gone from the worker folders, the claim files name the owners."""
    job = _chunked(tmp_path)
    want = [p.read_text(encoding="ascii").split()[0] for p in
            sorted(job.run_dir.glob("claim-*"))]
    for w in (1, 2, 3):
        for p in job.worker_dir(w).glob("chunk-*.dat"):
            p.unlink()
    (c,) = clean.plan([job.run_dir])
    entry = clean.apply(c, "zip")
    assert entry["zipped"] == 40 and entry["left"] == []
    assert _record(job)["split"]["claims"] == [" ".join(want)]


def test_clean_zip_on_a_run_directory(tmp_path):
    job = _old(tmp_path, "a", split=2, dealing="static")
    (c,) = clean.plan([job.run_dir])
    entry = clean.apply(c, "zip")
    assert entry["zipped"] == BLOCKS_PER_SET and entry["left"] == []
    assert (job.run_dir / run.BLOCKS_ZIP).is_file() and not any(job.run_dir.glob("block-*"))
    assert _record(job)["split"]["claims"] is None


@pytest.mark.parametrize("first", ["delete", "zip"])
@pytest.mark.parametrize("mode", ["delete", "zip"])
def test_clean_takes_the_markers_an_earlier_version_left(tmp_path, capsys, first, mode):
    """A run whose own removal knew worker folders, claims and blocks only."""
    job = Job(write_input(tmp_path / "a.mfj", "ok"), "he", 3, tmp_path / "study", split=2,
              settings=SMALL, scratch="keep", search="shared", chunk=25)
    assert run_one(job, launcher).ok
    d, names = job.run_dir, all_chunk_names(1, 10, 100, 25)
    if first == "zip":
        with zipfile.ZipFile(d / run.BLOCKS_ZIP, "w") as z:
            for n in names:
                z.write(d / n, n)
    for p in [*d.glob("claim-*"), *d.glob("chunk-*")]:
        p.unlink()
    for w in (1, 2):
        shutil.rmtree(job.worker_dir(w))
    rec0 = _record(job)

    assert cli.main(["clean", str(d)]) == 0
    assert ("0 worker folders, 0 claim files, 0 chunk files, 6 search files, "
            "3 projection pass files (10 files, "
            in capsys.readouterr().out)
    assert cli.main(["clean", str(d), "--scratch", mode, "--apply"]) == 0
    rec = _record(job)
    assert {k: rec[k] for k in rec0} == rec0
    (entry,) = rec["cleaned"]
    assert entry["left"] == [] and entry["removed"] == {
        "worker_folders": 0, "claim_files": 0, "block_files": 0, "search_files": 6,
        "pass_files": 3, "chunk_marker": 1}
    kept = {run.BLOCKS_ZIP} if first == "zip" else set()  # no archive of a search alone
    assert _left(job) == SERIAL | {"a.mfj", job.result_path.name} | kept
    if first == "zip":  # which could not be combined again without the size
        with zipfile.ZipFile(d / run.BLOCKS_ZIP) as z:
            assert set(z.namelist()) == {*names, CHUNK_MARKER} | (
                {*STEPS, run.SEARCH_MARKER, *PASS} if mode == "zip" else set())
        assert entry["zipped"] == 40
    assert clean.plan([d]) == []


def test_clean_harvests_whether_the_search_was_shared(tmp_path):
    for name, search in (("a", "shared"), ("b", "own")):
        job = _old(tmp_path, name, split=2, settings=SMALL, search=search)
        (c,) = clean.plan([job.run_dir])
        clean.apply(c)
        assert _record(job)["split"]["search"] == search
        assert not any(job.run_dir.glob("b2max-*"))
