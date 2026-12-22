"""MMFF94 atom types from a SMILES of the ion, assigned by RDKit.

``assign`` gives an ion file its ``mmff94_types`` column. RDKit types the molecule the SMILES
describes, hydrogens added, and each type goes to the atom of the geometry in the same place.
The geometry says only which atoms are bonded; every bond order and formal charge is the
SMILES's. Types are never perceived from a geometry alone: RDKit's own perception raises no error
on a chemically wrong structure (the charge on a methoxy O and a benzene ring broken up, for
colchicine protonated at its tropolone carbonyl), and so gives wrong types silently.

The SMILES must be of the ion as charged. Refused, with what differs: a formal charge other than
the ion's ``molecular_charge``, other elements or numbers of atoms, and another connectivity,
hydrogens included, so a SMILES of another isomer, of the neutral molecule or of another
protonation site is not taken. Every conformer must have the same bonds. Stereochemistry is not
compared, since no MMFF94 type depends on it. A metal ion (``METALS``) must stand free in the
SMILES, as in ``[Na+].C1COCCO1``, and is left unbonded in the geometry whatever is near it.

**Types the geometry cannot place.** The two dimethylamino N of methylene blue have the same
bonds, and the SMILES draws one as an amine (type 40) and the other as an iminium (54). Which atom
gets which is then the matching's first answer. ``Typed.interchangeable`` lists such atoms, and
the command says so.

RDKit is optional for a Python install (``mobcal[mmff94]``) and is in the installers. It is
imported here only, inside ``_rdkit``, so that nothing else loads it.

    from mobcal.io import ion, smiles
    t = smiles.assign(ion.Ion.read("choline.ion.json"), "C[N+](C)(C)CCO")
    t.ion.write("choline_mmff94.ion.json")
"""

from __future__ import annotations

import dataclasses
from collections import Counter, defaultdict
from dataclasses import dataclass

from mobcal import mmff94
from mobcal.io import exp6, ion
from mobcal.io.ion import Ion, IonError

METALS = ("Li", "Na", "Mg", "K", "Ca", "Fe", "Cu", "Zn")  # typed by MMFF94 as free cations only
BOHR = 0.52917706  # Å, the programs' own constant
MISSING = ("assigning MMFF94 types needs RDKit, which this Python environment does not have; `pip "
           "install rdkit` adds it, as the optional extra mobcal[mmff94] does, and the installed "
           "MOBCAL carries it")


@dataclass(frozen=True)
class Typed:
    ion: Ion  # with mmff94_types
    program: str  # RDKit and its version
    smiles: str  # as given
    interchangeable: tuple[tuple[int, ...], ...]  # atoms, from 1, whose types could be exchanged

    def table(self) -> str:
        """One line per atom: its number, element, MMFF94 type and the type's symbol."""
        known = mmff94.types()
        return "\n".join(f"{k:>6}  {s:<2}  {t:>2}  {known[t].symbol}" for k, (s, t) in enumerate(
            zip(self.ion.symbols, self.ion.per_atom[exp6.TYPES], strict=True), 1))


def _rdkit():
    try:
        import rdkit
        from rdkit import Chem, rdBase
        from rdkit.Chem import rdDetermineBonds, rdForceFieldHelpers
    except ImportError as e:
        if e.name == "rdkit":
            raise IonError(MISSING) from None
        raise IonError(f"RDKit is here and does not load: {e}") from e
    return rdkit.__version__, Chem, rdBase, rdDetermineBonds, rdForceFieldHelpers


def _formula(symbols) -> str:
    n = Counter(symbols)
    first = [s for s in ("C", "H") if s in n]
    return " ".join(f"{s}{n[s]}" for s in (*first, *sorted(set(n) - set(first))))


def _skeleton(Chem, symbols, bonds):
    """A molecule of bare atoms and single bonds: what a geometry says of one."""
    m = Chem.RWMol()
    for s in symbols:
        a = Chem.Atom(s)
        a.SetNoImplicit(True)
        m.AddAtom(a)
    for i, j in bonds:
        m.AddBond(i, j, Chem.BondType.SINGLE)
    m.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(m)
    return m.GetMol()


def _molecule(Chem, smiles: str):
    m = Chem.MolFromSmiles(smiles) if smiles.strip() else None
    if m is None:
        raise IonError(f"RDKit cannot read the SMILES {smiles!r}")
    m = Chem.AddHs(m)
    for a in m.GetAtoms():
        if a.GetSymbol() in METALS and a.GetDegree():
            raise IonError(f"the SMILES bonds {a.GetSymbol()} to another atom; MMFF94 has types "
                           f"for it as a free cation only, as in [{a.GetSymbol()}+].O")
    return m


