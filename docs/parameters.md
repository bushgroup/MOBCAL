# The element tables

Each MOBCAL program assigns every atom of an ion four numbers by the integer mass key of the atom:
a mass, a Lennard-Jones well depth, a Lennard-Jones radius, and a hard-sphere radius. The 2012
release wrote these tables into the Fortran as a chain of `if(imass(iatom).eq.NN)` blocks, nine
elements for helium and ten for nitrogen, and wrote each chain twice, once in each of the two
routines that read coordinates. MOBCAL now keeps the table for each gas as one data file instead,
`mobcal_He.toml` and `mobcal_N2.toml`, which ship with the program (in the source code, under
`src/mobcal/parameters/`), and renders a short table from it into every run directory. No
number has changed: every value in the two files is the literal the 2012 source spells, character
for character, and the test suite holds each file to the source row for row. These two tables are
the default for every run. Beside them the package ships a second helium table, the eight rows of
the 2000 release of the Jarrold group, from which the 2012 helium program was made, as a named
alternate that a run uses only when asked to, and for each gas a table of a second kind, the
constants of the exp-6 potential of 2017 and 2018.

This page describes the file format (format 1), the table the package renders from it, the 2000
helium set, the exp-6 tables, the table a method file carries, and how a run names its table and records which one
it used.

## Why every number is a string

The precision of a Fortran literal is in its spelling. `0.4020` is a single-precision (REAL(4))
literal and `0.4020d0` a double-precision (REAL(8)) one, and the two differ in the eighth
significant digit once promoted to double precision. The well depths and radii of the nitrogen
table are single-precision literals in the 2012 source, so every nitrogen cross section the
program has produced was computed with them in that form. A TOML number would be parsed as a
double, and the difference would be lost before the program saw it.

So every number in a parameter file is a TOML string holding the Fortran literal, and the file
declares the precision of each column. A literal with a `d` exponent is double precision and a
literal without an exponent is single precision; the package refuses a file in which the spelling
of a token disagrees with the declared kind of its column. Measured with gfortran 16.2.0, each of
the 80 numbers in the two files, read back from its rendered token at run time by its declared
kind, gives the same 64-bit pattern as the compiled literal in the 2012 source, whereas none of
the 20 single-precision literals does when read as double precision. Do not tidy a literal:
`1.35d-3` written as `1.35e-3` is a single-precision number, and `0.4020` written as `0.4020d0` is
a different number.

## The file

A parameter file is TOML, UTF-8, with four keys at the top, a `[kinds]` table, a `[combining]`
table for nitrogen only, and one `[[element]]` table per element:

```toml
format = 1                    # the schema version
name = "MOBCAL 2012 helium"   # the set's name, one line
gas = "He"                    # He or N2; must match the program the run uses
form = "pair"                 # pair for He, combining for N2

[kinds]                       # the precision of each column's literals: single or double
mass = "double"
epsilon = "double"
sigma = "double"
rhs = "double"

[[element]]
key = 12                      # the integer mass key, as the coordinate file carries it
symbol = "C"
mass = "12.01d0"
epsilon = "1.3266d-3"
sigma = "3.0126d0"
rhs = "2.7d0"
status = "fitted"             # fitted or provisional
rhs_status = "own"            # own, or borrowed from another element
provenance = "fitted to the mobility of C60 (2012 source)"
```

What the two numeric columns mean depends on `form`. In a `pair` table (helium) they are He–X
pair parameters used as they stand: the well depth in eV and σ in Å. In a `combining` table
(nitrogen) they are the X–X parameters of the element itself, f·D_I in kcal/mol and f·x_I in Å,
the universal force field (UFF) values of Rappé et al. scaled by one factor per element, and the
program combines each with the gas by a geometric mean using the four constants in
`[combining]`:

| Column | `pair` (helium) | `combining` (nitrogen) |
|---|---|---|
| `epsilon` | `eolj = epsilon*xe` | `eolj = dsqrt(eogas*epsilon)*conve*xe` |
| `sigma` | `rolj = sigma*1.0d-10` | `rolj = dsqrt(rogas*sigma)*convr*1.0d-10` |
| `rhs` | `rhs = rhs*1.0d-10` | `rhs = rhs*1.0d-10` |
| `mass` | the mass of the atom | the mass of the atom |

The `[combining]` table of the nitrogen file holds `eogas` and `rogas`, the UFF parameters of the
gas itself, `convr`, which is 2^(-1/6) and converts the UFF r_min to a Lennard-Jones σ, and
`conve`, which converts kcal/mol to eV. `conve` is written `4.2d0*0.01036427d0` in the 2012
source, with 4.2 kJ/kcal where the conversion is 4.184, so every nitrogen well depth is 0.382 %
higher than the literal conversion would make it. The per-element factors were fitted with that
constant in place, and it stays as the source writes it.

`status`, `rhs_status`, and `provenance` describe a row and do not enter the calculation. Every
row of the two shipped files is `fitted` and `own`, and its provenance line says where the 2012
source says the row came from. Format 1 keeps this record to a minimum on purpose; a later
format will extend it.

