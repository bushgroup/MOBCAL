"""The element tables: the TOML files are checked, pinned, and rendered as the program reads them.

That the files hold the 2012 numbers is proved elsewhere: ``test_elements.py`` reads every row
of the rendered table back through the program's own reader and holds it, bit for bit, to what
the 2012 source's ``if(imass(iatom).eq.NN)`` chains computed. Here: the two expressions fold as
the compiler folds them, the files verify against their pins, the rendered table has the shape
the reader expects, and every rule of the schema refuses what it should, naming where.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

from mobcal import ROOT, cli, fortran, methods, mmff94, parameters, run
from mobcal.parameters import ParameterError, exp6

# --- the files' literals and the rendered tokens --------------------------------------------

@pytest.mark.parametrize("gas", fortran.GASES)
def test_every_literal_renders_verbatim(gas):
    ps = parameters.shipped(gas)
    for e in ps.elements:
        for c, tok in zip(parameters.COLUMNS, e.tokens()[1:], strict=True):
            if getattr(e, c) not in parameters.EXPRESSIONS:
                assert tok == getattr(e, c)
    assert [c in parameters.EXPRESSIONS for e in ps.elements for c in
            (e.mass, e.epsilon, e.sigma, e.rhs)].count(True) == (1 if gas == "he" else 0)


# --- the two expressions --------------------------------------------------------------------

# Each expression as the 2012 source writes it, compiled and folded by gfortran 16.2.0 (MSYS2,
# Rev3) under the recorded flags, Windows 11, 2026-10-22, printed as its 64-bit pattern; the
# same measurement read every rendered token of both files back at run time by its declared
# kind and found all 80 bit-identical to the compiled constants (lab record, task 14).
COMPILED_FOLDS = {
    "3.97d0/1.12246d0": "400c4b84c985e8c9",
    "4.2d0*0.01036427d0": "3fa6498e35daa4c9",
}


def _bits(x: float) -> str:
    return struct.pack(">d", x).hex()


@pytest.mark.parametrize("expr", parameters.EXPRESSIONS)
def test_an_expression_renders_to_the_compiled_fold(expr):
    assert _bits(parameters.evaluate(expr)) == COMPILED_FOLDS[expr]
    tok = parameters.rendered_token(expr)
    assert re.fullmatch(r"\d\.\d{16}d[+-]\d\d", tok), tok  # 17 significant digits
    assert _bits(float(tok.replace("d", "e"))) == COMPILED_FOLDS[expr]


def test_the_rendered_expressions():
    assert parameters.rendered_token("3.97d0/1.12246d0") == "3.5368743652335053d+00"
    assert parameters.rendered_token("4.2d0*0.01036427d0") == "4.3529933999999999d-02"


# --- the files and their pins ---------------------------------------------------------------

def test_every_shipped_file_is_pinned_and_verifies():
    files = [f for sets in parameters.SETS.values() for f in sets.values()]
    assert sorted(parameters.SHA256) == sorted(files)  # one pin per set, no file twice
    assert parameters.verify() == []
    for gas in fortran.GASES:
        ps = parameters.shipped(gas)
        assert ps.shipped and ps.sha256 == parameters.SHA256[parameters.FILES[gas]]
        assert ps.set_name == parameters.DEFAULT
        for name in parameters.names(gas):
            ps = parameters.shipped(gas, name)
            assert ps.shipped and ps.set_name == name
            assert ps.sha256 == parameters.SHA256[parameters.SETS[gas][name]]


def test_the_sets_each_gas_ships():
    # The 2012 tables are the default for both gases; helium has the 2000 table besides.
    assert parameters.DEFAULT == "2012"
    assert parameters.FILES == {"he": "mobcal_He.toml", "n2": "mobcal_N2.toml"}
    assert parameters.names("he") == ("2012", "2000") and parameters.names("n2") == ("2012",)
    assert parameters.names() == ("2012", "2000")
    he_2000 = parameters.PARAMETERS_DIR / "mobcal_He_2000.toml"
    assert parameters.shipped_path("he", "2000") == he_2000
    assert parameters.shipped_path("n2") == parameters.default_path("n2")
    with pytest.raises(ParameterError, match="no shipped N2 set is named '2000'; the shipped "
                                             "N2 sets are 2012"):
        parameters.shipped("n2", "2000")
    with pytest.raises(ValueError, match="gas must be one of"):
        parameters.names("ar")


def test_path_for_takes_a_set_name_or_a_path(tmp_path):
    assert parameters.path_for(None, "he") == parameters.default_path("he")
    assert parameters.path_for("2012", "n2") == parameters.default_path("n2")
    assert parameters.path_for("2000", "he").name == "mobcal_He_2000.toml"
    assert parameters.path_for(str(tmp_path / "2000"), "he") == tmp_path / "2000"
    assert parameters.path_for("mine.toml", "he") == Path("mine.toml")
    with pytest.raises(ParameterError, match="no shipped N2 set"):
        parameters.path_for("2000", "n2")


def test_the_installer_bundles_every_shipped_file():
    spec = (ROOT / "packaging" / "mobcal.spec").read_text(encoding="utf-8")
    want = re.search(r"^_want = \{(.*?)\}$", spec, re.M | re.S).group(1)
    assert {s.strip().strip('"') for s in want.split(",")} == {
        *parameters.SHA256, *exp6.SHA256,
        *(f"{k}{methods.SUFFIX}" for k in methods.SHA256),
        *mmff94.SHA256,
        *(s.name for s in run.SCHEMAS)}


def test_verify_catches_a_changed_or_missing_file(tmp_path):
    for name in parameters.SHA256:
        (tmp_path / name).write_bytes((parameters.PARAMETERS_DIR / name).read_bytes())
    assert parameters.verify(tmp_path) == []
    p = tmp_path / "mobcal_N2.toml"
    p.write_bytes(p.read_bytes().replace(b'"0.4020"', b'"0.4020d0"'))
    (tmp_path / "mobcal_He.toml").unlink()
    problems = parameters.verify(tmp_path)
    assert problems[0] == "mobcal_He.toml: missing"
    assert problems[1].startswith("mobcal_N2.toml: sha256 ")


def test_a_copy_loads_but_is_not_shipped(tmp_path):
    p = tmp_path / "mine.toml"
    text = parameters.default_path("he").read_text(encoding="utf-8")
    p.write_text(text.replace('name = "MOBCAL 2012 helium"', 'name = "my helium"'),
                 encoding="utf-8")
    ps = parameters.load(p, gas="he")
    assert ps.name == "my helium" and not ps.shipped
    assert ps.record() == {"path": str(p), "name": "my helium", "format": 1, "gas": "He",
                           "sha256": ps.sha256, "shipped": False, "rendered": "parameters.tab"}


# --- the rendered table ---------------------------------------------------------------------

def test_the_rendered_helium_table(tmp_path):
    ps = parameters.shipped("he")
    out = ps.render(tmp_path)
    assert out == tmp_path / "parameters.tab"
    data = out.read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")
    lines = data.decode("ascii").splitlines()
    assert lines[:4] == [f"MOBCAL-LJ 1 He MOBCAL_2012_helium {ps.sha256}", "8 8 8 8", "9",
                         "1 1.008d0 0.6175d-03 2.2610d0 2.2d0"]
    assert lines[8] == "23 22.99d0 0.0278d-3 3.5368743652335053d+00 2.853d0"
    assert len(lines) == 3 + 9


def test_the_rendered_nitrogen_table(tmp_path):
    ps = parameters.shipped("n2")
    lines = ps.render(tmp_path).read_text(encoding="ascii").splitlines()
    assert lines[:5] == [f"MOBCAL-LJ 1 N2 MOBCAL_2012_nitrogen {ps.sha256}", "8 4 4 8",
                         "0.06900d0 3.6600d0 4.3529933999999999d-02 0.890898718d0", "10",
                         "1 1.008d0 0.0189 1.2409 2.2d0"]
    assert "28 28.09d0 0.4020 4.2950 2.95d0" in lines
    assert len(lines) == 4 + 10


@pytest.mark.parametrize("gas", fortran.GASES)
def test_a_rendered_table_is_list_directed_safe(gas, tmp_path):
    text = parameters.shipped(gas).render(tmp_path).read_text(encoding="ascii")
    assert not set("/,'\"*!\t") & set(text)
    for line in text.splitlines():
        assert line == " ".join(line.split())  # single blanks, nothing at either end
        assert all(len(tok) <= parameters.MAX_TOKEN for tok in line.split()[:4]
                   if not tok.startswith("MOBCAL"))


# --- refusals, one per rule -----------------------------------------------------------------

def _variant(tmp_path: Path, gas: str, old: str, new: str) -> Path:
    """The shipped file with the first occurrence of ``old`` outside a comment replaced."""
    text = parameters.default_path(gas).read_text(encoding="utf-8")
    i = text.find(old)
    while i >= 0 and "#" in text[text.rfind("\n", 0, i) + 1:i]:
        i = text.find(old, i + 1)
    assert i >= 0, old
    p = tmp_path / f"variant-{gas}.toml"
    p.write_text(text[:i] + new + text[i + len(old):], encoding="utf-8")
    return p


REFUSALS = [
    ("not TOML", "he", "format = 1", "format = = 1", "not a TOML file"),
    ("unknown key", "he", "format = 1", "format = 1\nversion = 2", "unknown key 'version'"),
    ("unknown format", "he", "format = 1", "format = 2", "format is 2"),
    ("format a string", "he", "format = 1", 'format = "1"', "format is '1'"),
    ("name with a slash", "he", '"MOBCAL 2012 helium"', '"MOBCAL 2012/helium"', "name"),
    ("name blank at the end", "he", '"MOBCAL 2012 helium"', '"MOBCAL 2012 helium "', "name"),
    ("unknown gas", "he", 'gas = "He"', 'gas = "Ar"', "gas is 'Ar'"),
    ("form the program lacks", "he", 'form = "pair"', 'form = "combining"',
     "implements 'pair' only"),
    ("unknown form", "n2", 'form = "combining"', 'form = "mixed"', "form is 'mixed'"),
    ("kinds incomplete", "he", 'rhs = "double"\n', "", r"\[kinds\] must declare exactly"),
    ("unknown kind", "he", 'mass = "double"', 'mass = "quad"', r"\[kinds\]: mass is 'quad'"),
    ("combining in a pair file", "he", "[kinds]", '[combining]\neogas = "1.0d0"\n\n[kinds]',
     r"\[combining\] is for form"),
    ("a combining constant missing", "n2", 'convr = "0.890898718d0"\n', "",
     r"\[combining\] must give exactly"),
    ("a single-precision constant", "n2", 'rogas = "3.6600d0"', 'rogas = "3.6600"',
     r"\[combining\] rogas: '3.6600' is spelled single"),
    ("an element without a field", "he", 'rhs_status = "own"\n', "", "element 1: no rhs_status"),
    ("an unknown element field", "he", 'symbol = "C"', 'symbol = "C"\ncharge = "0.0d0"',
     "element 12: unknown field 'charge'"),
    ("a duplicate key", "he", "key = 14", "key = 12", "element 12: key 12 appears twice"),
    ("a key that is not a positive integer", "he", "key = 14", "key = 0",
     "element 3: key must be a positive integer"),
    ("a key as a string", "he", "key = 14", 'key = "14"', "element 3: key must be"),
    ("a number as a TOML float", "he", 'epsilon = "1.3266d-3"', "epsilon = 1.3266e-3",
     "element 12: epsilon: must be a string"),
    ("a single literal in a double column", "he", 'rhs = "2.95d0"', 'rhs = "2.95"',
     "element 28: rhs: '2.95' is spelled single precision and the column is declared double"),
    ("a double literal in a single column", "n2", 'epsilon = "0.4020"', 'epsilon = "0.4020d0"',
     "element 28: epsilon: '0.4020d0' is spelled double"),
    ("an operator outside the two expressions", "he", 'sigma = "3.0126d0"',
     'sigma = "3.0126d0*1.0d0"', "element 12: sigma: .* an operator is allowed only"),
    ("an E exponent", "he", 'sigma = "3.0126d0"', 'sigma = "3.0126e0"',
     "element 12: sigma: '3.0126e0' is not a Fortran real literal"),
    ("a comma", "he", 'sigma = "3.0126d0"', 'sigma = "3,0126d0"', "not a Fortran real literal"),
    ("a blank", "he", 'sigma = "3.0126d0"', 'sigma = "3.0126 d0"', "not a Fortran real literal"),
    ("no decimal point", "he", 'mass = "12.01d0"', 'mass = "12d0"', "not a Fortran real literal"),
    ("a sign", "he", 'mass = "12.01d0"', 'mass = "-12.01d0"', "not a Fortran real literal"),
    ("zero", "he", 'epsilon = "1.3266d-3"', 'epsilon = "0.0d0"', "is not positive"),
    ("too long", "he", 'mass = "12.01d0"', 'mass = "12.010000000000000000000000000000d0"',
     "longer than 32"),
    ("an unknown status", "he", 'status = "fitted"', 'status = "guessed"', "element 1: status"),
    ("an unknown rhs_status", "he", 'rhs_status = "own"', 'rhs_status = "lent"', "rhs_status"),
    ("a provenance of two lines", "he", 'provenance = "fitted to the mobility of C60',
     'provenance = """fitted\nto the mobility of C60', "element 12: provenance must be one"),
    ("a symbol that is not one", "he", 'symbol = "C"', 'symbol = "carbon"', "symbol 'carbon'"),
]


