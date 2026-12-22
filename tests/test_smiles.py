"""MMFF94 types from a SMILES (``mobcal.io.smiles``, ``ccs-ion type``), on choline and on small ions
whose geometries are written here. RDKit is in the dev group, so these run wherever the suite does.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

from mobcal import cli, fortran, mmff94
from mobcal.io import exp6, ion, smiles, structure
from mobcal.io.ion import Conformer, Ion, IonError

DATA = Path(__file__).resolve().parent / "data" / "ion"
CHOLINE = "C[N+](C)(C)CCO"
TYPES = (34, 1, 1, 1, 1, *(5,) * 11, 1, 6, 5, 5, 21)  # what the Tinker fixture gives


@pytest.fixture(autouse=True)
def one_commit(monkeypatch):
    monkeypatch.setattr(fortran, "_commit", lambda *_: "0" * 40)


@pytest.fixture
def choline() -> Ion:
    return ion.from_mfj(fortran.FORTRAN_DIR / "Choline.mfj")


def made(atoms: str, z: int) -> Ion:
    """An ion from ``symbol x y z`` lines, its charge spread evenly."""
    rows = [s.split() for s in atoms.strip().splitlines()]
    n = len(rows)
    return Ion("test", z, "angstrom", 1.0, "calc", tuple(r[0] for r in rows),
               (Conformer(tuple(tuple(map(float, r[1:])) for r in rows), (z / n,) * n),),
               ion.written_by(), {"charges": {"unit": "e", "source": "even"}})


# Protonated formamidine, planar and symmetric: two N with the same bonds, drawn as one amine and
# one iminium. MMFF94 has one type for both (NCN+), so nothing is left open.
FORMAMIDINIUM = made("""
C  0.000  0.420 0.0
N  1.155 -0.200 0.0
N -1.155 -0.200 0.0
H  0.000  1.505 0.0
H  1.200 -1.210 0.0
H  2.015  0.330 0.0
H -1.200 -1.210 0.0
H -2.015  0.330 0.0
""", 1)
# Protonated formic acid: two OH, drawn as OH (6) and =OH+ (51), which the geometry cannot tell.
FORMIC = made("""
C  0.000  0.420 0.0
O  1.080 -0.230 0.0
O -1.080 -0.230 0.0
H  0.000  1.510 0.0
H  1.020 -1.210 0.0
H -1.020 -1.210 0.0
""", 1)
WATER_NA = made("""
O  0.000  0.000 0.0
Na 1.900  0.000 0.0
H -0.590  0.760 0.0
H -0.590 -0.760 0.0
""", 1)


def test_choline_gets_the_types_and_parameters_of_the_other_routes(choline):
    import rdkit
    t = smiles.assign(choline, CHOLINE)
    assert t.ion.per_atom == {"mmff94_types": TYPES} and t.interchangeable == ()
    assert t.ion.columns["mmff94_types"] == {
        "unit": "1", "source": f"assigned by RDKit {rdkit.__version__} from the SMILES {CHOLINE}"}
    assert t.ion.conformers == choline.conformers and t.ion.columns["charges"]
    want = ion.from_mfj(DATA / "choline_2018.mfj")
    assert exp6.filled(t.ion).per_atom == {**want.per_atom, "mmff94_types": TYPES}
    assert Ion.parse(t.ion.text()) == t.ion
    jsonschema.Draft202012Validator(json.loads(ion.SCHEMA.read_text(encoding="utf-8"))).validate(
        json.loads(t.ion.text()))


def test_the_order_of_the_atoms_and_of_the_smiles_do_not_matter(choline):
    c = choline.conformers[0]
    back = dataclasses.replace(choline, symbols=choline.symbols[::-1], conformers=(
        Conformer(c.geometry[::-1], c.charges[::-1]),))
    for s in (CHOLINE, "OCC[N+](C)(C)C"):
        assert smiles.assign(back, s).ion.per_atom["mmff94_types"] == TYPES[::-1]


def test_bohr_and_the_correction_factor_are_applied_before_distances(choline):
    c = choline.conformers[0]
    scaled = dataclasses.replace(choline, units="bohr", correction_factor=0.5, conformers=(
        Conformer(tuple(tuple(v / 0.52917706 / 0.5 for v in xyz) for xyz in c.geometry),
                  c.charges),))
    assert smiles.assign(scaled, CHOLINE).ion.per_atom["mmff94_types"] == TYPES


@pytest.mark.parametrize("given, why", [
    ("C[N", r"RDKit cannot read the SMILES 'C\[N'"),
    (" ", "RDKit cannot read the SMILES ' '"),
    ("CN(C)CCO", r"the SMILES is C4 H11 N1 O1 with its hydrogens, and the ion is C5 H14 N1 O1"),
    ("C[N+](C)(C)CC[O-]", "the SMILES is C5 H13 N1 O1 with its hydrogens"),
    ("CC[N+](C)(C)CO", r"not bonded in the geometry as in the SMILES \(20 bonds against 20"),
    ("CC(O)C[NH+](C)C", "not bonded in the geometry as in the SMILES"),
    ("C[NH2+]C(C)(C)CO", "not bonded in the geometry as in the SMILES")])
def test_a_smiles_that_is_not_of_the_ion_is_refused(choline, given, why):
    with pytest.raises(IonError, match=why):
        smiles.assign(choline, given)


def test_the_charge_must_be_the_ions(choline):
    neutral = dataclasses.replace(choline, molecular_charge=0)
    with pytest.raises(IonError, match=r"the SMILES has a charge of \+1, and the ion \+0"):
        smiles.assign(neutral, CHOLINE)
    with pytest.raises(IonError, match="does not say the net charge"):
        smiles.assign(dataclasses.replace(choline, molecular_charge=None), CHOLINE)


def test_an_ion_with_types_or_parameters_is_refused(choline):
    typed = smiles.assign(choline, CHOLINE).ion
    with pytest.raises(IonError, match=r"already carries mmff94_types \(assigned by RDKit"):
        smiles.assign(typed, CHOLINE)
    with pytest.raises(IonError, match="the ion carries mmff94_alpha, .* types would change noth"):
        smiles.assign(ion.from_mfj(DATA / "choline_2018.mfj"), CHOLINE)


def test_every_conformer_must_have_the_same_bonds(choline):
    c = choline.conformers[0]
    two = dataclasses.replace(choline, conformers=(c, c))
    assert len(smiles.assign(two, CHOLINE).ion.conformers) == 2
    far = list(c.geometry)
    far[20] = (9.0, 9.0, 9.0)  # the hydroxyl H
    with pytest.raises(IonError, match=r"^atoms 18 and 21 are bonded in one of conformers\[0\] and "
                                       r"conformers\[1\] and not in the other"):
        smiles.assign(dataclasses.replace(two, conformers=(c, Conformer(tuple(far), c.charges))),
                      CHOLINE)
    own = Conformer(c.geometry, c.charges, choline.symbols[::-1])
    with pytest.raises(IonError, match="a conformer lists its atoms in its own order"):
        smiles.assign(dataclasses.replace(choline, conformers=(c, own)), CHOLINE)


def test_atoms_whose_types_could_be_exchanged_are_named():
    t = smiles.assign(FORMIC, "C(=[OH+])O")
    types = t.ion.per_atom["mmff94_types"]
    assert sorted(types[1:3]) == [6, 51]
    assert t.interchangeable == ((2, 3), (5, 6))  # the two O and the H on each
    t = smiles.assign(FORMAMIDINIUM, "C(=[NH2+])N")
    assert t.ion.per_atom["mmff94_types"][1:3] == (55, 55) and t.interchangeable == ()


def test_a_metal_ion_is_never_bonded():
    t = smiles.assign(WATER_NA, "[Na+].O")
    assert t.ion.per_atom["mmff94_types"] == (70, 93, 31, 31)
    with pytest.raises(IonError, match="the SMILES bonds Na to another atom"):
        smiles.assign(WATER_NA, "[Na][OH2+]")


def test_the_table_names_each_type(choline):
    lines = smiles.assign(choline, CHOLINE).table().splitlines()
    assert len(lines) == 21 and lines[0].split() == ["1", "N", "34", mmff94.types()[34].symbol]


def test_the_command(choline, tmp_path, capsys):
    p = choline.write(tmp_path / "c.ion.json")
    assert cli.ccs_ion(["type", str(p), "--smiles", CHOLINE]) == 0
    out = capsys.readouterr()
    assert "c_mmff94.ion.json: the MMFF94 type of 21 atoms, assigned by RDKit 20" in out.out
    assert "     1  N   34  NR+" in out.out and out.err == ""
    i = Ion.read(tmp_path / "c_mmff94.ion.json")
    assert i.per_atom["mmff94_types"] == TYPES
    assert Ion.read(p) == choline  # the source is not touched
    assert cli.ccs_ion(["type", str(p), "--smiles", CHOLINE]) == 2
    assert "exists; not replacing it" in capsys.readouterr().err
    assert cli.ccs_ion(["type", str(p), "--smiles", CHOLINE, "--force"]) == 0
    assert cli.ccs_ion(["type", str(p), "--smiles", "CCO", "-o", str(tmp_path / "x.ion.json")]) == 2
    assert not (tmp_path / "x.ion.json").exists()
    assert cli.ccs_ion(["type", str(DATA / "choline.mfj"), "--smiles", CHOLINE]) == 2
    assert "reads and writes ion files" in capsys.readouterr().err


def test_the_command_notes_types_that_could_be_exchanged(tmp_path, capsys):
    p = FORMIC.write(tmp_path / "f.ion.json")
    assert cli.ccs_ion(["type", str(p), "--smiles", "C(=[OH+])O"]) == 0
    assert "note: atoms 2, 3 have the same bonds and got types " in capsys.readouterr().err


def test_without_rdkit_the_command_says_how_to_get_it(choline, monkeypatch):
    monkeypatch.setitem(sys.modules, "rdkit", None)
    with pytest.raises(IonError, match="needs RDKit, which this Python environment does not have"):
        smiles.assign(choline, CHOLINE)


def test_an_rdkit_that_does_not_load_is_not_called_missing(choline, monkeypatch):
    import rdkit.Chem
    monkeypatch.delattr(rdkit.Chem, "rdForceFieldHelpers", raising=False)
    monkeypatch.setitem(sys.modules, "rdkit.Chem.rdForceFieldHelpers", None)
    with pytest.raises(IonError, match="^RDKit is here and does not load: "):
        smiles.assign(choline, CHOLINE)


def test_nothing_else_loads_rdkit():
    code = ("import sys; from mobcal import cli, run, selfcheck; from mobcal.io import exp6; "
            "from mobcal.io import smiles, structure; cli.main(['version']); "
            "print('rdkit' in sys.modules)")
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          timeout=120, check=True)
    assert proc.stdout.split("\n")[-2] == "False"


def test_an_import_then_types_then_the_nine_columns(tmp_path):
    """The whole route, from an ORCA output to the 2018 input."""
    qm = Path(__file__).resolve().parent / "data" / "qm" / "orca" / "choline_sp" / "choline_sp.out"
    i = smiles.assign(structure.convert(structure.read(qm), "chelpg").ion, CHOLINE).ion
    back = ion.from_mfj(exp6.write(i, tmp_path / "c.mfj"))
    assert back.conformers[0].charges == i.conformers[0].charges
    assert sorted(back.per_atom["mmff94_alpha"]) == sorted(
        ion.from_mfj(DATA / "choline_2018.mfj").per_atom["mmff94_alpha"])
