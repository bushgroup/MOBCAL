"""A Tinker ``.xyz`` with MMFF94 atom types and its ``.key`` of charges, as ``sdf2tinkerxyz``
writes them and as the 2018 MMFF94 release's own input script reads them.

    X.xyz   line 1    the atom count, then a title
            then      index  element  x  y  z  type  [bonded atoms ...], one line per atom, ångström
    X.key   per atom  charge  -index  q

The type is Tinker's number, 1 to 214, not the MMFF94 type; ``read`` turns each into its MMFF94
type (``mobcal.mmff94``, which explains the two) and refuses, by atom number, one the table lacks
or whose element is not the atom's. The bonded atoms are not read: they carry no bond order,
which an ion file's ``connectivity`` needs.

The ``.key`` is the file of the same name beside the ``.xyz``. It need not exist, since the types
stand without it. Where it does, it must give every atom one charge, by the atom's number (the
release's script takes the lines in order and reads no number). Only ``charge`` lines with a
negative number are read: Tinker takes a positive one for an atom type, and every other keyword is
about a Tinker calculation.

An ``.xyz`` is Tinker's (``detect``) when its second line is an atom line numbered 1. In the
common layout that line is the comment, so the last atom line must be numbered with the count too.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from mobcal import mmff94

_INTEGER = re.compile(r"[+-]?\d+")
_SYMBOL = re.compile(r"[A-Za-z]{1,2}")


class TinkerError(ValueError):
    """A file this reader does not take, with the line or the atom named."""


@dataclass(frozen=True)
class TinkerXyz:
    title: str
    symbols: tuple[str, ...]
    coordinates: tuple[tuple[float, float, float], ...]
    tinker_types: tuple[int, ...]  # as the file has them
    mmff94_types: tuple[int, ...]


def _numbered(line: str, index: int) -> bool:
    f = line.split()
    return len(f) >= 6 and f[0] == str(index) and not _INTEGER.fullmatch(f[1])


def detect(text: str) -> bool:
    """Whether an ``.xyz`` has Tinker's layout."""
    lines = text.splitlines()
    first = lines[0].split() if lines else []
    if not first or not _INTEGER.fullmatch(first[0]) or int(first[0]) < 1:
        return False
    body = [s for s in lines[1:] if s.strip()]
    return bool(body) and _numbered(body[0], 1) and _numbered(body[-1], len(body))


def _real(token: str, where: str) -> float:
    try:
        v = float(token)
    except ValueError:
        v = math.nan
    if not math.isfinite(v):
        raise TinkerError(f"{where}: {token!r} is not a finite number")
    return v


def read(text: str) -> TinkerXyz:
    lines = text.splitlines()
    count, *title = lines[0].split(maxsplit=1)
    n = int(count)
    body = [(k, s) for k, s in enumerate(lines[1:], 2) if s.strip()]
    if len(body) != n:
        raise TinkerError(f"line 1 gives {n} atoms, and {len(body)} lines follow")
    known = {r.tinker: r for r in mmff94.records()}
    symbols, coordinates, tinker, types = [], [], [], []
    for i, (lineno, line) in enumerate(body, 1):
        where, f = f"line {lineno}", line.split()
        if not _numbered(line, i):
            raise TinkerError(f"{where}: not atom {i} of a Tinker .xyz (index, element, x, y, z, "
                              "type, bonded atoms)")
        if not _SYMBOL.fullmatch(f[1]):
            raise TinkerError(f"{where}: {f[1]!r} is not an element symbol")
        symbol = f[1].capitalize()
        coordinates.append(tuple(_real(v, where) for v in f[2:5]))
        record = known.get(int(f[5])) if _INTEGER.fullmatch(f[5]) else None
        if record is None:
            raise TinkerError(f"atom {i} ({symbol}): Tinker type {f[5]} is not in the "
                              f"{mmff94.MASS} of {mmff94.RELEASE}")
        if record.element != symbol:
            raise TinkerError(f"atom {i} is {symbol}, and Tinker type {f[5]} ({record.symbol}) "
                              f"is a type of {record.element}; the types must be the numbers of "
                              "Tinker's mmff.prm")
        symbols.append(symbol)
        tinker.append(record.tinker)
        types.append(record.type)
    return TinkerXyz("".join(title).strip(), tuple(symbols), tuple(coordinates), tuple(tinker),
                     tuple(types))


def read_key(text: str, n: int) -> tuple[float, ...]:
    """The charge of each of ``n`` atoms from a ``.key``."""
    found: dict[int, float] = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        f = line.split()
        if not f or f[0].lower() != "charge":
            continue
        where = f"line {lineno}"
        if len(f) < 3 or not _INTEGER.fullmatch(f[1]):
            raise TinkerError(f"{where}: {line.strip()!r} is not `charge -atom value`")
        atom = -int(f[1])
        if atom < 1:
            raise TinkerError(f"{where}: `charge {f[1]}` is the charge of an atom type; an atom "
                              "is given by its number with a minus sign")
        if atom > n:
            raise TinkerError(f"{where}: a charge for atom {atom} of {n}")
        if atom in found:
            raise TinkerError(f"{where}: a second charge for atom {atom}")
        found[atom] = _real(f[2], where)
    missing = [k for k in range(1, n + 1) if k not in found]
    if missing:
        raise TinkerError(f"no charge for atom {missing[0]}"
                          + (f" and {len(missing) - 1} more" if len(missing) > 1 else ""))
    return tuple(found[k] for k in range(1, n + 1))
