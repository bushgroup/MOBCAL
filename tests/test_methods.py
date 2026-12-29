"""The methods, the batch, the estimate and the study folder: the Qt-free half of the window.

Through the stand-in binary where a run is needed. A shipped method is held to the jobs the
version before methods carried their gas made for the same calculation, and to a command line
that spells its fields out, by the jobs they make and the bytes they stage: the program reads
nothing else, so equal staged directories are equal outputs at the same seed.
"""

from __future__ import annotations

import dataclasses
import itertools
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import jsonschema
import psutil
import pytest

from mobcal import batch, cli, estimate, fortran, methods, parameters, run, settings
from mobcal.batch import Batch, BatchError
from mobcal.io.infile import GENERATORS, MAX_SEED
from mobcal.parameters import tables
from mobcal.run import Job, Stop, run_many

FAKE = Path(__file__).resolve().parent / "fake_mobcal.py"
CHOLINE = fortran.FORTRAN_DIR / "Choline.mfj"
CHOLINE_2018 = Path(__file__).resolve().parent / "data" / "ion" / "choline_2018.mfj"
"""Choline in nine columns, with the masses and MMFF94 parameters an exp-6 method needs."""


def launcher(job: Job) -> list[str]:
    return [sys.executable, str(FAKE), job.gas]


def write_input(path: Path, label: str) -> Path:
    body = CHOLINE.read_text(encoding="latin-1").split("\n", 1)[1]
    path.write_text(f"{label}\n{body}", encoding="latin-1", newline="\n")
    return path


def from_cli(tmp_path: Path, *argv: str) -> Batch:
    return cli.batch_from_args(cli.parser().parse_args(["run", *argv, "--out",
                                                        str(tmp_path / "runs")]))


def staged(job: Job, d: Path) -> dict[str, bytes]:
    pset = job.table()
    run._prepare(job, d, None, pset, run.stage(job.input, pset))
    return {p.name: p.read_bytes() for p in sorted(d.iterdir())}


# --- the methods ----------------------------------------------------------------------------

def test_the_seven_methods():
    assert list(methods.METHODS) == ["2012-he", "2012-n2", "2012-philox-he", "2012-philox-n2",
                                     "2000-he", "2018-he", "2018-n2"]
    assert [m.title for m in methods.METHODS.values()] == [
        "MOBCAL 2012 (He)", "MOBCAL 2012 (N2)", "MOBCAL 2012 with Philox (He)",
        "MOBCAL 2012 with Philox (N2)", "MOBCAL 2000 (He)", "MOBCAL 2018 (He)",
        "MOBCAL 2018 (N2)"]
    fields = {k: (m.gas, m.set_name, m.generator, m.overrides())
              for k, m in methods.METHODS.items()}
    assert fields == {"2012-he": ("he", "2012", "ranlux", {}),
                      "2012-n2": ("n2", "2012", "ranlux", {}),
                      "2012-philox-he": ("he", "2012", "philox", {}),
                      "2012-philox-n2": ("n2", "2012", "philox", {}),
                      "2000-he": ("he", "2000", "ranlux", {"temperature": 298.0, "imp": 25}),
                      "2018-he": ("he", "2018", "ranlux", {"temperature": 298.0, "imp": 100}),
                      "2018-n2": ("n2", "2018", "ranlux", {"temperature": 298.0, "imp": 50})}
    assert [k for k, m in methods.METHODS.items() if m.exp6] == ["2018-he", "2018-n2"]
    assert methods.DEFAULT == "2012-philox-he" and methods.verify() == []
    assert all(m.shipped and m.key == m.ref == k for k, m in methods.METHODS.items())


# Each shipped method, and the jobs the version before it made for the same calculation: the
# default job of a gas (--gas he|n2), with --rng ranlux, or --method 2000.
OLD = {
    "2012-he": dict(gas="he", generator="ranlux"),
    "2012-n2": dict(gas="n2", generator="ranlux"),
    "2012-philox-he": dict(gas="he"),
    "2012-philox-n2": dict(gas="n2"),
    "2000-he": dict(gas="he", generator="ranlux",
                    parameters=parameters.shipped_path("he", "2000"),
                    settings=settings.resolve(temperature=298.0, imp=25)),
    "2018-he": dict(gas="he", generator="ranlux", parameters=tables.shipped_path("he", "2018"),
                    settings=settings.resolve(temperature=298.0, imp=100)),
    "2018-n2": dict(gas="n2", generator="ranlux", parameters=tables.shipped_path("n2", "2018"),
                    settings=settings.resolve(temperature=298.0, imp=50)),
}
# The same, as a command line of today that spells the fields out over another method.
SPELLED = {
    "2012-he": ["--rng", "ranlux"],
    "2012-n2": ["--method", "2012-philox-n2", "--rng", "ranlux"],
    "2012-philox-he": ["--method", "2012-he", "--rng", "philox"],
    "2012-philox-n2": ["--method", "2012-n2", "--rng", "philox"],
    "2000-he": ["--parameters", "2000", "--temperature", "298", "--imp", "25", "--rng",
                "ranlux"],
    "2018-he": ["--parameters", "2018", "--temperature", "298", "--imp", "100", "--rng",
                "ranlux"],
    "2018-n2": ["--method", "2012-n2", "--parameters", "2018", "--temperature", "298", "--imp",
                "50"],
}


@pytest.mark.parametrize("key", list(methods.METHODS))
def test_a_shipped_method_is_its_old_command_line_run_for_run(tmp_path, key):
    seeds = ["--seeds", "5013489,5013490"]
    choline = CHOLINE_2018 if methods.METHODS[key].exp6 else CHOLINE
    by_method = from_cli(tmp_path, str(choline), "--method", key, *seeds)
    old = [Job(choline, seed=s, out_dir=tmp_path / "runs", **OLD[key])
           for s in (5013489, 5013490)]
    spelled = from_cli(tmp_path, str(choline), *SPELLED[key], *seeds)
    a = by_method.jobs()
    for other in (old, spelled.jobs()):
        assert a == other and [j.label for j in a] == [j.label for j in other]
        for ja, jb in zip(a, other, strict=True):
            assert staged(ja, tmp_path / "a" / ja.label) == \
                staged(jb, tmp_path / "b" / jb.label)
            assert ja.method == jb.method == key
    assert by_method.title() == spelled.title() == methods.TITLES[key]
    assert by_method.resolved_gas == methods.METHODS[key].gas


def test_the_2000_method_names_its_run_directory_as_the_docs_say(tmp_path):
    b = from_cli(tmp_path, str(CHOLINE), "--method", "2000-he", "--seeds", "5013486")
    assert [j.label for j in b.jobs()] == ["Choline-he-5013486-ranlux-lj2000-t298-imp25"]


def test_a_method_and_a_table_of_another_gas_are_refused(tmp_path, capsys):
    n2 = str(parameters.default_path("n2"))
    with pytest.raises(cli.UsageError, match="is a table for N2 and MOBCAL 2000 \\(He\\) is a "
                                             "method for He"):
        from_cli(tmp_path, str(CHOLINE), "--method", "2000-he", "--parameters", n2)
    with pytest.raises(cli.UsageError, match="no shipped N2 set is named '2000'"):
        from_cli(tmp_path, str(CHOLINE), "--method", "2012-n2", "--parameters", "2000")
    with pytest.raises(cli.UsageError, match="no method is named '2000'; the methods are "
                                             "2012-he, 2012-n2"):
        from_cli(tmp_path, str(CHOLINE), "--method", "2000")
    assert cli.main(["run", str(CHOLINE), "--method", "current"]) == 2
    capsys.readouterr()
    with pytest.raises(SystemExit):  # run has no --gas: the method carries it
        cli.parser().parse_args(["run", str(CHOLINE), "--gas", "n2"])


@pytest.mark.parametrize("argv, want, title", [
    ([], "2012-philox-he", "MOBCAL 2012 with Philox (He)"),
    (["--rng", "ranlux"], "2012-he", "MOBCAL 2012 (He)"),
    (["--imp", "25"], "custom", "Custom (from MOBCAL 2012 with Philox (He))"),
    (["--method", "2012-n2", "--rng", "philox"], "2012-philox-n2",
     "MOBCAL 2012 with Philox (N2)"),
    (["--method", "2012-he", "--temperature", "300"], "custom",
     "Custom (from MOBCAL 2012 (He))"),
    (["--parameters", "2000", "--rng", "ranlux"], "custom",
     "Custom (from MOBCAL 2012 with Philox (He))"),
    (["--method", "2000-he", "--imp", "1000"], "custom", "Custom (from MOBCAL 2000 (He))"),
])
def test_a_run_records_the_method_its_fields_make(tmp_path, argv, want, title):
    b = from_cli(tmp_path, str(CHOLINE), *argv)
    assert b.method_now == want and b.title() == title


def test_run_has_no_settings_file_a_method_carries_the_settings(tmp_path, capsys):
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["run", str(CHOLINE), "--settings", "s.toml"])
    capsys.readouterr()


def test_the_gas_changed_over_a_method_makes_its_other_gas_or_custom(tmp_path):
    b = Batch((CHOLINE,), tmp_path, method="2012-he", gas="n2")
    assert b.method_now == "2012-n2" and [j.label for j in b.jobs()] == \
        ["Choline-n2-5013489-ranlux"]
    b = Batch((CHOLINE,), tmp_path, method="2000-he", gas="n2")
    assert b.method_now == "custom" and b.table() is None  # nitrogen has no 2000 table
    assert b.title() == "Custom (from MOBCAL 2000 (He))"


# --- method files ------------------------------------------------------------------------------

def own_table(path: Path, gas: str = "he") -> Path:
    path.write_bytes(parameters.default_path(gas).read_bytes().replace(
        b'name = "MOBCAL 2012 helium"', b'name = "my helium"'))
    return path


def test_a_saved_method_loads_back_as_the_fields_it_came_from(tmp_path):
    st = settings.resolve(temperature=298.15, itn=5)
    mine = tmp_path / "mine.method.json"
    m = methods.save(mine, "Mine at 298.15 K", "he", "2000", "ranlux", st)
    again = methods.load(mine)
    assert m == again and not m.shipped and m.key == "Mine at 298.15 K"
    assert (m.gas, m.set_name, m.generator) == ("he", "2000", "ranlux")
    assert m.table.document() == parameters.shipped("he", "2000").document()
    assert m.table.path is None
    assert m.settings.values() == st.values() and m.ref == str(mine)
    assert m.description is None
    text = mine.read_text(encoding="utf-8")
    assert text.startswith('{\n  "format": "ccs-method",\n  "version": 1,\n'
                           '  "name": "Mine at 298.15 K",\n  "gas": "He",\n'
                           '  "temperature": {\n    "value": 298.15,\n    "unit": "K"\n  },\n'
                           '  "mobcal": {\n    "generator": "ranlux",\n    "imp": 1000,\n'
                           '    "itn": 5,\n    "inp": 40,\n    "inum": 250000,\n'
                           '    "inor": 30,\n    "parameters": {\n      "format": 1,\n'
                           '      "name": "MOBCAL 2000 helium",\n')
    assert text.endswith("    }\n  }\n}\n") and "\r" not in text
    doc = json.loads(text)
    assert list(doc) == [k for k in methods.KEYS if k in doc]
    assert list(doc["mobcal"]) == list(methods.BLOCK)
    assert list(doc["mobcal"]["parameters"]) == [k for k in parameters.DOCUMENT_KEYS
                                                 if k != "combining"]
    # The batch the method makes is the batch the fields make, with the file's name recorded.
    by_file = from_cli(tmp_path, str(CHOLINE), "--method", str(mine))
    by_fields = from_cli(tmp_path, str(CHOLINE), "--method", "2000-he", "--temperature",
                         "298.15", "--imp", "1000", "--itn", "5")
    assert by_file.jobs() == by_fields.jobs()
    assert {j.method for j in by_file.jobs()} == {"Mine at 298.15 K"}
    assert by_file.jobs()[0].method_file == {"path": str(mine), "sha256": m.sha256}
    assert by_file.title() == "Mine at 298.15 K" and by_fields.method_now == "custom"
    # A field set over it is no longer the file's method.
    over = from_cli(tmp_path, str(CHOLINE), "--method", str(mine), "--imp", "25")
    assert over.method_now == "custom" and over.jobs()[0].method_file is None
    assert over.title() == "Custom (from Mine at 298.15 K)"


