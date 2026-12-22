"""The exp-6 tables: the constants of the MMFF94/exp-6 programs of 2017 and 2018, per gas.

A second kind of table beside the element tables of ``mobcal.parameters``. Those programs
(kept as distributed at https://github.com/bushgroup/MOBCAL-2018) replace the 12-6
Lennard-Jones term with the exp-6 term of MM3 and take the van der Waals parameters of every
atom of the ion from the input file, so the model has no row per element. What it has instead
is fourteen numbers: the MMFF94 constants of the gas, the constants of the MMFF94 combining
rules, the constants of the exp-6 term, all of which those programs compiled in, and the two
scale factors their command line carried. Each gas's fourteen are a TOML file beside this
module, ``mobcal_He_exp6.toml`` and ``mobcal_N2_exp6.toml``, pinned by ``SHA256``.

As in the element tables, every number is a string holding the Fortran literal exactly as the
source spells it, and the package never does arithmetic with one. The twelve compiled-in
literals are double precision and must be spelled with a ``d`` exponent. The two scale factors
were read by those programs from the command line into double precision, where ``0.98`` and
``0.98d0`` are the same number, so either spelling is taken.

``Exp6Set.render`` writes ``parameters.tab``, the same file name the element tables render
to, with another first token: ``MOBCAL-EXP6 1`` where an element table has ``MOBCAL-LJ 1``.
The first line is the selector: the Fortran program that reads it takes the potential from
it. Four lines of tokens follow, in ``GROUPS`` order, and the program reads every token into
double precision.

A method document carries the table whole, as it does an element table
(``mobcal.parameters.ParameterSet.document``): ``document`` is the TOML file's tree with its
``sha256``, ``rows_sha256`` and ``shipped``, and ``from_document`` reads it back under the same
rules. The shipped tables are the set ``2018`` of ``mobcal.parameters.tables``, which gives both
kinds of table under one set of names; the methods ``2018-he`` and ``2018-n2`` carry them.

    from mobcal.parameters import exp6
    exp6.shipped("he").render(Path("runs/choline-he-1000"))
"""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass
from pathlib import Path

from mobcal.parameters import (
    _LITERAL,
    _NAME,
    GAS,
    MAX_NAME,
    MAX_TOKEN,
    PARAMETERS_DIR,
    RENDERED,
    ParameterError,
    _difference,
    _document_hashes,
    _string,
    _value,
    kind_of,
)

SET_NAME = "2018"  # what --parameters calls the shipped tables (mobcal.parameters.tables)
FILES = {"he": "mobcal_He_exp6.toml", "n2": "mobcal_N2_exp6.toml"}

# Each shipped table as committed (LF line endings, see .gitattributes).
SHA256 = {
    "mobcal_He_exp6.toml": "3a02a5fc2c001da218d57e4b647a931f0255890ebc3827c67dad164ba99f5406",
    "mobcal_N2_exp6.toml": "ef453fb080340f70c83bce101875e7de08f4424a5fddda7c2abfa4111c515600",
}

FORMATS = (1,)  # the schema versions load() reads
MAGIC = "MOBCAL-EXP6"  # the first token of a rendered table
RENDERED_FORMAT = 1  # the rendered table's own version, its second token
FORM = "exp6"

# The tables of a file and their fields, in the order of the rendered lines and of the tokens
# on each: the gas, the combining rules, the exp-6 term, the scale factors.
GROUPS = (
    ("mmff", ("alpha", "N", "A", "G")),
    ("combining", ("B", "beta", "prefactor", "kcal")),
    ("exp6", ("repulsion", "exponent", "dispersion", "well")),
    ("scale", ("distance", "energy")),
)
SCALE = "scale"  # the one table whose tokens may be spelled without a d exponent
TOP_LEVEL = ("format", "name", "gas", "form", *(g for g, _ in GROUPS))
# A table embedded in a method document: the TOML's keys and three of its own, in this order.
DOCUMENT_KEYS = ("format", "name", "sha256", "rows_sha256", "shipped", "gas", "form",
                 *(g for g, _ in GROUPS))


