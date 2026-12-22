"""A structure and its charges, from an ORCA or Gaussian output or an ``.xyz``, written as an
ion file (``mobcal.io.ion``).

The 2012 model takes little from a structure: per atom x y z, the integer mass key of its
element, and a charge. No atom type, bond or force-field label. ``read`` gets the last geometry
and every charge block that belongs to it; ``convert`` turns one choice of charges into a
one-conformer ``Ion`` (ångström, ``calc`` mode, the charges declared with where they came from)
whose ``import`` block is the provenance record; ``write`` writes it as ``X.ion.json``. The
``.mfj`` a run reads is written from it per run, or on request by ``ccs-ion export``.

Sources. ORCA and Gaussian outputs are read with cclib, pinned in ``pyproject.toml`` and
imported here only, inside ``read``, so that nothing else in the package loads it or the numpy
and scipy it brings. Both programs print each charge block after the coordinate block it belongs
to; in an optimization ORCA prints Mulliken and Löwdin at the start geometry and again at the
stationary point, and CHELPG, when asked, after every cycle. cclib keeps the last coordinate
block and the last block of each kind, and those belong together only when the block comes
after the coordinates. ``read`` checks that order in the text, with the headings cclib's parser
triggers on, and a kind whose last block comes before the last geometry is reported and
refused, never paired. cclib's last geometry must also be the last coordinate block printed, to
its printed digits: in a Gaussian opt+freq log cclib keeps step 1's last point while step 2's
blocks follow step 2's own coordinates. An output that did not terminate normally (for
Gaussian, one "Normal termination" per job step and no "Error termination"), or an optimization
that did not converge, is refused; any other program cclib knows is refused. An output of a
major version other than ORCA 6 or Gaussian 16 is read, and carries a warning and
``untested_version`` in the record.

Gaussian. Offered: ``mulliken``, ``hirshfeld`` and ``cm5`` (G16's combined section),
``natural`` (Gaussian's built-in NBO 3.1 only), and the ESP fits ``mk`` and ``chelpg``; never
the hydrogen-summed sets or ``apt``. cclib reads an ESP fit only from a log printed at ``#P``,
so the fits are read here from the text, the ``ESP charges:`` rows: the scheme is named by the
radii line Gaussian prints before the fit and must be one the route's ``Pop=`` asks for, and
where cclib did read the fit the two must agree. Refused, each with its reason: CHELP,
Hu-Lu-Yang and MK-UFF fits (no test output), a fit with radii read from the input
(``ReadRadii``), and a dipole-constrained or point-dipole fit.

A ``.mfj`` is not a structure with charges to choose: ``from_mfj`` reads it through
``mobcal.io.ion.from_mfj``, the 2012 layout or MobCal-MPI's nine columns, its charge column,
charge mode and label as read, and only checks its elements against the tables, as below.

An ``.xyz`` is read here, without cclib: a count, a comment line, then ``symbol x y z`` per
atom with an optional fifth column, the charges (``column``). One frame only. One in Tinker's
layout is read by ``mobcal.io.tinker``: its atom types become the ion file's ``mmff94_types``,
Tinker's own numbers kept in the record as ``tinker_types``, and the charges of the ``.key`` of
the same name beside it, if there is one, are the choice ``key``. The parameters an exp-6 run
needs are looked up from the types when it is staged (``mobcal.io.exp6``), not here.

Charges. There is no default: ``convert`` refuses ``charges=None`` and names what the file
holds. ``uniform`` writes Q/N on every atom as explicit values in ``calc`` mode, never in
``equal`` mode, because the two 2012 programs disagree on ``equal``: ``mobcal_He.f`` gives
every atom 1/N whatever the ion's charge, ``mobcal_N2.f`` divides the sum of the charge column
(``fcoord``, label 2011 in each). The net charge Q is the one the output was computed at, or
the one given (when both, they must agree); an ``.xyz`` carries none. Named charges must sum
to Q within ``TOLERANCE`` and are written as read, never rescaled.

Elements. Each atom's key is its element's key in the shipped default table of every gas asked
for (``mobcal.parameters``), and an element a table lacks is refused, naming the gas: helium's
has no phosphorus. Nothing here adds a row. For the exp-6 potential, whose parameters go by
MMFF94 type and not by element, the elements are those of the MMFF94 tables (``MMFF94`` among
the ``gases``; ``mobcal.mmff94.elements``), chlorine, bromine and iodine among them. The record
then names the element tables when both hold every atom, and carries no ``elements`` otherwise.

    from mobcal.io import structure
    s = structure.read("choline_sp.out")
    structure.write(structure.convert(s, "chelpg"), "choline_sp_chelpg.ion.json")
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import warnings
from dataclasses import dataclass
from pathlib import Path

from mobcal import __version__, mmff94, parameters
from mobcal.io import ion, tinker
from mobcal.io.mfj import FIELD_WIDTH, MAX_ATOMS, Mfj, MfjError

# |sum of the named charges - Q|, in e. ORCA's Hirshfeld charges, integrated on a grid, sum to
# Q + 2.2e-4 for the 21-atom choline cation; Mulliken, Loewdin and CHELPG to Q at the printed
# digits. The ion file's tolerance is the same number, held in one place.
TOLERANCE = ion.TOLERANCE
UNIFORM = "uniform"
COLUMN = "column"  # an .xyz file's fifth column
KEY = "key"  # the .key beside a Tinker .xyz
GASES = ("he", "n2")
MMFF94 = "mmff94"  # among the gases: check the elements in the MMFF94 tables instead

# The major version each program's outputs are tested on; another imports with a warning.
TESTED = {"ORCA": "6", "Gaussian": "16"}

# The heading of each block cclib keys, as cclib's ORCA parser matches it (a line prefix).
ORCA_HEADINGS = {
    "mulliken": "MULLIKEN ATOMIC CHARGES",
    "lowdin": "LOEWDIN ATOMIC CHARGES",
    "chelpg": "CHELPG Charges",
    "hirshfeld": "HIRSHFELD ANALYSIS",
}
ORCA_COORDINATES = "CARTESIAN COORDINATES (ANGSTROEM)"

# Gaussian: the blocks offered from cclib, by the line prefixes its parser triggers on, and
# no others (not the *_sum sets, not apt). The ESP fits are read from the text here (see
# _gaussian_esp), because cclib reads them only from a log printed at #P.
GAUSSIAN_HEADINGS = {
    "mulliken": (" Mulliken charges:", " Mulliken atomic charges:",
                 " Mulliken charges and spin densities:"),
    "hirshfeld": " Hirshfeld charges, spin densities, dipoles, and CM5 charges",
    "cm5": " Hirshfeld charges, spin densities, dipoles, and CM5 charges",
    "natural": " Summary of Natural Population Analysis:",
}
GAUSSIAN_COORDINATES = ("Standard orientation:", "Input orientation:", "Z-Matrix orientation:")
GAUSSIAN_ESP = " ESP charges:"
GAUSSIAN_NBO = "Gaussian NBO Version 3.1"
# The ESP schemes, by the radii line Gaussian prints before the fit and by the Pop= option
# that asks for it. mk and chelpg are offered; the rest are recognized and refused.
ESP_RADII = {"Merz-Kollman": "mk", "Breneman": "chelpg", "Francl": "chelp",
             "Hu-Lu-Yang": "hly", "UFF": "mkuff"}
ESP_POP = {"mk": "mk", "merzkollman": "mk", "esp": "mk", "chelpg": "chelpg", "chelp": "chelp",
           "hly": "hly", "hlygat": "hly", "mkuff": "mkuff"}
ESP_UNTESTED = {"chelp": "CHELP", "hly": "Hu-Lu-Yang", "mkuff": "Merz-Kollman with UFF radii"}

_SYMBOL = re.compile(r"[A-Za-z]{1,2}")
_LABEL_UNSAFE = re.compile(r"[^\x21-\x7e]")
_ESP_ROW = re.compile(r"^\s+(\d+)\s+([A-Z][a-z]?)\s+(-?\d+\.\d+)\s*$")
_POP = re.compile(r"\bpop(?:ulation)?\s*=\s*(\([^)]*\)|[\w-]+)", re.I)


class StructureError(ValueError):
    """A file or a choice the import refuses, with the reason."""


@dataclass(frozen=True)
class Structure:
    path: Path
    sha256: str  # of the file's bytes
    program: str  # ORCA | Gaussian | xyz | Tinker
    version: str | None  # the program's, as the output prints it
    reader: str  # cclib and its version, or mobcal's own
    symbols: tuple[str, ...]
    coordinates: tuple[tuple[float, float, float], ...]  # ångström, the last geometry
    charges: dict[str, tuple[float, ...]]  # each block that belongs to that geometry, by key
    unpaired: dict[str, str]  # each block printed but refused: key -> why
    net_charge: int | None  # the charge the output was computed at; None for an .xyz
    details: dict  # what else the record carries: route keywords, input file name, comment
    warnings: tuple[str, ...] = ()  # what the import takes but the user should hear about
    mmff94_types: tuple[int, ...] | None = None  # from a Tinker .xyz

    @property
    def choices(self) -> tuple[str, ...]:
        """What ``convert`` takes for ``charges``: the blocks that belong, then ``uniform``."""
        return (*self.charges, UNIFORM)

    def offer(self) -> str:
        """The choices in words, for a refusal."""
        named = ", ".join(self.charges) if self.charges else "no charges of its own"
        skipped = "".join(f"; {k} is printed but refused: {why}" for k, why in
                          self.unpaired.items())
        return (f"{self.path.name} holds {named}{skipped}; or {UNIFORM} (Q/N on every atom, "
                "from the net charge)")


@dataclass(frozen=True)
class Imported:
    ion: ion.Ion
    gases: tuple[str, ...]  # whose default tables the elements were checked in, or MMFF94

    @property
    def record(self) -> dict:
        """The provenance record, the ion file's ``import`` block."""
        return self.ion.import_record

    @property
    def mfj(self) -> Mfj:
        """The ``.mfj`` a run on the first gas's default table reads (the shipped tables agree
        on every key, so it is the same for each gas checked)."""
        gas = self.gases[0] if self.gases[0] in GASES else GASES[0]
        return self.ion.mfj(parameters.shipped(gas))


