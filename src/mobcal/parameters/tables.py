"""Both kinds of table under one set of names: what a method, a job and ``--parameters`` take.

A run reads one ``parameters.tab``, rendered from an element table (``mobcal.parameters``: the
12-6 potential, a row per element) or from an exp-6 table (``mobcal.parameters.exp6``: the
MMFF94/exp-6 potential, fourteen constants, the parameters of each atom in the input). Both are
a TOML file with a ``form``, both have a ``path``, ``sha256``, ``rows_sha256``, ``name``,
``gas``, ``set_name``, ``document()``, ``render()`` and ``record()``, and these functions take or
give either. The shipped exp-6 table of each gas is the set ``2018``.

``mobcal.parameters``' own functions of the same names stay for what is about elements alone:
naming a ``.mfj``'s keys and checking an import against the element tables.

    from mobcal.parameters import tables
    tables.shipped("he", "2018").render(Path("runs/choline-he-1000"))
    tables.is_exp6(tables.load("mine.toml"))
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from mobcal import parameters
from mobcal.parameters import DEFAULT, GAS, ParameterError, ParameterSet, exp6
from mobcal.parameters.exp6 import Exp6Set

Table = ParameterSet | Exp6Set


def is_exp6(table: Table) -> bool:
    return table.form == exp6.FORM


def names(gas: str | None = None) -> tuple[str, ...]:
    """The shipped sets' names for a gas, the default first; without one, every gas's."""
    return (*parameters.names(gas), exp6.SET_NAME)


def shipped_path(gas: str, name: str = DEFAULT) -> Path:
    """The file of a shipped set for a gas, by name."""
    if name == exp6.SET_NAME:
        return exp6.shipped_path(gas)
    if name not in parameters.names(gas):
        raise ParameterError(f"no shipped {GAS[gas]} set is named {name!r}; the shipped "
                             f"{GAS[gas]} sets are {', '.join(names(gas))}")
    return parameters.shipped_path(gas, name)


def path_for(value: str | Path | None, gas: str) -> Path:
    """What ``--parameters`` names for a gas: nothing, the default set; a shipped set's name,
    that set's file; anything else, a path. A file called by a set's name is given with its
    directory, ``./2000``."""
    if value is None:
        return parameters.default_path(gas)
    if isinstance(value, str) and value in names():
        return shipped_path(gas, value)
    return Path(value)


def load(path: Path | str, gas: str | None = None) -> Table:
    """Read and check a table of either kind, told apart by its ``form``. Raises
    ParameterError."""
    try:
        form = tomllib.loads(Path(path).read_text(encoding="utf-8")).get("form")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        form = None  # parameters.load says what is wrong
    return exp6.load(path, gas) if form == exp6.FORM else parameters.load(path, gas)


def from_document(doc: object, where: str, gas: str | None = None) -> Table:
    """A table embedded in a method document, of either kind. Raises ParameterError."""
    kind = exp6 if isinstance(doc, dict) and doc.get("form") == exp6.FORM else parameters
    return kind.from_document(doc, where, gas)


def shipped(gas: str, name: str = DEFAULT) -> Table:
    """A shipped set for a gas, by name, loaded and checked."""
    return load(shipped_path(gas, name), gas=gas)


def pin(gas: str, name: str) -> str:
    """The SHA-256 a shipped set's file is pinned to."""
    return exp6.SHA256[exp6.FILES[gas]] if name == exp6.SET_NAME else \
        parameters.SHA256[parameters.SETS[gas][name]]