@pytest.mark.parametrize("gas,old,new,match", [r[1:] for r in REFUSALS],
                         ids=[r[0] for r in REFUSALS])
def test_a_bad_file_is_refused_naming_where(tmp_path, gas, old, new, match):
    if old.startswith('provenance = "fitted to the mobility of C60'):
        text = parameters.default_path(gas).read_text(encoding="utf-8")
        line = next(s for s in text.splitlines() if s.startswith(old))
        new = line.replace(old, new).replace('(2012 source)"', '(2012 source)"""')
        old = line
    p = _variant(tmp_path, gas, old, new)
    with pytest.raises(ParameterError, match=match) as e:
        parameters.load(p)
    assert str(e.value).startswith(str(p))


def test_a_table_for_the_other_gas_is_refused():
    with pytest.raises(ParameterError, match="is a table for N2, not He"):
        parameters.load(parameters.default_path("n2"), gas="he")


def test_no_elements_is_refused(tmp_path):
    p = tmp_path / "empty.toml"
    p.write_text('format = 1\nname = "x"\ngas = "He"\nform = "pair"\nelement = []\n'
                 '[kinds]\nmass = "double"\nepsilon = "double"\nsigma = "double"\n'
                 'rhs = "double"\n', encoding="utf-8")
    with pytest.raises(ParameterError, match="0 elements"):
        parameters.load(p)