def read(path: Path | str) -> Structure:
    """The last geometry of an ORCA output or an ``.xyz`` and the charge blocks that belong to
    it. Raises StructureError for anything the import does not take."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as e:
        raise StructureError(f"{path}: cannot read: {e.strerror or e}") from None
    sha = hashlib.sha256(data).hexdigest()
    if path.suffix.lower() == ".xyz":
        return _read_xyz(path, sha, data)
    return _read_output(path, sha, data)


def _read_xyz(path: Path, sha: str, data: bytes) -> Structure:
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        raise StructureError(f"{path}: not a text file") from None
    if tinker.detect("\n".join(lines)):
        return _read_tinker(path, sha, "\n".join(lines))
    first = lines[0].split() if lines else []
    try:
        n = int(first[0])
    except (IndexError, ValueError):
        raise StructureError(f"{path}: line 1 is not an atom count") from None
    if not 1 <= n <= MAX_ATOMS:
        raise StructureError(f"{path}: {n} atoms; the program holds 1 to {MAX_ATOMS}")
    body = lines[2:2 + n]
    if len(body) < n:
        raise StructureError(f"{path}: ends after {len(body)} of {n} atoms")
    if any(line.strip() for line in lines[2 + n:]):
        raise StructureError(f"{path}: more lines follow the {n} atoms; one file is one "
                             "geometry (a multi-frame .xyz is several runs)")
    symbols, coordinates, charges = [], [], []
    for i, line in enumerate(body, 3):
        t = line.split()
        if len(t) not in (4, 5):
            raise StructureError(f"{path}: line {i}: {len(t)} fields; an atom line is symbol "
                                 "x y z and optionally a charge")
        if not _SYMBOL.fullmatch(t[0]):
            raise StructureError(f"{path}: line {i}: {t[0]!r} is not an element symbol")
        try:
            values = [float(v) for v in t[1:]]
        except ValueError:
            raise StructureError(f"{path}: line {i}: not a number among {t[1:]}") from None
        if not all(math.isfinite(v) for v in values):
            raise StructureError(f"{path}: line {i}: not a finite number among {t[1:]}")
        symbols.append(t[0].capitalize())
        coordinates.append(tuple(values[:3]))
        charges.append(values[3] if len(values) == 4 else None)
    have = [q is not None for q in charges]
    if any(have) and not all(have):
        raise StructureError(f"{path}: {sum(have)} of {n} atoms carry a charge column; all or "
                             "none must")
    return Structure(path, sha, "xyz", None, f"mobcal {__version__}", tuple(symbols),
                     tuple(coordinates), {COLUMN: tuple(charges)} if all(have) else {}, {},
                     None, {"comment": lines[1].strip() if len(lines) > 1 else ""})


def _read_tinker(path: Path, sha: str, text: str) -> Structure:
    """A Tinker ``.xyz`` and, when it is there, the ``.key`` of the same name."""
    try:
        t = tinker.read(text)
    except tinker.TinkerError as e:
        raise StructureError(f"{path}: {e}") from None
    n = len(t.symbols)
    if n > MAX_ATOMS:
        raise StructureError(f"{path}: {n} atoms; the program holds 1 to {MAX_ATOMS}")
    details = {"comment": t.title, "tinker_types": list(t.tinker_types)}
    charges = {}
    key = path.with_suffix(".key")
    if key.is_file():
        try:
            data = key.read_bytes()
            charges[KEY] = tinker.read_key(data.decode("utf-8"), n)
        except OSError as e:
            raise StructureError(f"{key}: cannot read: {e.strerror or e}") from None
        except UnicodeDecodeError:
            raise StructureError(f"{key}: not a text file") from None
        except tinker.TinkerError as e:
            raise StructureError(f"{key}: {e}") from None
        details |= {"key_path": str(key.resolve()),
                    "key_sha256": hashlib.sha256(data).hexdigest()}
    return Structure(path, sha, "Tinker", None, f"mobcal {__version__}", t.symbols,
                     t.coordinates, charges, {}, None, details, mmff94_types=t.mmff94_types)


def _cclib():
    with warnings.catch_warnings():
        # cclib 1.9rc1's method/volume.py has an invalid escape in a docstring, reported once
        # when the module is first compiled.
        warnings.simplefilter("ignore", SyntaxWarning)
        import cclib
        import cclib.parser.utils
    return cclib


def _read_output(path: Path, sha: str, data: bytes) -> Structure:
    cclib = _cclib()
    logger = logging.getLogger("cclib")  # ccopen warns there of a file it cannot place
    level = logger.level
    logger.setLevel(logging.CRITICAL)
    try:
        log = cclib.io.ccopen(str(path), quiet=True, loglevel=logging.CRITICAL)
    except Exception as e:
        raise StructureError(f"{path}: cannot open: {e}") from None
    finally:
        logger.setLevel(level)
    name = type(log).__name__ if log is not None else None
    if name not in TESTED:
        if log is not None:
            log.inputfile.close()
        raise StructureError(f"{path}: " + (f"a {name} output" if name else
                                            "not an output of a program cclib recognizes, "
                                            "nor an .xyz")
                             + "; ORCA outputs, Gaussian outputs, and .xyz files are supported")
    reader = f"cclib {cclib.__version__}"
    try:
        out = log.parse()
    except Exception as e:
        raise StructureError(f"{path}: {reader} could not read this {name} output "
                             f"({type(e).__name__}: {e})") from None
    finally:
        log.inputfile.close()
    lines = data.decode("utf-8", errors="replace").splitlines()

    meta = out.metadata
    if name == "ORCA":
        version = meta.get("package_version")
        if not meta.get("success"):
            raise StructureError(f"{path}: ORCA did not terminate normally; the last geometry "
                                 "and charges may be from an unfinished step")
    else:
        version = _gaussian_version(meta.get("package_version"))
        _gaussian_terminated(path, lines)
    if hasattr(out, "geovalues") and not getattr(out, "optdone", False):
        raise StructureError(f"{path}: the optimization did not converge; the last geometry "
                             "is not a stationary point")
    if not hasattr(out, "atomcoords") or not hasattr(out, "atomnos"):
        raise StructureError(f"{path}: {reader} found no geometry")
    n = int(out.natom)
    if not 1 <= n <= MAX_ATOMS:
        raise StructureError(f"{path}: {n} atoms; the program holds 1 to {MAX_ATOMS}")
    table = cclib.parser.utils.PeriodicTable()
    symbols = tuple(table.element[int(z)] for z in out.atomnos)
    coordinates = tuple(tuple(float(v) for v in xyz) for xyz in out.atomcoords[-1])

    # Where each block is printed, by the headings cclib's parser triggers on.
    headings = ORCA_HEADINGS if name == "ORCA" else GAUSSIAN_HEADINGS
    last_geometry, last_block, nbo = -1, {}, -1
    for i, line in enumerate(lines):
        if (line.startswith(ORCA_COORDINATES) if name == "ORCA"
                else line.strip() in GAUSSIAN_COORDINATES):
            last_geometry = i
        elif GAUSSIAN_NBO in line and name == "Gaussian":
            nbo = i
        for key, heading in headings.items():
            if line.startswith(heading):
                last_block[key] = i
    if last_geometry < 0:
        raise StructureError(f"{path}: no coordinate block")
    _check_coordinates(path, lines, name, out.atomcoords[-1])

    charges, unpaired = {}, {}
    found = getattr(out, "atomcharges", {})
    for key, values in found.items():
        if key not in headings:
            if name == "ORCA":
                unpaired[key] = "the import cannot place its block in the file"
            continue
        if last_block.get(key, -1) < 0:
            unpaired[key] = "the import cannot place its block in the file"
        elif last_block[key] < last_geometry:
            unpaired[key] = ("its last block is printed before the last geometry, so it "
                             "belongs to an earlier one")
        elif len(values) != n:
            unpaired[key] = f"it has {len(values)} values for {n} atoms"
        elif key == "natural" and not last_geometry < nbo < last_block[key]:
            unpaired[key] = ("it is not from the NBO 3.1 built into Gaussian, the only NBO "
                             "program the import is tested on")
        else:
            charges[key] = tuple(float(q) for q in values)
    if name == "Gaussian":
        route = _gaussian_route(lines)
        _gaussian_esp(lines, route, symbols, last_geometry, found, charges, unpaired)
        details = {"route": route} if route else {}
    else:
        details = {k: meta[k] for k in ("keywords", "input_file_name") if k in meta}
    tested = version is not None and version.split(".")[0].split()[0] == TESTED[name]
    details["untested_version"] = not tested
    warned = () if tested else (
        f"{path.name} is from {name} {version or '(no version printed)'}; the import is tested "
        f"on {name} {TESTED[name]} outputs, so check the charges it writes against the output",)
    return Structure(path, sha, name, version, reader, symbols, coordinates, charges, unpaired,
                     int(out.charge), details, warned)


def _gaussian_version(package_version: str | None) -> str | None:
    """cclib's ``2016+B.01`` as Gaussian names it, ``16 Rev. B.01``."""
    if not package_version or "+" not in package_version:
        return package_version
    year, revision = package_version.split("+", 1)
    return f"{year[2:]} Rev. {revision}"


