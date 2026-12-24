# The MMFF94/exp-6 methods of 2017 and 2018

Lee et al. replaced the 12-6 Lennard-Jones potential of MOBCAL with an exp-6 potential whose
parameters come from the MMFF94 force field, first in helium [1] and then in nitrogen [2]. The
methods `2018-he` and `2018-n2` are the calculations of their two programs, kept as distributed at
[bushgroup/MOBCAL-2018](https://github.com/bushgroup/MOBCAL-2018). Under them the shipped programs
print every value that the programs of 2017 and 2018 print for choline, to the last digit:
55.735 Å² in helium and 117.14 Å² in nitrogen at seed 1000. This page describes what the methods
compute, which masses and parameters they need for each atom, how the cross sections compare with the published ones, and what
to report and cite.

## The methods

| | `2018-he` | `2018-n2` |
|---|---|---|
| Name in the window | **MOBCAL 2018 (He)** | **MOBCAL 2018 (N2)** |
| Scale factor of the distance, r\* | 0.98 | 0.76 |
| Scale factor of the well depth, ε | 0.81 | 0.86 |
| Temperature | 298 K | 298 K |
| `imp`, trajectories per block | 100 | 50 |
| Trajectories in all | 40,000 | 20,000 |
| Generator | RANLUX | RANLUX |

The 2012 methods give each element one well depth and one radius. The exp-6 methods instead give
each atom the parameters of its MMFF94 atom type, so that, e.g., a hydrogen on nitrogen and a
hydrogen on carbon differ. The constants of the gas, of the MMFF94 combining rules, and of the exp-6
term, and the two scale factors, are those of the two programs ([The exp-6
tables](parameters.md#the-exp-6-tables)). The rest of the potential is as in 2012: the ion-induced
dipole term in both gases and, in nitrogen, the interaction of the partial charges with the
quadrupole of the molecule.

The two methods sample 10 and 20 times fewer trajectories than the 2012 methods, so the values of
one ion at different seeds scatter more, with a standard deviation of about 1.1 % in both gases for
choline. One coordinate set of choline takes about a minute in helium and 8 minutes in nitrogen as one
process ([What a run costs](large-ions.md#what-a-run-costs)). To narrow a value, run several seeds and average them, or raise `imp`. The helium method
reports the trajectory method alone, because the programs of 2017 and 2018 left out the projection
approximation and the exact hard-sphere method.

## The parameters each atom needs

An exp-6 calculation needs the mass of every atom and its MMFF94 parameters α, N, A, and G. There
are four ways to provide them ([MMFF94 types and
parameters](import.md#mmff94-types-and-parameters)):

- a nine-column `.mfj`, in the layout of the 2018 programs or in that of MobCal-MPI. The first runs
  as it is, and the second runs once it is imported into an ion file;
- a Tinker `.xyz` file with its MMFF94 atom types, imported into an ion file;
- a SMILES of the ion, from which `ccs-ion type` assigns the MMFF94 type of each atom of its ion file
  ([Types from a SMILES](import.md#types-from-a-smiles));
- an ion file to which the MMFF94 type of each atom has been added by hand as `mmff94_types`.

MOBCAL never assigns types from the coordinates alone. An ion without the parameters is refused, in the window by its
row in the list of inputs and by `mobcal run` when the run starts, with a message that names what is
missing and the ways to provide it. For example, choline runs from an ORCA output and its SMILES:

```
ccs-ion import choline_sp.out --charges chelpg --mmff94
ccs-ion type choline_sp_chelpg.ion.json --smiles "C[N+](C)(C)CCO"
mobcal run choline_sp_chelpg_mmff94.ion.json --method 2018-he --seeds 1000
mobcal run choline_sp_chelpg_mmff94.ion.json --method 2018-n2 --seeds 1000
```

It also runs from the Tinker file and the `.key` file that `sdf2tinkerxyz` writes:

```
ccs-ion import choline.xyz --charges key --net-charge 1 --mmff94
mobcal run choline_key.ion.json --method 2018-he --seeds 1000
mobcal run choline_key.ion.json --method 2018-n2 --seeds 1000
```

`--mmff94` checks that every element has an MMFF94 type instead of a row in the element tables, so
that an ion with chlorine, bromine, or iodine is taken. The nine-column `.mfj` that the programs
read is written into the run directory, and `ccs-ion export --parameters 2018` writes it on request.

## Comparison with the published values

To test whether the two programs give the published cross sections, we calculated them for ions of
the two papers and compared them with the calculated values in the supplementary information. The
geometries were optimized with density functional theory (B3LYP/6-311G\*\*). Each value is the mean
of three seeds for the conformer of lowest energy, with the partial charges computed by one scheme
for each gas.

| Method | Charges | Published values | Ions | Mean difference | Mean absolute difference | Largest |
|---|---|---|---|---|---|---|
| `2018-he` | Mulliken | [1], Table S9 | 8 | −0.7 % | 1.1 % | 2.9 %, protonated amantadine |
| `2018-n2` | CHELPG | [2], Tables S2 and S3 | 9 | +0.3 % | 0.7 % | 1.0 %, tetramethylammonium |

These differences are similar to the scatter of one calculation between seeds. Note that the papers
give no coordinates, charges, or seeds, and do not say whether a value is that of one conformer or
an average, so the comparison includes the differences between their structures and ours. In
nitrogen, CHELPG charges stand in for the Merz-Kollman charges of the paper.

The three seeds, 1000, 2000, and 3000, run high in nitrogen, where choline averages 117.11 Å² over
them and 114.67 ± 0.38 Å² (standard error) over ten further seeds, so the calculated cross sections
behind the `2018-n2` row lean high, by up to about 2 %.

## State the charge scheme

A cross section from `2018-n2` depends on the partial charges, and a report of one must name the
scheme they came from. For the ions of the comparison, going from CHELPG to Mulliken charges moved
the cross section by −5.1 to +3.3 Å² in nitrogen, whereas it moved it by at most 0.41 Å² in helium.
The import records the scheme in the ion file, and the methods text of a run names it
([Charges](import.md#the-import-record)). For a `.mfj`, which does not say where its charges came
from, record the scheme yourself.

## Where the methods have been tested

The comparison above covers small organic ions at 298 K, the temperature of the two programs: the
largest of its ions is protonated colchicine, and all but one of them, paraquat, carry one charge.
The methods also run at other temperatures and for ions of any size the programs hold, but the
comparison does not test them there. A value for a protein ion, for a highly charged ion, or at
another temperature is an extrapolation of the method, and a report of one should say so.

MMFF94 atom types follow from the bonds drawn in the structure, and a program that guesses the bonds
from coordinates can assign wrong types without an error. `ccs-ion type` takes the bond orders and
the formal charges from the SMILES you give and prints the type of each atom. For the ions of the
comparison that were typed from a SMILES, it assigns the same types. Check the types from any source
before trusting a cross section.

## What to report and cite

`mobcal methods-text` and **Copy methods text** write the paragraph for the methods section of a
paper, with its references. A calculation with `2018-he` should reference [1], and one with
`2018-n2` should reference [2], beside the preprint of MOBCAL 2
([Citation](https://github.com/bushgroup/MOBCAL#citation)).

1. Lee, J. W.; Davidson, K. L.; Bush, M. F.; Kim, H. I. Collision Cross Sections and Ion Structures:
   Development of a General Calculation Method via High-Quality Ion Mobility Measurements and
   Theoretical Modeling. *Analyst* 2017, 142, 4289-4298. https://doi.org/10.1039/c7an01276d
2. Lee, J. W.; Lee, H. H. L.; Davidson, K. L.; Bush, M. F.; Kim, H. I. Structural Characterization
   of Small Molecular Ions by Ion Mobility Mass Spectrometry in Nitrogen Drift Gas: Improving the
   Accuracy of Trajectory Method Calculations. *Analyst* 2018, 143, 1786-1796.
   https://doi.org/10.1039/c8an00270c
