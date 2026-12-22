"""What an exp-6 run needs of each atom, and the nine-column ``.mfj`` that carries it.

The exp-6 potential takes five numbers per atom beyond the position and charge: the mass and
the MMFF94 van der Waals parameters α, N, A and G. ``lookup`` gets them for an ion file:

- the four parameters **as given**, where the file carries ``mmff94_alpha``, ``mmff94_n``,
  ``mmff94_a`` and ``mmff94_g``; the masses as given, where it carries ``masses``;
- otherwise **looked up** in the 2018 release's tables (``mobcal.mmff94``) from the MMFF94 type
  of each atom, where the file carries ``mmff94_types``.

Columns given win over the types, and are not compared with them. Refused, naming the atom
(counted from 1): some of the four columns without the others, a type the tables lack, a type of
another element than the atom's (most often a Tinker type number, ``mobcal.mmff94``), and a value
that is not positive. An atom with α = 0 has no well, and a trajectory near it does not conserve
energy (Lee et al., Analyst 2017, 142, 4295). An ion with neither the columns nor the types is
refused with the ways to give them. Nothing here assigns a type; ``mobcal.io.smiles`` does, from a
SMILES, and names itself in the ``source`` of ``mmff94_types``.

``Parameters.source`` says where each column came from, in the words of an ion file's
``columns.*.source``, and ``filled`` returns the ion with the looked-up columns declared so.
``filled`` is for an ion file meant for another program. The import does not call it, because
columns win: a type corrected by hand in a filled file would change nothing.

``text`` is the layout the 2018 programs read, for each conformer:

    line 1-6   as the 2012 layout (mobcal.io.mfj)
    then       x y z mass charge alpha N A G, one line per atom
    then       one discarded line, then the next set's atoms, for each further set

Coordinates, charges and values given are written as their shortest round-trip literals; a value
looked up is the table's token, verbatim. The file ``filled`` gives therefore writes ``1.05``
where the unfilled one writes ``1.050``, the same double.

``staged`` is what a run stages from an ion file: this layout under an exp-6 table, the 2012
layout under an element table. ``read_mfj`` reads a ``.mfj`` given to an exp-6 run itself,
which stages it byte for byte, and refuses one the run could not use. ``problem`` says in one
sentence why an input cannot run under an exp-6 table, for the window.

    from mobcal.io import exp6, ion
    exp6.write(ion.Ion.read("choline.ion.json"), "choline.mfj")
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from pathlib import Path

from mobcal import mmff94
from mobcal.io import ion
from mobcal.io.ion import Ion, IonError
from mobcal.io.mfj import Mfj, MfjError, mmff94_columns
from mobcal.io.structure import Structure
from mobcal.parameters import tables

TYPES = "mmff94_types"
VDW = ("mmff94_alpha", "mmff94_n", "mmff94_a", "mmff94_g")
COLUMNS = ("masses", *VDW)  # the order of an atom line, the charge between the first two
_FIELD = {"masses": "mass", "mmff94_alpha": "alpha", "mmff94_n": "n", "mmff94_a": "a",
          "mmff94_g": "g"}  # each column's field of mmff94.AtomType
_TABLE = {"masses": mmff94.MASS, **dict.fromkeys(VDW, mmff94.VDW)}

ROUTES = ("an exp-6 calculation needs the mass and the MMFF94 parameters alpha, N, A, and G of "
          "every atom: import a nine-column .mfj, which carries them, or a Tinker .xyz with its "
          "MMFF94 atom types, or give the ion file the MMFF94 type of each atom as "
          f"{TYPES}, which `ccs-ion type` assigns from a SMILES")
NINE_UNDER_LJ = ("its atom lines carry the nine columns of the 2018 MMFF94 programs, which a 12-6 "
                 "calculation does not read; run it under 2018-he or 2018-n2, or `ccs-ion "
                 "import` it into an ion file, which runs under every method")


@dataclass(frozen=True)
class Parameters:
    tokens: dict[str, tuple[str, ...]]  # each of COLUMNS, one token per atom
    source: dict[str, str]  # each of COLUMNS, where its values came from
    looked_up: tuple[str, ...]  # the columns that were not given


def looked_up_source(column: str) -> str:
    """The ``source`` of a column the lookup filled."""
    name = _TABLE[column]
    return (f"looked up from {TYPES} in {name} of {mmff94.RELEASE} (SHA-256 "
            f"{mmff94.RELEASE_SHA256[name]})")


def _given(i: Ion, column: str) -> tuple[str, ...]:
    values = i.per_atom[column]
    if len(values) != i.atoms:
        raise IonError(f"{column}: {len(values)} entries for {i.atoms} atoms")
    for k, v in enumerate(values, 1):
        if v is None:
            raise IonError(f"atom {k} ({i.symbols[k - 1]}) has no {column}")
        if not (math.isfinite(v) and v > 0):
            raise IonError(f"atom {k} ({i.symbols[k - 1]}): {column} is {v:g}, and an exp-6 "
                           "calculation needs a positive value on every atom")
    return tuple(repr(float(v)) for v in values)


def _types(i: Ion) -> list[mmff94.AtomType]:
    numbers = i.per_atom[TYPES]
    if len(numbers) != i.atoms:
        raise IonError(f"{TYPES}: {len(numbers)} entries for {i.atoms} atoms")
    known, out = mmff94.types(), []
    for k, (number, symbol) in enumerate(zip(numbers, i.symbols, strict=True), 1):
        t = known.get(number)
        if t is None:
            raise IonError(f"atom {k} ({symbol}): MMFF94 type {number} is not in the tables of "
                           f"{mmff94.RELEASE}, which hold 1 to 82 and 87 to 99")
        if t.element != symbol:
            raise IonError(f"atom {k} is {symbol}, and MMFF94 type {number} ({t.symbol}) is a "
                           f"type of {t.element}; {TYPES} holds MMFF94 types, not the type "
                           "numbers of a Tinker .xyz")
        out.append(t)
    return out


def lookup(i: Ion) -> Parameters:
    """The mass and α N A G of every atom, given or looked up. Raises IonError."""
    own = next((k for k, c in enumerate(i.conformers) if c.symbols is not None), None)
    if own is not None:
        raise IonError(f"conformers[{own}] lists its atoms in its own order, so no column gives "
                       "its atoms their MMFF94 parameters")
    have = [c for c in VDW if c in i.per_atom]
    if have and len(have) < len(VDW):
        lacks = [c for c in VDW if c not in i.per_atom]
        raise IonError(f"atoms 1 to {i.atoms} have {', '.join(have)} and no {', '.join(lacks)}; "
                       "give all four columns, or none and the MMFF94 types")
    typed = TYPES in i.per_atom
    missing = [c for c in COLUMNS if c not in i.per_atom]
    if missing and not typed:
        what = ("no masses" if missing == ["masses"] else "no MMFF94 parameters"
                if "masses" not in missing else "no masses and no MMFF94 parameters")
        raise IonError(f"the ion has {what}, and no MMFF94 types to look them up from; {ROUTES}")
    types = _types(i) if missing else []
    tokens, source = {}, {}
    for c in COLUMNS:
        if c in missing:
            tokens[c] = tuple(getattr(t, _FIELD[c]) for t in types)
            source[c] = looked_up_source(c)
        else:
            tokens[c] = _given(i, c)
            source[c] = i.columns.get(c, {}).get("source", "given")
    return Parameters(tokens, source, tuple(missing))


def filled(i: Ion) -> Ion:
    """The ion with every column ``lookup`` had to look up, declared with its source; the ion
    itself when all were given."""
    p = lookup(i)
    if not p.looked_up:
        return i
    columns = dict(i.columns)
    per_atom = dict(i.per_atom)
    for c in p.looked_up:
        columns[c] = {"unit": ion.COLUMNS[c], "source": p.source[c]}
        per_atom[c] = tuple(map(float, p.tokens[c]))
    return dataclasses.replace(i, columns=columns, per_atom=per_atom)


def text(i: Ion) -> str:
    """The nine-column ``.mfj``. Raises IonError for what ``lookup`` refuses, an ion file the
    reader would refuse, and an atom without a charge, which the program reads in every mode."""
    p = lookup(i)
    Ion.from_dict(i.to_dict())  # the header, the counts and the finite reals
    rows = list(zip(*(p.tokens[c] for c in COLUMNS), strict=True))
    lines = [i.label, str(len(i.conformers)), str(i.atoms), ion.UNITS[i.units], i.charge_mode,
             repr(float(i.correction_factor))]
    for s, c in enumerate(i.conformers, 1):
        if s > 1:
            lines.append(f"coordinate set {s}")
        charges = c.charges if c.charges is not None else (None,) * i.atoms
        for k, (xyz, q, (mass, *vdw)) in enumerate(zip(c.geometry, charges, rows, strict=True),
                                                    1):
            if q is None:
                raise IonError(f"atom {k} of conformers[{s - 1}] has no charge, and a "
                               f"nine-column .mfj carries one in {i.charge_mode} mode too")
            lines.append(" ".join([*(f"{float(v)!r:>22}" for v in xyz), f"{mass:>8}",
                                   f"{float(q)!r:>22}", *(f"{v:>6}" for v in vdw)]))
    return "\n".join(lines) + "\n"


def staged(i: Ion, table: tables.Table) -> str:
    """The ``.mfj`` a run on ``table`` reads, written from an ion file. Raises IonError."""
    return text(i) if tables.is_exp6(table) else i.mfj(table).text()


def read_mfj(source: str) -> Mfj:
    """A ``.mfj``'s text as an exp-6 run takes it: nine numbers on every atom line, the mass and
    the four parameters positive. Raises MfjError."""
    m = Mfj.parse(source)
    given = mmff94_columns(source, m)
    if given is None:
        raise MfjError(f"its atom lines carry no mass and MMFF94 parameters; {ROUTES}")
    for a, values in enumerate(given, 1):
        for name, v in zip(COLUMNS, values, strict=True):
            if not (math.isfinite(v) and v > 0):
                raise MfjError(f"atom {a}: {_FIELD[name]} is {v:g}, and an exp-6 calculation "
                               "needs a positive value on every atom")
    return m


def lj_problem(source: str, m: Mfj | None = None) -> str:
    """Why a ``.mfj``'s text cannot run under an element table, or empty: nine numbers on its
    atom lines, which the 12-6 program refuses (``ljline`` in ``mobcal_ljread.inc``) and before
    2026-12-22 read five of. ``m`` is the text parsed, when the caller holds it."""
    try:
        given = mmff94_columns(source, m or Mfj.parse(source))
    except MfjError as e:
        return str(e)
    return NINE_UNDER_LJ if given is not None else ""


def problem(source: Ion | Structure | str) -> str:
    """Why an ion file, a structure to import, or a ``.mfj``'s text cannot run under an exp-6
    table, or empty."""
    try:
        if isinstance(source, str):
            read_mfj(source)
        elif isinstance(source, Ion):
            text(source)
        elif source.mmff94_types is None:
            return ROUTES
        else:
            lookup(Ion(source.path.stem, None, "angstrom", 1.0, "none", source.symbols,
                       (ion.Conformer(source.coordinates),), {},
                       per_atom={TYPES: source.mmff94_types}))
    except (IonError, MfjError) as e:
        return str(e)
    return ""


def write(i: Ion, path: Path | str) -> Path:
    """Write ``text(i)`` to ``path`` (ISO 8859-1, LF) and return it."""
    path = Path(path)
    path.write_text(text(i), encoding="latin-1", newline="\n")
    return path