def _gaussian_terminated(path: Path, lines: list[str]) -> None:
    """One "Normal termination" for each job step and no "Error termination". cclib's success
    flag is set by any normal termination, so a two-step job cut off in step 2 reads as one."""
    if any(line.startswith(" Error termination") for line in lines):
        raise StructureError(f"{path}: Gaussian stopped with an error termination; the last "
                             "geometry and charges may be from an unfinished step")
    steps = 1 + sum(line.startswith(" Link1:  Proceeding to internal job step") for line in lines)
    normal = sum(line.startswith(" Normal termination of Gaussian") for line in lines)
    if normal < steps:
        raise StructureError(f"{path}: {normal} of {steps} job step"
                             f"{'s' if steps > 1 else ''} terminated normally; the last "
                             "geometry and charges may be from an unfinished step")


def _gaussian_route(lines: list[str]) -> str:
    """The route of the job as given: the first ``#`` section, its lines joined."""
    for i, line in enumerate(lines):
        if line.startswith(" #"):
            parts = []
            for s in lines[i:]:
                if s.startswith(" ---"):
                    break
                parts.append(s[1:])
            return "".join(parts).strip()
    return ""


def _check_coordinates(path: Path, lines: list[str], name: str, xyz) -> None:
    """cclib's last geometry must be the last coordinate block printed, to its printed digits:
    in a Gaussian two-step job cclib keeps step 1's last point, and step 2's blocks belong to
    the geometry step 2 printed."""
    if name == "ORCA":
        starts = [i for i, s in enumerate(lines) if s.startswith(ORCA_COORDINATES)]
        first, end, fields = 2, (lambda s: not s.strip()), slice(1, 4)
    else:
        kind = ("Standard orientation:",) if any(
            s.strip() == "Standard orientation:" for s in lines) else GAUSSIAN_COORDINATES
        starts = [i for i, s in enumerate(lines) if s.strip() in kind]
        first, end, fields = 5, (lambda s: s.startswith(" ---")), slice(3, 6)
    rows = []
    for s in lines[starts[-1] + first:]:
        if end(s):
            break
        t = s.split()
        if name == "Gaussian" and t[1] == "-1":  # a dummy atom, which cclib leaves out
            continue
        rows.append(t[fields])
    if len(rows) != len(xyz) or any(
            abs(float(p) - float(v)) > 0.5 * 10.0 ** -len(p.partition(".")[2]) + 1e-12
            for printed, value in zip(rows, xyz, strict=True)
            for p, v in zip(printed, value, strict=True)):
        raise StructureError(f"{path}: the last geometry the reader keeps is not the last "
                             "geometry printed, so the charges after it cannot be paired")


