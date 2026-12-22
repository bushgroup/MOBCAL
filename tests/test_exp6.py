"""The exp-6 tables: the files, the rendered table, and what the Fortran reads back from it.

``mobcal_He_exp6.toml`` and ``mobcal_N2_exp6.toml`` carry the twelve literals each of the
MMFF94/exp-6 programs of 2017 and 2018 compiled in and the two scale factors its command line
carried. ``tests/elements/exp6_2018.json`` records, for both programs
(``bushgroup/MOBCAL-2018`` at ``v1.0``, each source's SHA-256 recorded), every literal as the
source spells it with the lines it stands on, and the 64-bit pattern a compiled program gives
it: the literals assigned to double precision variables as the sources assign them, the scale
factors read from a ``character(30)`` by a list-directed internal read as the sources' main
programs read their command line. This file holds the tables to that record three ways:

- **Token for token.** Every token of a shipped file is the recorded literal, character for
  character.
- **Bit for bit, through the reader.** ``exp6probe.f``, compiled with the program's own
  ``mobcal_ljread.inc`` under the recorded flags, reads the rendered table and prints the
  fourteen numbers as 64-bit patterns; each must be the recorded pattern. The reader sets
  ``ipot`` to 2 for an exp-6 table and to 1 for an element table, which it reads as before.
- **Through the real binaries.** A run under an exp-6 table reads the table, reads the input,
  and stops with status 1 where the pair parameters of the atoms would be combined: this
  version reads the table and does not compute with it.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import gate
from mobcal import fortran, parameters
from mobcal.io.outfile import OutFile
from mobcal.parameters import ParameterError, exp6

ROOT = Path(__file__).resolve().parent.parent
PROBE = Path(__file__).resolve().parent / "exp6probe.f"
RECORD = json.loads((Path(__file__).resolve().parent / "elements" / "exp6_2018.json")
                    .read_text(encoding="utf-8"))
FIELDS = [(g, f) for g, fields in exp6.GROUPS for f in fields]
# The two sources of bushgroup/MOBCAL-2018 at v1.0, the files the literals were captured from.
SOURCES = {
    "he": ("mobcal_MMFF_Exp6_helium.f",
           "49a1a905593f2f0ac1e9806cf37ec306dc6493aa3b4c6b254d253fccb04659fe"),
    "n2": ("mobcal_MMFF_Exp6_nitrogen.f",
           "21e5660ade03bd2f116fa296cd9931af271c66e6b963c62fc578b6c10aa2996a"),
}
REFUSAL = ("parameters.tab is a MOBCAL-EXP6 1 table; this version of the program reads it and "
           "does not compute with it")


# --- the files, their pins and the record ---------------------------------------------------

def test_both_files_are_pinned_and_verify():
    assert sorted(exp6.SHA256) == sorted(exp6.FILES.values())
    assert exp6.verify() == []
    assert not set(exp6.SHA256) & set(parameters.SHA256)  # a second kind, not a named set
    for gas in fortran.GASES:
        ps = exp6.shipped(gas)
        assert ps.shipped and ps.sha256 == exp6.SHA256[exp6.FILES[gas]] and ps.gas == gas
        assert ps.record() == {"path": str(exp6.shipped_path(gas)), "name": ps.name,
                               "format": 1, "gas": parameters.GAS[gas], "form": "exp6",
                               "sha256": ps.sha256, "shipped": True,
                               "rendered": "parameters.tab"}
    assert exp6.shipped("he").name == "MOBCAL 2018 helium"
    assert exp6.shipped("n2").name == "MOBCAL 2018 nitrogen"


def test_verify_catches_a_changed_or_missing_file(tmp_path):
    for name in exp6.SHA256:
        (tmp_path / name).write_bytes((parameters.PARAMETERS_DIR / name).read_bytes())
    assert exp6.verify(tmp_path) == []
    p = tmp_path / "mobcal_He_exp6.toml"
    p.write_bytes(p.read_bytes().replace(b'"4.40d0"', b'"4.4d0"'))
    (tmp_path / "mobcal_N2_exp6.toml").unlink()
    problems = exp6.verify(tmp_path)
    assert len(problems) == 2 and problems[0].startswith("mobcal_He_exp6.toml: sha256 ")
    assert problems[1] == "mobcal_N2_exp6.toml: missing"
    assert not exp6.load(p).shipped  # it loads: 4.4d0 is a literal, only not the source's


def test_the_installer_bundles_both_files():
    spec = (ROOT / "packaging" / "mobcal.spec").read_text(encoding="utf-8")
    want = re.search(r"^_want = \{(.*?)\}$", spec, re.M | re.S).group(1)
    assert set(exp6.SHA256) <= {s.strip().strip('"') for s in want.split(",")}


def test_the_record_is_of_the_released_sources():
    src = RECORD["captured"]["source"]
    assert (src["repository"], src["tag"]) == ("https://github.com/bushgroup/MOBCAL-2018", "v1.0")
    for gas, (name, sha) in SOURCES.items():
        assert src["files"][gas] == {"file": name, "sha256": sha}
        assert [(g, f) for g in RECORD["tables"][gas] for f in RECORD["tables"][gas][g]] == FIELDS


@pytest.mark.parametrize("gas", fortran.GASES)
def test_every_token_is_the_2018_literal(gas):
    ps = exp6.shipped(gas)
    for group, field in FIELDS:
        assert ps.tokens[group][field] == RECORD["tables"][gas][group][field]["token"], field


def test_the_gases_differ_in_the_gas_constants_and_the_factors_only():
    he, n2 = exp6.shipped("he").tokens, exp6.shipped("n2").tokens
    assert he["combining"] == n2["combining"] and he["exp6"] == n2["exp6"]
    assert he["mmff"] == {"alpha": "0.205236d0", "N": "1.42d0", "A": "4.40d0", "G": "1.209d0"}
    assert n2["mmff"] == {"alpha": "1.739688487d0", "N": "5.918d0", "A": "3.1781544d0",
                          "G": "1.16175013d0"}
    assert he["scale"] == {"distance": "0.98", "energy": "0.81"}
    assert n2["scale"] == {"distance": "0.76", "energy": "0.86"}


# --- the rendered table ---------------------------------------------------------------------

def test_the_rendered_table(tmp_path):
    ps = exp6.shipped("he")
    assert ps.lines() == [
        f"MOBCAL-EXP6 1 He MOBCAL_2018_helium {ps.sha256}",
        "0.205236d0 1.42d0 4.40d0 1.209d0",
        "0.2d0 12.d0 181.16d0 4.184d3",
        "1.84d5 12.d0 2.25d0 1.1195d0",
        "0.98 0.81",
    ]
    out = ps.render(tmp_path)
    assert out == tmp_path / parameters.RENDERED  # the name an element table renders to
    assert out.read_bytes() == ("\n".join(ps.lines()) + "\n").encode("ascii")
    n2 = exp6.shipped("n2").lines()
    assert n2[0].split()[:4] == ["MOBCAL-EXP6", "1", "N2", "MOBCAL_2018_nitrogen"]
    assert n2[1] == "1.739688487d0 5.918d0 3.1781544d0 1.16175013d0" and n2[4] == "0.76 0.86"
    assert n2[2:4] == ps.lines()[2:4]


# --- what load() refuses --------------------------------------------------------------------

def _edited(tmp_path: Path, old: str, new: str, gas: str = "he") -> Path:
    text = exp6.shipped_path(gas).read_text(encoding="utf-8")
    assert old in text, old
    p = tmp_path / "table.toml"
    p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    return p


LOAD_REFUSALS = {
    "a number": ('N = "1.42d0"', "N = 1.42", r"\[mmff\] N: must be a string"),
    "single precision": ('"1.84d5"', '"1.84e5"', r"\[exp6\] repulsion: '1.84e5' is not a "
                                                 "Fortran real literal"),
    "no exponent": ('"181.16d0"', '"181.16"', r"\[combining\] prefactor: '181.16' is spelled "
                                               "single precision"),
    "an expression": ('"4.184d3"', '"4.2d0*0.01036427d0"', r"\[combining\] kcal: .* is not a "
                                                           "Fortran real literal"),
    "a sign": ('"0.2d0"', '"-0.2d0"', r"\[combining\] B: '-0.2d0' is not a Fortran real"),
    "zero": ('"0.98"', '"0.0"', r"\[scale\] distance: '0.0' is not positive"),
    "a long token": ('"0.81"', '"0.' + "8" * 31 + '"', r"\[scale\] energy: .* is longer than 32"),
    "a missing field": ('G = "1.209d0"', "", r"\[mmff\] must give exactly alpha, N, A, G"),
    "an extra field": ('energy = "0.81"', 'energy = "0.81"\ncharge = "1.0"',
                       r"\[scale\] must give exactly distance, energy"),
    "an unknown key": ('form = "exp6"', 'form = "exp6"\nform2 = "x"', "unknown key 'form2'"),
    "another form": ('form = "exp6"', 'form = "pair"', "form is 'pair'; an exp-6 table has "
                                                         "form 'exp6'"),
    "another format": ("format = 1", "format = 2", "format is 2; this version of mobcal reads "
                                                   "format 1"),
    "a name": ('name = "MOBCAL 2018 helium"', 'name = "a/b"', "name 'a/b' must be 1 to 60"),
    "another gas": ('gas = "He"', 'gas = "Ar"', "gas is 'Ar', not one of He, N2"),
}


@pytest.mark.parametrize("case", LOAD_REFUSALS)
def test_load_refuses(tmp_path, case):
    old, new, message = LOAD_REFUSALS[case]
    with pytest.raises(ParameterError, match=message):
        exp6.load(_edited(tmp_path, old, new))


def test_load_refuses_a_table_for_the_other_gas_and_an_element_table():
    with pytest.raises(ParameterError, match="is a table for N2, not He"):
        exp6.load(exp6.shipped_path("n2"), gas="he")
    with pytest.raises(ParameterError, match="unknown key 'kinds'"):
        exp6.load(parameters.default_path("he"))
    with pytest.raises(ParameterError, match="unknown key 'mmff'"):
        parameters.load(exp6.shipped_path("he"))
    with pytest.raises(ValueError, match="gas must be one of"):
        exp6.shipped_path("ar")


def test_a_scale_factor_is_taken_in_either_spelling(tmp_path):
    ps = exp6.load(_edited(tmp_path, '"0.98"', '"0.98d0"'))
    assert ps.tokens["scale"]["distance"] == "0.98d0" and ps.lines()[4] == "0.98d0 0.81"
    assert not ps.shipped


# --- bit for bit, through the reader --------------------------------------------------------

@pytest.fixture(scope="module")
def probe(gfortran, tmp_path_factory) -> Path:
    """``exp6probe.f`` compiled with the pinned include under the recorded flags, no warnings."""
    d = tmp_path_factory.mktemp("exp6probe")
    exe = d / ("exp6probe.exe" if sys.platform == "win32" else "exp6probe")
    cmd = [gfortran, *fortran.flags(), "-I", str(fortran.FORTRAN_DIR), "-o", str(exe),
           str(PROBE)]
    proc = subprocess.run(cmd, env=fortran._env(gfortran), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace")
    assert proc.returncode == 0, proc.stdout
    assert fortran.count_warnings(proc.stdout) == 0, proc.stdout
    return exe


def _probe(exe: Path, d: Path, gas: str) -> tuple[subprocess.CompletedProcess, list[str]]:
    proc = subprocess.run([str(exe)], cwd=d, input=parameters.GAS[gas] + "\n",
                          capture_output=True, text=True, timeout=60)
    text = (d / "probe.txt").read_text(encoding="ascii") if (d / "probe.txt").exists() else ""
    return proc, [s.rstrip("\r") for s in text.splitlines()]


@pytest.mark.parametrize("gas", fortran.GASES)
def test_the_table_reads_back_bit_identical_to_the_compiled_literals(probe, tmp_path, gas):
    ps = exp6.shipped(gas)
    ps.render(tmp_path)
    proc, lines = _probe(probe, tmp_path, gas)
    assert proc.returncode == 0, (proc.stdout, lines)
    assert proc.stdout.split() == ["parameter", "set", ps.name.replace(" ", "_"), ps.sha256]
    assert lines[0].split() == ["2", "0"]  # ipot, and no element row
    want = [RECORD["tables"][gas][g][f]["bits"] for g, f in FIELDS]
    assert [s.lower() for s in lines[1:]] == want


def test_a_scale_factor_reads_the_same_with_and_without_the_exponent(probe, tmp_path):
    exp6.load(_edited(tmp_path, '"0.98"', '"0.98d0"')).render(tmp_path)
    proc, lines = _probe(probe, tmp_path, "he")
    assert proc.returncode == 0
    assert lines[13].lower() == RECORD["tables"]["he"]["scale"]["distance"]["bits"]


@pytest.mark.parametrize("gas", fortran.GASES)
def test_an_element_table_is_the_12_6_potential(probe, tmp_path, gas):
    ps = parameters.shipped(gas)
    ps.render(tmp_path)
    proc, lines = _probe(probe, tmp_path, gas)
    assert proc.returncode == 0
    assert lines == [f"1 {len(ps.elements):4d}"]


def _rendered(gas: str, edit) -> str:
    lines = exp6.shipped(gas).lines()
    return "\n".join(edit(lines)) + "\n"


# (the parameters.tab the probe finds; the refusal)
READER_REFUSALS = {
    "other gas": (_rendered("n2", lambda ls: ls),
                  "parameters.tab is a table for N2; this program is for He"),
    "rendered format": (_rendered("he", lambda ls: [ls[0].replace("EXP6 1 ", "EXP6 2 ")] + ls[1:]),
                        "parameters.tab is not a MOBCAL-LJ 1 or MOBCAL-EXP6 1 table"),
    "magic": (_rendered("he", lambda ls: [ls[0].replace("EXP6", "EXP7")] + ls[1:]),
              "parameters.tab is not a MOBCAL-LJ 1 or MOBCAL-EXP6 1 table"),
    "short": (_rendered("he", lambda ls: ls[:4]),
              "parameters.tab cannot be read as a MOBCAL-EXP6 1 table"),
    "a line short": (_rendered("he", lambda ls: ls[:4] + ["0.98"]),
                     "parameters.tab cannot be read as a MOBCAL-EXP6 1 table"),
    "token": (_rendered("he", lambda ls: ls[:3] + ["1.84d5 12.d0 2.2x5d0 1.1195d0", ls[4]]),
              "parameters.tab cannot be read as a MOBCAL-EXP6 1 table"),
}


@pytest.mark.parametrize("case", READER_REFUSALS)
def test_the_reader_refuses(probe, tmp_path, case):
    table, refusal = READER_REFUSALS[case]
    (tmp_path / parameters.RENDERED).write_text(table, encoding="ascii", newline="\n")
    proc, lines = _probe(probe, tmp_path, "he")
    assert proc.returncode == 1
    assert lines == [" " + refusal]
    assert " " + refusal in proc.stdout.replace("\r", "").splitlines()


# --- through the real binaries --------------------------------------------------------------

def test_an_exp6_run_is_refused_where_the_pair_parameters_would_be_combined(pool, tmp_path):
    for gas, binary in pool.binaries.items():
        d = tmp_path / gas
        d.mkdir()
        shutil.copyfile(gate.CHOLINE, d / "Choline.mfj")
        (d / "mobcal.in").write_text("Choline.mfj\nout.txt\n1000\n", encoding="ascii",
                                     newline="\n")
        ps = exp6.shipped(gas)
        ps.render(d)
        proc = subprocess.run([str(binary)], cwd=d, capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL)
        out = OutFile.read(d / "out.txt")
        assert proc.returncode == 1, (gas, proc.returncode, out.last_line)
        assert out.last_line == REFUSAL and not out.ok
        # the table was read and named, and the input read to its last atom, before the stop
        assert ["parameter", "set", ps.name.replace(" ", "_"), ps.sha256] == \
            proc.stdout.split()[:4]
        assert out.lines[0].startswith(" input file name = Choline.mfj")
        assert " number of atoms =     21" in out.lines
        assert out.lines[-2].startswith(" total absolute charge =")
        assert not any("MOBIL4" in s or "MOBIL2" in s for s in out.lines)
