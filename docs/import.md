# Importing a structure and its charges

The programs read an ion from a `.mfj` file, which gives, for every atom, its x, y, and z
coordinates, the integer key of its element, and a partial charge. The methods with the 12-6
potential need nothing else from a structure: no atom types, no bonds, and no force-field labels.
The exp-6 methods, `2018-he` and `2018-n2`, need a mass and four MMFF94 parameters for each atom as
well ([below](#mmff94-types-and-parameters)). `ccs-ion import` writes an ion file, `X.ion.json` ([The ion file](ion-file.md)), from an ORCA output, a Gaussian output, or
an `.xyz` file, with the charges you name, or from a `.mfj`, with its own charges
([below](#a-mfj-as-the-source)). The ion file carries the record of where every number came
from. From an output or an `.xyz` file, the ion file has one conformer, coordinates in ångström,
the element of each atom, and charges in `calc` mode, i.e., one explicit charge on every atom,
which is the form the helium and nitrogen programs read the same way. The `.mfj` the program
reads is written from the ion file.

This page describes what the import reads, how the charges are chosen, and what it refuses. It
does not choose a level of theory or a charge scheme for you;
[Running the quantum chemistry for an import](qm.md) gives inputs for both programs, the
calculation behind the 2012 choline charges, and how much the choice of charges moves the cross
section.

## The command

In the window, an ORCA output, a Gaussian output, or an `.xyz` file added to the inputs is
imported by the rules on this page, and its row offers the charges the file holds
([The window](window.md#inputs)). From a terminal,

```
ccs-ion import choline_sp.out --charges chelpg
```

reads the ORCA output `choline_sp.out` and writes the ion file `choline_sp_chelpg.ion.json` in
the current directory:

```
wrote choline_sp_chelpg.ion.json: 21 atoms from choline_sp.out (ORCA 6.1.1), chelpg charges summing to +1.000000 (net charge +1), every element in the He and N2 tables
```

`-o NAME.ion.json` names the file instead. The import never replaces an existing file unless
given `--force`.

To run the imported ion, give the ion file to `mobcal run` like any other input, in helium
under the default method and in nitrogen under its nitrogen form:

```
mobcal run choline_sp_chelpg.ion.json
mobcal run choline_sp_chelpg.ion.json --method 2012-philox-n2
```

Each run writes the `.mfj` the program reads from the ion file and the element table of the run,
and keeps it in the run directory as `choline_sp_chelpg.mfj`
([Writing the `.mfj`](ion-file.md#writing-the-mfj)). For a `.mfj` beside the ion file, e.g., to
read in another program, `ccs-ion export` writes one, with the key each element has in the
element table of each gas (both by default, so the file runs in either):

```
ccs-ion export choline_sp_chelpg.ion.json
```

`ccs-ion export` takes `--gas he` or `n2` for the table of one gas, `--parameters` for another
table ([The element tables](parameters.md)), and `-o NAME.mfj` for another name, and it refuses
an element the table lacks. The `.mfj` it writes is a function of the ion file and the table
alone, so the same ion file gives the same bytes on every computer.

The installed program carries this ORCA output as `examples/choline_sp.out`, and a Gaussian 16
output on the same ion as `examples/choline_2012_mk.log`. They are two of six ORCA jobs and three
Gaussian jobs on the choline cation in `tests/data/qm/` of the source code, and
[their README](../tests/data/qm/README.md) gives the route of each job and which charge blocks it
prints.

## Choosing the charges

There is no default. The charge distribution enters every trajectory through the ion-induced
dipole potential, so the choice belongs to the person running the calculation, and the import
refuses until one is named. Without `--charges` it lists what the file holds:

```
error: choose the charges: choline_opt_chelpg.out holds mulliken, lowdin, chelpg; or uniform (Q/N on every atom, from the net charge)
```

The names are the ones the blocks of each program are read under:

| `--charges` | ORCA block | Gaussian block |
|---|---|---|
| `mulliken` | MULLIKEN ATOMIC CHARGES | Mulliken charges |
| `lowdin` | LOEWDIN ATOMIC CHARGES | |
| `hirshfeld` | HIRSHFELD ANALYSIS (`Hirshfeld` on the route) | the Q-H column of the Hirshfeld and CM5 block (`Pop=Hirshfeld`) |
| `cm5` | | the Q-CM5 column of the same block |
| `natural` | | Summary of Natural Population Analysis (`Pop=NBO`, the NBO 3.1 built into Gaussian) |
| `chelpg` | CHELPG Charges (`CHELPG` on the route) | ESP charges fitted with Breneman radii (`Pop=CHELPG`) |
| `mk` | | ESP charges fitted with Merz-Kollman radii (`Pop=MK`) |

Three more choices name no block: `column` is the fifth column of an `.xyz` file, `key` is the
`.key` file beside a Tinker `.xyz` file ([below](#a-tinker-xyz-file)), and `uniform` is Q/N on
every atom, from any of these sources.

Gaussian prints the hydrogen-summed form of each set as well, and atomic polar tensor charges
after a frequency calculation; the import offers neither, because neither is one charge per atom
of the kind the model takes. An ESP fit is named by the radii line Gaussian prints before it,
e.g., `Merz-Kollman atomic radii used.`, and the `Pop=` option of the route must ask for the
same fit.

The 2012 choline input carries a charge column labelled `Choline_631G++dp_pop` and nothing else
about where it came from. `--charges mk` on `choline_2012_mk.log`, a B3LYP/6-31++G(d,p) single
point at the 2012 coordinates, reproduces that column to within 0.005 e on every atom (root mean
square 0.002 e), whereas the CHELPG fit at the same geometry and level is 0.17 e away on one atom.
The 2012 column is therefore a Merz-Kollman fit
([The 2012 choline charges](qm.md#the-2012-choline-charges)).

The net charge Q is the charge the calculation was run at. `--net-charge Q` may be given as
well, and the import refuses when the two disagree. An `.xyz` file carries no net charge, so
`--net-charge` is required for one.

Named charges are written as the output prints them and are never rescaled. They must sum to Q
within 0.001 e, and the import refuses a block that does not, giving the sum. ORCA prints
Mulliken, Löwdin, and CHELPG charges that sum to Q at the printed digits, whereas it integrates
Hirshfeld charges on a grid, and for the 21-atom choline cation they sum to +1.0002. The
Hirshfeld and CM5 charges Gaussian prints for the same ion sum to +1.00002.

`uniform` writes Q/N as an explicit charge on every atom, in `calc` mode. The `.mfj` has a mode
for a uniform charge, `equal`, which the import never writes, because the helium and nitrogen
programs read it differently ([Charges](ion-file.md#charges)). An explicit charge on every line
means the same thing to both.

## Which geometry

The import takes the last geometry the output prints and, for each kind of charge, the last
block of that kind, and pairs them only when the block is printed after that geometry. ORCA
prints a block after the coordinates it was computed at. In an optimization, ORCA 6 prints the
Mulliken and Löwdin charges twice, at the starting geometry and after the final energy
evaluation at the stationary point, and with `CHELPG` on the route it prints the CHELPG charges
after every cycle as well; the last block of each kind follows the stationary point. A file with
two jobs (`$new_job`) is read the same way, so the geometry and charges of the second job are
the ones imported. A kind whose last block comes before the last geometry belongs to an earlier
one, and the import lists it as refused rather than pair it with the wrong coordinates.

Gaussian also prints each block after the coordinates it belongs to, in the standard orientation
unless `NoSymm` is on the route, in which case the coordinates are the input orientation, i.e.,
the coordinates as given. An `Opt Freq` job writes two job steps to one log, and the frequency
step prints its own coordinates and its own population analysis, with the `Pop=` options of the
route carried into it. The import takes the geometry and blocks of the frequency step, and it
checks that this geometry is the last point of the optimization to the printed digits, refusing
the log if it is not.

An output from a run that did not terminate normally is refused, and so is an optimization that
did not converge, because its last geometry is not a stationary point. A Gaussian log must end
every job step with a normal termination, so a two-step log whose second step stopped part way
is refused even though its first step finished.

## Program versions

The import is tested on ORCA 6 and Gaussian 16 outputs. An output of another version is
imported, the command prints a warning naming the tested version, and the record carries
`"untested_version": true`. In the window, the status of the input reads "ready (untested
version)". Check the charges such an import writes against the output before running it.

## An `.xyz` file

An `.xyz` file holds one geometry: an atom count, a comment line, and one line per atom with the
element symbol, x, y, and z in ångström, and optionally a charge in a fifth column. The
`<job>.chelpg.xyz` file ORCA writes has that form, so it imports with
`--charges column --net-charge Q`. A file with more than one frame is refused; conformers are
separate inputs, which `mobcal run` runs side by side.

## A Tinker `.xyz` file

The program `sdf2tinkerxyz` assigns MMFF94 atom types and charges to a molecule and writes them as a
Tinker `.xyz` file and a `.key` file. The import recognizes a Tinker `.xyz` file by its numbered atom
lines, each of which holds the number of the atom, its element, x, y, and z in ångström, an atom type,
and the numbers of the atoms bonded to it. With `choline.key` in the same folder,

```
ccs-ion import choline.xyz --charges key --net-charge 1
```

writes `choline_key.ion.json` with the charges of the `.key` file, which must give every atom one
charge on a line of the form `charge -1 -0.021059`, i.e., the number of the atom with a minus sign
and its charge. The charges of any scheme can be put in that form. Without a `.key` file, `uniform`
is the one choice. Check the types and the charges before using them: the authors of the 2018
programs recommend it, because `sdf2tinkerxyz` can assign charges that do not sum to the net charge
of a protonated molecule. The import refuses charges that do not.

Tinker numbers its atom types from 1 to 214, whereas MMFF94 numbers its own from 1 to 99. An ether
oxygen is type 25 in a Tinker file and type 6 in MMFF94, in which type 25 is phosphorus. The import
turns each Tinker type into its MMFF94 type and writes those as the `mmff94_types` column of the ion
file, and it keeps the Tinker types in the record. A type the table lacks, or a type of another
element than that of the atom, is refused by the number of the atom. The bonded atoms are not kept,
because the file gives no bond orders.

## A `.mfj` as the source

A `.mfj` already holds an ion with its charges, so `ccs-ion import` takes one without a choice of
charges:

```
ccs-ion import Choline.mfj
```

writes `Choline.ion.json`, i.e., the name of the source file with `.ion.json` in place of `.mfj`.
The import reads three layouts. The first is the one the programs read
([Reading a `.mfj` into an ion file](ion-file.md#reading-a-mfj-into-an-ion-file)): the label,
units, charge mode, correction factor, every coordinate set, and the charge column are kept as
read, and each integer key is named as an element from the shipped element tables.

The second is the nine-column `.mfj` that MobCal-MPI reads. In it, line 6 is the switch of the
empirical high-field correction of MobCal-MPI and not a coordinate factor, line 7 is a run line
(`itn inp imp igas seed T_bath`, optionally followed by T_eff,max and the number of temperature
points), and each atom line holds x, y, z, a mass, a charge, and the MMFF94 parameters α, N, A,
and G of the MMFF94 type of the atom. The import recognizes this layout by a run line of six to
eight fields, the first five of them integers, at line 7 and by nine fields on line 8, the first
atom line; a file without both is read by the first layout, unless it is refused as the next
paragraph describes. The element of each atom is the one whose
mass in the shipped tables lies within 0.25 u of the mass the file gives, a window that holds
both the average mass of every element the tables hold and its monoisotopic mass, which the
MobCal-MPI input generator writes for C, N, O, and S. A mass in the window of no element, or of
two, is refused. The masses and the four MMFF94 parameters are kept as declared columns of the
ion file, and line 6 and the run line as written are kept in the record, so the ion file loses
nothing the source holds. The correction factor of the ion file is 1, because MobCal-MPI applies
no factor to the coordinates. MobCal-MPI reads one coordinate set, and a nine-column file with
more is refused. `mobcal run` refuses a nine-column file given to it directly, before the
program starts, since the program would read its run line as the first atom; the ion file
imported from it runs instead.

A file with nine fields on line 8 whose line 7 is not a run line is refused, naming line 7. Such
a file is a nine-column file with a damaged run line, which the programs would read as the first
atom, taking the mass of every atom after it for an element key, and `mobcal run` and the window
refuse it too, before the program starts.

The third layout is that of the 2018 MMFF94 programs, which has nine fields on every atom line and no
run line. The import reads the first five fields of each atom line by the first layout, the mass
rounding to the key of the element, and keeps the masses and α, N, A, and G as columns of the ion
file, each declared with its column of the source. An atom line without all nine fields is refused
by the number of its atom, and so is a coordinate set that gives an atom other values than the first
set does. The methods with an element table refuse such a file given to `mobcal run` or to the window
directly, before the program starts, since a 12-6 calculation would read five of its nine fields and
leave the parameters unread; the programs refuse an atom line of nine numbers under an element table
as well. The ion file imported from it runs under every method.

In every layout the charges are the charge column of the file, the charge mode is that of the
file, and the net charge is the integer the charges of every coordinate set sum to within
0.001 e, or none when they do not. `--charges` and `--net-charge` are refused. The programs weigh
each atom by the mass of its element in the element table of the run, and a run from the ion
file does so too, so a mass column in the source moves no number a run computes. A MobCal-MPI
input in `equal` mode keeps that mode, with the meaning each program gives it
([Charges](ion-file.md#charges)).

## MMFF94 types and parameters

The methods `2018-he` and `2018-n2` take the mass of each atom and its four MMFF94 van der Waals
parameters α, N, A, and G from the ion ([The MMFF94/exp-6 methods](mobcal-2018.md)). The other methods
use none of them. An ion file provides them in one of two ways:

- as given, in the columns `masses`, `mmff94_alpha`, `mmff94_n`, `mmff94_a`, and `mmff94_g`, which an
  import from a nine-column `.mfj` of either layout writes;
- by type, in the column `mmff94_types`, which `ccs-ion type` assigns from a SMILES
  ([below](#types-from-a-smiles)) and an import from a Tinker `.xyz` file writes. MOBCAL
  looks up the parameters of each type in the two tables of the 2018 release, which it ships
  unchanged but for their line ends.

Values given are used even where the file also carries types. An ion file from any other source can
carry types added by hand: an `mmff94_types` array with one MMFF94 type per atom, and its declaration
under `columns` with the unit `"1"` and a `source` that says how the types were assigned.

The release gives one mass per MMFF94 type, the isotopic mass for C, N, O, F, P, S, and I and the
average mass for the other elements. Where its table lists a type more than once, the last entry
applies, as in the script of the release. The entries disagree for one type: that of terminal oxygens
(type 32), in which the entry for the oxygen of an N-oxide holds the mass of nitrogen, 14.003. The
last entry holds 15.995, so every oxygen of type 32 weighs 15.995.

An ion is refused, by the number of the atom, when a type is not in the tables or is a type of
another element, or when a mass or a parameter is not positive. An atom with α = 0 has no potential
well, and the trajectories near it do not conserve energy [1]. An ion with some of the four parameter
columns and not the others is refused as well, and so is an ion with neither the parameters nor the
types. A `.mfj` in the layout of the 2018 programs runs under these methods as it is, and a `.mfj` in
the 2012 layout, which holds no parameters, is refused. Under the other methods the 2018 layout is
refused in turn, and the ion file imported from it runs.

A run writes the nine-column `.mfj` of the 2018 programs from the ion file and keeps it in the run
directory. To write that file for another program,

```
ccs-ion export choline_key.ion.json --parameters 2018
```

gives it as `choline_key.mfj`. It is the same for both gases.

1. Lee, J. W.; Davidson, K. L.; Bush, M. F.; Kim, H. I. *Analyst* 2017, 142, 4289-4298.
   https://doi.org/10.1039/c7an01276d

## Types from a SMILES

To assign the MMFF94 types of an ion that has none, give `ccs-ion type` its ion file and a SMILES of
the ion:

```
ccs-ion type choline_sp_chelpg.ion.json --smiles "C[N+](C)(C)CCO"
```

It writes `choline_sp_chelpg_mmff94.ion.json`, i.e., the same ion with the `mmff94_types` column, and
prints the type of every atom. RDKit assigns the types to the molecule the SMILES describes, and each
type goes to the atom with the same bonds in the geometry. The `source` of the column names the version
of RDKit and the SMILES:

```
wrote choline_sp_chelpg_mmff94.ion.json: the MMFF94 type of 21 atoms, assigned by RDKit 2026.09.3 from C[N+](C)(C)CCO
  atom      type
     1  N   34  NR+
     2  C    1  CR
     3  C    1  CR
     4  C    1  CR
     5  C    1  CR
     6  H    5  HC
     7  H    5  HC
     8  H    5  HC
     9  H    5  HC
    10  H    5  HC
    11  H    5  HC
    12  H    5  HC
    13  H    5  HC
    14  H    5  HC
    15  H    5  HC
    16  H    5  HC
    17  C    1  CR
    18  O    6  OR
    19  H    5  HC
    20  H    5  HC
    21  H   21  HOR
```

The ion file then runs under `2018-he` and `2018-n2`. The installed program carries RDKit, and so does
a clone run with uv. In any other Python environment it is optional: `pip install rdkit` adds it, as
the optional extra `mmff94` of the package does. Without it the command says so, and everything else
works.

The bond orders and formal charges come from the SMILES and never from the geometry, because
perceiving them from a geometry can fail without an error: for colchicine protonated at the oxygen of
its tropolone ring, RDKit places the charge on a methoxy oxygen instead. The SMILES must therefore be
of the ion as charged, with the proton where the ion carries it. The SMILES of choline above has a
charge of +1, whereas a database usually lists the neutral form of a molecule that is observed
protonated. The command refuses a SMILES with another charge than the ion, with other elements or
numbers of atoms, or with other bonds, hydrogens included, so that a SMILES of another isomer or
another protonation site is not taken. It does not compare stereochemistry, on which no MMFF94 type
depends. A metal ion is written apart from the rest, e.g., `[Na+].C1COCCOCCOCCOCCOCCO1` for the sodium
adduct of 18-crown-6, and it is never bonded to the atoms near it.

A SMILES draws one resonance form, and MMFF94 types can depend on which. In methylene blue, one
dimethylamino nitrogen is drawn as an amine (type 40) and the other as an iminium (type 54), although
the two have the same bonds in the ion. The command then notes which atoms could exchange their types.
The parameters differ slightly between the two types, and the choice of form changed the cross
section of methylene blue by at most 0.4 Å² in either gas.

## Elements

The key of each atom is the key its element has in the element table of each gas
([The element tables](parameters.md)). By default the import checks both tables, so the file
runs in both gases. An element a table lacks is refused, naming the gas and what the table holds.
The helium table has no phosphorus, so an ion with phosphorus imports only with `--gas n2`. The
import adds no element to either table.

The exp-6 methods need no element row, so for them `--mmff94` checks instead that each element has an
MMFF94 type. An ion with chlorine, bromine, or iodine, which neither element table holds, imports
with `--mmff94` and runs under `2018-he` and `2018-n2` alone. The window makes this check by itself
when an exp-6 method is chosen. The record of an ion with such an
element has no `elements` block.

## What is refused

- an output of any program but ORCA or Gaussian;
- an output that did not terminate normally (for Gaussian, every job step), or an optimization
  that did not converge;
- a Gaussian log whose last geometry is not the last point of the optimization;
- no `--charges`, or a block the file does not hold, or one printed only before the last
  geometry;
- a Gaussian ESP fit whose radii line and `Pop=` option disagree, a fit with radii read from the
  input (`Pop=ReadRadii`), a fit constrained to the dipole moment or fitting point dipoles, and
  the CHELP, Hu-Lu-Yang, and MK-UFF fits, for which the import has no test output;
- natural charges from an NBO program other than the NBO 3.1 built into Gaussian (`Pop=NBO6` or
  `NBO7`);
- charges that sum to more than 0.001 e from the net charge;
- no net charge for `uniform` or `column` from an `.xyz`, or a `--net-charge` that disagrees
  with the output;
- an element not in the table of a gas asked for, or, with `--mmff94`, one without an MMFF94 type;
- more than 200,000 atoms, the bound the programs are built with;
- an `.xyz` with more than one frame, a charge on some atoms but not all, or a line that is not
  an element symbol and three coordinates;
- a `.mfj` the program would not read to the end, a key no shipped table defines, or `--charges`
  or `--net-charge` given with a `.mfj`;
- a `.mfj` with nine fields on line 8 and a line 7 that is neither a run line nor nine fields, or
  with nine fields on some atom lines and not on others;
- a Tinker `.xyz` whose types are not in the `mmff.prm` of Tinker, or a `.key` beside it that does not
  give every atom one charge;
- a nine-column MobCal-MPI `.mfj` with more than one coordinate set, an atom line of other than
  nine fields, a mass within 0.25 u of no element of the shipped tables or of two, or lines
  after the last atom;
- a name for the ion file that does not end in `.ion.json`.

Each refusal exits with status 2, writes nothing, and says why.

## The import record

The `import` block of the ion file
([The record of how the file was made](ion-file.md#the-record-of-how-the-file-was-made)) records
the source, the charges, and the elements. Of the source, it holds the path and SHA-256 of the
file, the program and version that wrote it, whether the import is tested on that version, the
reader (cclib and its version for an ORCA or Gaussian output), and the route keywords and input
file name an ORCA output reports or the route of a Gaussian log. Of the charges, it holds the
choice with its sum, the net charge and where it came from, the tolerance, the blocks the file
held, and any it refused. Of the elements, it holds the key of each with the name and SHA-256 of
each table checked. The declaration of the charge column names the charges and the output they
came from, e.g., `chelpg charges from choline_sp.out (ORCA 6.1.1)`. The label, i.e., line 1 of
the `.mfj`, holds 30 characters, and the import writes the name of the source file and the
charge choice there, joined by `_`; the ion file is where the rest goes.

ORCA and Gaussian outputs are read with cclib 1.9rc1, which the package pins. cclib 1.8.1, the
last stable release, stops with an error on every ORCA 6.1.1 output in `tests/data/qm/`. cclib
reads Gaussian ESP fits only from a log printed at `#P`, so the import reads the ESP charges from
the text of the log itself, at any print level, and where cclib has read the same fit the two
must agree.