def _gaussian_esp(lines: list[str], route: str, symbols: tuple[str, ...], last_geometry: int,
                  found: dict, charges: dict, unpaired: dict) -> None:
    """The ESP fits, read from the text: the last block of each scheme that follows the last
    geometry, the scheme named from the radii line printed before the block and checked against
    the route's Pop= options. ReadRadii, a dipole-constrained fit and the schemes without a
    test file are refused; where cclib read the same fit (a log printed at #P), they agree."""
    asked = {ESP_POP[o] for m in _POP.finditer(route)
             for o in re.split(r"[,()\s]+", m[1].lower()) if o in ESP_POP}
    read_radii = "readradii" in route.lower().replace(" ", "")
    last, scheme, replaced, dipole = {}, None, False, False
    for i, line in enumerate(lines):
        if line.startswith(" Read replacement radii"):
            replaced = True
        elif line.rstrip().endswith("radii used.") or (
                scheme is None and "Potential Derived Charges using" in line):
            scheme = next((k for r, k in ESP_RADII.items() if r in line), scheme)
        elif "dipole moment will be constrained" in line or "and point dipoles" in line:
            dipole = True
        elif line.rstrip() == GAUSSIAN_ESP or (line.startswith(GAUSSIAN_ESP[:-1])
                                                and "Point Dipoles" in line):
            key = scheme or (next(iter(asked)) if len(asked) == 1 else "esp")
            last[key] = (i, scheme, replaced or read_radii, dipole, line.rstrip() == GAUSSIAN_ESP)
            scheme, replaced, dipole = None, False, False
    for key, (i, scheme, replaced, dipole, plain) in last.items():
        q, why = [], None
        for s in lines[i + 2:i + 2 + len(symbols)]:
            m = _ESP_ROW.match(s)
            if not m:
                break
            q.append((m[2], float(m[3])))
        if i < last_geometry:
            why = ("its last block is printed before the last geometry, so it belongs to an "
                   "earlier one")
        elif replaced:
            why = "the fit used radii read from the input (ReadRadii), which the import refuses"
        elif dipole or not plain:
            why = ("the fit constrains the dipole moment or fits point dipoles, which the import "
                   "refuses")
        elif scheme is None:
            why = "no radii line before the block names the ESP scheme"
        elif scheme not in asked:
            why = (f"the radii line names {scheme}, and the route asks for "
                   f"{', '.join(sorted(asked)) or 'no ESP fit'}")
        elif scheme in ESP_UNTESTED:
            why = f"{ESP_UNTESTED[scheme]} fits are not among the outputs the import is tested on"
        elif len(q) != len(symbols) or [s for s, _ in q] != list(symbols):
            why = (f"the import read {len(q)} rows for {len(symbols)} atoms in the order of the "
                   "geometry")
        else:
            theirs = found.get({"mk": "esp", "chelpg": "chelpg"}[scheme])
            ours = tuple(v for _, v in q)
            if theirs is not None and (len(theirs) != len(ours) or max(
                    abs(a - b) for a, b in zip(theirs, ours, strict=True)) > 5e-7):
                why = "cclib reads other values for the same fit"
            else:
                charges[key] = ours
        if why:
            unpaired[key] = why


