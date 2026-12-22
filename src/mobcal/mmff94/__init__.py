"""The MMFF94 van der Waals parameters and masses of the 2018 exp-6 programs, by atom type.

``vdw.prm`` and ``mass.prm`` beside this module are the two tables of the 2018 MMFF94/exp-6
release (https://github.com/bushgroup/MOBCAL-2018, tag ``v1.0``, GPL-3.0), every line as
released; the one change is the line ends, CRLF there and LF here. ``SHA256`` pins the files as
committed and ``RELEASE_SHA256`` is what the release's README gives for its own; ``verify``
checks both, putting the CRLF back for the second.

- ``vdw.prm``: 95 MMFF94 atom types, each with α (Å³), N, A, G, a donor/acceptor flag the
  release never reads, a symbol and a source key. From Appendix B of Halgren, J. Comput. Chem.
  1996, 17, 490-519.
- ``mass.prm``: 212 ``atom`` records of Tinker's ``mmff.prm``: Tinker's own type number, the
  MMFF94 type, a symbol, a description, the atomic number, the mass (u) and the valence.

**Two numberings.** What MMFF94 calls an atom type, 1 to 99 (RDKit's ``GetMMFFAtomType``, and
the ion file's ``mmff94_types``), is the second number of a ``mass.prm`` record, which Tinker
calls the class. The first, 1 to 214, is Tinker's type, the number a Tinker ``.xyz`` carries.
Both are small integers and most of one are also in the other: 25 is phosphorus as an MMFF94
type and an ether oxygen as a Tinker type. ``from_tinker`` goes from Tinker's to MMFF94's.

**Which mass a type gets.** 32 MMFF94 types have several records. The rule is the release
script's: the mass goes by MMFF94 type and the last record wins. It decides one type only. In
type 32 (terminal oxygens) record 108, the N-oxide oxygen, gives 14.003, nitrogen's mass, for
atomic number 8, and the type's other 14 records give 15.995, the last among them. So every
type 32 oxygen weighs 15.995, one that came as Tinker type 108 included, as in the release. The
record is shipped as released. Masses are the isotope's for C, N, O, F, S, P and I and the
average for the rest, as Tinker has them.

Every number is handed out as its token, the string in the file: the lookup
(``mobcal.io.exp6``) copies it into the input the program reads and nothing here converts it.
No Qt, and no arithmetic.

    from mobcal import mmff94
    mmff94.types()[34].alpha        # "1.00"
    mmff94.from_tinker()[123]       # 34
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

MMFF94_DIR = Path(__file__).resolve().parent
VDW, MASS = "vdw.prm", "mass.prm"
RELEASE = "MOBCAL-2018 v1.0"  # how a column's source names where the tables come from

# The files as committed (LF line ends, see .gitattributes).
SHA256 = {
    VDW: "54b224151172a981d229a183eb095d0f85e40d1009dd081f6d1fca55c1854efa",
    MASS: "82ddbfcc959a5154f137fecf754a1b66dbb20cb2dd2aa6ec10f917a454f60b12",
}
# The release's own files (CRLF), as its README lists them.
RELEASE_SHA256 = {
    VDW: "0b963e3089abb2f628d1a13a723a9b20cf1f29f5c9d9d41b805dd5d6d29f0d6d",
    MASS: "b9d1711efa8592eb3c594c4d6e25d111f9867d9db77302fd95e9a91ca431b2ff",
}

# The atomic numbers mass.prm holds.
ELEMENTS = {1: "H", 3: "Li", 6: "C", 7: "N", 8: "O", 9: "F", 11: "Na", 12: "Mg", 14: "Si",
            15: "P", 16: "S", 17: "Cl", 19: "K", 20: "Ca", 26: "Fe", 29: "Cu", 30: "Zn",
            35: "Br", 53: "I"}


@dataclass(frozen=True)
class AtomType:
    number: int  # the MMFF94 type
    symbol: str  # MMFF94's, as vdw.prm has it: NR+
    element: str
    mass: str  # u; this and the four below are the files' tokens
    alpha: str  # Å³
    n: str
    a: str
    g: str


@dataclass(frozen=True)
class Record:
    """One line of ``mass.prm``."""
    tinker: int  # Tinker's type number
    type: int  # the MMFF94 type, Tinker's class
    symbol: str
    element: str
    mass: str


def _lines(name: str) -> list[list[str]]:
    text = (MMFF94_DIR / name).read_text(encoding="ascii")
    return [f for f in map(str.split, text.splitlines()) if f]


@cache
def records() -> tuple[Record, ...]:
    """Every record of ``mass.prm``, in file order."""
    return tuple(Record(int(f[1]), int(f[2]), f[3], ELEMENTS[int(f[5])], f[6])
                 for f in _lines(MASS))


@cache
def types() -> dict[int, AtomType]:
    """Each MMFF94 type and its parameters, by number."""
    last = {r.type: r for r in records()}  # the last record of a type wins, as in the release
    return {int(f[0]): AtomType(int(f[0]), f[6], last[int(f[0])].element, last[int(f[0])].mass,
                                *f[1:5]) for f in _lines(VDW)}


def elements() -> tuple[str, ...]:
    """The elements with an MMFF94 type in both tables, lightest first: what an exp-6
    calculation can take by type."""
    held = {t.element for t in types().values()}
    return tuple(s for _, s in sorted(ELEMENTS.items()) if s in held)


@cache
def key_symbols() -> dict[int, str]:
    """Each element by its mass rounded to an integer, as a ``.mfj``'s fourth field is read."""
    out: dict[int, str] = {}
    for t in types().values():
        if t.element in elements():
            out[round(float(t.mass))] = t.element
    return out


@cache
def from_tinker() -> dict[int, int]:
    """Each Tinker type number and its MMFF94 type."""
    return {r.tinker: r.type for r in records()}


def verify(directory: Path = MMFF94_DIR) -> list[str]:
    """One line per table that is missing, differs from its pin, or is not the release's file
    but for its line ends. Empty means both are what they say."""
    problems = []
    for name, pin in SHA256.items():
        path = directory / name
        if not path.is_file():
            problems.append(f"{name}: missing")
            continue
        data = path.read_bytes()
        got = hashlib.sha256(data).hexdigest()
        if got != pin:
            problems.append(f"{name}: SHA-256 {got}, pinned {pin}")
        if hashlib.sha256(data.replace(b"\n", b"\r\n")).hexdigest() != RELEASE_SHA256[name]:
            problems.append(f"{name}: with CRLF line ends, not the file of {RELEASE}")
    return problems