@pytest.mark.parametrize("key", list(methods.METHODS))
def test_save_writes_a_shipped_method_byte_for_byte(tmp_path, key):
    """The shipped files are in the form save writes: the same fields and description saved
    again are the same bytes, so one writer makes every method file, and the table each
    carries is its pinned TOML file's, in either form save takes it."""
    m = methods.METHODS[key]
    for table in (m.set_name, tables.shipped_path(m.gas, m.set_name), m.table):
        again = methods.save(tmp_path / key, m.name, m.gas, table, m.generator, m.settings,
                             description=m.description, shipped=True)
        assert again.path == tmp_path / f"{key}.method.json"
        assert again.path.read_bytes() == methods.shipped_path(key).read_bytes()
    text = methods.shipped_path(key).read_text(encoding="utf-8")
    assert methods.dumps(json.loads(text)) == text


def test_each_shipped_methods_table_renders_the_bytes_of_its_toml(tmp_path):
    """The rendered parameters.tab of each shipped table, from its TOML file and from the
    method that carries it, byte for byte: the table the program reads has not moved."""
    for key, m in methods.METHODS.items():
        (tmp_path / "toml" / key).mkdir(parents=True)
        (tmp_path / "method" / key).mkdir(parents=True)
        a = tables.shipped(m.gas, m.set_name).render(tmp_path / "toml" / key)
        b = m.table.render(tmp_path / "method" / key)
        assert a.read_bytes() == b.read_bytes(), key
        assert m.table.sha256 == tables.pin(m.gas, m.set_name)


@pytest.mark.parametrize("given, named", [("mine", "mine.method.json"),
                                          ("mine.json", "mine.method.json"),
                                          ("mine.method.json", "mine.method.json"),
                                          ("Mine.Method.JSON", "Mine.Method.JSON")])
def test_a_saved_method_file_is_named_name_method_json(tmp_path, given, named):
    m = methods.save(tmp_path / given, "Mine", "he", "2012", "philox", settings.DEFAULTS)
    assert m.path == tmp_path / named and m.path.is_file()
    assert methods.stem(m.path) == ("mine" if named.islower() else "Mine")


def test_a_method_file_carries_its_own_table_and_needs_no_other_file(tmp_path):
    (tmp_path / "tables").mkdir()
    table = own_table(tmp_path / "tables" / "mine_he.toml")
    f = tmp_path / "m.method.json"
    m = methods.save(f, "Mine", "he", table, "philox", settings.DEFAULTS)
    sha = run.hashlib.sha256(table.read_bytes()).hexdigest()
    pset = parameters.load(table, gas="he")
    assert m.table_sha256 == sha and m.set_name is None and m.table.path is None
    assert m.table.lines() == pset.lines() and m.job_table() == m.table
    carried = json.loads(f.read_text("utf-8"))["mobcal"]["parameters"]
    assert carried == pset.document() and carried["shipped"] is False
    assert carried["sha256"] == sha and carried["rows_sha256"] == pset.rows_sha256
    assert "path" not in carried
    jobs = Batch((CHOLINE,), tmp_path / "runs", method=str(f)).jobs()
    assert jobs[0].parameters == m.table and jobs[0].method == "Mine"
    assert jobs[0].label == f"Choline-he-5013489-lj{sha[:8]}"
    by_file = Batch((CHOLINE,), tmp_path / "runs", parameters=str(table)).jobs()[0]
    assert by_file.label == jobs[0].label  # the same table, by file or carried
    from_file = staged(by_file, tmp_path / "b")
    assert staged(jobs[0], tmp_path / "a") == from_file
    # The TOML file changed, then gone: the method is the same method.
    table.write_bytes(table.read_bytes() + b"\n")
    assert methods.load(f) == m
    table.unlink()
    assert methods.load(f) == m
    again = from_cli(tmp_path, str(CHOLINE), "--method", str(f)).jobs()[0]
    assert again == jobs[0] and staged(again, tmp_path / "c") == from_file


def test_a_carried_table_edited_by_hand_is_refused(tmp_path):
    """The table's rows must hash to its rows_sha256, and a table that says it is shipped must
    be the pinned file's: neither a hand edit nor a mislabelled table names a table it is not."""
    table = own_table(tmp_path / "mine_he.toml")
    f = methods.save(tmp_path / "m", "Mine", "he", table, "philox", settings.DEFAULTS).path
    doc = json.loads(f.read_text(encoding="utf-8"))
    rows = doc["mobcal"]["parameters"]["element"]
    rows[1]["sigma"] = "3.0127d0"
    f.write_text(methods.dumps(doc), encoding="utf-8")
    with pytest.raises(methods.MethodError, match="mobcal.parameters: its rows differ from "
                                                  "those it was saved with"):
        methods.load(f)
    with pytest.raises(BatchError, match="its rows differ"):
        Batch((CHOLINE,), tmp_path / "runs", method=str(f))
    # A shipped table relabelled: its provenance changed, its rows' hash still theirs.
    s = json.loads(methods.shipped_path("2012-he").read_text(encoding="utf-8"))
    s["mobcal"]["parameters"]["element"][0]["provenance"] = "edited"
    f.write_text(methods.dumps(s), encoding="utf-8")
    with pytest.raises(methods.MethodError, match="says it is the shipped '2012' set and "
                                                  "differs from mobcal_He.toml in element 1, "
                                                  "provenance"):
        methods.load(f)
    s = json.loads(methods.shipped_path("2012-he").read_text(encoding="utf-8"))
    s["mobcal"]["parameters"]["shipped"] = False
    f.write_text(methods.dumps(s), encoding="utf-8")
    with pytest.raises(methods.MethodError, match="shipped is false and its sha256 is the pin "
                                                  "of the shipped '2012' set"):
        methods.load(f)


BASE = json.loads(methods.shipped_path("2012-philox-he").read_text(encoding="utf-8"))
BASE["name"] = "X"
del BASE["description"]


def _at(doc: dict, path: str) -> tuple[object, object]:
    """The container and the key a ``body`` keyword names: ``mobcal__imp`` is the block's
    ``imp``, ``mobcal__parameters__element__1__sigma`` the second row's sigma."""
    *outer, last = path.split("__")
    d = doc
    for k in outer:
        d = d[int(k)] if isinstance(d, list) else d[k]
    return d, int(last) if isinstance(d, list) else last


def body(drop: tuple[str, ...] = (), **fields) -> str:
    """A method file's text: ``BASE`` without ``drop``, with ``fields`` set or added, each
    named as ``_at`` reads it."""
    doc = json.loads(json.dumps(BASE))
    for k in drop:
        d, key = _at(doc, k)
        del d[key]
    for k, v in fields.items():
        d, key = _at(doc, k)
        d[key] = v
    return json.dumps(doc, indent=2)


T = "mobcal__parameters"  # the table's keyword prefix
# A method file the reader refuses, and the start of what it says; the schema refuses each too.
REFUSED = [
    (body(drop=("mobcal__generator",)), "no generator; the mobcal block needs"),
    (body(drop=("version",)), "no version; a method file begins"),
    (body(drop=("format",)), "no format; a method file begins"),
    (body(drop=("temperature",)), "no temperature; a method file needs"),
    (body(drop=("mobcal",)), "no mobcal; a method file needs"),
    (body(drop=("mobcal",), mobcalmpi={"ntraj": 1}),
     "a method for mobcalmpi, whose block it carries; MOBCAL runs a method with a 'mobcal' "
     "block"),
    (body(sead=1), "unknown key 'sead'"),
    (body(mobcal__sead=1), "unknown key 'sead'; the keys of the mobcal block are"),
    (body(mobcal="x"), "mobcal must be an object"),
    (body(seed=0), "seed is 0; a seed is a positive integer up to 2147483647"),
    (body(seed=2147483648), "seed is 2147483648"),
    (body(seed="42"), "seed is '42'"),
    (body(seed=4.2), "seed is 4.2"),
    (body(seed=True), "seed is True"),
    (body(seed=None), "seed is None"),
    (body(format=1), "format is 1; this reader reads 'ccs-method'"),
    (body(format="ccs-ion"), "format is 'ccs-ion'"),
    (body(format="mobcal-method"), "format is 'mobcal-method', the name this format had in "
                                   "development versions before 2.1.0, which no release wrote"),
    (body(version=2), "version is 2; this version of MOBCAL reads version 1 of ccs-method"),
    (body(version=True), "version is True"),
    (body(version="1"), "version is '1'"),
    (body(gas="Ar"), "gas is 'Ar'; the gases are He, N2"),
    (body(gas="he"), "gas is 'he'; the gases are He, N2"),
    (body(gas=["He"]), r"gas is \['He'\]"),
    (body(gas="N2"), "is a table for He, not N2"),
    (body(mobcal__generator="rand"), "generator is 'rand'"),
    (body(name=""), "name must be 1 to 60"),
    (body(name="X "), "name must be 1 to 60"),
    (body(name="A\tB"), "name must be 1 to 60"),
    (body(name="x" * 61), "name must be 1 to 60"),
    (body(name=7), "name must be 1 to 60"),
    (body(description=42), "description must be a string, not 42"),
    (body(description=None), "description must be a string, not None"),
    (body(mobcal__itn=0), "itn is 0"),
    (body(temperature__value=0), "temperature 0 is not a positive number"),
    (body(temperature__value="301"), "temperature must be a number"),
    (body(temperature=301), 'temperature must be {"value": T, "unit": "K"}'),
    (body(temperature__unit="C"), "temperature.unit is 'C'; it is 'K'"),
    (body(temperature__kelvin=1), "temperature must be"),
    (body().replace('"value": 301', '"value": 1e400'), "temperature inf is not a positive"),
    (body(mobcal__imp=1.5), "imp must be an integer"),
    (body(mobcal__inor=101), "inor is 101; 1 to 100"),
    (body(drop=("mobcal__imp",)), "no imp; the mobcal block needs"),
    (body(drop=(f"{T}",)), "no parameters; the mobcal block needs"),
    (body(**{f"{T}__sha256": "A" * 64}), "sha256 must be 64 lowercase hexadecimal digits"),
    (body(**{f"{T}__rows_sha256": "a"}), "rows_sha256 must be 64 lowercase hexadecimal"),
    (body(**{f"{T}__shipped": "yes"}), "shipped must be true or false"),
    (body(**{f"{T}__path": "t.toml"}), "unknown key 'path'"),
    (body(**{f"{T}__format": 2}), "format is 2; this version of mobcal reads format 1"),
    (body(**{f"{T}__element__1__sigma": "3.0126e0"}), "is not a Fortran real literal"),
    (body(**{f"{T}__element__1__sigma": 3.0126}), "must be a string holding the Fortran"),
    (body(**{f"{T}__element__1__status": "guessed"}), "status is 'guessed'"),
    (body(**{f"{T}__element": []}), "0 elements; 1 to 100 are allowed"),
    (body(**{f"{T}__form": "combining"}), "the He program implements 'pair' only"),
    ("[]", "not a method file: the file must be one JSON object"),
]


@pytest.mark.parametrize("text, match", REFUSED)
def test_a_method_file_that_cannot_be_used_is_refused_by_key(tmp_path, text, match):
    f = tmp_path / "bad.method.json"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(methods.MethodError, match=re.escape(match) if "{" in match else match):
        methods.load(f)