def test_a_missing_file_is_refused(tmp_path):
    with pytest.raises(ParameterError, match="cannot read"):
        parameters.load(tmp_path / "none.toml")


# --- the command line -----------------------------------------------------------------------

@pytest.mark.parametrize("gas", fortran.GASES)
def test_render_parameters_writes_what_the_driver_writes(tmp_path, capsys, gas):
    assert cli.main(["render-parameters", gas, str(tmp_path / "here")]) == 0
    got = (tmp_path / "here" / "parameters.tab").read_bytes()
    assert got == parameters.shipped(gas).render(tmp_path).read_bytes()
    assert capsys.readouterr().out.startswith(f"wrote {tmp_path / 'here' / 'parameters.tab'}")


def test_render_parameters_takes_a_set_by_name(tmp_path, capsys):
    assert cli.main(["render-parameters", "he", str(tmp_path / "here"),
                     "--parameters", "2000"]) == 0
    got = (tmp_path / "here" / "parameters.tab").read_bytes()
    assert got == parameters.shipped("he", "2000").render(tmp_path).read_bytes()
    assert got.split()[:4] == [b"MOBCAL-LJ", b"1", b"He", b"MOBCAL_2000_helium"]
    assert "MOBCAL 2000 helium, 8 elements" in capsys.readouterr().out
    assert cli.main(["render-parameters", "n2", str(tmp_path / "n2"),
                     "--parameters", "2000"]) == 2
    assert "no shipped N2 set is named '2000'" in capsys.readouterr().err
    assert not (tmp_path / "n2" / "parameters.tab").exists()


