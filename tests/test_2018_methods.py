"""The methods ``2018-he`` and ``2018-n2`` through the package: the runs a user makes of the
MMFF94/exp-6 potential, from the command line's batch to the result file.

``test_exp6`` holds the programs to the outputs of 2017 and 2018, whole, in run directories it
makes by hand. Here the driver is held to the same directories, byte for byte, so that a run of
either method at the references' seed is that calculation, and one run per gas goes through the
real binary, divided, to the reference's cross section (nitrogen under the ``nitrogen`` marker).
The rest runs on the stand-in: which inputs are refused and what the refusal says, an ion file's
staged file, the labels, a table of one's own, the result file and back, and the estimate.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import pytest

import gate
from mobcal import cli, estimate, fortran, methods, mmff94, parameters, run, settings
from mobcal.io import exp6 as nine
from mobcal.io import ion, result, structure
from mobcal.io.infile import InFile
from mobcal.io.outfile import OutFile
from mobcal.parameters import exp6, tables
from mobcal.run import Job, run_one

DATA = Path(__file__).resolve().parent / "data"
FAKE = Path(__file__).resolve().parent / "fake_mobcal.py"
CHOLINE = fortran.FORTRAN_DIR / "Choline.mfj"
TINKER = DATA / "ion" / "choline_tinker.xyz"
METHOD = {"he": "2018-he", "n2": "2018-n2"}
LABEL = {"he": "choline_2018-he-1000-ranlux-exp6-t298-imp100",
         "n2": "choline_2018-n2-1000-ranlux-exp6-t298-imp50"}


def launcher(job: Job) -> list[str]:
    return [sys.executable, str(FAKE), job.gas]


def jobs(tmp_path: Path, inp: Path, *argv: str) -> tuple[Job, ...]:
    return tuple(cli.batch_from_args(cli.parser().parse_args(
        ["run", str(inp), "--out", str(tmp_path / "runs"), *argv])).jobs())


@pytest.fixture
def typed(tmp_path) -> Path:
    """Choline's ion file from its Tinker .xyz: MMFF94 types, no parameters."""
    s = structure.read(TINKER)
    return structure.write(structure.convert(s, "key", 1), tmp_path / "typed.ion.json")


# --- the calculation of the 2018 programs ----------------------------------------------------

@pytest.mark.parametrize("gas", fortran.GASES)
def test_the_method_stages_the_directory_the_references_were_made_from(tmp_path, gas):
    job, = jobs(tmp_path, gate.CHOLINE_2018, "--method", METHOD[gas], "--seeds",
                str(gate.SEED_2018))
    assert job.label == LABEL[gas] and job.exp6 and job.method == METHOD[gas]
    table = job.table()
    d, hand = tmp_path / "driver", tmp_path / "hand"
    run._prepare(job, d, None, table, run.stage(job.input, table))
    hand.mkdir()
    (hand / job.staged).write_bytes(gate.CHOLINE_2018.read_bytes())
    InFile(job.staged, run.OUTPUT_NAME, gate.SEED_2018, None, "ranlux").write(hand)
    exp6.shipped(gas).render(hand)
    settings.resolve(**gate.SETTINGS_2018[gas]).render(hand)
    a, b = ({p.name: p.read_bytes() for p in x.iterdir()} for x in (d, hand))
    assert a == b


def _reference_run(tmp_path: Path, pool, gas: str, gfortran, tmp_path_factory) -> None:
    if gas not in pool.binaries:
        pool.binaries[gas] = fortran.build(gas, tmp_path_factory.mktemp(f"bin-{gas}"),
                                           gfortran).binary
    job, = jobs(tmp_path, gate.CHOLINE_2018, "--method", METHOD[gas], "--seeds",
                str(gate.SEED_2018))
    r = run_one(dataclasses.replace(job, split=4), lambda j: [str(pool.binaries[j.gas])])
    ref = OutFile.read(gate.MOBCAL_2018 / gate.REFERENCE_2018[gas]).cross_sections
    assert r.ok, r.message
    assert r.cross_sections == pytest.approx(ref, rel=1e-3)
    if gate.platform_key() in gate.strict_platforms():
        assert r.cross_sections == ref
    got = result.Result.read(job.result_path)
    assert got.method.key == METHOD[gas] and set(got.doc["results"]["cross_sections"]) == {"TM"}


def test_the_helium_method_gives_the_reference_cross_section(tmp_path, pool, gfortran,
                                                             tmp_path_factory):
    _reference_run(tmp_path, pool, "he", gfortran, tmp_path_factory)


@pytest.mark.nitrogen
def test_the_nitrogen_method_gives_the_reference_cross_section(tmp_path, pool, gfortran,
                                                               tmp_path_factory):
    _reference_run(tmp_path, pool, "n2", gfortran, tmp_path_factory)


