![MOBCAL: three helium trajectories past a choline ion](packaging/banner/mobcal-banner-2560x1280.png)

# MOBCAL

MOBCAL calculates the collision cross section of an ion in helium or in nitrogen by the
trajectory method, and in helium by the projection approximation and the exact hard-sphere method
as well. Version 2 runs the models of three releases of MOBCAL as reference methods: the 2012
release (Campuzano et al., *Anal. Chem.* 2012, 84, 1026), whose two Fortran programs it keeps,
with every change since counted line by line in [`fortran/README.md`](fortran/README.md), the
2000 helium release of the Jarrold group (Mesleh et al., *J. Phys. Chem.* 1996, 100, 16082;
Shvartsburg and Jarrold, *Chem. Phys. Lett.* 1996, 261, 86), from which the 2012 helium program
was made, and the MMFF94/exp-6 programs of 2017 and 2018 (Lee et al., *Analyst* 2017, 142, 4289 and
2018, 143, 1786). The test suite reproduces reference cross sections of all three on Windows,
macOS, and Linux on every change. The Python package around the programs gives them a window and
a command line, and is distributed for Windows, macOS, and Linux as a program that runs without a
Fortran compiler and without Python. It runs many calculations at once on the cores of a
workstation, or divides one calculation among them and reports the result of one process exactly.
The programs hold an ion of up to 200,000 atoms, where the 2012 release held 1,000. The ion, the
method, and the result of a calculation are each a JSON file with a schema, so that a cross
section can be traced to the calculation that gave it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-dark.png">
  <img alt="The window of MOBCAL during a batch of three runs in nitrogen" src="docs/images/window-light.png">
</picture>

The window during a batch of three choline inputs in nitrogen under **MOBCAL 2012 with Philox
(N2)**: two runs are complete, and the third is divided among 36 processes ([The
window](docs/window.md)).

## Installing