def test_run_refuses_a_set_name_the_gas_does_not_ship(tmp_path, capsys):
    rc = cli.main(["run", str(fortran.FORTRAN_DIR / "Choline.mfj"), "--method", "2012-n2",
                   "--parameters", "2000", "--out", str(tmp_path / "runs")])
    assert rc == 2 and "no shipped N2 set is named '2000'" in capsys.readouterr().err
    assert not (tmp_path / "runs").exists()


def test_render_parameters_refuses_a_table_for_the_other_gas(tmp_path, capsys):
    rc = cli.main(["render-parameters", "he", str(tmp_path),
                   "--parameters", str(parameters.default_path("n2"))])
    assert rc == 2 and "is a table for N2, not He" in capsys.readouterr().err
    assert not (tmp_path / "parameters.tab").exists()


def test_run_refuses_a_bad_table_before_anything_runs(tmp_path, capsys):
    bad = _variant(tmp_path, "he", 'rhs = "2.95d0"', 'rhs = "2.95"')
    rc = cli.main(["run", str(fortran.FORTRAN_DIR / "Choline.mfj"), "--parameters", str(bad),
                   "--out", str(tmp_path / "runs")])
    assert rc == 2 and "element 28: rhs" in capsys.readouterr().err
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("method", ["2012-philox-he", "2000-he"])
def test_run_refuses_a_table_for_another_gas(tmp_path, capsys, method):
    rc = cli.main(["run", str(fortran.FORTRAN_DIR / "Choline.mfj"), "--method", method,
                   "--parameters", str(parameters.default_path("n2")),
                   "--out", str(tmp_path / "runs")])
    assert rc == 2 and "is a table for N2 and MOBCAL 20" in capsys.readouterr().err