@pytest.mark.parametrize("key", methods.BLOCK)
def test_every_key_of_the_block_is_required(tmp_path, key):
    """A method document is a record: no setting is taken by default from its absence."""
    f = tmp_path / "short.method.json"
    f.write_text(body(drop=(f"mobcal__{key}",)), encoding="utf-8")
    with pytest.raises(methods.MethodError, match=f"no {key}; the mobcal block needs"):
        methods.load(f)


@pytest.mark.parametrize("text, match", [
    (body().replace('"name": "X"', '"name": "X",\n  "name": "Y"'),
     "key 'name' appears twice in one object"),
    (body().replace('"value": 301', '"value": NaN'), "NaN is not a JSON number"),
    (body().replace('"imp": 1000', '"imp": Infinity'), "Infinity is not a JSON number"),
    (body()[:-2], "not JSON: "),
    ("﻿" + body(seed=3), None),  # a byte-order mark, as some editors write, is read
])
def test_a_method_file_is_read_as_strict_json(tmp_path, text, match):
    """As the ion file is read: a key twice in one object, or a constant JSON does not have,
    is refused by name rather than read one way."""
    f = tmp_path / "m.method.json"
    f.write_text(text, encoding="utf-8")
    if match is None:
        assert methods.load(f).seed == 3
        return
    with pytest.raises(methods.MethodError, match=match):
        methods.load(f)


TOML_METHOD = ('format = 1\nname = "Old"\ngas = "he"\nparameters = "2012"\n'
               'generator = "philox"\n')


def test_a_toml_method_file_is_refused_naming_the_json_form(tmp_path):
    """The TOML method files of 2.0 were converted to JSON when the format changed; a TOML
    method file is refused with a message that says what a method file is now."""
    f = tmp_path / "old.toml"
    f.write_text(TOML_METHOD, encoding="utf-8")
    want = "a TOML method file, which this version of MOBCAL does not read; a method file is " \
        "JSON, NAME.method.json"
    with pytest.raises(methods.MethodError, match=want):
        methods.load(f)
    with pytest.raises(methods.MethodError, match=want):
        methods.get(str(f))
    with pytest.raises(cli.UsageError, match=want):
        from_cli(tmp_path, str(CHOLINE), "--method", str(f))
    with pytest.raises(BatchError, match="a TOML method file"):
        Batch((CHOLINE,), tmp_path / "runs", method=str(f))
    # Gone is refused the same way, never read as a method's key.
    with pytest.raises(methods.MethodError, match="gone.toml: a TOML method file"):
        methods.get(str(tmp_path / "gone.toml"))
    with pytest.raises(methods.MethodError, match="gone.method.json: cannot read"):
        methods.get(str(tmp_path / "gone.method.json"))


def test_clash_finds_a_shipped_methods_name_or_key_case_folded():
    for key, m in methods.METHODS.items():
        assert methods.clash(m.name) == key and methods.clash(key) == key
        assert methods.clash(m.name.upper()) == key and methods.clash(key.upper()) == key
    assert methods.clash("custom") == methods.clash("Custom") == methods.CUSTOM
    assert methods.clash("Mine") is None and methods.clash("2012") is None
    assert methods.clash("MOBCAL 2012 (He) mine") is None


def clashing(tmp_path: Path, name: str, **changes) -> Path:
    """The shipped 2012-he file under another name and description, with ``changes`` made to
    its block and core."""
    doc = json.loads(methods.shipped_path("2012-he").read_text(encoding="utf-8"))
    doc |= {"name": name, "description": "ours"}
    for k, v in changes.items():
        if k in methods.BLOCK:
            doc["mobcal"][k] = v
        else:
            doc[k] = v
    f = tmp_path / "mine.method.json"
    f.write_text(methods.dumps(doc), encoding="utf-8", newline="\n")
    return f


@pytest.mark.parametrize("name, key", [
    ("MOBCAL 2012 (He)", "2012-he"),  # a shipped method's name, which the window lists
    ("2012-he", "2012-he"),  # a shipped key, which the record and the methods text read
    ("mobcal 2012 with philox (n2)", "2012-philox-n2"),  # case-folded
    ("2000-HE", "2000-he"),
])
def test_a_file_named_as_a_shipped_method_is_refused_wherever_it_is_loaded(tmp_path, name, key):
    """A run records a method file by its name and the methods text describes a shipped method
    by its key, so a file of one's own under either would have its values described as the
    shipped method's: ``load`` refuses it, and with it ``mobcal run``, a batch and ``save``."""
    f = clashing(tmp_path, name, generator="philox", temperature={"value": 298.15, "unit": "K"})
    want = f"mine.method.json: '{re.escape(name)}' is the name of the shipped method {key}, " \
        "which a run of the file would record; give the file another name$"
    with pytest.raises(methods.MethodError, match=want):
        methods.load(f)
    with pytest.raises(methods.MethodError, match=want):
        methods.get(str(f))
    with pytest.raises(cli.UsageError, match=want):
        from_cli(tmp_path, str(CHOLINE), "--method", str(f))
    with pytest.raises(BatchError, match=want):
        Batch((CHOLINE,), tmp_path / "runs", method=str(f))
    m = methods.from_document(json.loads(f.read_text(encoding="utf-8")), f, "")
    assert m.name == name  # a result file's document is read as it is (mobcal.io.result)
    out = tmp_path / "saved.method.json"
    with pytest.raises(methods.MethodError, match="saved.method.json: '.*' is the name of the "
                                                  f"shipped method {key}"):
        methods.save(out, name, "he", "2012", "ranlux", settings.DEFAULTS)
    assert not out.exists()  # refused before the file is written
    for key2, shipped in methods.METHODS.items():  # the shipped files themselves load
        assert methods.load(shipped.path, shipped=True).key == key2


def test_a_file_equal_to_the_shipped_method_of_its_name_is_refused_saying_so(tmp_path):
    """A seed and a description are not fields that identify a method: a file of a shipped
    method's values under its name is refused, and the message says the shipped method makes
    the same runs."""
    f = clashing(tmp_path, "MOBCAL 2012 (He)", seed=42)
    with pytest.raises(methods.MethodError, match="is the name of the shipped method 2012-he, "
                       "which a run of the file would record; give the file another name; the "
                       "file holds the values of 2012-he, so the shipped method itself makes "
                       "the same runs$"):
        methods.load(f)
    with pytest.raises(methods.MethodError, match="the shipped method 2012-he.*another name$"):
        methods.load(clashing(tmp_path, "MOBCAL 2012 (He)", itn=9))  # other values: no more


def test_a_file_named_custom_is_refused(tmp_path):
    """``custom`` is what a record says of settings no method gives, and the methods text
    reads it as such."""
    for name in ("custom", "Custom"):
        with pytest.raises(methods.MethodError, match=f"'{name}' is the name a run records for "
                                                      "custom settings; give the file another "
                                                      "name$"):
            methods.load(clashing(tmp_path, name))


def test_a_description_is_carried_and_is_not_part_of_the_method(tmp_path):
    assert all(m.description for m in methods.METHODS.values())
    plain = methods.save(tmp_path / "plain", "Plain", "he", "2012", "ranlux", settings.DEFAULTS)
    said = methods.save(tmp_path / "said", "Said", "he", "2012", "ranlux", settings.DEFAULTS,
                        description="The 2012 release in helium, saved with a note.")
    assert "description" not in json.loads(plain.path.read_text(encoding="utf-8"))
    assert said.description == "The 2012 release in helium, saved with a note."
    assert list(json.loads(said.path.read_text(encoding="utf-8")))[3] == "description"
    pin = parameters.SHA256[parameters.FILES["he"]]
    for m in (plain, said):  # both are the 2012 helium calculation
        assert m.matches("he", pin, "ranlux", settings.DEFAULTS)
        assert methods.identify(m.gas, m.table_sha256, m.generator, m.settings) == "2012-he"
    a, b = (from_cli(tmp_path, str(CHOLINE), "--method", str(m.path)).jobs()[0]
            for m in (plain, said))
    assert a.label == b.label and staged(a, tmp_path / "a") == staged(b, tmp_path / "b")
    # A shipped method says what it is; verify says so of one that does not.
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    for key in methods.SHA256:
        (shipped / f"{key}.method.json").write_bytes(methods.shipped_path(key).read_bytes())
    f = shipped / "2012-he.method.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    del doc["description"]
    f.write_text(methods.dumps(doc), encoding="utf-8", newline="\n")
    assert "2012-he.method.json: carries no description; a shipped method says what it is" in \
        methods.verify(shipped)


def test_verify_refuses_a_shipped_method_with_a_table_of_ones_own(tmp_path):
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    for key in methods.SHA256:
        (shipped / f"{key}.method.json").write_bytes(methods.shipped_path(key).read_bytes())
    table = parameters.load(own_table(tmp_path / "mine_he.toml"), gas="he")
    f = shipped / "2012-he.method.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    doc["mobcal"]["parameters"] = table.document()
    f.write_text(methods.dumps(doc), encoding="utf-8", newline="\n")
    assert "2012-he.method.json: carries a table of one's own; a shipped method carries a " \
        "shipped set" in methods.verify(shipped)


# --- the schema ----------------------------------------------------------------------------

def schema() -> dict:
    return json.loads(methods.SCHEMA.read_text(encoding="utf-8"))


def validator() -> jsonschema.Draft202012Validator:
    s = schema()
    jsonschema.Draft202012Validator.check_schema(s)
    return jsonschema.Draft202012Validator(s)


def test_every_shipped_and_saved_method_is_valid_against_the_schema(tmp_path):
    v = validator()
    for key in methods.SHA256:
        v.validate(json.loads(methods.shipped_path(key).read_text(encoding="utf-8")))
    table = own_table(tmp_path / "mine_he.toml")
    st = settings.resolve(temperature=298.15, itn=5)
    for i, (t, seed, said) in enumerate([("2012", None, None), ("2000", 42, "A note."),
                                         (table, 7, None)]):
        m = methods.save(tmp_path / f"m{i}", f"Mine {i}", "he", t, "ranlux", st, seed=seed,
                         description=said)
        v.validate(json.loads(m.path.read_text(encoding="utf-8")))


def test_the_schema_holds_the_readers_keys_and_bounds():
    s, v = schema(), validator()
    p, d = s["properties"], s["$defs"]
    assert tuple(p) == methods.KEYS and tuple(s["required"]) == methods.REQUIRED
    assert p["format"]["const"] == methods.FORMAT
    assert (p["version"]["const"],) == methods.VERSIONS and methods.VERSION in methods.VERSIONS
    assert p["name"]["maxLength"] == methods.MAX_NAME
    assert p["gas"]["enum"] == list(parameters.GAS.values())
    assert p["temperature"]["properties"]["unit"]["const"] == methods.TEMPERATURE_UNIT
    assert p["temperature"]["properties"]["value"]["exclusiveMaximum"] == \
        settings.MAX_TEMPERATURE
    assert p["seed"]["maximum"] == MAX_SEED
    assert f"{methods.DEFAULT_SEED}, the 2012 seed" in p["seed"]["description"]
    b = d["mobcal"]
    assert tuple(b["properties"]) == methods.BLOCK == tuple(b["required"])
    assert tuple(b["properties"]["generator"]["enum"]) == GENERATORS
    for k, (lo, hi) in settings.BOUNDS.items():
        q = b["properties"][k]
        assert (q["minimum"], q["maximum"]) == (lo, hi), k
        said = re.search(r"(\d+) in 2012", q["description"]).group(1)
        assert int(said) == getattr(settings.DEFAULTS, k), k
    t = d["table"]
    assert tuple(t["properties"]) == parameters.DOCUMENT_KEYS
    assert set(t["required"]) == set(parameters.DOCUMENT_KEYS) - {"combining"}
    assert tuple(t["properties"]["kinds"]["required"]) == parameters.COLUMNS
    assert tuple(t["properties"]["combining"]["required"]) == parameters.CONSTANTS
    assert t["properties"]["element"]["maxItems"] == parameters.MAX_ROWS
    assert t["properties"]["name"]["maxLength"] == parameters.MAX_NAME
    assert tuple(d["element"]["required"]) == parameters.ELEMENT_FIELDS
    assert tuple(d["element"]["properties"]["status"]["enum"]) == parameters.STATUS
    assert tuple(d["element"]["properties"]["rhs_status"]["enum"]) == parameters.RHS_STATUS
    assert d["token"]["maxLength"] == parameters.MAX_TOKEN
    for e in parameters.EXPRESSIONS:
        assert re.fullmatch(d["token"]["pattern"], e)
    for gas in parameters.SETS:  # the table is the gas's
        other = "N2" if gas == "he" else "He"
        doc = json.loads(methods.shipped_path(f"2012-{gas}").read_text(encoding="utf-8"))
        assert v.is_valid(doc) and not v.is_valid({**doc, "gas": other})