def element_keys(symbols: tuple[str, ...] | list[str],
                 gases: tuple[str, ...] = GASES) -> dict[str, int]:
    """Each distinct element's key in the default table of every gas named. Refuses an element
    a table lacks, naming the gas."""
    tables = {g: parameters.shipped(g) for g in gases}
    keys = {}
    for sym in dict.fromkeys(symbols):
        found = {g: next((e.key for e in t.elements if e.symbol == sym), None)
                 for g, t in tables.items()}
        missing = [g for g, k in found.items() if k is None]
        if missing:
            g = missing[0]
            have = ", ".join(e.symbol for e in tables[g].elements)
            others = [h for h in GASES if h not in missing and
                      any(e.symbol == sym for e in parameters.shipped(h).elements)]
            raise StructureError(
                f"{sym} ({symbols.count(sym)} atom{'s' if symbols.count(sym) != 1 else ''}) is "
                f"not in the {parameters.GAS[g]} element table, which holds {have}"
                + (f"; the {', '.join(parameters.GAS[h] for h in others)} table has it, and "
                   f"an import for that gas alone would take it" if others else "")
                + ("; the exp-6 methods take it by its MMFF94 type, and `ccs-ion import "
                   "--mmff94` checks for one" if sym in mmff94.elements() else ""))
        distinct = set(found.values())
        if len(distinct) != 1:  # the shipped tables agree on every key; a guard, not a case
            raise StructureError(f"{sym} has different keys in the tables: {found}")
        keys[sym] = distinct.pop()
    return keys