# --- what the input must carry ----------------------------------------------------------------

@pytest.mark.parametrize("gas", fortran.GASES)
@pytest.mark.parametrize("inp, lacks", [
    (CHOLINE, "Choline.mfj: its atom lines carry no mass and MMFF94 parameters; "),
    (DATA / "ion" / "choline.ion.json", "choline.ion.json: the ion has no masses and no MMFF94 "
                                        "parameters, and no MMFF94 types to look them up from; "),
])
def test_an_ion_without_the_parameters_is_refused_with_the_ways_to_give_them(
        tmp_path, capsys, monkeypatch, gas, inp, lacks):
    r = run_one(jobs(tmp_path, inp, "--method", METHOD[gas])[0], launcher)
    assert not r.ok and r.message == f"input refused: {lacks}{nine.ROUTES}"
    # the command looks for the program before it reads the input, which it then refuses unstarted
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / fortran.binary_name(gas)).touch(mode=0o755)
    monkeypatch.setenv("MOBCAL_BIN_DIR", str(tmp_path / "bin"))
    assert cli.main(["run", str(inp), "--method", METHOD[gas], "--out",
                     str(tmp_path / "cli")]) == 1
    assert nine.ROUTES in capsys.readouterr().out


def test_an_atom_whose_parameters_are_not_positive_is_refused(tmp_path):
    lines = gate.CHOLINE_2018.read_text(encoding="ascii").splitlines()
    f = lines[8].split()
    f[5] = "0.0"
    lines[8] = " ".join(f)
    bad = tmp_path / "bad.mfj"
    bad.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    r = run_one(jobs(tmp_path, bad, "--method", "2018-he")[0], launcher)
    assert not r.ok and "bad.mfj: atom 3: alpha is 0, and an exp-6 calculation needs" in r.message


def test_an_ion_file_with_types_stages_the_nine_columns_export_writes(tmp_path, typed, capsys):
    i = ion.Ion.read(typed)
    for gas in fortran.GASES:
        job, = jobs(tmp_path, typed, "--method", METHOD[gas])
        assert run.stage(typed, job.table()).data == nine.text(i).encode("latin-1")
        assert run_one(job, launcher).ok
        assert (job.run_dir / job.staged).read_text(encoding="latin-1") == nine.text(i)
    out = tmp_path / "typed.mfj"
    assert cli.ccs_ion(["export", str(typed), "--parameters", "2018", "-o", str(out)]) == 0
    assert "the nine columns of the 2018 MMFF94 programs" in capsys.readouterr().out
    assert out.read_text(encoding="latin-1") == nine.text(i)
    # the same ion under an element method stages the 2012 layout
    old, = jobs(tmp_path, typed, "--method", "2012-he")
    assert run.stage(typed, old.table()).data == i.mfj(old.table()).text().encode("latin-1")
    # and one that carries no types cannot be exported in nine columns
    capsys.readouterr()
    assert cli.ccs_ion(["export", str(DATA / "ion" / "choline.ion.json"), "--parameters",
                        "2018", "-o", str(tmp_path / "no.mfj")]) == 2
    assert nine.ROUTES in capsys.readouterr().err and not (tmp_path / "no.mfj").exists()


def test_import_takes_an_element_by_its_mmff94_type(tmp_path, capsys):
    """Chlorine, bromine and iodine have MMFF94 types and no row in an element table."""
    by_element = {}
    for r in mmff94.records():
        by_element.setdefault(r.element, r.tinker)
    for symbol in ("Cl", "Br", "I"):
        x = tmp_path / f"h{symbol}.xyz"
        x.write_text(f"2 test\n1 {symbol} 0.0 0.0 0.0 {by_element[symbol]} 2\n"
                     f"2 H 1.6 0.0 0.0 {by_element['H']} 1\n", encoding="utf-8", newline="\n")
        out = tmp_path / f"h{symbol}.ion.json"
        argv = ["import", str(x), "--charges", "uniform", "--net-charge", "1", "-o", str(out)]
        assert cli.ccs_ion(argv) == 2
        assert "--mmff94" in capsys.readouterr().err and not out.exists()
        assert cli.ccs_ion([*argv, "--mmff94"]) == 0
        assert "every element with an MMFF94 type" in capsys.readouterr().out
        for gas in fortran.GASES:
            assert run_one(jobs(tmp_path, out, "--method", METHOD[gas])[0], launcher).ok
        # a nine-column .mfj of it is read back, its elements named from the masses
        m = tmp_path / f"h{symbol}.mfj"
        nine.write(ion.Ion.read(out), m)
        assert cli.ccs_ion(["import", str(m), "--mmff94", "-o", str(out), "--force"]) == 0
        assert ion.Ion.read(out).symbols == (symbol, "H")
        a, b = (nine.text(ion.Ion.read(out)), m.read_text(encoding="latin-1"))
        assert [[*map(float, s.split())] for s in a.splitlines()[6:]] == \
            [[*map(float, s.split())] for s in b.splitlines()[6:]]
        capsys.readouterr()


