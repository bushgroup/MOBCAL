"""The MMFF94 tables (``mobcal.mmff94``): the 2018 release's two files, token for token, and the
rules that read them. Their text is checked against the hashes the release publishes."""

from __future__ import annotations

import shutil
from collections import defaultdict

from mobcal import mmff94


def test_the_tables_are_the_release_files_but_for_their_line_ends(tmp_path):
    assert mmff94.verify() == []
    for name in mmff94.SHA256:
        shutil.copy(mmff94.MMFF94_DIR / name, tmp_path)
    (tmp_path / "vdw.prm").write_bytes(
        (tmp_path / "vdw.prm").read_bytes().replace(b"0.70 ", b"0.700", 1))
    (tmp_path / "mass.prm").unlink()
    problems = mmff94.verify(tmp_path)
    assert len(problems) == 3 and problems[2] == "mass.prm: missing"
    assert problems[0].startswith("vdw.prm: SHA-256") and "not the file of" in problems[1]


def test_the_tokens_are_as_spelled():
    t = mmff94.types()
    assert (t[6].alpha, t[6].n, t[6].a, t[6].g) == ("0.70", "3.150", "3.890", "1.282")
    assert (t[1].alpha, t[1].mass, t[1].symbol) == ("1.050", "12.000", "CR")
    assert (t[87].n, t[87].a, t[87].g) == ("6.", "4.", "1.4")
    assert t[93].element == "Na" and t[99].mass == "24.305"
    assert set(t) == {*range(1, 83), *range(87, 100)}
    assert all(float(v) > 0 for x in t.values() for v in (x.mass, x.alpha, x.n, x.a, x.g))


def test_the_last_record_gives_a_type_its_mass_and_decides_only_type_32():
    by_type = defaultdict(list)
    for r in mmff94.records():
        by_type[r.type].append(r)
    assert set(by_type) == set(mmff94.types())
    assert sum(len(v) > 1 for v in by_type.values()) == 32
    assert all(len({r.element for r in v}) == 1 for v in by_type.values())
    assert [t for t, v in by_type.items() if len({r.mass for r in v}) > 1] == [32]
    odd = [r for r in by_type[32] if r.mass != "15.995"]
    assert [(r.tinker, r.symbol, r.element, r.mass) for r in odd] == [(108, "OXN", "O", "14.003")]
    assert len(by_type[32]) == 15 and mmff94.types()[32].mass == "15.995"


def test_the_two_numberings_differ():
    assert mmff94.from_tinker()[25] == 6 and mmff94.types()[25].element == "P"
    assert mmff94.from_tinker()[108] == 32
