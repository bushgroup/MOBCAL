"""The check ``mobcal run`` and the window make before a batch: a program that does not check is
refused in a checkout and an installed program, and runs with a warning when ``MOBCAL_BIN_DIR``
names it. No gfortran: the programs are placeholders beside a ``build.json`` written here."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from mobcal import cli, fortran, run

FAKE = Path(__file__).resolve().parent / "fake_mobcal.py"
CHOLINE = fortran.FORTRAN_DIR / "Choline.mfj"
STALE_HE = "built from a mobcal_He.f that is not the pinned file"


def programs_in(d: Path, *stale: str) -> Path:
    """Placeholder programs in ``d`` with a ``build.json`` that matches them and the pins, but
    for the source of each gas in ``stale``."""
    d.mkdir(parents=True, exist_ok=True)
    recs = {}
    for gas in fortran.GASES:
        name = fortran.binary_name(gas)
        (d / name).write_bytes(b"placeholder " + gas.encode())
        recs[name] = {
            "gas": gas,
            "sha256": fortran._sha256(d / name),
            "source_sha256": "0" * 64 if gas in stale else fortran.SHA256[fortran.SOURCE[gas]],
            "includes": {i: fortran.SHA256[i] for i in fortran.INCLUDES},
            "flags": fortran.flags() + ["-fno-automatic"],
        }
    (d / fortran.MANIFEST).write_text(json.dumps({"binaries": recs}), encoding="utf-8")
    return d


@pytest.fixture
def checkout(tmp_path, monkeypatch) -> Path:
    """A source checkout whose ``build/fortran`` is in ``tmp_path``; returns that directory."""
    monkeypatch.delenv("MOBCAL_BIN_DIR", raising=False)
    monkeypatch.setattr(fortran, "ROOT", tmp_path)
    return tmp_path / "build" / "fortran"


@pytest.fixture
def stand_in(monkeypatch) -> None:
    """The stand-in in place of the program found, for a batch with no launcher of its own."""
    monkeypatch.setattr(run, "default_launcher", lambda job: [sys.executable, str(FAKE), job.gas])


def mobcal_run(out: Path, *args: str) -> int:
    return cli.main(["run", str(CHOLINE), "--out", str(out), "--workers", "1", *args])


@pytest.mark.parametrize("installed, found", [
    (("ucrt64",), "ucrt64"), (("mingw64",), "mingw64"), (("mingw64", "ucrt64"), "ucrt64"),
    ((), None)])
def test_gfortran_in_the_default_folders_of_msys2(tmp_path, monkeypatch, installed, found):
    names = [str(d).split("\\")[2] for d in fortran.MSYS2_BINS]  # not .parent: no "\\" on POSIX
    assert names == ["ucrt64", "mingw64"]
    monkeypatch.setattr(fortran, "MSYS2_BINS", tuple(tmp_path / n / "bin" for n in names))
    for name in installed:
        (tmp_path / name / "bin").mkdir(parents=True)
        (tmp_path / name / "bin" / "gfortran.exe").touch()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(fortran.shutil, "which", lambda name: None)
    want = found and str(tmp_path / found / "bin" / "gfortran.exe")
    assert fortran.find_gfortran() == want


def test_only_the_gas_asked_for_is_checked(checkout):
    programs_in(checkout, "n2")
    assert not fortran.check_programs("he").problems
    assert fortran.check_programs("he").message == ""
    assert fortran.check_programs("n2").refused
    assert len(fortran.verify_binaries(checkout)) == 1


def test_a_checkout_is_told_to_build_and_an_installed_program_to_reinstall(checkout, monkeypatch):
    programs_in(checkout, "he")
    p = fortran.check_programs("he")
    assert p.refused and STALE_HE in p.message and p.message.endswith("run `mobcal build`")
    monkeypatch.setattr(fortran, "frozen", lambda: True)
    monkeypatch.setattr(fortran, "binary_dir", lambda: checkout)
    assert fortran.check_programs("he").message.endswith("reinstall MOBCAL")


def test_mobcal_run_refuses_before_any_run_directory(checkout, tmp_path, capsys):
    programs_in(checkout, "he")
    assert mobcal_run(tmp_path / "out") == 2
    err = capsys.readouterr().err
    assert err.startswith("error: the helium program in ") and STALE_HE in err
    assert not (tmp_path / "out").exists()


def test_mobcal_run_refuses_programs_with_no_build_record(checkout, tmp_path, capsys):
    programs_in(checkout)
    (checkout / fortran.MANIFEST).unlink()
    assert mobcal_run(tmp_path / "out") == 2
    assert "no readable build.json" in capsys.readouterr().err


@pytest.mark.parametrize("stale", [(), ("he",)])
def test_under_mobcal_bin_dir_it_warns_runs_and_records(tmp_path, monkeypatch, capsys, stand_in,
                                                        stale):
    monkeypatch.setenv("MOBCAL_BIN_DIR", str(programs_in(tmp_path / "bin", *stale)))
    assert mobcal_run(tmp_path / "out") == 0
    err = capsys.readouterr().err
    [record] = (tmp_path / "out").glob(f"*/{run.RECORD_JSON}")
    binary = json.loads(record.read_text(encoding="utf-8"))["binary"]
    if stale:
        assert err.startswith("warning: the helium program in ") and "MOBCAL_BIN_DIR" in err
        assert binary["problems"] == [f"{fortran.binary_name('he')}: {STALE_HE}"]
    else:
        assert "warning" not in err and "problems" not in binary
