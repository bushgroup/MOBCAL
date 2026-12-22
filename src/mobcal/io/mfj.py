"""The ``.mfj`` input file, read the way the 2012 program reads it.

``fcoord`` serves the first coordinate set and ``ncoord`` every set after it, and this module
follows those two subroutines line for line rather than describing a format of its own. There is
no version number and no comment syntax; every line means something by position:

    line 1   label                 a30: the first 30 characters, leading blanks kept
    line 2   coordinate sets       list-directed integer
    line 3   atoms per set         list-directed integer
    line 4   ang | au              a30, compared with blank padding, so a leading blank refuses
    line 5   equal | calc | none   a30, the same
    line 6   correction factor     list-directed real, applied to every centred coordinate
    then     x y z key [charge]    one line per atom; the charge is read in ``calc`` mode only
    then     one discarded line, then the next set's atoms, for each further set

The fourth field is an integer key, not a mass: the program rounds it (``nint``) and looks it up
in its element table, and the table's mass is what the ion weighs from then on. The key is
recorded here and not validated. The package has no element table of its own, and an undefined
key is a refusal the program prints (``type not defined for atom number``), which the driver
reports as a failed run.

What this reader refuses, before a binary is launched: an atom count above 200,000 or a set
count above 100 (``parameter (len=200000)`` in ``fortran/mobcal_arrays.inc``, which
``MAX_ATOMS`` mirrors and ``tools/check_public.py`` compares, and the main program's
``dimension tmc(100)``; the 2012 code read into both without a check and the program now
refuses too), a unit or charge mode the program would stop on, a missing or short atom line,
and a file that ends before its last set. Nothing about charge or geometry is checked; the
program's own checks (``masses do not add up``) stand.

It refuses one file the 2012 program read to the end: MobCal-MPI's nine-column layout
(``mobcal.io.mobcalmpi``), recognized by nine fields on line 8 where line 7 carries other than
nine. Intact, line 7 is MobCal-MPI's run line; damaged, it is whatever the damage left. Either
way the program would take line 7 for the first atom and each mass for an element key. A file
of the 2018 MMFF94 programs has nine fields on every atom line from line 7 and no run line;
this reader takes its first five fields as a 2012 atom line, the mass rounding to the element
key, and ``mmff94_columns`` gives the other fields to the import, which keeps them in the ion
file, and to an exp-6 run. Under an element table the program refuses such a line and
``mobcal.run.stage`` the file (``mobcal.io.exp6.lj_problem``).

Two points where the nitrogen source differs from the helium source, both in ``fcoord`` and
neither in ``ncoord``: ``mobcal_N2.f`` reads five fields per atom of the first set whatever the
charge mode, so a four-column file in ``equal`` or ``none`` mode fails its first read; and its
``equal`` mode divides the sum of the charge column evenly instead of assigning 1/N. The safe
file carries five columns on every line with charges that sum to the intended net charge.
``Mfj.has_charge_column`` says whether a file does.

One divergence from the program: a list-directed read that finds too few values on a line
continues onto the next, and this reader refuses instead. No shipped input relies on it.

``Mfj.text`` and ``Mfj.write`` go the other way, for ``mobcal.io.structure``: one atom per line,
every real as its shortest round-trip literal, so that the file parses back to the same object.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

MAX_ATOMS = 200000
MAX_SETS = 100
UNITS = ("ang", "au")
CHARGE_MODES = ("equal", "calc", "none")
FIELD_WIDTH = 30  # the a30 edit descriptor
# MobCal-MPI's nine-column layout, which mobcal.io.mobcalmpi reads and this reader refuses
NINE_FIELDS = ("x", "y", "z", "mass", "charge", "alpha", "N", "A", "G")
RUN_LINE = ("itn", "inp", "imp", "igas", "seed", "T_bath", "T_eff,max", "n_grid")

_SEPARATORS = re.compile(r"[\s,]+")
_D_EXPONENT = re.compile(r"(?<=[\d.])[dD](?=[+-]?\d)")
_INTEGER = re.compile(r"[+-]?\d+")


class MfjError(ValueError):
    """The file is not one the 2012 program would read to the end, or is MobCal-MPI's
    nine-column layout, which it would misread."""


@dataclass(frozen=True)
class Atom:
    x: float
    y: float
    z: float
    key: int  # the integer the program looks up; nint of the fourth field
    charge: float | None  # the fifth field when the file carries one, read or not


def _a30(line: str) -> str:
    """What an ``a30`` read leaves of a line: the first 30 characters, trailing blanks dropped.

    Fortran compares strings with the shorter one blank-padded, so trailing blanks never
    matter and leading ones always do.
    """
    return line[:FIELD_WIDTH].rstrip(" ")


def _tokens(line: str) -> list[str]:
    return [t for t in _SEPARATORS.split(line.strip()) if t]


def _real(token: str, what: str, lineno: int) -> float:
    try:
        return float(_D_EXPONENT.sub("e", token))
    except ValueError:
        raise MfjError(f"line {lineno}: {what} is not a number: {token!r}") from None


def _is_run_line(tokens: list[str]) -> bool:
    """MobCal-MPI's run line: six to eight fields, the first five integers."""
    return 6 <= len(tokens) <= len(RUN_LINE) and all(_INTEGER.fullmatch(t) for t in tokens[:5])


