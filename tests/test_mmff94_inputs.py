"""The lookup of each atom's mass and MMFF94 parameters and the nine-column writer
(``mobcal.io.exp6``), and the two sources of their input: a ``.mfj`` in the 2018 MMFF94 layout and
a Tinker pair (``mobcal.io.tinker``). The fixtures are choline; ``tests/data/ion/README.md`` says
how each was made.
"""

from __future__ import annotations

import dataclasses
import json
import math
import shutil
from pathlib import Path

import jsonschema
import pytest

from mobcal import cli, fortran, mmff94, parameters
from mobcal.io import exp6, ion, structure, tinker
from mobcal.io.ion import Conformer, Ion, IonError
from mobcal.io.mfj import Mfj, MfjError
from mobcal.io.structure import StructureError

DATA = Path(__file__).resolve().parent / "data" / "ion"
NINE = DATA / "choline_2018.mfj"
XYZ, KEY = DATA / "choline_tinker.xyz", DATA / "choline_tinker.key"
CHOLINE = fortran.FORTRAN_DIR / "Choline.mfj"


@pytest.fixture(autouse=True)
def one_commit(monkeypatch):
    """git is not asked again for every ion made here."""
    monkeypatch.setattr(fortran, "_commit", lambda *_: "0" * 40)


def rows(text: str) -> list[list[str]]:
    return [s.split() for s in text.splitlines()[6:]]


@pytest.fixture
def typed() -> Ion:
    """Choline with MMFF94 types and no parameters, from the Tinker pair."""
    return structure.convert(structure.read(XYZ), "key", 1).ion


@pytest.fixture
def given() -> Ion:
    return ion.from_mfj(NINE)


def without(i: Ion, *names: str) -> Ion:
    return dataclasses.replace(
        i, columns={k: v for k, v in i.columns.items() if k not in names},
        per_atom={k: v for k, v in i.per_atom.items() if k not in names})


def with_column(i: Ion, name: str, values) -> Ion:
    return dataclasses.replace(
        i, columns={**i.columns, name: {"unit": ion.COLUMNS[name], "source": "a test"}},
        per_atom={**i.per_atom, name: tuple(values)})


# --- the lookup -------------------------------------------------------------------------------

def test_types_alone_are_looked_up_as_the_tables_tokens(typed):
    p = exp6.lookup(typed)
    want = rows(NINE.read_text(encoding="ascii"))
    assert p.looked_up == exp6.COLUMNS
    for name, k in zip(exp6.COLUMNS, (3, 5, 6, 7, 8), strict=True):
        assert p.tokens[name] == tuple(r[k] for r in want), name
        table = "mass.prm" if name == "masses" else "vdw.prm"
        assert p.source[name] == (f"looked up from mmff94_types in {table} of MOBCAL-2018 v1.0 "
                                  f"(SHA-256 {mmff94.RELEASE_SHA256[table]})")


def test_columns_given_win_over_the_types(typed):
    i = typed
    for name, v in zip(exp6.VDW, (9.5, 8.5, 7.5, 6.5), strict=True):
        i = with_column(i, name, [v] * i.atoms)
    p = exp6.lookup(i)
    assert p.looked_up == ("masses",)
    assert p.tokens["mmff94_alpha"] == ("9.5",) * 21 and p.source["mmff94_alpha"] == "a test"
    assert p.tokens["masses"][0] == "14.003"
    # with everything given the types are not read, so one the tables lack is no matter
    full = with_column(with_column(i, "masses", [12.5] * 21), "mmff94_types", [500] * 21)
    assert exp6.lookup(full).looked_up == () and exp6.filled(full) is full
    # masses alone are kept, and the rest looked up
    assert exp6.lookup(with_column(typed, "masses", [12.5] * 21)).looked_up == exp6.VDW


def test_an_unknown_type_is_refused_by_atom(typed):
    types = list(typed.per_atom["mmff94_types"])
    types[2] = 83
    with pytest.raises(IonError, match=r"^atom 3 \(C\): MMFF94 type 83 is not in the tables"):
        exp6.lookup(with_column(typed, "mmff94_types", types))


