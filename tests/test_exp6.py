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
- **Through the real binaries.** Choline in the nine-column layout those programs read
  (``tests/data/ion/choline_2018.mfj``: the mass and the MMFF94 alpha, N, A and G on every atom
  line), under the shipped exp-6 table of each gas, RANLUX, 298 K and the number of trajectories
  that program compiled in (100 in helium, 50 in nitrogen), prints every value the unedited
  program of 2017 or 2018 printed for that input and seed (``tests/data/mobcal-2018/``), to
  the last digit: the lines are the same strings but for the changes of print format made here
  since 2012 (``gate.underived_2018``). The whole output gates on the platforms of
  ``strict-platforms.txt`` and the cross section within ``REL_TOL`` everywhere, as for the 2012
  references. Helium runs in every session; nitrogen is about nine minutes and carries the
  ``nitrogen`` marker. A helium run divided among four processes prints the lines of the serial
  run, on every platform.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import gate
from mobcal import fortran, parameters, settings
from mobcal.io import exp6 as exp6_input
from mobcal.io.infile import InFile
from mobcal.io.outfile import OutFile
from mobcal.parameters import ParameterError, exp6
from test_regression import REL_TOL
from test_split import shared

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
REFERENCE_SHA256 = {
    "choline_He_1000.out": "38aa6483cc9488806c62e564319e4850809f5836412fa91833be7fa7c0de840b",
    "choline_N2_1000.out": "7bdf30d6a766d06c1860efcb2610eb8929dc6db9a0c7b3d861ff57a17bf102cd",
    "choline2.mfj": "4da67333bb6bbe351cbf2751495f85a982535642ca21315290c5a6e089bcddd8",
    "choline2_He_1000.out": "ebee67fc950e61d8486d98601df6a61ee32e3cd2dbd851c58f46a2dd81458f23",
}
TWO_SETS = ("choline2.mfj", "choline2_He_1000.out")
"""Choline with a second coordinate set, the first with every coordinate times 1.05, and the
output of the helium program of 2017 for it."""
CHOLINE_2018_SHA256 = "66f0394ef26f7b7e0291af679cff3b754a8e40e71e3d9dedfc889701531b3b65"
WORKERS = 4


# --- the files, their pins and the record ---------------------------------------------------

def test_both_files_are_pinned_and_verify():
    assert sorted(exp6.SHA256) == sorted(exp6.FILES.values())
    assert exp6.verify() == []
    assert not set(exp6.SHA256) & set(parameters.SHA256)  # a second kind of table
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

INPUT = "choline.mfj"  # the name the references echo
OUT = "out.txt"
QUICK = dict(temperature=298, imp=5, itn=2, inp=8)
"""Settings of a calculation of a few seconds, for what does not need a reference's sampling."""


def _binary(pool, gas: str, gfortran, tmp_path_factory) -> Path:
    """The session's binary of the gas, or one built here when the session built none."""
    if gas not in pool.binaries:
        pool.binaries[gas] = fortran.build(gas, tmp_path_factory.mktemp(f"bin-{gas}"),
                                           gfortran).binary
    return pool.binaries[gas]


def _stage(d: Path, gas: str, text: str, *, seed: int = gate.SEED_2018, split=None,
           generator: str = "ranlux", table=None, **values) -> None:
    """A run directory made by hand, apart from the driver (``test_2018_methods``): the
    input, the run file, the table and the settings."""
    d.mkdir(parents=True, exist_ok=True)
    (d / INPUT).write_text(text, encoding="ascii", newline="\n")
    InFile(INPUT, OUT, seed, split, generator).write(d)
    (table or exp6.shipped(gas)).render(d)
    settings.resolve(**(values or gate.SETTINGS_2018[gas])).render(d)