def _check(token: object, where: str, double: bool) -> str:
    """One token: a positive Fortran real literal, spelled in double precision when ``double``
    and in either precision otherwise (a scale factor). No expression is taken."""
    if not isinstance(token, str):
        raise ParameterError(f"{where}: must be a string holding the Fortran literal, as "
                             f'"1.84d5"; a TOML number would lose its spelling')
    if len(token) > MAX_TOKEN:
        raise ParameterError(f"{where}: {token!r} is longer than {MAX_TOKEN} characters")
    if not _LITERAL.fullmatch(token):
        raise ParameterError(f"{where}: {token!r} is not a Fortran real literal (digits, one "
                             f"'.', digits, an optional d exponent)")
    if double and kind_of(token) != "double":
        raise ParameterError(f"{where}: {token!r} is spelled single precision; the literals "
                             f"of an exp-6 table are double precision, with a d exponent")
    if not _value(token) > 0:
        raise ParameterError(f"{where}: {token!r} is not positive")
    return token


@dataclass(frozen=True)
class Exp6Set:
    path: Path | None  # the TOML file; None for a table read from a method document
    sha256: str  # of the TOML file's bytes
    format: int
    name: str
    gas: str  # the package's spelling, he | n2
    tokens: dict[str, dict[str, str]]  # table -> field -> the literal, verbatim

    form = FORM

    def __hash__(self) -> int:  # the dict field is not hashable; the two hashes identify it
        return hash((self.sha256, self.rows_sha256))

    @property
    def where(self) -> str:
        """How a refusal names the table: its file, or its name for one from a document."""
        return str(self.path) if self.path is not None else f"the exp-6 table {self.name!r}"

    @property
    def rows_sha256(self) -> str:
        """The SHA-256 of the rendered table from its second line on, every byte the program
        converts."""
        return hashlib.sha256(("\n".join(self.lines()[1:]) + "\n").encode("ascii")).hexdigest()

    @property
    def set_name(self) -> str | None:
        """``2018`` for the shipped table of its gas, by its pin, else None."""
        return SET_NAME if self.shipped else None

    def document(self) -> dict:
        """The table as a method document embeds it (``DOCUMENT_KEYS`` order)."""
        return {"format": self.format, "name": self.name, "sha256": self.sha256,
                "rows_sha256": self.rows_sha256, "shipped": self.shipped, "gas": GAS[self.gas],
                "form": FORM, **{g: dict(self.tokens[g]) for g, _ in GROUPS}}

    @property
    def shipped(self) -> bool:
        """True when this is the package's own file for its gas, as pinned."""
        return self.sha256 == SHA256[FILES[self.gas]]

    def lines(self) -> list[str]:
        """The rendered table, line by line."""
        lines = [f"{MAGIC} {RENDERED_FORMAT} {GAS[self.gas]} {self.name.replace(' ', '_')} "
                 f"{self.sha256}"]
        lines += [" ".join(self.tokens[group][f] for f in fields) for group, fields in GROUPS]
        bad = [line for line in lines if set("/,*\t") & set(line)]
        if bad:  # cannot happen after load(); a list-directed read would stop or split on it
            raise ParameterError(f"{self.where}: the rendered table would carry {bad[0]!r}")
        return lines

    def render(self, d: Path) -> Path:
        """Write ``parameters.tab`` into ``d`` (LF, ASCII) and return its path."""
        out = Path(d) / RENDERED
        out.write_text("\n".join(self.lines()) + "\n", encoding="ascii", newline="\n")
        return out

    def record(self) -> dict:
        """What a run's record says about the table it used."""
        return {"path": None if self.path is None else str(self.path), "name": self.name,
                "format": self.format, "gas": GAS[self.gas], "form": FORM, "sha256": self.sha256,
                "shipped": self.shipped, "rendered": RENDERED}


def shipped_path(gas: str) -> Path:
    """The package's own exp-6 table for a gas."""
    if gas not in FILES:
        raise ValueError(f"gas must be one of {tuple(FILES)}, not {gas!r}")
    return PARAMETERS_DIR / FILES[gas]


def shipped(gas: str) -> Exp6Set:
    """The package's own exp-6 table for a gas, loaded and checked."""
    return load(shipped_path(gas), gas=gas)