def test_tinker_numbers_in_the_type_column_are_refused(typed):
    numbers = tinker.read(XYZ.read_text(encoding="ascii")).tinker_types
    with pytest.raises(IonError, match=r"^atom 1 \(N\): MMFF94 type 123 is not in"):
        exp6.lookup(with_column(typed, "mmff94_types", numbers))
    types = list(typed.per_atom["mmff94_types"])
    types[17] = 25  # Tinker's number for an ether or alcohol oxygen
    with pytest.raises(IonError, match=r"^atom 18 is O, and MMFF94 type 25 \(PO4\) is a type of "
                                       r"P; mmff94_types holds MMFF94 types, not the type "):
        exp6.lookup(with_column(typed, "mmff94_types", types))


@pytest.mark.parametrize("left_out", [("mmff94_g",), ("mmff94_alpha", "mmff94_n")])
def test_some_of_the_four_columns_are_refused_with_types_or_without(given, typed, left_out):
    for i in (without(given, *left_out), with_column(without(given, *left_out), "mmff94_types",
                                                     typed.per_atom["mmff94_types"])):
        with pytest.raises(IonError, match=rf"^atoms 1 to 21 have .* and no {left_out[0]}.*; give "
                                           "all four columns"):
            exp6.lookup(i)


@pytest.mark.parametrize("bad, why", [
    (0.0, "atom 5 (C): mmff94_alpha is 0, and an exp-6 calculation needs a positive value"),
    (-1.0, "atom 5 (C): mmff94_alpha is -1,"),
    (math.nan, "atom 5 (C): mmff94_alpha is nan,"),
    (None, "atom 5 (C) has no mmff94_alpha")])
def test_a_value_that_is_missing_or_not_positive_is_refused_by_atom(given, bad, why):
    values = list(given.per_atom["mmff94_alpha"])
    values[4] = bad
    with pytest.raises(IonError) as e:
        exp6.lookup(with_column(given, "mmff94_alpha", values))
    assert str(e.value).startswith(why)


def test_an_ion_with_neither_is_refused_with_the_ways_to_give_them(given):
    with pytest.raises(IonError) as e:
        exp6.lookup(ion.from_mfj(CHOLINE))
    assert str(e.value) == ("the ion has no masses and no MMFF94 parameters, and no MMFF94 types "
                            f"to look them up from; {exp6.ROUTES}")
    with pytest.raises(IonError, match="^the ion has no masses, and no MMFF94 types"):
        exp6.lookup(without(given, "masses"))
    with pytest.raises(IonError, match="^the ion has no MMFF94 parameters, and no MMFF94 types"):
        exp6.lookup(without(given, *exp6.VDW))


def test_filled_declares_what_was_looked_up_and_is_a_valid_ion_file(typed):
    full = exp6.filled(typed)
    assert Ion.parse(full.text()) == full
    jsonschema.Draft202012Validator(json.loads(ion.SCHEMA.read_text(encoding="utf-8"))).validate(
        json.loads(full.text()))
    assert full.columns["mmff94_types"] == typed.columns["mmff94_types"]
    assert full.columns["mmff94_g"] == {"unit": "1", "source": exp6.looked_up_source("mmff94_g")}
    assert full.per_atom["mmff94_alpha"][0] == 1.0 and full.per_atom["masses"][1] == 12.0
    assert exp6.lookup(full).looked_up == ()
    assert exp6.lookup(full).source == exp6.lookup(typed).source


# --- the writer -------------------------------------------------------------------------------

def test_the_writer_gives_the_2018_input_from_types_alone(typed, tmp_path):
    p = exp6.write(typed, tmp_path / "c.mfj")
    assert b"\r" not in p.read_bytes()
    got, want = p.read_text(encoding="latin-1"), NINE.read_text(encoding="ascii")
    assert got.splitlines()[1:6] == ["1", "21", "ang", "calc", "1.0"]
    for a, b in zip(rows(got), rows(want), strict=True):
        assert (a[3], *a[5:]) == (b[3], *b[5:])  # tokens
        assert [float(v) for v in (*a[:3], a[4])] == [float(v) for v in (*b[:3], b[4])]


def test_the_written_file_reads_back(given, tmp_path):
    p = exp6.write(given, tmp_path / "c.mfj")
    back = ion.from_mfj(p)
    assert (back.per_atom, back.conformers, back.symbols) == (
        given.per_atom, given.conformers, given.symbols)
    assert Mfj.read(p) == Mfj.read(CHOLINE)  # what a 12-6 run reads of it


def test_every_conformer_is_written_with_the_parameters(typed):
    c = typed.conformers[0]
    two = dataclasses.replace(typed, conformers=(c, Conformer(
        tuple((x + 1.0, y, z) for x, y, z in c.geometry), c.charges)))
    lines = exp6.text(two).splitlines()
    assert lines[1] == "2" and lines[27] == "coordinate set 2" and len(lines) == 6 + 21 + 1 + 21
    assert lines[28].split()[3:] == lines[6].split()[3:]