Released versions are on the [Releases page](https://github.com/bushgroup/MOBCAL/releases): an
installer for Windows, an archive for macOS on Apple silicon, and an archive for Linux on x86-64.
[Installing MOBCAL](docs/install.md) describes each of them. To check that an installed copy can
compute a cross section, run

```
mobcal self-check
```

which takes about a second.

## A first calculation

To open the window, choose **MOBCAL** in the Start menu on Windows, open `MOBCAL.app` on macOS,
or from a terminal on any platform, run `mobcal gui` ([The window](docs/window.md)). Everything
the window does, the `mobcal` command does too ([The command line](docs/command-line.md)):

```
mobcal run <installation>/examples/Choline.mfj --out runs
```

runs choline, the 21-atom example of the 2012 release, in helium, and prints its three cross
sections. The results folder, `runs`, then holds a run directory with the input, the output of
the program, the record of the run, and the result file, and two summary files that cover every
run in the folder ([The results folder](docs/results-folder.md)). Adding `--split 8` divides the
calculation among eight processes and reports the same result ([Divided
runs](docs/large-ions.md#divided-runs)).

A tutorial for each platform, [Windows](docs/tutorial-windows.md), [macOS](docs/tutorial-macos.md),
and [Linux](docs/tutorial-linux.md), takes a new user from the package to two calculations in the
window in about half an hour: choline in helium, and an ORCA output of the same ion in nitrogen.

## The guide

The guide is the pages of [`docs/`](docs/), which the window shows under **Help ▸ MOBCAL Help**.

- [A first calculation on Windows](docs/tutorial-windows.md), [on
  macOS](docs/tutorial-macos.md), and [on Linux](docs/tutorial-linux.md): from the package to two
  calculations in the window, the help, and the self-check.
- [The window](docs/window.md): the form, the queue, and the table of results.
- [Installing MOBCAL](docs/install.md): the three packages and the self-check.
- [The command line](docs/command-line.md): every command and option.
- [The ion file](docs/ion-file.md): the input, `X.ion.json`.
- [Importing a structure and its charges](docs/import.md): an ion file from an ORCA output, a
  Gaussian output, an `.xyz` file, or a `.mfj`.
- [Running the quantum chemistry for an import](docs/qm.md): ORCA and Gaussian inputs, and how
  much the choice of charges moves the cross section.
- [Methods](docs/methods.md): the seven shipped methods and the method file, `NAME.method.json`.
- [The element tables](docs/parameters.md): the parameters of each element in each gas.
- [The run settings](docs/settings.md): the temperature and the five sampling counts.
- [Random numbers](docs/random-numbers.md): the two generators and the seed.
- [The results folder](docs/results-folder.md): the run directory, the record of a run, and the
  summary files.
- [The result file](docs/result-file.md): `NAME.result.json`, written to be read without MOBCAL.
- [Large ions and long runs](docs/large-ions.md): the limits, what a run costs, and the divided
  run.
- [Reproducing MOBCAL 2012](docs/mobcal-2012.md) and [Reproducing MOBCAL
  2000](docs/mobcal-2000.md): the commands, and the comparison with the outputs of each release.
- [The MMFF94/exp-6 methods of 2017 and 2018](docs/mobcal-2018.md): what they need of an ion, how
  they compare with the published values, and what to cite.
- [`fortran/README.md`](fortran/README.md): every change to the Fortran since 2012.

## The 2000, 2012, and 2018 releases and this version

A run under the default method, `2012-philox-he`, or under its counterpart in nitrogen,
`2012-philox-n2`, uses the 2012 element table of the gas, the 2012 temperature and sampling
counts, and, unless it is given another, the 2012 seed. It differs from the calculation of the
2012 release in one choice, the random number generator, which is Philox4x32-10 where the release
drew from RANLUX ([Random numbers](docs/random-numbers.md)). A number computed with the 2000 or
2012 release reproduces only under RANLUX at its seed, so the calculation of each release is a
method of its own, in each gas for the 2012 release:

```
mobcal run Choline.mfj --method 2012-he
mobcal run Choline.mfj --method 2012-n2
```

These report the 2012 choline values: 61.075 Å² by the projection approximation, 63.473 Å² by the
exact hard-sphere method, and 55.402 Å² by the trajectory method in helium, and 115.92 Å² by the
trajectory method in nitrogen. Compared as [Reproducing MOBCAL 2012](docs/mobcal-2012.md)
describes, each output is the 2012 output in every line but 41, and each of those 41 lines is a
change in how a value is printed, not in the value. The test suite makes this comparison on
Windows, macOS, and Linux ([What the tests hold](docs/mobcal-2012.md#what-the-tests-hold)).

The element table of each gas is the 2012 table, and the test suite holds every row of it to the
2012 number to the last bit ([The element tables](docs/parameters.md)). One value has moved since
2012, on purpose: the 2012 nitrogen program gave silicon the parameters of iron from the second
coordinate set of an input on, which was a copy error ([Silicon in
nitrogen](docs/mobcal-2012.md#silicon-in-nitrogen)). No change to a parameter will land without a
stated decision and a stated reason.

The 2000 helium release differs from the 2012 helium calculation in its element table, its
temperature, 298 K, and its 25 trajectories per block, and the method `2000-he` carries all
three:

```
mobcal run a10A1.mfj --method 2000-he --seeds 5013486
```

On `a10A1.mfj`, the example of the release (a sodiated alanine decamer, 104 atoms in 50
coordinate sets), this reports the averages of the 2000 output: 183.74 Å² by the projection
approximation, 206.03 Å² by the exact hard-sphere method, and 196.31 Å² by the trajectory method.
Compared as [Reproducing MOBCAL 2000](docs/mobcal-2000.md) describes, the output is the 2000
output in every line but 42, and each of those 42 lines is a change in how a value is printed,
not in the value. The test suite makes this comparison on Windows, macOS, and Linux, five of the
50 coordinate sets on every change and all of them weekly ([What the tests
hold](docs/mobcal-2012.md#what-the-tests-hold)).

The MMFF94/exp-6 programs of 2017 (helium) and 2018 (nitrogen) are a branch of the same lineage.
They replace the 12-6 Lennard-Jones term with an exp-6 term and give each atom the parameters of its
MMFF94 atom type, which the ion must carry. The methods `2018-he` and `2018-n2` are their
calculations, with the published scale factors, 298 K, and 100 or 50 trajectories per block:

```
mobcal run choline_2018.mfj --method 2018-he --seeds 1000
mobcal run choline_2018.mfj --method 2018-n2 --seeds 1000
```

On `choline_2018.mfj`, choline with those parameters (`tests/data/ion/`), these report the values of
the two programs, 55.735 Å² in helium and 117.14 Å² in nitrogen. The test suite makes the comparison
in helium on every change and in nitrogen weekly. [The MMFF94/exp-6
methods](docs/mobcal-2018.md) describes the comparison with the published cross sections, and why a
value from `2018-n2` needs its charge scheme stated.

The 2012 release is kept as published at
[bushgroup/MOBCAL-2012](https://github.com/bushgroup/MOBCAL-2012), the 2000 helium release as
distributed at [bushgroup/MOBCAL-2000](https://github.com/bushgroup/MOBCAL-2000), and the
MMFF94/exp-6 programs of 2017 and 2018, a branch of the same lineage, as distributed at
[bushgroup/MOBCAL-2018](https://github.com/bushgroup/MOBCAL-2018).

## From source

MOBCAL also runs from a clone of this repository, on any platform with
[uv](https://docs.astral.sh/uv/) and gfortran ([From source](docs/install.md#from-source)):

```
git clone https://github.com/bushgroup/MOBCAL.git
cd MOBCAL
uv run mobcal build
uv run tools/check_public.py
uv run pytest
```

`mobcal build` compiles the helium and nitrogen programs into `build/fortran/` with the flags
that `mobcal.fortran` records. One of those flags, `-fno-automatic`, is not optional: without it
an optimized build runs to completion and loses every trajectory ([What the 2012 release said
about building](fortran/README.md#what-the-2012-release-said-about-building)).
`tools/check_public.py` checks that the files under `fortran/`, the element tables, and the
shipped methods are the files this repository pins, and that both sources compile without a
warning. `uv run pytest` runs the tests, the comparison of choline in helium with the 2012 output
among them. The [`ci` workflow](.github/workflows/ci.yml) runs all three on Windows, macOS, and
Linux for every change, builds the three packages, and runs each package through
`mobcal self-check --choline` before it is kept.

The repository holds:

- `fortran/`: the sources, the choline input, the run file, and the two 2012 reference outputs.
- `src/mobcal/`: the Python package, with the element tables, the shipped methods, and the window.
- `tests/`: the test suite and its references.
- `tools/`: `check_public.py`, and the scripts that build the packages and the command-line page.
- `packaging/`: how the packages are built ([`packaging/README.md`](packaging/README.md)).
- `docs/`: the guide.

## Citation

Any research that uses this code or the included Lennard-Jones parameters should reference [1],
and research that uses version 2 of the code should also reference [5]. Calculations under the
method `2000-he`, which uses the element table of the 2000 release, should also reference [2] and
[4], those under `2018-he` should also reference [6], and those under `2018-n2` should also
reference [7].

1. Campuzano, I.; Bush, M. F.; Robinson, C. V.; Beaumont, C.; Richardson, K.; Kim, H.; Kim, H. I.
   Structural Characterization of Drug-like Compounds by Ion Mobility Mass Spectrometry:
   Comparison of Theoretical and Experimentally Derived Nitrogen Collision Cross Sections. *Anal.
   Chem.* 2012, 84, 1026-1033. https://doi.org/10.1021/ac202625t
2. Mesleh, M. F.; Hunter, J. M.; Shvartsburg, A. A.; Schatz, G. C.; Jarrold, M. F. Structural
   Information from Ion Mobility Measurements: Effects of the Long Range Potential. *J. Phys.
   Chem.* 1996, 100, 16082-16086.
3. Kim, H.; Kim, H. I.; Johnson, P. V.; Beegle, L. W.; Beauchamp, J. L.; Goddard, W. A.; Kanik,
   I. Experimental and Theoretical Investigation into the Correlation between Mass and Ion
   Mobility for Choline and Other Ammonium Cations in N2. *Anal. Chem.* 2008, 80, 1928-1936.
4. Shvartsburg, A. A.; Jarrold, M. F. An Exact Hard-Spheres Scattering Model for the Mobilities
   of Polyatomic Ions. *Chem. Phys. Lett.* 1996, 261, 86-91.
5. Bush, M. F.; Campuzano, I. D. G.; Narisawa, L.; Lee, Y.-J. Accessible, Scalable, Maintainable,
   and Reproducible Reference Methods for Calculating Collision Cross Sections: MOBCAL 2.
   *ChemRxiv* 2026. https://doi.org/10.26434/chemrxiv.15014527/v1

6. Lee, J. W.; Davidson, K. L.; Bush, M. F.; Kim, H. I. Collision Cross Sections and Ion
   Structures: Development of a General Calculation Method via High-Quality Ion Mobility
   Measurements and Theoretical Modeling. *Analyst* 2017, 142, 4289-4298.
   https://doi.org/10.1039/c7an01276d
7. Lee, J. W.; Lee, H. H. L.; Davidson, K. L.; Bush, M. F.; Kim, H. I. Structural Characterization
   of Small Molecular Ions by Ion Mobility Mass Spectrometry in Nitrogen Drift Gas: Improving the
   Accuracy of Trajectory Method Calculations. *Analyst* 2018, 143, 1786-1796.
   https://doi.org/10.1039/c8an00270c

## License

GNU General Public License v3.0. See [`LICENSE`](LICENSE).