### The two expressions

Two tokens are expressions because the 2012 source writes them as expressions: the σ of sodium in
helium, `3.97d0/1.12246d0` (r_min over an approximation to 2^(1/6)), and `conve` for nitrogen. The
files keep them as written, since the expression is the record, and they are the only tokens
allowed an operator. The package evaluates each in IEEE double precision, one correctly rounded
division or product, and renders the 17-significant-digit literal that reproduces the result
exactly: `3.5368743652335053d+00` and `4.3529933999999999d-02`. A compiled fold of the same
expression by gfortran gives the same 64-bit pattern, and the test suite holds both values to the
patterns measured from the compiled source.

### What a file must satisfy

The package refuses a file, naming the file, the element key, and the field, when any of these
fails:

- `format` is 1, `gas` is `He` or `N2`, `form` is the one the program for that gas implements,
  and the file has no key at the top but those shown above;
- `name` is 1 to 60 characters of letters, digits, blanks, and `._()+-`, with no blank at either
  end;
- `[kinds]` declares exactly the four columns, each `single` or `double`, and in a nitrogen file
  `[combining]` gives exactly the four constants, each double precision;
- there are 1 to 100 elements, each with every field and no other, keys positive and unique, and
  each `symbol` a capital letter followed by at most two small ones;
- every numeric token is a string of at most 32 characters, digits, one `.`, digits, and an
  optional `d` exponent, with no sign, no `e` exponent, no blank, comma, or slash, spelled with
  the declared kind of the column, and greater than zero; no token but the two expressions above
  holds an operator;
- `status` is `fitted` or `provisional`, `rhs_status` is `own` or `borrowed`, and `provenance`
  is one line that is not empty.

## The rendered table

Before a run starts, the package writes `parameters.tab` into the run directory beside
`mobcal.in`. It is the table the program reads, designed so that a Fortran list-directed read
takes it line by line with no parsing of its own: blank-separated tokens, no comments, no free
text, and no comma or slash, either of which would split or end a list-directed record. The
helium table begins

```
MOBCAL-LJ 1 He MOBCAL_2012_helium 6e19c7ce13dbff2035bac9c762226db61316e706b23f52f2336028af76da18f0
8 8 8 8
9
1 1.008d0 0.6175d-03 2.2610d0 2.2d0
12 12.01d0 1.3266d-3 3.0126d0 2.7d0
```

The first line carries a fixed word, the format number of the rendered table itself, the gas, the
name of the set with blanks made underscores, and the SHA-256 of the TOML file it was rendered
from. The second gives the kind of the mass, well-depth, radius, and hard-sphere columns in bytes,
4 for single precision and 8 for double. The nitrogen table has one more line here, the four
`[combining]` constants in the order `eogas rogas conve convr`. Then come the number of elements
and one row per element: the key and the four tokens, each copied verbatim from the file except
the two expressions, which appear as their evaluated literals. The program reads each token as
text and converts it with an internal read into a REAL(4) or REAL(8) variable by the kind of its
column, which is how the 80 numbers above were measured.

The table is written for every run, every time, and is never edited by hand. To prepare a
directory for running a program without `mobcal run`, render the table there:

```
mobcal render-parameters he path/to/run
```

The programs read this table and nothing else. Started in a directory without one, or with a
table that is not of this format, is for the other gas, declares a kind other than 4 or 8
bytes, does not have 1 to 100 rows, or cannot be read to its end, a program stops with status 1
and says which, on the screen and as the only line of its output file. The name and hash of the
set are printed to the screen; the output file gains no line, so it still compares byte for byte
with the 2012 references. The test suite reads every row of both 2012 tables back through the
reader in the programs themselves and holds each number to the one the 2012 source computed, to
the last bit.

## The 2000 helium set