def _bonds(Chem, rdDetermineBonds, i: Ion, k: int) -> frozenset[tuple[int, int]]:
    """The bonded atoms of conformer ``k``, by distance; a metal ion has none."""
    scale = i.correction_factor * (BOHR if i.units == "bohr" else 1.0)
    keep = [n for n, s in enumerate(i.symbols) if s not in METALS]
    if len(keep) < 2:
        return frozenset()
    xyz = i.conformers[k].geometry
    m = Chem.MolFromXYZBlock(f"{len(keep)}\n\n" + "".join(
        f"{i.symbols[n]} " + " ".join(f"{v * scale:.10f}" for v in xyz[n]) + "\n" for n in keep))
    rdDetermineBonds.DetermineConnectivity(m)
    return frozenset(tuple(sorted((keep[b.GetBeginAtomIdx()], keep[b.GetEndAtomIdx()])))
                     for b in m.GetBonds())  # sorted, so that two conformers compare


def assign(i: Ion, smiles: str) -> Typed:
    """The ion with the MMFF94 type of every atom, from a SMILES of it. Raises IonError."""
    version, Chem, rdBase, rdDetermineBonds, rdForceFieldHelpers = _rdkit()
    given = [c for c in exp6.VDW if c in i.per_atom]
    if given:
        raise IonError(f"the ion carries {', '.join(given)}, which a calculation uses as given, so "
                       "types would change nothing")
    if exp6.TYPES in i.per_atom:
        raise IonError(f"the ion already carries {exp6.TYPES} "
                       f"({i.columns.get(exp6.TYPES, {}).get('source', 'no source')})")
    if any(c.symbols is not None for c in i.conformers):
        raise IonError("a conformer lists its atoms in its own order, so one column of types "
                       "cannot serve every conformer")
    if i.molecular_charge is None:
        raise IonError("the ion file does not say the net charge (molecular_charge), which the "
                       "SMILES must have")
    with rdBase.BlockLogs():
        m = _molecule(Chem, smiles)
        symbols = [a.GetSymbol() for a in m.GetAtoms()]
        if _formula(symbols) != _formula(i.symbols):
            raise IonError(f"the SMILES is {_formula(symbols)} with its hydrogens, and the ion is "
                           f"{_formula(i.symbols)}; the SMILES must be of the ion, any added or "
                           "removed proton included")
        z = Chem.GetFormalCharge(m)
        if z != i.molecular_charge:
            raise IonError(f"the SMILES has a charge of {z:+d}, and the ion "
                           f"{i.molecular_charge:+d}")
        bonds = _bonds(Chem, rdDetermineBonds, i, 0)
        for k in range(1, len(i.conformers)):
            differ = bonds ^ _bonds(Chem, rdDetermineBonds, i, k)
            if differ:
                a, b = min(differ)
                raise IonError(f"atoms {a + 1} and {b + 1} are bonded in one of conformers[0] and "
                               f"conformers[{k}] and not in the other, so one column of types "
                               "cannot serve both")
        want = [(b.GetBeginAtomIdx(), b.GetEndAtomIdx()) for b in m.GetBonds()]
        shape = _skeleton(Chem, i.symbols, bonds)
        match = (shape.GetSubstructMatch(_skeleton(Chem, symbols, want))
                 if len(want) == len(bonds) else ())
        if not match:
            raise IonError("the atoms are not bonded in the geometry as in the SMILES "
                           f"({len(bonds)} bonds against {len(want)}, by the distances between "
                           "atoms): it is of another isomer or protonation site, or two atoms are "
                           "too close or too far apart")
        props = rdForceFieldHelpers.MMFFGetMoleculeProperties(m)
        if props is None:
            raise IonError("RDKit has no MMFF94 type for some atom of the SMILES")
        types = [0] * i.atoms
        for n, atom in enumerate(match):
            types[atom] = props.GetMMFFAtomType(n)
        ranks = Chem.CanonicalRankAtoms(shape, breakTies=False, includeChirality=False)
    places = defaultdict(list)
    for n, rank in enumerate(ranks):
        places[rank].append(n)
    loose = tuple(tuple(n + 1 for n in atoms) for atoms in places.values()
                  if len({types[n] for n in atoms}) > 1)
    typed = dataclasses.replace(
        i, columns={**i.columns, exp6.TYPES: {
            "unit": ion.COLUMNS[exp6.TYPES],
            "source": f"assigned by RDKit {version} from the SMILES {smiles.strip()}"}},
        per_atom={**i.per_atom, exp6.TYPES: tuple(types)})
    exp6.lookup(typed)  # every type is in the tables, and is a type of its atom's element
    return Typed(typed, f"RDKit {version}", smiles.strip(), tuple(sorted(loose)))