def test_the_writer_refuses_an_atom_without_a_charge_and_a_conformer_of_its_own_order(typed):
    c = typed.conformers[0]
    none = dataclasses.replace(typed, charge_mode="none", conformers=(
        Conformer(c.geometry, (*c.charges[:6], None, *c.charges[7:])),))
    with pytest.raises(IonError, match=r"^atom 7 of conformers\[0\] has no charge"):
        exp6.text(none)
    own = dataclasses.replace(typed, conformers=(c, Conformer(
        c.geometry, c.charges, typed.symbols[::-1])))
    with pytest.raises(IonError, match=r"^conformers\[1\] lists its atoms in its own order"):
        exp6.lookup(own)
    with pytest.raises(IonError, match="^label: "):
        exp6.text(dataclasses.replace(typed, label="x" * 31))


# --- a .mfj in the 2018 layout ----------------------------------------------------------------

def _write(lines: list[str], d: Path) -> Path:
    p = d / "x.mfj"
    p.write_text("\n".join(lines) + "\n", encoding="latin-1", newline="\n")
    return p


def test_the_import_keeps_the_columns_and_says_where_each_came_from(given, tmp_path, capsys):
    want = rows(NINE.read_text(encoding="ascii"))
    for name, field in ion.MMFF94_LAYOUT.items():
        assert given.per_atom[name] == tuple(float(r[field - 1]) for r in want)
        assert given.columns[name]["source"] == (f"choline_2018.mfj, column {field} (2018 MMFF94 "
                                                 "layout)")
    assert "mmff94_types" not in given.columns
    out = tmp_path / "c.ion.json"
    assert cli.ccs_ion(["import", str(NINE), "-o", str(out)]) == 0
    assert "from choline_2018.mfj (2018 MMFF94 layout), calc mode" in capsys.readouterr().out
    assert Ion.read(out).per_atom == given.per_atom
    for gas in ("he", "n2"):  # the 12-6 programs' input takes nothing from them
        assert given.mfj(parameters.shipped(gas)) == Mfj.read(CHOLINE)


def test_an_atom_line_without_all_nine_is_refused_by_atom(tmp_path):
    lines = NINE.read_text(encoding="ascii").splitlines()
    lines[9] = " ".join(lines[9].split()[:8])
    with pytest.raises(MfjError, match=r"^line 10: atom 4 does not have the nine fields x y z"):
        ion.from_mfj(_write(lines, tmp_path))
    with pytest.raises(StructureError, match="atom 4 does not have the nine fields"):
        structure.from_mfj(tmp_path / "x.mfj")


def test_a_2012_file_with_words_after_its_fields_still_has_no_columns(tmp_path):
    lines = [s + " one two three four" if k > 5 else s for k, s in
             enumerate(CHOLINE.read_text(encoding="latin-1").splitlines())]
    assert ion.from_mfj(_write(lines, tmp_path)).per_atom == {}


def test_sets_must_agree_on_the_parameters(tmp_path):
    lines = NINE.read_text(encoding="ascii").splitlines()
    lines[1] = "2"
    two = [*lines, "next", *lines[6:]]
    assert len(ion.from_mfj(_write(two, tmp_path)).conformers) == 2
    f = two[29].split()  # atom 2 of set 2
    two[29] = " ".join([*f[:5], "9.9", *f[6:]])
    with pytest.raises(MfjError, match="^line 30: atom 2 of coordinate set 2 has another mass"):
        ion.from_mfj(_write(two, tmp_path))
    two[29], two[28] = two[28], lines[7]  # atoms 1 and 2 exchanged, N and C
    with pytest.raises(MfjError, match="atom 1 of coordinate set 2 has another mass"):
        ion.from_mfj(_write(two, tmp_path))


# --- a Tinker pair ----------------------------------------------------------------------------