@pytest.mark.parametrize("text, match", REFUSED)
def test_the_schema_refuses_what_the_reader_refuses(text, match):
    assert not validator().is_valid(json.loads(text))


def _shipped_table_as_own(**rows) -> str:
    """BASE with its table relabelled as one's own (another TOML's hash) and rows changed,
    its rows_sha256 recomputed, so that only what the document's rows say can refuse it."""
    doc = json.loads(body())
    t = doc["mobcal"]["parameters"]
    t |= {"sha256": "b" * 64, "shipped": False}
    for k, v in rows.items():
        i, f = k.split("__")
        t["element"][int(i)][f] = v
    try:
        t["rows_sha256"] = parameters.from_document(
            {**t, "rows_sha256": "0" * 64}, "probe").rows_sha256
    except parameters.ParameterError:
        pass  # a row the reader refuses before its hash
    return json.dumps(doc, indent=2)


@pytest.mark.parametrize("text, match", [
    (body(mobcal__itn=100, mobcal__inp=100), "at most 9999999 points"),
    (body(name="A​B"), "name must be 1 to 60 printable"),
    (body(mobcal__imp=1000.0), "imp must be an integer, not 1000.0"),
    (body(seed=42.0), "seed is 42.0"),
    (body(version=1.0), "version is 1.0"),
    (body().replace('"name": "X"', '"name": "X",\n  "name": "Y"'), "appears twice"),
    (body(**{f"{T}__element__1__sigma": "3.0127d0"}), "its rows differ from those it was saved"),
    (body(**{f"{T}__shipped": False}), "shipped is false and its sha256 is the pin of the "
                                       "shipped '2012' set"),
    (body(**{f"{T}__sha256": "b" * 64}), "shipped is true and its sha256 is the pin of no "
                                         "shipped set"),
    (_shipped_table_as_own(**{"1__sigma": "3.0126"}), "is spelled single precision and the "
                                                      "column is declared double"),
    (_shipped_table_as_own(**{"1__sigma": "0.0d0"}), "'0.0d0' is not positive"),
    (_shipped_table_as_own(**{"1__key": 1}), "key 1 appears twice"),
])
def test_what_only_the_reader_refuses(tmp_path, text, match):
    """The rules the schema's description lists as the reader's: a document the schema accepts
    and ``load`` refuses."""
    assert validator().is_valid(json.loads(text))
    f = tmp_path / "bad.method.json"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(methods.MethodError, match=match):
        methods.load(f)


# --- the record, the summary and the study folder ------------------------------------------

def test_the_record_and_the_summary_carry_the_method(tmp_path):
    inp = write_input(tmp_path / "ok.mfj", "ok")
    jobs = [Job(inp, "he", 1, tmp_path / "runs"),
            Job(inp, "he", 1, tmp_path / "runs", generator="ranlux")]
    s = run_many(jobs, 2, launcher=launcher)
    csv_path, json_path = s.write(tmp_path / "runs")
    recs = [json.loads((j.run_dir / "record.json").read_text(encoding="utf-8")) for j in jobs]
    assert [r["method"] for r in recs] == ["2012-philox-he", "2012-he"]
    assert [r["method_file"] for r in recs] == [None, None]
    assert [r["method"] for r in json.loads(json_path.read_text(encoding="utf-8"))["runs"]] \
        == ["2012-philox-he", "2012-he"]
    assert [line.split(",")[5] for line in csv_path.read_text().splitlines()] == \
        ["method", "2012-philox-he", "2012-he"]


def test_a_method_seed_is_the_first_seed_and_seeds_wins(tmp_path):
    """A method's seed is where its runs start without --seeds; --seeds wins when given, and
    the run is still a run of the method, which the seed does not identify."""
    assert all(m.seed is None and m.first_seed == batch.DEFAULT_SEED
               for m in methods.METHODS.values())
    plain = methods.save(tmp_path / "plain", "Plain", "he", "2012", "ranlux",
                         settings.DEFAULTS)
    assert "seed" not in plain.path.read_text(encoding="utf-8") and plain.seed is None
    m = methods.save(tmp_path / "m", "Seeded", "he", "2012", "ranlux", settings.DEFAULTS,
                     seed=42)
    assert '  },\n  "seed": 42,\n  "mobcal": {\n' in m.path.read_text(encoding="utf-8")
    assert (m.seed, m.first_seed) == (42, 42) and methods.load(m.path).seed == 42
    by_method = from_cli(tmp_path, str(CHOLINE), "--method", str(m.path))
    assert [j.seed for j in by_method.jobs()] == [42]
    assert {j.method for j in by_method.jobs()} == {"Seeded"}
    given = from_cli(tmp_path, str(CHOLINE), "--method", str(m.path), "--seeds", "7,8")
    assert [j.seed for j in given.jobs()] == [7, 8]
    assert {j.method for j in given.jobs()} == {"Seeded"}
    assert [j.seed for j in from_cli(tmp_path, str(CHOLINE)).jobs()] == [batch.DEFAULT_SEED]
    # Shipped methods carry none; verify says so of one that does.
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    for key in methods.SHA256:
        (shipped / f"{key}.method.json").write_bytes(methods.shipped_path(key).read_bytes())
    f = shipped / "2012-he.method.json"
    f.write_text(methods.dumps({**json.loads(f.read_text(encoding="utf-8")), "seed": 42}),
                 encoding="utf-8", newline="\n")
    assert "2012-he.method.json: carries a seed; a shipped method carries none" in \
        methods.verify(shipped)


def test_a_batch_refuses_a_seed_the_program_cannot_take(tmp_path):
    with pytest.raises(BatchError, match="seed 0: a seed is a positive integer"):
        Batch((CHOLINE,), tmp_path / "runs", seeds=(0,))
    with pytest.raises(cli.UsageError, match="seed 2147483648"):
        from_cli(tmp_path, str(CHOLINE), "--seeds", "2147483648")


def test_a_run_from_a_method_file_records_its_name_and_sha256(tmp_path):
    inp = write_input(tmp_path / "ok.mfj", "ok")
    m = methods.save(tmp_path / "m.method.json", "My method", "n2", "2012", "philox",
                     settings.resolve(itn=2))
    b = Batch((inp,), tmp_path / "runs", method=m.ref, seeds=(1,), split=None)
    s = run_many(b.jobs(), 1, launcher=launcher)
    _, json_path = s.write(tmp_path / "runs")
    rec = json.loads((b.jobs()[0].run_dir / "record.json").read_text(encoding="utf-8"))
    assert rec["method"] == "My method" and rec["binary"]["gas"] == "n2"
    assert rec["method_file"] == {"path": str(tmp_path / "m.method.json"),
                                  "sha256": m.sha256}
    assert json.loads(json_path.read_text(encoding="utf-8"))["runs"][0]["method_file"] == \
        rec["method_file"]
    para = methods.text(methods.read_records([tmp_path / "runs"]))
    assert "The nitrogen calculations used the method My method: the MOBCAL 2012 nitrogen" in para


def test_a_record_holds_every_field_of_its_method(tmp_path):
    """The record needs no method file to say what the method was: the gas, the generator, the
    seed, the table by path and SHA-256 and the six settings are each in it, so a method file
    that moves, changes or goes leaves its runs described."""
    inp = write_input(tmp_path / "ok.mfj", "ok")
    table = own_table(tmp_path / "mine_he.toml")
    m = methods.save(tmp_path / "m.method.json", "Mine", "he", table, "ranlux",
                     settings.resolve(temperature=298.15, itn=2), seed=42)
    b = Batch((inp,), tmp_path / "runs", method=m.ref, split=None)
    run_many(b.jobs(), 1, launcher=launcher)
    rec = json.loads((b.jobs()[0].run_dir / "record.json").read_text(encoding="utf-8"))
    assert rec["binary"]["gas"] == m.gas
    assert (rec["mobcal_in"]["generator"], rec["mobcal_in"]["seed"]) == (m.generator, m.seed)
    # the table came from the method, not a file: no path, the TOML file's SHA-256
    assert (rec["parameters"]["path"], rec["parameters"]["sha256"]) == (None, m.table_sha256)
    assert {k: rec["settings"][k] for k in settings.NAMES} == m.settings.values()


@pytest.mark.parametrize("old, gas, new", [("current", "he", "2012-philox-he"),
                                           ("current", "n2", "2012-philox-n2"),
                                           ("2012", "n2", "2012-n2"), ("2000", "he", "2000-he"),
                                           ("custom", "he", "custom")])
def test_a_record_from_before_methods_carried_their_gas_still_reads(tmp_path, old, gas, new):
    inp = write_input(tmp_path / "ok.mfj", "ok")
    job = Job(inp, gas, 1, tmp_path / "runs")
    run_many([job], 1, launcher=launcher)
    f = job.run_dir / "record.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    del doc["method_file"]  # as the version before wrote it
    doc["method"] = old
    f.write_text(json.dumps(doc), encoding="utf-8")
    assert methods.record_method(doc) == new
    assert run.read_records(tmp_path / "runs")[job.label]["method"] == new
    methods.text(methods.read_records([job.run_dir]))  # reads, whatever the old name


def test_the_summary_covers_every_run_in_the_folder(tmp_path):
    out = tmp_path / "runs"
    a = write_input(tmp_path / "a.mfj", "ok")
    b = write_input(tmp_path / "b.mfj", "refuse")
    run_many([Job(a, "he", 1, out)], 1, launcher=launcher).write(out)
    s = run_many([Job(b, "he", 2, out), Job(a, "he", 3, out)], 2, launcher=launcher)
    csv_path, json_path = s.write(out)
    doc = json.loads(json_path.read_text(encoding="utf-8"))
    assert [r["name"] for r in doc["runs"]] == ["a-he-1", "a-he-3", "b-he-2"]
    assert doc["batch"] == ["b-he-2", "a-he-3"] and doc["workers"] == 2
    assert [r["status"] for r in doc["runs"]] == ["ok", "ok", "failed"]
    assert doc["runs"][0]["output"] == str(out / "a-he-1" / "mobcal.out")
    assert len(csv_path.read_text().splitlines()) == 4


def test_a_table_other_than_the_default_names_the_run_directory(tmp_path):
    inp = write_input(tmp_path / "ok.mfj", "ok")
    mine = tmp_path / "mine.toml"
    mine.write_bytes(parameters.default_path("he").read_bytes().replace(
        b'name = "MOBCAL 2012 helium"', b'name = "my helium"'))
    copy = tmp_path / "copy.toml"
    copy.write_bytes(parameters.default_path("he").read_bytes())
    sha = run.hashlib.sha256(mine.read_bytes()).hexdigest()
    assert Job(inp, "he", 1, tmp_path).label == "ok-he-1"
    assert Job(inp, "he", 1, tmp_path, parameters=copy).label == "ok-he-1"
    assert Job(inp, "he", 1, tmp_path,
               parameters=parameters.shipped_path("he", "2000")).label == "ok-he-1-lj2000"
    assert Job(inp, "he", 1, tmp_path, parameters=mine).label == f"ok-he-1-lj{sha[:8]}"
    assert Job(inp, "he", 1, tmp_path, parameters=mine).method == "custom"