def load(path: Path | str, gas: str | None = None) -> Exp6Set:
    """Read and check an exp-6 table; with ``gas``, also refuse a table for the other gas.

    Raises ParameterError naming the file, and the table and field where there is one.
    """
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as e:
        raise ParameterError(f"{path}: cannot read: {e.strerror or e}") from None
    sha = hashlib.sha256(data).hexdigest()
    try:
        doc = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ParameterError(f"{path}: not a TOML file: {e}") from None
    unknown = [k for k in doc if k not in TOP_LEVEL]
    if unknown:
        raise ParameterError(f"{path}: unknown key {unknown[0]!r}")
    return _from_tree(doc, str(path), path, sha, gas)


def from_document(doc: object, where: str, gas: str | None = None) -> Exp6Set:
    """A table embedded in a method document (``Exp6Set.document``), checked as ``load`` checks a
    file and by the rules ``mobcal.parameters.from_document`` applies to an element table.
    Raises ParameterError."""
    doc = _document_hashes(doc, where, DOCUMENT_KEYS)
    es = _from_tree({k: v for k, v in doc.items() if k in TOP_LEVEL}, where, None,
                    doc["sha256"], gas)
    if es.rows_sha256 != doc["rows_sha256"]:
        raise ParameterError(f"{where}: its numbers differ from those it was saved with (their "
                             "SHA-256 is not rows_sha256); make the table a TOML file and save "
                             "the method again")
    if doc["shipped"] is not es.shipped:
        raise ParameterError(
            f"{where}: shipped is {str(doc['shipped']).lower()} and its sha256 is the pin of "
            + ("the" if es.shipped else "no") + " shipped exp-6 table")
    if es.shipped:
        want = shipped(es.gas)
        diff = _difference(es.document(), want.document(), DOCUMENT_KEYS)
        if diff:
            raise ParameterError(f"{where}: says it is the shipped exp-6 table and differs from "
                                 f"{want.path.name} in {diff}")
    return es


def _from_tree(doc: dict, where: str, path: Path | None, sha: str,
               gas: str | None) -> Exp6Set:
    """A table's tree, read from a TOML file or a method document, checked; ``where`` names it
    in refusals."""
    fmt = doc.get("format")
    if type(fmt) is not int or fmt not in FORMATS:
        raise ParameterError(f"{where}: format is {fmt!r}; this version of mobcal reads "
                             f"format {', '.join(map(str, FORMATS))}")
    name = _string(doc, "name", where)
    if not (0 < len(name) <= MAX_NAME and _NAME.fullmatch(name) and name == name.strip()):
        raise ParameterError(f"{where}: name {name!r} must be 1 to {MAX_NAME} characters of "
                             f"letters, digits, blanks and ._()+- with no blank at either end")
    file_gas = _string(doc, "gas", where, tuple(GAS.values()))
    pkg_gas = next(g for g, s in GAS.items() if s == file_gas)
    if gas is not None and gas != pkg_gas:
        raise ParameterError(f"{where}: is a table for {file_gas}, not {GAS[gas]}")
    form = _string(doc, "form", where)
    if form != FORM:
        raise ParameterError(f"{where}: form is {form!r}; an exp-6 table has form {FORM!r}")

    tokens: dict[str, dict[str, str]] = {}
    for group, fields in GROUPS:
        table = doc.get(group)
        if not isinstance(table, dict) or set(table) != set(fields):
            raise ParameterError(f"{where}: [{group}] must give exactly {', '.join(fields)}")
        tokens[group] = {
            f: _check(table[f], f"{where}: [{group}] {f}", double=group != SCALE)
            for f in fields}
    return Exp6Set(path, sha, fmt, name, pkg_gas, tokens)


def verify(parameters_dir: Path = PARAMETERS_DIR) -> list[str]:
    """One line per shipped exp-6 table that is missing or differs from its pin. Empty means
    every one is the committed file."""
    problems = []
    for name, want in SHA256.items():
        p = parameters_dir / name
        if not p.is_file():
            problems.append(f"{name}: missing")
            continue
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != want:
            problems.append(f"{name}: sha256 {got[:12]}... differs from the pinned {want[:12]}...")
    return problems