def _not_a_run_line(line: str) -> str:
    return (f"line 7: {line.strip()!r} is not a run line ({' '.join(RUN_LINE[:6])}, then "
            f"optionally {' '.join(RUN_LINE[6:])})")


def _nine_column(lines: list[str]) -> str | None:
    """Why the text is MobCal-MPI's nine-column layout, intact or with its run line damaged, or
    None: nine fields on line 8 and other than nine on line 7."""
    if len(lines) < 8 or len(_tokens(lines[7])) != len(NINE_FIELDS):
        return None
    seven = _tokens(lines[6])
    if len(seven) == len(NINE_FIELDS):
        return None  # the 2018 MMFF94 layout, which an exp-6 run and the import read
    if _is_run_line(seven):
        return ("lines 7 and 8 are a run line and an atom line of nine fields: the nine-column "
                "layout of MobCal-MPI, which the 2012 program would misread; `ccs-ion import` "
                "reads it into an ion file")
    return (f"{_not_a_run_line(lines[6])}, and line 8 carries the nine fields "
            f"{' '.join(NINE_FIELDS)}: a nine-column MobCal-MPI file with a damaged run line, "
            "which the 2012 program would misread with line 7 as the first atom")


def _integer(line: str, what: str, lineno: int) -> int:
    tokens = _tokens(line)
    if not tokens:
        raise MfjError(f"line {lineno}: {what} is missing")
    try:
        return int(tokens[0])
    except ValueError:
        raise MfjError(f"line {lineno}: {what} is not an integer: {tokens[0]!r}") from None


@dataclass(frozen=True)
class Mfj:
    label: str
    units: str
    charge_mode: str
    correct: float
    sets: tuple[tuple[Atom, ...], ...]

    @classmethod
    def read(cls, path: Path | str) -> Mfj:
        path = Path(path)
        with open(path, encoding="latin-1") as f:
            return cls.parse(f.read())

    @classmethod
    def parse(cls, text: str) -> Mfj:
        lines = text.splitlines()

        def line(i: int, what: str) -> str:
            if i >= len(lines):
                raise MfjError(f"line {i + 1}: file ends before the {what}")
            return lines[i]

        label = _a30(line(0, "label"))
        n_sets = _integer(line(1, "number of coordinate sets"), "number of coordinate sets", 2)
        n_atoms = _integer(line(2, "number of atoms"), "number of atoms", 3)
        units = _a30(line(3, "units line"))
        mode = _a30(line(4, "charge-mode line"))
        tokens = _tokens(line(5, "correction factor"))
        if not tokens:
            raise MfjError("line 6: correction factor is missing")
        correct = _real(tokens[0], "correction factor", 6)

        if not 1 <= n_sets <= MAX_SETS:
            raise MfjError(f"line 2: {n_sets} coordinate sets; the program holds 1 to {MAX_SETS}")
        if not 1 <= n_atoms <= MAX_ATOMS:
            raise MfjError(f"line 3: {n_atoms} atoms; the program holds 1 to {MAX_ATOMS}")
        if units not in UNITS:
            raise MfjError(f"line 4: units {units!r}; the program stops unless it is exactly "
                           f"{' or '.join(UNITS)} (a leading blank counts)")
        if mode not in CHARGE_MODES:
            raise MfjError(f"line 5: charge mode {mode!r}; the program stops unless it is "
                           f"exactly {', '.join(CHARGE_MODES)} (a leading blank counts)")
        nine = _nine_column(lines)
        if nine:
            raise MfjError(nine)

        sets: list[tuple[Atom, ...]] = []
        i = 6
        for k in range(1, n_sets + 1):
            if k > 1:
                line(i, f"separator before coordinate set {k}")  # read and discarded
                i += 1
            atoms = []
            for a in range(1, n_atoms + 1):
                raw = line(i, f"atom {a} of coordinate set {k}")
                atoms.append(_atom(raw, i + 1, mode))
                i += 1
            sets.append(tuple(atoms))
        return cls(label, units, mode, correct, tuple(sets))

    @property
    def coordinate_sets(self) -> int:
        return len(self.sets)

    @property
    def atoms(self) -> int:
        return len(self.sets[0])

    @cached_property
    def keys(self) -> tuple[int, ...]:
        """The distinct element keys, ascending."""
        return tuple(sorted({a.key for s in self.sets for a in s}))

    @property
    def has_charge_column(self) -> bool:
        """Every atom line carries a fifth field, which the nitrogen source needs in every mode."""
        return all(a.charge is not None for s in self.sets for a in s)

    def net_charge(self, index: int = 0) -> float | None:
        """The sum of the charge column of one set, or None where the column is absent."""
        charges = [a.charge for a in self.sets[index]]
        return None if any(c is None for c in charges) else sum(charges)  # type: ignore[arg-type]

    def text(self) -> str:
        """The file as the program reads it, LF, such that ``parse(text())`` equals this object.

        Every real is written as Python's shortest round-trip literal (``repr``), which a
        list-directed read takes, so no digit is lost or invented; the key is the integer. An
        atom without a charge is written with four fields, so a ``calc`` file needs every
        charge and the nitrogen program needs them in every mode (``has_charge_column``).
        """
        if len(self.label) > FIELD_WIDTH or "\n" in self.label or "\r" in self.label:
            raise MfjError(f"label {self.label!r} is not one line of at most {FIELD_WIDTH} "
                           "characters")
        if self.label != self.label.rstrip(" "):
            raise MfjError(f"label {self.label!r} ends in a blank, which an a30 read drops")
        if self.units not in UNITS or self.charge_mode not in CHARGE_MODES:
            raise MfjError(f"units {self.units!r} or charge mode {self.charge_mode!r} is not "
                           "one the program reads")
        if not 1 <= len(self.sets) <= MAX_SETS or any(len(s) != len(self.sets[0])
                                                      for s in self.sets):
            raise MfjError(f"{len(self.sets)} coordinate sets of unequal or no length")
        if not 1 <= len(self.sets[0]) <= MAX_ATOMS:
            raise MfjError(f"{len(self.sets[0])} atoms; the program holds 1 to {MAX_ATOMS}")
        if self.charge_mode == "calc" and not self.has_charge_column:
            raise MfjError("calc mode needs a charge on every atom")
        lines = [self.label, str(len(self.sets)), str(len(self.sets[0])), self.units,
                 self.charge_mode, repr(float(self.correct))]
        for k, atoms in enumerate(self.sets):
            if k:
                lines.append(f"coordinate set {k + 1}")  # the line ncoord reads and discards
            for a in atoms:
                fields = [f"{a.x!r:>22}", f"{a.y!r:>22}", f"{a.z!r:>22}", f"{a.key:>4d}"]
                if a.charge is not None:
                    fields.append(f"{a.charge!r:>22}")
                lines.append(" ".join(fields))
        return "\n".join(lines) + "\n"

    def write(self, path: Path | str) -> Path:
        """Write ``text()`` to ``path`` (ASCII unless the label is not, LF) and return it."""
        path = Path(path)
        path.write_text(self.text(), encoding="latin-1", newline="\n")
        return path