The 2012 helium program descends from the 2000 release of MOBCAL by the Jarrold group (Mesleh et
al., *J. Phys. Chem.* 1996, 100, 16082; Shvartsburg and Jarrold, *Chem. Phys. Lett.* 1996, 261,
86), kept as distributed at [bushgroup/MOBCAL-2000](https://github.com/bushgroup/MOBCAL-2000).
To make numbers calculated with that release reproducible with this package, its helium table
ships beside the 2012 tables as `mobcal_He_2000.toml`, a set named `2000` (its `name` is
`MOBCAL 2000 helium`). The file holds eight rows, hydrogen, carbon, nitrogen, oxygen, sodium,
silicon, sulfur, and iron, and every token in it is the literal of the `if(imass(iatom).eq.NN)`
chain in the `fcoord` routine of `mobcal.f` in that release (tag `v1.0`, lines 581 to 662),
character for character; the chain in `ncoord` is identical. The file is pinned by its SHA-256
as the 2012 tables are, and `mobcal self-check` verifies it.

The 2000 and 2012 tables differ in eight numbers. The well depths and radii of hydrogen,
carbon, nitrogen, and oxygen in the 2012 table are the 2000 values multiplied by one factor per
element, 0.95, 0.99, 1.10, and 0.80, the same factor for both columns, whereas the masses, the
hard-sphere radii, and the sodium, silicon, sulfur, and iron rows are the same literals in both.
In the 2000 table nitrogen and oxygen carry the well depth and radius of carbon, as the comments
in the release say. The test suite holds the file to its source without a network connection: a
record of the eight rows, taken from the release with its SHA-256 recorded, gives the literals of
each row as spelled and the 64-bit values that a program holding the statements of the chain
computed (gfortran 16.2.0, Windows, 2026-10-24). Every token of the file must equal its literal,
and every row of the rendered table, read back through the reader in the program itself, must
equal its value to the last bit.

The 2000 set is a table and nothing more. The release has no fluorine row, so neither has the
set, and an ion with a fluorine atom is refused with it: the program stops with status 1 and
writes `type not defined for atom number N`, as the 2000 program did. This is correct, and the
set is not patched with a fluorine row from 2012. The set is for helium only; the nitrogen
program has no 2000 table. The release also ran at 298 K with `imp = 25`, where the 2012 values
are 301 K and `imp = 1000`, and those two numbers are run settings, not part of the table
([The run settings](settings.md)). The method **MOBCAL 2000 (He)**, `--method 2000-he`, sets the
table and both settings, and [Reproducing MOBCAL 2000](mobcal-2000.md) gives the command for the
example of the release and compares the output with its reference.

## The exp-6 tables

The MMFF94/exp-6 programs of 2017 and 2018 have no row for each element, because the ion carries the
parameters of each atom ([The MMFF94/exp-6 methods](mobcal-2018.md)). Their tables,
`mobcal_He_exp6.toml` and `mobcal_N2_exp6.toml`, are the set `2018`, and each holds the fourteen
numbers the potential needs besides:

| Table | Keys | What they are |
|---|---|---|
| `[mmff]` | `alpha`, `N`, `A`, `G` | the MMFF94 parameters of the gas |
| `[combining]` | `B`, `beta`, `prefactor`, `kcal` | the constants of the MMFF94 combining rules, and the joules in a kilocalorie |
| `[exp6]` | `repulsion`, `exponent`, `dispersion`, `well` | the constants of the exp-6 term |
| `[scale]` | `distance`, `energy` | the factors on r\* and on ε, 0.98 and 0.81 in helium and 0.76 and 0.86 in nitrogen |

`format`, `name`, and `gas` are as in an element table, and `form` is `exp6`. Every number is again a
string that holds the literal of the source. The first twelve are double precision and must be
spelled with a `d` exponent. The scale factors, which those programs read from the command line, may
be spelled with or without one. The rendered table has the same name, `parameters.tab`, and its
first line begins `MOBCAL-EXP6 1`, from which the program takes the potential.

To try other scale factors, copy one of the two files, change `[scale]`, and run the copy with
`--parameters` or **Other file…**. The run records `custom` and the SHA-256 of the copy.

## The table inside a method

A method file carries its element table whole, so that a method, and the result file that
records a run of it, runs on a computer that has never seen the TOML file of the table. The
carried table is the content of the TOML file as JSON with the two hashes that tie it to that
file, and `parameters.tab` rendered from it is the one rendered from the TOML file, byte for
byte ([The element table in a method](methods.md#the-element-table-in-a-method)). The TOML file
stays the way to write a table: **File ▸ Save method…** and `--parameters` read it, and a method
carries what they read.

## Choosing a table for a run

By default a run uses the 2012 table for its gas. In the window, **Element table** under Basics
lists the tables shipped for the gas, and **Other file…** opens a TOML file of your own. From a
terminal, pass the name of a shipped set or the path of a file to `--parameters`:

```
mobcal run ion.mfj --parameters 2000
mobcal run choline.mfj --method 2012-philox-n2 --parameters my_nitrogen.toml
```

The shipped sets are `2012`, for both gases and the default, `2000`, for helium, and `2018`, the
[exp-6 tables](#the-exp-6-tables), for both gases. The name of
a set stands for the set of that name in the gas of the method, so
`--method 2012-n2 --parameters 2000` is refused, because nitrogen has no `2000` set. Anything that
is not the name of a set is read as a path; a file of your own called `2000` is named with its
directory, as `./2000`. A file is checked the same way as the shipped ones, and a file for the
other gas is refused. `mobcal render-parameters` takes the same names and paths. The record of the
run ([The record of a run](results-folder.md#the-record-of-a-run)) names the table it used, by
path, name, and hash, and says whether it is one of the shipped files, so that a result from
another table is never mistaken for one from the default. The method of the run, which its
result file carries ([The method](result-file.md#the-method)), carries the table that
`--parameters` named, so the result file reruns without the TOML file.

A method file that carries a table of your own ([Method files](methods.md#method-files)) runs on
that table, and no TOML file is read: the record names the table by name and hash, and its path
is `null`. A method that carries a shipped table runs on the shipped file, which the carried
table has been checked to equal.
