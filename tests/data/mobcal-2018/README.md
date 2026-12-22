# tests/data/mobcal-2018/

Outputs of the two MMFF94/exp-6 programs of 2017 and 2018, kept as distributed at
[bushgroup/MOBCAL-2018](https://github.com/bushgroup/MOBCAL-2018), for choline. That release
carries no example and no reference output, so these were made for this repository: each program
of its tag `v1.0` was compiled unedited and run at seed 1000 with the scale factors published
for its gas. The outputs are as those programs wrote them, with end-of-line carriage returns
stripped, and are never edited.

| File | What it is | SHA-256 |
|---|---|---|
| `choline_He_1000.out` | The output of `mobcal_MMFF_Exp6_helium.f` for `tests/data/ion/choline_2018.mfj`, run as `choline.mfj choline.out 1000 0.98 0.81` | `38aa6483cc9488806c62e564319e4850809f5836412fa91833be7fa7c0de840b` |
| `choline_N2_1000.out` | The output of `mobcal_MMFF_Exp6_nitrogen.f` for the same input, run as `choline.mfj choline.out 1000 0.76 0.86` | `7bdf30d6a766d06c1860efcb2610eb8929dc6db9a0c7b3d861ff57a17bf102cd` |
| `choline2.mfj` | That input with a second coordinate set, the first with every coordinate multiplied by 1.05 | `4da67333bb6bbe351cbf2751495f85a982535642ca21315290c5a6e089bcddd8` |
| `choline2_He_1000.out` | The output of the helium program for `choline2.mfj`, run as the first | `ebee67fc950e61d8486d98601df6a61ee32e3cd2dbd851c58f46a2dd81458f23` |

The two sources are `mobcal_MMFF_Exp6_helium.f`, SHA-256
`49a1a905593f2f0ac1e9806cf37ec306dc6493aa3b4c6b254d253fccb04659fe`, and
`mobcal_MMFF_Exp6_nitrogen.f`,
`21e5660ade03bd2f116fa296cd9931af271c66e6b963c62fc578b6c10aa2996a`. The first two outputs were
produced 2026-12-18 and the third 2026-12-22, on Windows 11 with MSYS2 gfortran 16.2.0 and the
flags `mobcal.fortran` records. A second run of the helium program gave the same bytes, and so
did a build of it without optimization. The helium program compiles in 298 K, 10 cycles,
40 velocity points, and 100 trajectories per point per cycle. The nitrogen program compiles in
the same but for 50 trajectories. Neither calls the projection and hard-sphere pass. The
trajectory method cross sections of the one set are 55.735 Å² in helium and 117.14 Å² in
nitrogen.

`tests/test_exp6.py` holds each file to its SHA-256 and runs the same inputs through the programs
of `fortran/` under the exp-6 table of each gas, with RANLUX, the same seed, and those settings.
Every value those programs print is the value in these files, to the last digit. The lines
differ only by the changes of print format made in `fortran/` since 2012
(`fortran/README.md`, Changes): the atom count is printed in a wider field, the q1st column is
four times larger, the `mass of ion` line has the exponent letter `E` where these files have
`D`, and the nitrogen program of 2018 prints the total charge and the total absolute charge
twice where the current one prints them once. The helium program of 2017 also prints a total
charge of zero for every coordinate set after the first, a sum it resets and never adds to,
and the current program prints that line for the first set only, as the 2012 program does.