def test_prior_runs_in_the_folder(tmp_path):
    out = tmp_path / "runs"
    a = write_input(tmp_path / "a.mfj", "ok")
    bad = write_input(tmp_path / "bad.mfj", "refuse")
    run_many([Job(a, "he", 1, out), Job(bad, "he", 1, out)], 2, launcher=launcher)
    other = tmp_path / "elsewhere"
    other.mkdir()
    a2 = write_input(other / "a.mfj", "sets 2")  # another input under the same name
    found = {p.job.input: p for p in batch.prior([Job(a, "he", 1, out), Job(bad, "he", 1, out),
                                                  Job(a, "he", 2, out)])}
    assert found[a].kind == batch.DONE and found[bad].kind == batch.NOT_DONE
    assert len(found) == 2  # seed 2 has no directory
    clash = batch.prior([Job(a2, "he", 1, out)])
    assert [p.kind for p in clash] == [batch.CLASH]
    assert cli.main(["run", str(a2), "--seeds", "1", "--out", str(out)]) == 2


def two_of_a_name(tmp_path: Path, second: str = "sets 2") -> tuple[Path, Path]:
    for d in ("one", "two"):
        (tmp_path / d).mkdir()
    return (write_input(tmp_path / "one" / "c01.mfj", "ok"),
            write_input(tmp_path / "two" / "c01.mfj", second))


@pytest.mark.parametrize("second", ["sets 2", "ok"])  # another ion, and a copy of the first
@pytest.mark.parametrize("extra", [[], ["--skip-done"]])
def test_two_inputs_of_one_batch_never_share_a_run_directory(tmp_path, monkeypatch, capsys,
                                                             second, extra):
    monkeypatch.setattr(fortran, "find_binary", lambda gas: FAKE)
    monkeypatch.setattr(fortran, "check_programs",
                        lambda gas: fortran.Programs(gas, FAKE.parent, (), False))
    monkeypatch.setattr(cli, "run_many", lambda *a, **k: pytest.fail("a run started"))
    a, b = two_of_a_name(tmp_path, second)
    out = tmp_path / "runs"
    assert cli.main(["run", str(tmp_path / "*" / "c01.mfj"), "--seeds", "1,2",
                     "--out", str(out), *extra]) == 2
    err = capsys.readouterr().err
    assert err.count(str(a)) == err.count(str(b)) == 1  # once, not once per seed
    assert "would share the run directory c01-he-1" in err and "rename the inputs" in err
    assert not out.exists()


def test_the_inputs_that_would_share_a_run_directory(tmp_path, monkeypatch):
    def jobs(*inputs, seeds=(1, 2)):
        return Batch(tuple(Path(i) for i in inputs), tmp_path, seeds=seeds).jobs()

    assert batch.shared(jobs("a/x.mfj", "a/y.mfj", "b/z.mfj")) == []
    assert batch.shared(jobs("a/x.mfj")) == []
    # An ion file and a .mfj of one stem, and three of a name.
    assert [s.inputs for s in batch.shared(jobs("a/x.mfj", "a/x.ion.json", "a/y.mfj"))] == \
        [(Path("a/x.mfj"), Path("a/x.ion.json"))]
    three, = batch.shared(jobs("a/x.mfj", "b/x.mfj", "c/x.mfj"))
    assert str(three).startswith(f"{Path('a/x.mfj')}, {Path('b/x.mfj')} and {Path('c/x.mfj')} ")
    # The names differ only in case: one directory where the file system folds it.
    cased = jobs("a/x.mfj", "b/X.mfj")
    for platform, n in (("win32", 1), ("darwin", 1), ("linux", 0)):
        monkeypatch.setattr(batch.sys, "platform", platform)
        assert len(batch.shared(cased)) == n


# --- stop -----------------------------------------------------------------------------------

def test_stop_ends_a_batch_and_marks_its_runs_stopped(tmp_path):
    out = tmp_path / "runs"
    jobs = [Job(write_input(tmp_path / f"s{i}.mfj", "sleep 30"), "he", i, out)
            for i in (1, 2, 3)]
    jobs.append(Job(write_input(tmp_path / "later.mfj", "ok"), "he", 9, out))
    stop = Stop()
    timer = run.threading.Timer(1.5, stop)
    timer.start()
    t0 = time.perf_counter()
    s = run_many(jobs, workers=3, launcher=launcher, stop=stop)
    assert time.perf_counter() - t0 < 15
    assert [r.status for r in s.results] == ["stopped"] * 4
    assert s.results[3].message == "not started: the batch was stopped"
    assert not jobs[3].run_dir.exists()
    rec = json.loads((jobs[0].run_dir / "record.json").read_text(encoding="utf-8"))
    assert rec["status"] == "stopped" and rec["message"].startswith("stopped")
    assert "4 stopped" in str(s) and not s.failed
    _, json_path = s.write(out)
    assert {r["status"] for r in json.loads(json_path.read_text())["runs"]} == {"stopped"}


def test_drain_lets_the_runs_in_flight_finish_and_starts_nothing_more(tmp_path):
    out = tmp_path / "runs"
    jobs = [Job(write_input(tmp_path / f"s{i}.mfj", "sleep 2"), "he", i, out) for i in (1, 2)]
    jobs += [Job(write_input(tmp_path / f"later{i}.mfj", "ok"), "he", i, out) for i in (3, 4)]
    stop = Stop()
    started = []

    def on_start(job):
        started.append(job)
        if len(started) == 2:
            stop.drain()
    s = run_many(jobs, workers=2, launcher=launcher, stop=stop, on_start=on_start)
    assert [r.status for r in s.results] == ["ok", "ok", "waiting", "waiting"]
    assert s.results[2].message == "not started: the batch was paused"
    assert not jobs[2].run_dir.exists() and not s.failed and not s.stopped
    assert [r.job for r in s.waiting] == jobs[2:] and "2 waiting" in str(s)
    _, json_path = s.write(out)
    doc = json.loads(json_path.read_text(encoding="utf-8"))
    assert [r["name"] for r in doc["runs"]] == sorted(j.label for j in jobs[:2])
    assert doc["batch"] == [j.label for j in jobs[:2]]


def test_a_waiting_run_leaves_an_earlier_record_of_its_name_in_the_summary(tmp_path):
    out = tmp_path / "runs"
    job = Job(write_input(tmp_path / "a.mfj", "ok"), "he", 1, out)
    run_many([job], 1, launcher=launcher).write(out)
    stop = Stop()
    stop.drain()
    s = run_many([job], 1, launcher=launcher, stop=stop)
    assert s.results[0].waiting
    _, json_path = s.write(out)
    assert [r["status"] for r in json.loads(json_path.read_text())["runs"]] == ["ok"]


def test_stop_ends_a_split_run_before_its_combining_run(tmp_path):
    job = Job(write_input(tmp_path / "s.mfj", "sleep 30"), "he", 1, tmp_path / "runs", split=3)
    stop = Stop()
    run.threading.Timer(1.5, stop).start()
    t0 = time.perf_counter()
    r = run_many([job], 1, launcher=launcher, stop=stop).results[0]
    assert time.perf_counter() - t0 < 15
    assert r.status == "stopped" and not (job.run_dir / "mobcal.out").exists()


def test_no_process_opens_a_console_window(tmp_path, monkeypatch):
    # The window's mobcal-gui.exe has no console, and Windows gives each console program it
    # starts a console window of its own unless told not to: one per run, and one per taskkill.
    seen = []
    popen, sub_run = run.subprocess.Popen, run.subprocess.run

    def spy_popen(*a, **kw):
        seen.append(("Popen", kw))
        return popen(*a, **kw)

    def spy_run(*a, **kw):
        seen.append(("run", kw))
        return sub_run(*a, **kw)

    monkeypatch.setattr(run.subprocess, "Popen", spy_popen)
    monkeypatch.setattr(run.subprocess, "run", spy_run)
    job = Job(write_input(tmp_path / "s.mfj", "sleep 30"), "he", 1, tmp_path / "runs", split=2)
    stop = Stop()
    run.threading.Timer(1.5, stop).start()
    assert run_many([job], 1, launcher=launcher, stop=stop).results[0].status == "stopped"
    kinds = [k for k, _ in seen]
    assert kinds.count("Popen") >= 2  # the two workers, and on Windows taskkill's own Popen
    if sys.platform == "win32":
        assert kinds.count("run") >= 2  # taskkill, once per worker at least
        assert all(kw.get("creationflags", 0) & run.subprocess.CREATE_NO_WINDOW
                   for _, kw in seen)
    else:
        assert all(kw.get("start_new_session") for k, kw in seen if k == "Popen")


def test_an_interrupt_kills_the_program_it_was_waiting_for(tmp_path, monkeypatch):
    # Ctrl+C in a terminal does not reach a program with no console or its own process group.
    job = Job(write_input(tmp_path / "s.mfj", "sleep 30"), "he", 1, tmp_path / "runs")
    procs = []
    start = run._start

    def interrupted(command, d, running):
        proc = start(command, d, running)
        procs.append(proc)
        monkeypatch.setattr(proc, "wait", _interrupt_once(proc.wait))
        return proc

    monkeypatch.setattr(run, "_start", interrupted)
    t0 = time.perf_counter()
    with pytest.raises(KeyboardInterrupt):
        run.run_one(job, launcher)
    assert procs and procs[0].wait(timeout=15) is not None
    assert time.perf_counter() - t0 < 15


posix = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")


@posix
def test_a_binary_killed_by_the_signal_that_stops_the_batch_reports_stopped(tmp_path):
    """A scheduler signals the binaries as well as the driver; a binary that dies of the signal
    before the stop is set waits for the stop, and counts stopped when it comes."""
    job = Job(write_input(tmp_path / "s.mfj", "sleep 30"), "he", 1, tmp_path / "runs")
    stop = Stop()

    def kill_then_stop():
        while not (procs := list(stop._procs)):
            time.sleep(0.05)
        os.kill(procs[0].pid, signal.SIGTERM)
        time.sleep(1.0)  # the run sees its binary die well before the stop
        stop()

    run.threading.Thread(target=kill_then_stop, daemon=True).start()
    r = run_many([job], 1, launcher=launcher, stop=stop).results[0]
    assert r.status == "stopped" and r.returncode == -signal.SIGTERM


@posix
def test_a_binary_killed_by_a_signal_with_no_stop_is_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "SIGNALLED_GRACE", 0.5)
    job = Job(write_input(tmp_path / "s.mfj", "sleep 30"), "he", 1, tmp_path / "runs")
    stop = Stop()

    def kill():
        while not (procs := list(stop._procs)):
            time.sleep(0.05)
        os.kill(procs[0].pid, signal.SIGKILL)

    run.threading.Thread(target=kill, daemon=True).start()
    r = run_many([job], 1, launcher=launcher, stop=stop).results[0]
    assert r.status == "failed" and r.returncode == -signal.SIGKILL


@posix
def test_after_a_signal_sigterm_stays_ignored_to_the_end(monkeypatch):
    """A forwarded copy of the signal that lands after the summary is written must not kill
    the program before it exits with 128 + the signal; without a signal the handlers are put
    back as they were."""
    before = signal.getsignal(signal.SIGTERM)
    try:
        stop = Stop()
        with run.stop_on_signals(stop) as signalled:
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(0.1)  # the handler runs in the main thread at the next bytecode
            assert stop.is_set() and signalled.signum == signal.SIGTERM
            os.kill(os.getpid(), signal.SIGTERM)  # the forwarded copy: ignored
        assert signal.getsignal(signal.SIGTERM) == signal.SIG_IGN
        os.kill(os.getpid(), signal.SIGTERM)  # after the block, still ignored
        assert signal.getsignal(signal.SIGINT) == signal.default_int_handler
    finally:
        signal.signal(signal.SIGTERM, before)
    with run.stop_on_signals(Stop()):
        pass
    assert signal.getsignal(signal.SIGTERM) == before