# --- tables, labels, the result file, the estimate ---------------------------------------------

def test_a_table_of_ones_own_is_a_method_of_ones_own(tmp_path):
    toml = tmp_path / "mine.toml"
    toml.write_text(exp6.shipped_path("he").read_text(encoding="utf-8").replace(
        'distance = "0.98"', 'distance = "0.97"'), encoding="utf-8", newline="\n")
    by_table, = jobs(tmp_path, gate.CHOLINE_2018, "--method", "2018-he", "--parameters",
                     str(toml))
    sha = tables.load(toml).sha256
    assert by_table.exp6 and by_table.method == "custom"
    assert by_table.label == \
        f"choline_2018-he-5013489-ranlux-exp6-{sha[:8]}-t298-imp100"
    m = methods.save(tmp_path / "mine", "Mine", "he", toml, "ranlux", by_table.settings)
    assert m.exp6 and not m.table.shipped and methods.load(m.path).table == m.table
    by_method, = jobs(tmp_path, gate.CHOLINE_2018, "--method", str(m.path))
    assert by_method.label == by_table.label and by_method.method == "Mine"
    assert m.table.render(tmp_path).read_text(encoding="ascii").endswith("0.97 0.81\n")
    with pytest.raises(cli.UsageError):
        jobs(tmp_path, gate.CHOLINE_2018, "--method", "2018-n2", "--parameters", str(toml))


def test_a_method_document_with_a_changed_exp6_table_is_refused(tmp_path):
    doc = json.loads(methods.shipped_path("2018-he").read_text(encoding="utf-8"))
    doc["name"] = "Changed"
    doc["mobcal"]["parameters"]["scale"]["energy"] = "0.82"
    p = tmp_path / "changed.method.json"
    p.write_text(methods.dumps(doc), encoding="utf-8", newline="\n")
    with pytest.raises(methods.MethodError):
        methods.load(p)


@pytest.mark.parametrize("gas", fortran.GASES)
def test_the_result_file_unpacks_into_the_same_calculation(tmp_path, gas, typed):
    job, = jobs(tmp_path, typed, "--method", METHOD[gas], "--seeds", "1000")
    assert run_one(job, launcher).ok
    r = result.Result.read(job.result_path)
    assert r.record()["parameters"]["form"] == "exp6"
    assert set(r.doc["results"]["cross_sections"]) == {"TM"}
    u = result.unpack(r, tmp_path / "u")
    assert u.ion.identical and u.method.identical and u.staged
    again, = jobs(tmp_path, u.ion.path, *u.rerun[3:])
    assert again.label.split("-")[1:] == job.label.split("-")[1:]
    assert run.stage(again.input, again.table()).data == run.stage(typed, job.table()).data
    text = methods.text([json.loads((job.run_dir / "record.json").read_text(encoding="utf-8"))])
    assert "MMFF94/exp-6 method" in text and "Lee, J. W." in text
    assert "Campuzano, I.;" not in text  # the model's paper, not the 2012 one
    assert "hard-sphere" not in text


def test_the_estimate_costs_an_exp6_run_by_its_own_points():
    for gas in fortran.GASES:
        old, new = estimate.cost(21, 1, gas), estimate.cost(21, 1, gas, exp6=True)
        assert new.trajectories > old.trajectories  # an exponential per atom
        assert estimate.model_of(gas, True) == f"{gas}-exp6"
    # no projection pass, so inum moves nothing
    few = settings.resolve(inum=1000)
    assert estimate.cost(21, 1, "he", few, exp6=True) == estimate.cost(21, 1, "he", exp6=True)
    assert estimate.cost(21, 1, "he", few) != estimate.cost(21, 1, "he")


def test_the_set_names_of_both_kinds(tmp_path):
    assert tables.names("he") == ("2012", "2000", "2018")
    assert tables.names("n2") == ("2012", "2018")
    for gas in fortran.GASES:
        for name in tables.names(gas):
            t = tables.shipped(gas, name)
            assert t.sha256 == tables.pin(gas, name) and t.set_name == name
            assert tables.is_exp6(t) == (name == "2018")
            assert tables.from_document(t.document(), "here", gas).render(tmp_path)
            assert cli.main(["render-parameters", gas, str(tmp_path / gas), "--parameters",
                             name]) == 0
            assert (tmp_path / gas / parameters.RENDERED).read_bytes() == \
                ("\n".join(t.lines()) + "\n").encode("ascii")