def _table_keys(symbols: list[str] | tuple[str, ...], gases: tuple[str, ...]) \
        -> tuple[dict[str, int] | None, tuple[str, ...]]:
    """The elements' keys and the gases whose tables gave them. Under ``MMFF94`` an element is
    checked against those tables, and the keys are the element tables' when both hold every
    element, else None."""
    if MMFF94 not in gases:
        return element_keys(symbols, gases), gases
    have = mmff94.elements()
    missing = [s for s in dict.fromkeys(symbols) if s not in have]
    if missing:
        s = missing[0]
        raise StructureError(f"{s} ({symbols.count(s)} atom{'s' if symbols.count(s) != 1 else ''}"
                             f") has no type in the MMFF94 tables, which hold {', '.join(have)}")
    try:
        return element_keys(symbols, GASES), GASES
    except StructureError:
        return None, GASES


def convert(structure: Structure, charges: str | None, net_charge: int | None = None,
            gases: tuple[str, ...] = GASES, label: str | None = None) -> Imported:
    """The ion file for one choice of charges, with its provenance record."""
    s = structure
    if charges is None:
        raise StructureError(f"choose the charges: {s.offer()}")
    if s.net_charge is not None and net_charge is not None and net_charge != s.net_charge:
        raise StructureError(f"{s.path.name} was computed at charge {s.net_charge:+d}, and the "
                             f"net charge given is {net_charge:+d}")
    q_net = s.net_charge if s.net_charge is not None else net_charge
    if q_net is None:
        raise StructureError(f"{s.path.name} does not carry the net charge of the ion; give it")
    n = len(s.symbols)
    if charges == UNIFORM:
        q = (q_net / n,) * n
    elif charges in s.charges:
        q = s.charges[charges]
    elif charges in s.unpaired:
        raise StructureError(f"{s.path.name}: {charges} is refused: {s.unpaired[charges]}")
    else:
        raise StructureError(f"no {charges!r} charges: {s.offer()}")
    total = math.fsum(q)
    if abs(total - q_net) > TOLERANCE:
        raise StructureError(f"{s.path.name}: the {charges} charges sum to {total:+.6f}, "
                             f"{total - q_net:+.2e} e from the net charge {q_net:+d}; the "
                             f"import allows {TOLERANCE:g} e")
    keys, of = _table_keys(s.symbols, gases)
    if label is None:
        label = _LABEL_UNSAFE.sub("_", f"{s.path.stem}_{charges}")[:FIELD_WIDTH]
    q_from = "output" if s.net_charge is not None else "given"
    if charges == UNIFORM:
        source = f"uniform: {q_net:+d}/{n} e on every atom, the net charge {q_from}"
    elif charges == COLUMN:
        source = f"column 5 of {s.path.name}"
    elif charges == KEY:
        source = f"{s.path.with_suffix('.key').name}, beside {s.path.name}"
    else:
        source = (f"{charges} charges from {s.path.name} ("
                  + " ".join(p for p in (s.program, s.version) if p) + ")")
    record = {
        "source": {"path": str(s.path.resolve()), "sha256": s.sha256, "program": s.program,
                   "version": s.version, "reader": s.reader, **s.details},
        "charges": {"choice": charges, "net_charge": q_net, "net_charge_from": q_from,
                    "sum": total, "difference": total - q_net, "tolerance": TOLERANCE,
                    "available": list(s.charges), "refused": dict(s.unpaired)},
    }
    if keys is not None:
        record["elements"] = {"keys": keys, "tables": {
            parameters.GAS[g]: {"name": t.name, "sha256": t.sha256}
            for g, t in ((g, parameters.shipped(g)) for g in of)}}
    columns, per_atom = {"charges": {"unit": "e", "source": source}}, {}
    if s.mmff94_types is not None:
        columns["mmff94_types"] = {
            "unit": ion.COLUMNS["mmff94_types"],
            "source": f"the Tinker atom types of {s.path.name}, each as its MMFF94 type in "
                      f"{mmff94.MASS} of {mmff94.RELEASE}"}
        per_atom["mmff94_types"] = s.mmff94_types
    made = ion.Ion(label, q_net, "angstrom", 1.0, "calc", s.symbols,
                   (ion.Conformer(s.coordinates, tuple(q)),), ion.written_by(),
                   columns, per_atom, import_record=record, written=ion.now())
    return Imported(made, tuple(gases))