def test_the_tinker_pair_is_read(typed):
    s = structure.read(XYZ)
    assert (s.program, s.choices, s.net_charge) == ("Tinker", ("key", "uniform"), None)
    want = Mfj.read(CHOLINE).sets[0]
    assert s.coordinates == tuple((a.x, a.y, a.z) for a in want)
    assert s.charges["key"] == tuple(a.charge for a in want)
    assert typed.per_atom == {"mmff94_types": (34, 1, 1, 1, 1, *(5,) * 11, 1, 6, 5, 5, 21)}
    assert typed.columns["mmff94_types"]["source"] == (
        "the Tinker atom types of choline_tinker.xyz, each as its MMFF94 type in mass.prm of "
        "MOBCAL-2018 v1.0")
    assert typed.columns["charges"]["source"] == "choline_tinker.key, beside choline_tinker.xyz"
    src = typed.import_record["source"]
    assert src["tinker_types"][:2] == [123, 1] and src["comment"] == "choline"
    assert src["key_path"].endswith("choline_tinker.key") and len(src["key_sha256"]) == 64
    assert Ion.parse(typed.text()) == typed


def test_the_command_imports_the_pair(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.ccs_ion(["import", str(XYZ)]) == 2
    assert "choline_tinker.xyz holds key; or uniform" in capsys.readouterr().err
    assert cli.ccs_ion(["import", str(XYZ), "--charges", "key", "--net-charge", "1"]) == 0
    i = Ion.read(tmp_path / "choline_tinker_key.ion.json")
    assert i.mfj(parameters.shipped("he")).sets == Mfj.read(CHOLINE).sets


def test_the_methods_text_names_the_key(typed):
    from mobcal import methods
    assert methods.charges(ion.charges_record(typed)) == "those given in the Tinker .key input"


def test_the_types_stand_without_a_key(tmp_path):
    shutil.copy(XYZ, tmp_path / "c.xyz")
    s = structure.read(tmp_path / "c.xyz")
    assert s.choices == ("uniform",)
    i = structure.convert(s, "uniform", 1).ion
    assert exp6.lookup(i).tokens["masses"][0] == "14.003"


def test_a_common_xyz_is_not_taken_for_tinkers():
    assert tinker.detect(XYZ.read_text(encoding="ascii"))
    for text in ("2\ncomment\nC 0 0 0\nO 1.1 0 0\n", "1\n1 C 0 0 0 1\nC 0 0 0\n", "", "x\n",
                 "2\n\nC 0 0 0\nO 1.1 0 0\n"):
        assert not tinker.detect(text), text


@pytest.mark.parametrize("old, new, why", [
    ("   123     2", "   999     2", r"atom 1 \(N\): Tinker type 999 is not in the mass.prm"),
    ("   123     2", "     1     2", r"atom 1 is N, and Tinker type 1 \(CR\) is a type of C"),
    ("     3  C ", "     4  C ", "line 4: not atom 3 of a Tinker .xyz"),
    ("    0.539000", "         nan", "line 4: 'nan' is not a finite number"),
    ("    21  choline", "    22  choline", "line 1 gives 22 atoms, and 21 lines follow")])
def test_a_tinker_xyz_the_import_refuses(tmp_path, old, new, why):
    text = XYZ.read_text(encoding="ascii")
    assert text.count(old) == 1
    (tmp_path / "c.xyz").write_text(text.replace(old, new), encoding="ascii")
    with pytest.raises(StructureError, match=why):
        structure.read(tmp_path / "c.xyz")


@pytest.mark.parametrize("old, new, why", [
    ("charge -3 ", "# ", "no charge for atom 3$"),
    ("charge -3 ", "charge 3 ", "line 3: `charge 3` is the charge of an atom type"),
    ("charge -3 ", "charge -2 ", "line 3: a second charge for atom 2"),
    ("charge -3 ", "charge -22 ", "line 3: a charge for atom 22 of 21"),
    ("charge -3 -0.017251", "charge -3 x", "line 3: 'x' is not a finite number"),
    ("charge -3 -0.017251", "charge -3", "line 3: 'charge -3' is not")])
def test_a_key_the_import_refuses(tmp_path, old, new, why):
    shutil.copy(XYZ, tmp_path / "c.xyz")
    text = KEY.read_text(encoding="ascii")
    assert text.count(old) == 1
    (tmp_path / "c.key").write_text(text.replace(old, new), encoding="ascii")
    with pytest.raises(StructureError, match=why):
        structure.read(tmp_path / "c.xyz")


def test_the_key_is_read_by_atom_number_and_past_other_keywords():
    lines = KEY.read_text(encoding="ascii").splitlines()
    q = tinker.read_key("\n".join(lines), 21)
    assert tinker.read_key("\n".join(["parameters mmff", *lines[::-1], "CUTOFF 12"]), 21) == q