def _start(binary: Path, d: Path) -> subprocess.Popen:
    return subprocess.Popen([str(binary)], cwd=d, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def _run(binary: Path, d: Path) -> tuple[int, OutFile, str]:
    proc = _start(binary, d)
    console, _ = proc.communicate(timeout=3600)
    return proc.returncode, OutFile.read(d / OUT), console


def _reference(gas: str) -> OutFile:
    return OutFile.read(gate.MOBCAL_2018 / gate.REFERENCE_2018[gas])


def _diff(pairs: list[tuple[str, str]], n: int = 20) -> str:
    return "\n".join(f"- {a}\n+ {b}" for a, b in pairs[:n])


def test_the_references_and_the_input_are_the_pinned_files():
    files = {p.name for p in gate.MOBCAL_2018.iterdir()} - {"README.md"}
    assert files == set(REFERENCE_SHA256) == set(gate.REFERENCE_2018.values()) | set(TWO_SETS)
    for name, pin in REFERENCE_SHA256.items():
        assert hashlib.sha256((gate.MOBCAL_2018 / name).read_bytes()).hexdigest() == pin, name
    assert hashlib.sha256(gate.CHOLINE_2018.read_bytes()).hexdigest() == CHOLINE_2018_SHA256
    for gas in fortran.GASES:
        ref = _reference(gas)
        assert ref.ok and ref.seed == gate.SEED_2018 and ref.generator == "ranlux"
        assert (ref.temperature, ref.imp, ref.itn, ref.inp) == (
            gate.SETTINGS_2018[gas]["temperature"], gate.SETTINGS_2018[gas]["imp"], 10, 40)
        assert set(ref.cross_sections) == {"TM"}  # no projection or hard-sphere pass


@pytest.fixture(scope="module")
def helium(pool, gfortran, tmp_path_factory) -> dict[str, OutFile]:
    """Choline in helium at the reference's seed and settings, serial and divided among
    ``WORKERS`` processes with the fixed share, all started at once."""
    binary = _binary(pool, "he", gfortran, tmp_path_factory)
    root = tmp_path_factory.mktemp("exp6-he")
    text = gate.CHOLINE_2018.read_text(encoding="ascii")
    _stage(root / "serial", "he", text)
    _stage(root / "split", "he", text, split=(WORKERS, 0))
    procs = [_start(binary, root / "serial")]
    for w in range(1, WORKERS + 1):
        _stage(root / "split" / f"w{w:02d}", "he", text, split=(WORKERS, w))
        procs.append(_start(binary, root / "split" / f"w{w:02d}"))
    for p in procs:
        console, _ = p.communicate(timeout=3600)
        assert p.returncode == 0, console[-2000:]
    for w in range(1, WORKERS + 1):
        for b in (root / "split" / f"w{w:02d}").glob("block-*"):
            shutil.copyfile(b, root / "split" / b.name)
    rc, split, console = _run(binary, root / "split")
    assert rc == 0, console[-2000:]
    return {"serial": OutFile.read(root / "serial" / OUT), "split": split}


@pytest.fixture(scope="module")
def nitrogen(pool, gfortran, tmp_path_factory) -> OutFile:
    binary = _binary(pool, "n2", gfortran, tmp_path_factory)
    d = tmp_path_factory.mktemp("exp6-n2")
    _stage(d, "n2", gate.CHOLINE_2018.read_text(encoding="ascii"))
    rc, out, console = _run(binary, d)
    assert rc == 0, console[-2000:]
    return out


def _whole_output(gas: str, new: OutFile, ref: list[str] | None = None) -> None:
    ref = ref or _reference(gas).lines
    lines = new.lines
    assert len(lines) == len(ref) - (2 if gas == "n2" else 0)
    bad = gate.underived_2018(ref, lines, gas)
    if not bad:
        return
    here = gate.platform_key()
    if here not in gate.strict_platforms():
        pytest.xfail(f"{len(bad)} lines differ from the 2018 program's; the whole output does "
                     f"not gate on {here}")
    pytest.fail(f"{len(bad)} lines differ from the 2018 program's on {here}, a strict "
                "platform:\n" + _diff(bad))


def _cross_section(gas: str, new: OutFile) -> None:
    ref = _reference(gas).cross_sections
    assert new.ok and new.cross_sections.keys() == ref.keys() == {"TM"}
    assert abs(new.cross_sections["TM"] - ref["TM"]) <= REL_TOL * ref["TM"], \
        (ref, new.cross_sections)


def test_helium_prints_every_value_of_the_2017_program(helium):
    _whole_output("he", helium["serial"])


def test_helium_cross_section(helium):
    _cross_section("he", helium["serial"])


def test_helium_calls_no_projection_or_hard_sphere_pass(helium):
    lines = helium["serial"].lines
    assert not any("MOBIL4" in s or "EHS" in s or "PA " in s for s in lines)
    assert " mobility calculation by MOBIL2 (trajectory method)" in lines


def test_a_divided_run_prints_the_serial_run(helium):
    serial, split = helium["serial"], helium["split"]
    assert gate.provenance(0, 400, 0, 0, WORKERS) in split.lines
    a, b = shared(serial.lines), shared(split.lines)
    assert a == b, "\n".join(difflib.unified_diff(a, b, "serial", "divided", lineterm=""))
    assert split.cross_sections == serial.cross_sections


@pytest.mark.nitrogen
def test_nitrogen_prints_every_value_of_the_2018_program(nitrogen):
    _whole_output("n2", nitrogen)


@pytest.mark.nitrogen
def test_nitrogen_cross_section(nitrogen):
    _cross_section("n2", nitrogen)


def test_a_second_coordinate_set_is_read_and_computed(pool, gfortran, tmp_path_factory, tmp_path):
    """NCOORD reads the nine numbers of each atom of a later set and combines them as FCOORD
    does: a short calculation in each gas runs to its SUMMARY with a cross section for each
    set. ``test_two_coordinate_sets_print_every_value_of_the_2017_program`` holds the digits."""
    text = (gate.MOBCAL_2018 / TWO_SETS[0]).read_text(encoding="ascii")
    for gas in fortran.GASES:
        binary = _binary(pool, gas, gfortran, tmp_path_factory)
        _stage(tmp_path / gas, gas, text, **QUICK)
        rc, out, console = _run(binary, tmp_path / gas)
        assert rc == 0 and out.ok, (gas, console[-2000:], out.last_line)
        a, b = (c["TM"] for c in out.conformers)
        assert 0.5 * a < b < 2 * a, (gas, a, b)


@pytest.mark.long
def test_two_coordinate_sets_print_every_value_of_the_2017_program(pool, gfortran,
                                                                  tmp_path_factory, tmp_path):
    """The helium program of 2017 prints, for each set after the first in ``calc`` mode, a
    total charge and a total absolute charge of zero, which it never sums; the programs here
    print none, as the 2012 programs. Those two lines apart, the outputs are held as for one
    set."""
    binary = _binary(pool, "he", gfortran, tmp_path_factory)
    _stage(tmp_path, "he", (gate.MOBCAL_2018 / TWO_SETS[0]).read_text(encoding="ascii"))
    rc, out, console = _run(binary, tmp_path)
    assert rc == 0 and out.ok, (console[-2000:], out.last_line)
    ref = OutFile.read(gate.MOBCAL_2018 / TWO_SETS[1]).lines
    first = ref.index(" coordinate set =    1")
    zero = [" total charge = 0.0000E+00", " total absolute charge = 0.0000E+00"]
    i = ref.index(zero[0], first)
    assert ref[i:i + 2] == zero and ref.count(zero[0]) == 1
    _whole_output("he", out, ref[:i] + ref[i + 2:])


def _recharged(text: str, mode: str, charge) -> str:
    """The input with its charge mode set and each atom's charge replaced by ``charge(q)``."""
    lines = text.splitlines()
    lines[4] = mode
    for i in range(6, 6 + int(lines[2])):
        f = lines[i].split()
        f[4] = repr(charge(float(f[4])))
        lines[i] = " ".join(f)
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("gas", fortran.GASES)
def test_equal_mode_gives_each_atom_the_summed_charge_over_the_atoms(pool, gfortran,
                                                                     tmp_path_factory, tmp_path,
                                                                     gas):
    """Under an exp-6 table ``equal`` is the sum of the charges of the atom lines over the
    number of atoms, as the programs of 2017 and 2018 have it, and not the 1/N of the 2012
    helium program: choline with every charge doubled, a sum of 2, prints in ``equal`` mode
    what a ``calc`` input carrying that quotient on every atom prints, and not what the same
    input with a sum of 1 prints."""
    text = gate.CHOLINE_2018.read_text(encoding="ascii")
    n, total = int(text.splitlines()[2]), 0.0
    for s in text.splitlines()[6:6 + n]:
        total += 2 * float(s.split()[4])  # in the order and the arithmetic of FCOORD
    assert abs(total - 2) < 1e-5
    inputs = {"equal": _recharged(text, "equal", lambda q: 2 * q),
              "calc": _recharged(text, "calc", lambda q: total / n),
              "unit": _recharged(text, "equal", lambda q: q)}
    binary = _binary(pool, gas, gfortran, tmp_path_factory)
    out = {}
    for name, body in inputs.items():
        _stage(tmp_path / name, gas, body, **QUICK)
        rc, out[name], console = _run(binary, tmp_path / name)
        assert rc == 0 and out[name].ok, (name, console[-2000:])
    equal, calc = ([s for s in out[k].lines if "charge" not in s] for k in ("equal", "calc"))
    assert equal == calc, "\n".join(difflib.unified_diff(calc, equal, "calc", "equal",
                                                         lineterm=""))
    assert out["equal"].cross_sections != out["unit"].cross_sections


NINE = (" atom line{:7d} does not carry the nine numbers an exp-6 table needs",
        " (x, y, z, mass, charge, alpha, N, A, G)")


def _five(line: str) -> str:
    return " ".join(line.split()[:5])


def _short_lines() -> dict[str, tuple[str, int]]:
    """Inputs an exp-6 table cannot be used with, and the atom line each is refused at."""
    one = gate.CHOLINE_2018.read_text(encoding="ascii").splitlines()
    two = (gate.MOBCAL_2018 / TWO_SETS[0]).read_text(encoding="ascii").splitlines()
    n = int(one[2])
    third = [*one[:8], _five(one[8]), *one[9:]]
    word = [*one[:8], one[8].replace(one[8].split()[6], "N"), *one[9:]]
    later = [*two[:7 + n + 4], _five(two[7 + n + 4]), *two[7 + n + 5:]]
    return {"the 2012 input": (gate.CHOLINE.read_text(encoding="ascii"), 1),
            "five numbers on the third line": ("\n".join(third) + "\n", 3),
            "a word among the nine": ("\n".join(word) + "\n", 3),
            "the last line missing": ("\n".join(one[:-1]) + "\n", n),
            "five numbers in the second set": ("\n".join(later) + "\n", 5)}


@pytest.mark.parametrize("gas", fortran.GASES)
@pytest.mark.parametrize("case", _short_lines())
def test_an_atom_line_without_nine_numbers_is_refused(pool, gfortran, tmp_path_factory,
                                                      tmp_path, gas, case):
    """An input in the 2012 layout, or any atom line short of nine numbers, stops the run
    with status 1 and the line's number, in the first coordinate set before any trajectory and
    in a later one when NCOORD reaches it; the list-directed read would otherwise go on into
    the next line."""
    text, atom = _short_lines()[case]
    _stage(tmp_path, gas, text, **QUICK)
    rc, out, console = _run(_binary(pool, gas, gfortran, tmp_path_factory), tmp_path)
    last = [NINE[0].format(atom), NINE[1]]
    assert rc == 1 and not out.ok, console[-2000:]
    assert [s for s in out.lines if s.strip()][-2:] == last
    assert [s.rstrip() for s in console.splitlines() if s.strip()][-3:-1] == last or \
        [s.rstrip() for s in console.splitlines() if s.strip()][-2:] == last, console[-500:]
    done = sum(1 for s in out.lines if "average TM cross section" in s)
    assert done == (1 if case.endswith("second set") else 0)


# --- an element table: an atom line of nine numbers is refused ------------------------------

LJ_NINE = (" atom line{:7d} carries nine numbers (x, y, z, mass, charge, alpha,",
           " N, A, G), which an exp-6 table reads and this 12-6 table does not")
MOBCALMPI = gate.CHOLINE_2018.with_name("choline_mobcalmpi.mfj")


def _nine_lines() -> dict[str, tuple[str, int | None, int]]:
    """Inputs under an element table: the atom line each is refused at, or None for one that
    runs, and the coordinate sets finished before a refusal."""
    one = gate.CHOLINE_2018.read_text(encoding="ascii").splitlines()
    two = (gate.MOBCAL_2018 / TWO_SETS[0]).read_text(encoding="ascii").splitlines()
    n = int(one[2])
    five = [*one[:6], *map(_five, one[6:])]
    third = [*five[:8], one[8], *five[9:]]
    later = [*two[:6], *map(_five, two[6:6 + n]), *two[6 + n:]]
    slash = [*five[:8], five[8] + " / 1.0 2.0 3.0 4.0", *five[9:]]
    word = [*five[:6], *(s + " 1 2 3 4 C" for s in five[6:])]
    ten = [*five[:6], *(s + " 1 2 3 4 5" for s in five[6:])]
    return {"the 2018 input": ("\n".join(one) + "\n", 1, 0),
            "nine numbers on the third line": ("\n".join(third) + "\n", 3, 0),
            "nine numbers in the second set": ("\n".join(later) + "\n", 1, 1),
            "the MobCal-MPI input": (MOBCALMPI.read_text(encoding="ascii"), 2, 0),
            "five numbers on every line": ("\n".join(five) + "\n", None, 0),
            "five numbers, a slash, and four more": ("\n".join(slash) + "\n", None, 0),
            "nine numbers and a word": ("\n".join(word) + "\n", None, 0),
            "ten numbers": ("\n".join(ten) + "\n", None, 0)}


@pytest.mark.parametrize("gas", fortran.GASES)
@pytest.mark.parametrize("case", _nine_lines())
def test_an_atom_line_of_nine_numbers_is_refused_under_an_element_table(
        pool, gfortran, tmp_path_factory, tmp_path, gas, case):
    """An input written for the exp-6 potential, or any atom line that reads as nine numbers,
    stops a 12-6 run with status 1 and the line's number, in the first coordinate set before
    any trajectory and in a later one when NCOORD reaches it; the 2012 read would otherwise
    take five of the nine and say nothing. A line of five numbers reads as it did, also when a
    slash ends the list-directed read before the ninth, and so does a line of more than nine
    fields. The driver refuses the same inputs as the program, and no others."""
    text, atom, done = _nine_lines()[case]
    assert bool(exp6_input.lj_problem(text)) == (atom is not None)
    _stage(tmp_path, gas, text, table=parameters.shipped(gas), **QUICK)
    rc, out, console = _run(_binary(pool, gas, gfortran, tmp_path_factory), tmp_path)
    if atom is None:
        assert rc == 0 and out.ok, console[-2000:]
        return
    assert sum(1 for s in out.lines if "average TM cross section" in s) == done
    last = [LJ_NINE[0].format(atom), LJ_NINE[1]]
    # the console ends in STOP 1, on Linux and macOS after gfortran's note of the
    # floating-point flags a finished coordinate set raised
    shown = [s.rstrip() for s in console.splitlines()
             if s.strip() and not s.startswith("Note: The following floating-point")
             and s.strip() != "STOP 1"]
    assert rc == 1 and not out.ok, console[-2000:]
    assert [s for s in out.lines if s.strip()][-2:] == last
    assert shown[-2:] == last, console[-500:]