def from_mfj(path: Path | str, gases: tuple[str, ...] = GASES) -> Imported:
    """The ion file of a ``.mfj``, the 2012 layout or MobCal-MPI's nine columns
    (``mobcal.io.ion.from_mfj``): its charges as read, its charge mode and label kept, so there
    is no choice to make. Every element must be in the default table of each gas named, or in
    the MMFF94 tables under ``MMFF94``."""
    path = Path(path)
    try:
        made = ion.from_mfj(path)
    except OSError as e:
        raise StructureError(f"{path}: cannot read: {e.strerror or e}") from None
    except (ion.IonError, MfjError) as e:
        raise StructureError(f"{path}: {e}") from None
    # the first conformer's atoms, counted, then any element only a later conformer holds
    _table_keys([*made.symbols, *(s for c in made.conformers for s in c.symbols or ()
                                  if s not in made.symbols)], gases)
    return Imported(made, tuple(gases))


def default_name(source: Path | str, charges: str | None) -> Path:
    """Where ``ccs-ion import`` writes by default: ``SOURCE-STEM_CHARGES.ion.json``, or
    ``SOURCE-STEM.ion.json`` for a ``.mfj``, whose charges are not chosen."""
    stem = Path(source).stem
    return Path(f"{stem}_{charges}{ion.SUFFIX}" if charges else f"{stem}{ion.SUFFIX}")


def write(imported: Imported, out: Path | str, overwrite: bool = False) -> Path:
    """Write the ion file; refuses a name not ending in ``.ion.json``, and to replace a file
    unless told to."""
    out = Path(out)
    if not out.name.endswith(ion.SUFFIX):
        raise StructureError(f"{out}: an import writes an ion file, named X{ion.SUFFIX}; "
                             "ccs-ion export writes a .mfj from it")
    if out.exists() and not overwrite:
        raise StructureError(f"{out} exists; not replacing it")
    try:
        if ion.Ion.parse(imported.ion.text()) != imported.ion:  # the writer's promise
            raise StructureError(f"{out}: the file would not read back as written")
    except ion.IonError as e:
        raise StructureError(f"{out}: {e}") from None
    return imported.ion.write(out, overwrite=True)