def fake_bin_dir(tmp_path: Path) -> Path:
    """A ``MOBCAL_BIN_DIR`` whose binaries are the stand-in, for ``mobcal run`` in a subprocess."""
    d = tmp_path / "bin"
    d.mkdir()
    for gas in fortran.GASES:
        p = d / fortran.binary_name(gas)
        p.write_text(f"#!/bin/sh\nexec '{sys.executable}' '{FAKE}' {gas}\n", encoding="utf-8")
        p.chmod(0o755)
    return d


@posix
@pytest.mark.parametrize("signum, how", [
    (signal.SIGTERM, "alone"),     # kill PID
    (signal.SIGTERM, "binaries"),  # a scheduler's time limit or scancel: every process of the job
    (signal.SIGTERM, "twice"),     # the scheduler's, and srun's or a trap's forwarded copy
    (signal.SIGINT, "alone"),      # Ctrl+C, which the binaries in their own sessions never see
])
def test_mobcal_run_stops_cleanly_on_a_signal_and_resumes(tmp_path, signum, how):
    """Mid-batch, the signal ends ``mobcal run`` as Stop does: the summary is written, every run
    is recorded stopped, the exit status is 128 + the signal, and ``--skip-done`` finishes it."""
    inp = write_input(tmp_path / "s.mfj", "sleep 3")
    out = tmp_path / "runs"
    argv = [sys.executable, "-m", "mobcal.cli", "run", str(inp), "--seeds", "1,2,3,4",
            "--workers", "2", "--out", str(out)]
    env = {**os.environ, "MOBCAL_BIN_DIR": str(fake_bin_dir(tmp_path))}
    proc = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)
    t0 = time.perf_counter()
    while len(list(out.glob("*/stdout.log"))) < 2:
        assert time.perf_counter() - t0 < 30, "the runs never started"
        time.sleep(0.05)
    time.sleep(0.3)
    binaries = psutil.Process(proc.pid).children(recursive=True)
    assert len(binaries) == 2
    if how == "binaries":
        for child in binaries:
            child.send_signal(signum)
    proc.send_signal(signum)
    if how == "twice":
        time.sleep(0.05)
        proc.send_signal(signum)
    text, _ = proc.communicate(timeout=60)
    assert proc.returncode == 128 + signum, text
    assert f"stopped by {signal.Signals(signum).name}" in text and "Traceback" not in text
    runs = json.loads((out / run.SUMMARY_JSON).read_text(encoding="utf-8"))["runs"]
    assert [r["status"] for r in runs] == ["stopped"] * 4, text
    started = [json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*/record.json")]
    assert len(started) == 2 and all(r["status"] == "stopped" for r in started)
    assert not any(b.is_running() for b in binaries)  # none left behind in its own session

    if signum == signal.SIGTERM and how == "alone":
        again = subprocess.run([*argv, "--skip-done"], env=env, capture_output=True, text=True,
                               timeout=60)
        assert again.returncode == 0, again.stdout + again.stderr
        runs = json.loads((out / run.SUMMARY_JSON).read_text(encoding="utf-8"))["runs"]
        assert [r["status"] for r in runs] == ["ok"] * 4


def _interrupt_once(wait):
    calls = []

    def fake(timeout=None):
        if not calls:
            calls.append(1)
            raise KeyboardInterrupt
        return wait(timeout)

    return fake


# --- the batch as data -------------------------------------------------------------------

def test_a_batch_round_trips_through_the_queue_file(tmp_path):
    b1 = Batch((CHOLINE,), tmp_path / "runs", method="2012-he", gas="n2", seeds=(1, 2),
               settings=settings.resolve(imp=25), split=4, workers=2)
    b2 = Batch((CHOLINE,), tmp_path / "runs", method="2000-he", parameters=None, split="auto")
    m = methods.save(tmp_path / "m.method.json", "Mine", "he", "2012", "ranlux",
                     settings.DEFAULTS)
    b3 = Batch((CHOLINE,), tmp_path / "runs", method=m.ref)
    path = batch.save([b1, b2, b3], tmp_path / "queue.json")
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["batches"].append({**doc["batches"][1], "method": "1996"})
    path.write_text(json.dumps(doc), encoding="utf-8")
    got, problems = batch.load(path)
    assert got == [b1, b2, b3] and [b.jobs() for b in got] == [b1.jobs(), b2.jobs(), b3.jobs()]
    assert problems == ["queued batch 4: no method is named '1996'; the methods are 2012-he, "
                        "2012-n2, 2012-philox-he, 2012-philox-n2, 2000-he, "
                        "2018-he, 2018-n2, or the path of a "
                        "method file"]
    assert [b.title() for b in got] == ["Custom (from MOBCAL 2012 (He))", "MOBCAL 2000 (He)",
                                        "Mine"]


def test_a_queue_file_from_before_one_method_a_batch_loads_one_batch_per_gas(tmp_path):
    old = {"format": 1, "inputs": [str(CHOLINE)], "out_dir": str(tmp_path / "runs"),
           "seeds": [1], "parameters": None, "generator": None, "settings": None,
           "split": "auto", "workers": None, "skip_done": False}
    path = tmp_path / "queue.json"
    path.write_text(json.dumps({"format": 1, "batches": [
        {**old, "gases": ["he", "n2"], "method": "current"},
        {**old, "gases": ["n2"], "method": "2012"},
        {**old, "gases": ["he"], "method": "2000"},
        {**old, "gases": ["he"], "method": "1996"}]}), encoding="utf-8")
    got, problems = batch.load(path)
    assert [(b.method, b.gas, b.method_now) for b in got] == [
        ("2012-philox-he", None, "2012-philox-he"), ("2012-philox-n2", None, "2012-philox-n2"),
        ("2012-n2", None, "2012-n2"), ("2000-he", None, "2000-he")]
    assert problems == ["queued batch 4: no method was named '1996'; the methods were current, "
                        "2012, 2000"]


def test_a_paused_batch_runs_only_its_remaining_runs_and_keeps_them_in_the_file(tmp_path):
    out = tmp_path / "runs"
    a = write_input(tmp_path / "a.mfj", "ok")
    full = Batch((a,), out, seeds=(1, 2, 3))
    run_many(full.jobs(), 3, launcher=launcher)  # every run complete in the folder
    labels = [j.label for j in full.jobs()]
    # Queued to run them again and paused after the first: the other two are complete in the
    # folder from the earlier calculation, and skip_done would skip exactly those.
    paused = Batch((a,), out, seeds=(1, 2, 3), remaining=labels[1:])
    assert [j.label for j in paused.to_run()] == labels[1:]
    assert dataclasses.replace(paused, skip_done=True).to_run() == paused.to_run()
    assert Batch((a,), out, seeds=(1, 2, 3), skip_done=True).to_run() == []
    path = batch.save([paused, full], tmp_path / "queue.json")
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["format"] == 3 and doc["batches"][0]["remaining"] == labels[1:]
    assert doc["batches"][1]["remaining"] is None
    assert batch.load(path) == ([paused, full], [])


def test_a_queue_file_of_format_2_still_loads(tmp_path):
    b = Batch((CHOLINE,), tmp_path / "runs", method="2012-n2", seeds=(1, 2))
    entry = b.to_dict()
    del entry["remaining"]
    path = tmp_path / "queue.json"
    path.write_text(json.dumps({"format": 2, "batches": [{**entry, "format": 2}]}),
                    encoding="utf-8")
    assert batch.load(path) == ([b], [])


def test_a_batch_refuses_what_cannot_run(tmp_path):
    with pytest.raises(BatchError, match="no method is named '2000'"):
        Batch((CHOLINE,), tmp_path, method="2000")
    with pytest.raises(BatchError, match="gas must be one of"):
        Batch((CHOLINE,), tmp_path, gas="ar")
    with pytest.raises(BatchError, match="split must be"):
        Batch((CHOLINE,), tmp_path, split="sometimes")
    with pytest.raises(BatchError, match="no shipped N2 set is named '2000'"):
        Batch((CHOLINE,), tmp_path, method="2012-n2", parameters="2000").jobs()


# --- the estimate and the allocation -------------------------------------------------------

def test_the_model_reproduces_its_own_points():
    for gas, points in estimate.COSTS.items():
        for atoms, prologue, tau in points:
            c = estimate.cost(atoms, 1, gas)
            assert c.prologue == pytest.approx(prologue)
            assert c.trajectories == pytest.approx(tau * settings.DEFAULTS.points)
    for gas, points in estimate.SLOWEST.items():
        for atoms, kappa in points:
            assert estimate.slowest(gas, atoms) == pytest.approx(kappa)


def test_the_curve_rises_with_atoms():
    """Through the measured points and past both ends, a larger ion never costs less."""
    sizes = [round(10 * 1.25 ** k) for k in range(36)]  # 10 to about 26,000 atoms
    for gas in estimate.COSTS:
        costs = [estimate.cost(n, 1, gas) for n in sizes]
        for a, b in itertools.pairwise(costs):
            assert b.prologue > a.prologue and b.trajectories > a.trajectories


def test_a_split_pays_the_prologue_twice_but_for_what_is_made_once():
    c = estimate.Cost(10.0, 400.0)
    assert c.wall() == 410.0 and c.wall(1) == 410.0 and c.wall(40) == 30.0
    # The b2max search the processes make once, between them: the rest of the prologue twice,
    # the search divided among them and the part of it they cannot divide.
    s = estimate.Cost(10.0, 400.0, search=4.0)
    shared = 4.0 * (1 / 40 + estimate.SEARCH_SERIAL) + 40 * estimate.SEARCH_FILES
    assert s.wall() == 410.0 and s.before() == s.before(1) == 10.0
    assert s.shared(40) == pytest.approx(shared) and s.before(40) == pytest.approx(6 + shared)
    assert s.wall(40) == pytest.approx(2 * 6 + shared + 10)
    # The projection and hard-sphere pass, which one worker makes for all: it joins the work the
    # workers divide, and no wall is shorter than the pass of one coordinate set.
    p = estimate.Cost(10.0, 400.0, search=4.0, once=5.0)
    assert p.wall() == 410.0 and p.before(40) == s.before(40)
    assert p.wall(40) == pytest.approx(2 * 1 + shared + 405 / 40)
    long = estimate.Cost(100.0, 400.0, once=90.0)
    assert long.wall(40) == 2 * 10 + 90 and dataclasses.replace(long, sets=9).wall(40) == (
        2 * 10 + 490 / 40)
    # In nitrogen and under the exp-6 potential the prologue is the search; in helium it is the
    # part that does not follow inum.
    for gas, exp6 in (("n2", False), ("he", True), ("n2", True)):
        c = estimate.cost(433, 2, gas, exp6=exp6)
        assert c.search == c.prologue and c.once == 0
    he, twice = (estimate.cost(433, 1, "he", settings.resolve(inum=n)) for n in (250_000, 500_000))
    assert he.search == twice.search == pytest.approx((1 - estimate.PROJECTION_SHARE) * 21.7)
    assert he.prologue == pytest.approx(21.7) == he.search + he.once
    assert twice.once == pytest.approx(2 * he.once) and twice.prologue > he.prologue
    # The 433-atom ion at 2/40/1000, its walls measured at 484 s in nitrogen across 20 processes
    # and at 19.4 s in helium across 36 (other processes at 1.1 % of the workstation), where the
    # pass paid by every process gave 47 s.
    st = settings.resolve(itn=2)
    n2, he = estimate.cost(433, 1, "n2", st), estimate.cost(433, 1, "he", st)
    assert n2.before(20) == pytest.approx(119 * (0.05 + estimate.SEARCH_SERIAL)
                                          + 20 * estimate.SEARCH_FILES)
    walls = [c.wall(w, estimate.chunk_size(c, w, 1000) / 1000) for c, w in ((n2, 20), (he, 36))]
    assert walls == pytest.approx([484.1, 19.43], rel=0.05)
    # A search under SHARE_MIN seconds is not shared, the files costing more than its steps:
    # choline in helium, whose every process makes its own. Choline in nitrogen shares.
    small = estimate.cost(21, 1, "he")
    own = 0.27 * 1.61
    assert own < estimate.SHARE_MIN and small.search == 0
    assert small.before(40) == small.prologue == pytest.approx(1.61)
    assert small.wall(40) == pytest.approx(2 * own + (small.trajectories + small.once) / 40)
    for exp6, search in ((False, 2.72), (True, 3.46)):
        assert estimate.cost(21, 1, "n2", exp6=exp6).search == pytest.approx(search)


def test_a_split_waits_on_its_costliest_block():
    c = estimate.Cost(10.0, 400.0, floor=30.0)
    assert c.wall(10) == 60.0 and c.wall(40) == 50.0  # 2 * 10 + max(400 / W, 30), no search
    assert c.widest == pytest.approx(400 / 30) and c.efficiency(10) == pytest.approx(410 / 600)
    assert estimate.Cost(10.0, 400.0).widest == float("inf")
    # The floor is the slowest velocity point's block: SLOWEST times the mean block, per set.
    two = estimate.cost(21, 2, "n2")
    assert two.floor == pytest.approx(2 * 3.96 * settings.DEFAULTS.imp * 3.66e-3)


def test_chunks_take_the_costliest_block_below_the_even_share(tmp_path):
    """The 433-atom ion in nitrogen at 2/40/1000, its costliest block 4.57 / 80 of the
    trajectories: under a tenth of them, over a twentieth and over a fortieth."""
    st = settings.resolve(itn=2)
    c = estimate.cost(433, 1, "n2", st)
    assert c.widest == pytest.approx(80 / 4.57)
    # half the even share over the costliest block: 1000 * 0.5 * (80 / W) / 4.57
    sizes = {10: 0, 20: 437, 40: 218}
    assert {w: estimate.chunk_size(c, w, 1000) for w in sizes} == sizes
    job = Job(CHOLINE, "n2", 1, tmp_path, settings=st)  # chunk_part reads its settings alone
    assert [estimate.chunk_part(job, c, w) for w in (None, 1, 10, 20, 40)] == [
        1, 1, 1, 0.437, 0.218]
    # whole blocks where the run takes no chunks, and a size given rather than chosen
    for how, part in (({"dealing": "static"}, 1), ({"chunk": 0}, 1), ({"chunk": 100}, 0.1),
                      ({"chunk": 5000}, 1)):
        assert estimate.chunk_part(dataclasses.replace(job, **how), c, 40) == part, how
    # in chunks the wall is the even share's; in whole blocks the costliest block holds it
    assert c.wall(40, 0.218) == pytest.approx(c.before(40) + c.trajectories / 40)
    assert c.wall(40) == pytest.approx(c.before(40) + c.floor)
    # no more than CHUNKS_MAX chunks a block, however far the block is above the share
    assert estimate.chunk_size(estimate.Cost(0.0, 400.0, floor=400.0), 40, 1000) == (
        1000 / estimate.CHUNKS_MAX)


def test_allocation(tmp_path):
    """The throughput mode is the rule --split auto had before the modes."""
    jobs = [Job(CHOLINE, "he", s, tmp_path) for s in range(4)]
    most = estimate.THROUGHPUT
    one = estimate.allocate(jobs[:1], cpus=80, mode=most)
    assert one.workers == 1 and one.jobs[0].split == estimate.MAX_SPLIT
    four = estimate.allocate(jobs, cpus=80, mode=most)
    assert four.workers == 4 and {j.split for j in four.jobs} == {20}
    many = estimate.allocate(jobs, cpus=4, mode=most)
    assert many.workers == 4 and {j.split for j in many.jobs} == {None}
    two_cores = estimate.allocate(jobs[:1], cpus=2, mode=most)
    assert two_cores.jobs[0].split == 2  # about 3 + 167 / 2 is well under 0.8 * 168.6
    # The prologue dominating, as in the 2000 release's example at imp 25 with its projection
    # pass per set: no split however many cores, in any mode.
    st = settings.resolve(imp=1)
    for mode in estimate.MODES:
        lean = estimate.allocate([Job(CHOLINE, "he", 1, tmp_path, settings=st)], cpus=80,
                                 mode=mode)
        assert lean.jobs[0].split is None
    # A split never exceeds what its costliest unit of work lets it use, nor the blocks there
    # are to deal. Of 5 blocks, the slowest 1.8 times the mean in helium, whole blocks let it
    # use 3 processes (static, or claimed with chunk=0); in chunks, the default, the 5 blocks
    # are the limit.
    st = settings.resolve(itn=1, inp=5, imp=100_000)
    for how, split in (({}, 5), ({"chunk": 0}, 3), ({"dealing": "static"}, 3)):
        job = Job(CHOLINE, "he", 1, tmp_path, settings=st, **how)
        assert estimate.allocate([job], cpus=80).jobs[0].split == split, how
    with pytest.raises(ValueError, match="mode must be one of"):
        estimate.allocate(jobs, cpus=8, mode="fastest")


# (gas, cores, mode) -> (runs at once, split) for 1, 8, 40 and 80 choline runs at the 2012
# settings; None is one process per run.
MODES = {
    ("he", 8, "in-order"): [(1, 8)] * 4,
    ("he", 8, "balanced"): [(1, 8)] * 4,
    ("he", 8, "throughput"): [(1, 8), (8, None), (8, None), (8, None)],
    ("he", 40, "in-order"): [(1, 40)] * 4,
    ("he", 40, "balanced"): [(1, 40)] * 4,
    ("he", 40, "throughput"): [(1, 40), (8, 5), (40, None), (40, None)],
    ("n2", 8, "in-order"): [(1, 8)] * 4,
    ("n2", 8, "balanced"): [(1, 8)] * 4,
    ("n2", 8, "throughput"): [(1, 8), (8, None), (8, None), (8, None)],
    ("n2", 40, "in-order"): [(1, 40)] * 4,
    ("n2", 40, "balanced"): [(1, 40)] * 4,
    ("n2", 40, "throughput"): [(1, 40), (8, 5), (40, None), (40, None)],
}


@pytest.mark.parametrize("gas, cores, mode", list(MODES))
def test_each_mode_allocates(tmp_path, gas, cores, mode):
    for n, (workers, split) in zip((1, 8, 40, 80), MODES[(gas, cores, mode)], strict=True):
        p = estimate.allocate([Job(CHOLINE, gas, s, tmp_path) for s in range(n)], cpus=cores,
                              mode=mode)
        assert (p.workers, {j.split for j in p.jobs}) == (workers, {split}), n
        assert p.mode == mode and p.processes <= cores
        assert f"({estimate.MODE_TITLES[mode].lower()})" in estimate.describe(p)


def test_the_balanced_mode_keeps_its_efficiency(tmp_path):
    st = settings.resolve(itn=2)  # short enough that a run across all 40 cores loses too much
    jobs = [Job(CHOLINE, "he", s, tmp_path, settings=st) for s in range(12)]
    p = estimate.allocate(jobs, cpus=40)
    c = estimate.cost(21, 1, "he", st)
    w = p.jobs[0].split
    assert p.mode == estimate.DEFAULT_MODE == estimate.BALANCED
    assert c.efficiency(w) >= estimate.BALANCE > c.efficiency(40 // (p.workers - 1))


def test_cores_a_run_cannot_use_take_another_run(tmp_path):
    """Finish in order, a run whose costliest block caps its split leaves cores over, and they
    take a further run at the same split: 40 blocks, the slowest 4 times the mean, so 11
    where the blocks are whole. A claimed run takes them in chunks and uses all 40 cores."""
    st = settings.resolve(itn=1)
    for how, workers, split in (({"dealing": "static"}, 3, 11), ({"chunk": 0}, 3, 11),
                                ({}, 1, 40)):
        jobs = [Job(CHOLINE, "n2", s, tmp_path, settings=st, **how) for s in range(4)]
        p = estimate.allocate(jobs, cpus=40, mode=estimate.IN_ORDER)
        assert p.workers == workers and {j.split for j in p.jobs} == {split}, how


def test_cores_are_physical_with_a_fallback(monkeypatch):
    monkeypatch.delattr(run.os, "sched_getaffinity", raising=False)  # as on Windows and macOS
    monkeypatch.setattr(run.psutil, "cpu_count", lambda logical=True: 40 if not logical else 80)
    monkeypatch.setattr(run.os, "cpu_count", lambda: 80)
    assert run.cores() == 40 and run.processors() == 80
    monkeypatch.setattr(run.psutil, "cpu_count", lambda logical=True: None)
    assert run.cores() == 80
    monkeypatch.setattr(run.os, "cpu_count", lambda: None)
    assert run.cores() == 1 and run.processors() == 1
    assert estimate.allocate([], mode=estimate.IN_ORDER).cpus == 1


@pytest.fixture
def node(tmp_path, monkeypatch):
    """A Linux node of 2 sockets x 14 cores x 2 threads, numbered as the kernel numbers such a
    node (CPUs n and n + 28 are the two threads of one core), and a settable affinity set."""
    for n in range(56):
        topology = tmp_path / f"cpu{n}" / "topology"
        topology.mkdir(parents=True)
        (topology / "core_cpus_list").write_text(f"{n % 28},{n % 28 + 28}\n", encoding="ascii")
    monkeypatch.setattr(run, "CPU_TOPOLOGY", tmp_path)
    monkeypatch.setattr(run.os, "cpu_count", lambda: 56)
    monkeypatch.setattr(run.psutil, "cpu_count", lambda logical=True: 56 if logical else 28)
    held = {"cpus": set(range(56))}
    monkeypatch.setattr(run.os, "sched_getaffinity", lambda pid: set(held["cpus"]), raising=False)

    def hold(cpus):
        held["cpus"] = set(cpus)
    return hold


def counts():
    return run.cores(), run.processors()


def test_cores_count_within_the_affinity_set(node):
    """A batch job's cpuset sets the default: the physical cores it holds, and the logical
    CPUs as the most a user may ask for. The whole machine is counted as before."""
    assert counts() == (28, 56)  # --exclusive: the set is the machine, psutil's counts stand
    assert run.cpu_set() is None
    node([*range(4), *range(28, 32)])  # -c 4 where a scheduler's CPU is a core: both threads
    assert counts() == (4, 8)
    assert estimate.allocate([], mode=estimate.IN_ORDER).cpus == 4
    node([*range(8), *range(28, 36)])  # -c 8
    assert counts() == (8, 16)
    node(range(4))  # a scheduler that counts threads as CPUs, one thread of each core
    assert counts() == (4, 4)
    node([0, 28, 1])  # two threads of one core and one of another
    assert counts() == (2, 3)
    node([14, 42])  # one core on the second socket
    assert counts() == (1, 2)


def test_cores_in_a_set_from_an_older_kernel_or_without_topology(node, tmp_path):
    """Before Linux 5.7 the siblings are ``thread_siblings_list``; with neither file, the set's
    size scaled by the machine's ratio of cores to logical processors, rounded up."""
    node([*range(4), *range(28, 32)])
    for n in range(56):
        topology = tmp_path / f"cpu{n}" / "topology"
        (topology / "core_cpus_list").rename(topology / "thread_siblings_list")
    assert counts() == (4, 8)
    (tmp_path / "cpu3" / "topology" / "thread_siblings_list").unlink()
    assert counts() == (4, 8)  # 8 * 28 / 56
    node(range(5))
    assert counts() == (3, 5)  # 5 * 28 / 56 = 2.5, up to 3


def test_cores_where_affinity_cannot_be_read(node, monkeypatch):
    def refuse(pid):
        raise OSError("no affinity here")
    monkeypatch.setattr(run.os, "sched_getaffinity", refuse)
    assert counts() == (28, 56)


def test_the_mode_on_the_command_line(tmp_path):
    def args(*argv):
        return cli.parser().parse_args(["run", str(CHOLINE), *argv])

    a = args("--mode", "in-order")
    assert cli.batch_from_args(a).split == batch.AUTO and a.mode == "in-order"
    assert cli.batch_from_args(args()).split is None  # no --mode, no --split: one process
    with pytest.raises(cli.UsageError, match="--mode chooses under --split auto"):
        cli.batch_from_args(args("--mode", "balanced", "--split", "4"))
    with pytest.raises(SystemExit):
        args("--mode", "fastest")


def test_the_estimate_follows_the_queue(tmp_path):
    p = estimate.plan([Job(CHOLINE, "he", s, tmp_path) for s in range(3)], workers=2)
    one = estimate.cost(21, 1, "he").wall()
    assert p.seconds == pytest.approx(2 * one) and p.walls == (pytest.approx(one),) * 3
    assert estimate.describe(p) == "3 runs, 2 at once; about 4 min"
    missing = estimate.plan([Job(tmp_path / "nothing.mfj", "he", 1, tmp_path)], workers=1)
    assert missing.walls == (None,) and "no estimate" in estimate.describe(missing)


def test_a_large_ion_shows_its_prologue(tmp_path):
    sys.path.insert(0, str(Path(__file__).parent))
    import synthetic
    big = synthetic.write(tmp_path / "big.mfj", synthetic.globule(3000), "globule")
    # the work named is the gas's own: the nitrogen program runs no projection pass; of the two,
    # that of the longer prologue
    for gases, work in ((["he"], "projection pass"), (["n2"], "largest impact parameter"),
                        (["he", "n2"], "projection pass")):
        p = estimate.allocate([Job(big, g, 1, tmp_path) for g in gases], cpus=80)
        line = estimate.describe(p)
        assert "per process before its first trajectory" in line and work in line
        assert ("projection pass" in line) == (work == "projection pass")


@pytest.mark.parametrize("seconds, text", [(4, "4 s"), (37, "40 s"), (185, "3 min"),
                                           (4190, "70 min"), (5331, "89 min"), (6000, "1.7 h"),
                                           (36 * 3600, "36 h"), (37 * 86400, "37.0 days")])
def test_durations(seconds, text):
    assert estimate.duration(seconds) == text


# --- the methods text ----------------------------------------------------------------------

def test_the_methods_text(tmp_path, capsys):
    out = tmp_path / "runs"
    a = write_input(tmp_path / "a.mfj", "ok")
    jobs = [Job(a, "he", s, out, generator="ranlux") for s in (1, 2, 3)]
    jobs += [Job(a, "n2", 1, out)]
    jobs += [Job(write_input(tmp_path / "bad.mfj", "refuse"), "he", 1, out)]
    run_many(jobs, 5, launcher=launcher).write(out)
    text = methods.text(methods.read_records([out]))
    para, refs = text.split("\n\n")
    assert "—" not in text and "–" not in para
    assert para.startswith("Collision cross sections were calculated by the trajectory method "
                           "in helium and nitrogen with MOBCAL ")
    assert f"(1; {methods.REPOSITORY})." in para
    assert ("The helium calculations used the method of the MOBCAL 2012 release: the MOBCAL "
            "2012 helium element table (2), 301 K, 400,000 trajectories per structure") in para
    assert "at 3 seeds per structure, and each cross section is the mean and standard " \
           "deviation over its 3 runs." in para
    assert "RANLUX at luxury level 3 (3, 4)" in para and "Philox4x32-10 (5), at seed 1." in para
    assert ("The nitrogen calculations used the method of the MOBCAL 2012 release with its "
            "random number generator replaced") in para
    assert refs.splitlines()[0].startswith("1. Bush, M. F.")
    assert refs.splitlines()[1].startswith("2. Campuzano, I.")
    assert len(refs.splitlines()) == 5
    assert cli.main(["methods-text", str(jobs[0].run_dir)]) == 0
    one = capsys.readouterr().out
    assert "at seed 1." in one and "nitrogen" not in one
    assert cli.main(["methods-text", str(tmp_path / "nothing")]) == 2


def test_the_methods_text_cites_the_paper_of_the_table_the_runs_used(tmp_path):
    """The 2000 set cites its two papers under its own method and under custom settings, and
    not the 2012 paper."""
    a = write_input(tmp_path / "a.mfj", "ok")
    m = methods.get("2000-he")
    for i, s in enumerate((m.settings, dataclasses.replace(m.settings, imp=26))):
        out = tmp_path / f"runs{i}"
        run_many([Job(a, "he", 1, out, generator="ranlux",
                      parameters=parameters.shipped_path("he", "2000"), settings=s)], 1,
                 launcher=launcher).write(out)
        text = methods.text(methods.read_records([out]))
        assert ("custom settings" in text) == bool(i)
        assert "element table (2, 3), 298 K" in text
        assert "Mesleh, M. F." in text and "Shvartsburg, A. A." in text
        assert "Campuzano, I.;" not in text


def test_one_preprint_is_cited_everywhere():
    """The DOI of the methods text and About is the README's and CITATION.cff's, so a move to
    the next version, or to the article, reaches all of them."""
    root = Path(__file__).resolve().parents[1]
    url = methods.REFERENCES[methods.PREPRINT].rpartition(" ")[2]
    doi = url.removeprefix("https://doi.org/")
    cff = (root / "CITATION.cff").read_text(encoding="utf-8")
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert f"  doi: {doi}\n" in cff and f"  url: {url}\n" in cff
    for text in (cff, readme):
        assert set(re.findall(r"10\.26434/chemrxiv[^\s\"]*", text)) == {doi}


QM = Path(__file__).resolve().parent / "data" / "qm"


def import_ion(path: Path, source: Path, charges: str) -> Path:
    """An ion file imported from a quantum chemistry output, labelled for the stand-in."""
    from mobcal.io import structure
    return structure.convert(structure.read(source), charges, label="ok").ion.write(path)


@pytest.mark.parametrize("inp, said", [
    ({"charge_mode": "calc", "import": {"source": {"program": "ORCA", "version": "6.1.1",
                                                   "keywords": ["B3LYP", "def2-TZVP", "CHELPG"]},
                                        "charges": {"choice": "chelpg"}}},
     "the CHELPG charges from ORCA 6.1.1 (keywords B3LYP def2-TZVP CHELPG)"),
    ({"charge_mode": "calc", "import": {"source": {"program": "Gaussian", "version": "16",
                                                   "route": "#p B3LYP/6-31G(d) Pop=MK"},
                                        "charges": {"choice": "mk"}}},
     "the Merz-Kollman charges from Gaussian 16 (route #p B3LYP/6-31G(d) Pop=MK)"),
    ({"charge_mode": "calc", "import": {"source": {"program": "ORCA", "version": None},
                                        "charges": {"choice": "lowdin"}}},
     "the Löwdin charges from ORCA"),
    ({"charge_mode": "calc", "import": {"source": {"program": "ORCA", "version": "6.1.1"},
                                        "charges": {"choice": "uniform"}}},
     "the net charge divided equally among the atoms"),
    ({"charge_mode": "calc", "import": {"source": {"program": "xyz", "version": None},
                                        "charges": {"choice": "column"}}},
     "those given in the .xyz input"),
    ({"charge_mode": "calc", "import": {"source": {"program": "MobCal-MPI", "version": None},
                                        "charges": {"choice": "column"}}},
     "those given in the MobCal-MPI .mfj input"),
    ({"charge_mode": "equal", "import": {"source": {"program": "mfj", "version": None},
                                         "charges": {"choice": "column"}}},
     "+1 e divided equally among the atoms"),
    ({"charge_mode": "none", "import": {"source": {"program": "mfj", "version": None},
                                        "charges": {"choice": "column"}}},
     "not assigned"),
    ({"charge_mode": "calc"}, None),  # an ion file with no import record
    ({"path": "a.mfj", "sha256": "0" * 64}, None),  # a .mfj input
])
def test_what_a_record_says_the_charges_were(inp, said):
    assert methods.charges(inp) == said


def test_the_methods_text_names_the_charges_when_every_run_records_them(tmp_path):
    orca = import_ion(tmp_path / "orca.ion.json", QM / "orca" / "choline_sp" / "choline_sp.out",
                      "chelpg")
    gaussian = import_ion(tmp_path / "g.ion.json",
                          QM / "gaussian" / "choline_2012_mk" / "choline_2012_mk.log", "mk")
    out = tmp_path / "runs"
    run_many([Job(orca, "he", s, out) for s in (1, 2)], 2, launcher=launcher).write(out)
    rec = methods.read_records([out])
    assert rec[0]["input"]["charge_mode"] == "calc"
    assert rec[0]["input"]["import"] == {
        "source": {"program": "ORCA", "version": "6.1.1",
                   "keywords": ["B3LYP", "D3BJ", "def2-TZVP", "CHELPG", "Hirshfeld"]},
        "charges": {"choice": "chelpg"}}
    para = methods.text(rec).split("\n\n")[0]
    assert ("The partial charges on the atoms were the CHELPG charges from ORCA 6.1.1 (keywords "
            "B3LYP D3BJ def2-TZVP CHELPG Hirshfeld). The helium calculations used") in para

    run_many([Job(gaussian, "he", 1, out)], 1, launcher=launcher).write(out)
    para = methods.text(methods.read_records([out])).split("\n\n")[0]
    assert ("The partial charges on the atoms were the Merz-Kollman charges from Gaussian 16 "
            "Rev. B.01 (route # B3LYP/6-31++G(d,p) SP NoSymm Pop=(MK,Hirshfeld)) for 1 ion "
            "file and the CHELPG charges from ORCA 6.1.1 (keywords B3LYP D3BJ def2-TZVP CHELPG "
            "Hirshfeld) for 1 ion file.") in para  # in the records' order, by run name

    # one run whose record cannot say, and the paragraph says nothing of charges
    run_many([Job(write_input(tmp_path / "a.mfj", "ok"), "he", 1, out)], 1,
             launcher=launcher).write(out)
    assert "partial charges" not in methods.text(methods.read_records([out]))


# --- the result file's ion: embedded or named, from the command line and the queue file ---------

def test_result_ion_travels_from_the_command_line_and_the_queue_file(tmp_path):
    default = from_cli(tmp_path, str(CHOLINE))
    ref = from_cli(tmp_path, str(CHOLINE), "--result-ion", "reference")
    assert default.result_ion == "embed" and ref.result_ion == "reference"
    assert {j.result_ion for j in ref.jobs()} == {"reference"}
    assert {j.result_ion for j in default.jobs()} == {"embed"}
    assert ref.jobs() == default.jobs()  # not a field of the calculation
    path = batch.save([ref, default], tmp_path / "queue.json")
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert [b["result_ion"] for b in doc["batches"]] == ["reference", "embed"]
    assert batch.load(path) == ([ref, default], [])
    del doc["batches"][0]["result_ion"]  # a queue file written before the key: embed
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert batch.load(path)[0][0].result_ion == "embed"
    with pytest.raises(BatchError, match="result_ion"):
        Batch((CHOLINE,), tmp_path, result_ion="maybe")
    with pytest.raises(SystemExit):
        from_cli(tmp_path, str(CHOLINE), "--result-ion", "maybe")