def mmff94_columns(text: str, m: Mfj) -> tuple[tuple[float, ...], ...] | None:
    """The mass, alpha, N, A and G of each atom of a file in the 2018 MMFF94 layout, nine
    numbers on every atom line, or None when no atom line has nine; ``m`` is the text parsed.

    Refuses, naming the atom, a file where only some lines have nine, and one whose later sets
    give an atom other values than the first, since the parameters belong to the ion."""
    lines = text.splitlines()

    def nine(k: int, a: int) -> tuple[float, ...] | None:
        tokens = _tokens(lines[6 + k * (m.atoms + 1) + a])
        try:
            values = [_real(t, "", 0) for t in tokens]
        except MfjError:  # words after the fields the program reads
            return None
        return (values[3], *values[5:]) if len(values) == len(NINE_FIELDS) else None

    sets = [[nine(k, a) for a in range(m.atoms)] for k in range(len(m.sets))]
    if all(v is None for s in sets for v in s):
        return None
    for k, s in enumerate(sets):
        for a, v in enumerate(s):
            where = (f"line {7 + k * (m.atoms + 1) + a}: atom {a + 1}"
                     + (f" of coordinate set {k + 1}" if k else ""))
            if v is None:
                raise MfjError(f"{where} does not have the nine fields {' '.join(NINE_FIELDS)} "
                               "that other atoms of the file have")
            if v != sets[0][a]:
                raise MfjError(f"{where} has another mass, alpha, N, A, or G than in the first "
                               "set; the atoms of every set must be the same, in one order")
    return tuple(sets[0])


def _atom(raw: str, lineno: int, mode: str) -> Atom:
    tokens = _tokens(raw)
    need = 5 if mode == "calc" else 4
    if len(tokens) < need:
        raise MfjError(f"line {lineno}: {len(tokens)} fields on an atom line; "
                       f"{need} are read in {mode} mode")
    x, y, z = (_real(t, f"coordinate {n}", lineno) for t, n in zip(tokens[:3], "xyz",
                                                                    strict=True))
    key = round(_real(tokens[3], "element key", lineno))
    charge = _real(tokens[4], "charge", lineno) if len(tokens) >= 5 else None
    return Atom(x, y, z, key, charge)
