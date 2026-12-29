# Large ions and long runs

The time a calculation takes grows with the number of atoms of the ion and with its charge, and
the programs reach an ion only up to a limit in each. This page gives those limits and what a run
costs. It then describes the divided run, i.e., one calculation run as several processes, which
reports the result of one process exactly; the rule by which a batch uses the cores; and the
estimate that the window and `mobcal run` print.

## How charged and how large an ion can be

The programs hold an ion of up to 200,000 atoms in up to 100 coordinate sets, and the package
refuses a larger input before the program starts ([A run that
fails](results-folder.md#a-run-that-fails)). The arrays of that bound take about 30 MB in each
process, whatever the size of the ion. Within the bound, the search described here sets a second
limit, on the charge and the extent of the ion.

Before its trajectories, each program finds at each velocity point the largest impact parameter,
b_max, at which a trajectory still deflects the gas. It integrates one trajectory at a time,
with b² rising in steps of ro² (ro = 3.043 Å), until five in a row give 1 − cos χ under the
cutoff of 5 × 10⁻⁴, and it refuses the ion with `ibst greater than 10000` if the walk passes
10,000 steps, b = 304 Å. The 2012 program stopped at 500 steps, b = 68 Å. The refusal comes
after the ion has been read, the projection and hard-sphere pass made in helium, and the potential scanned,
so for a large ion it arrives minutes to hours into the run.

b_max is largest at the slowest velocity point, and there it grows with the net charge of the
ion, through the attraction between the charge and the dipole it induces in the gas, and with
the size of the ion. For a compact charge, choline with every partial charge multiplied by z,
b_max² at the slowest point is z times a slope that falls as the inverse square root of the
temperature:

| Gas | Slope at 200 K | Slope at 301 K | Slope at 500 K | First charge the 2012 program refused, 200 / 301 / 500 K |
|---|---|---|---|---|
| nitrogen | 47.0 ro² | 38.3 ro² | 29.7 ro² | 11+ / 13+ / 17+ |
| helium | 16.2 ro² | 13.2 ro² | 10.3 ro² | 31+ / 38+ / 50+ |

At 10,000 ro² the cap is reached by a compact charge near 260+ in nitrogen and 750+ in helium at
301 K. An extended ion adds its size. At 1+, b_max at the slowest point lies about 11 Å beyond
the outer atoms of an ion of protein density in helium and about 18 Å in nitrogen, so the 2012
program refused such an ion beyond an outer radius of about 57 Å in helium and 50 Å in nitrogen,
about 39,000 and 26,000 atoms, whereas the cap now lies far beyond the radius of an ion of
200,000 atoms, about 98 Å. A charged protein ion sits above the line of its charge alone: a
5,220-atom protein ion of 12+ (the β-lactoglobulin A dimer, an IM-MS size calibrant, as an
in-vacuo MD endpoint from PDB 1BSY with OPLS-AA per-atom charges) needs b_max² = 563 ro² at 301
K in nitrogen, which the 2012 program refused, and 262 ro² in helium. The search costs about 700
trajectories plus one per ro² of the largest b_max², so an ion that needs no more than 500 costs
what it did.

In nitrogen a second limit arrives well before the cap. The program abandons a trajectory that
takes more than 30,000 integration steps, prints `trajectory lost`, and counts it with a
deflection of 90° rather than as a failure. For a compact charge at 301 K this begins near 30+,
with an occasional lost trajectory in the Monte Carlo, and from about 50+ the search itself runs
through lost trajectories, so that b_max at the slowest point is set by the step limit rather
than by the deflection. Helium lost no trajectory up to 100+ in the same tests. A colder gas
brings the limit to lower charges, since its trajectories are slower: at 20 K choline given a
charge of 2+ loses trajectories in nitrogen, and at 1 K choline loses them in helium.

Every run counts the trajectories it lost, those of the search and those of the Monte Carlo
apart. A trajectory lost in the Monte Carlo enters the cross section with its 90°, whereas one lost
in the search only moves b_max. `mobcal run` therefore prints a warning with the count when a run
lost one or more in the Monte Carlo, and the window shows "ok, trajectories lost" as the status of
the row, with the count in its tooltip. Both counts are in the result file of every run, as
`lost_trajectories` ([The mobcal block](result-file.md#the-mobcal-block)), and in its
`record.json`. In an input of several coordinate sets, the program prints nothing between the search
and the Monte Carlo of any set after the first. When such a set loses trajectories in a run as one
process, only the total is known, and the warning says so. A divided run gives both counts for
every set.

The walk lays b along the axis through the farthest atom of the ion, starts inside the ion, and
ends at the first five small deflections. An atom far beyond the rest along that axis is
therefore not reached: a 200-atom ion with one atom 40 to 100 Å out on that axis is given b_max
= 18 Å in helium and 25 Å in nitrogen at the slowest point, whatever the distance of that atom.
This is the 2012 convention, and both programs keep it.

## What a run costs

A run spends its time in two parts. Before its first trajectory, the program reads the ion, makes
the projection and hard-sphere pass in helium (except under `2018-he`), and searches for b_max. The trajectory method then
integrates `itn` × `inp` × `imp` trajectories for each coordinate set, 400,000 at the 2012
settings. Both parts grow with the number of atoms. The table gives them as they were measured
for the estimate, on one 36-core workstation with every core busy (Windows 11, MSYS2 gfortran
16.2.0, December 2026); its last column is the first part plus 400,000 times the second.

| Ion | Gas | Before the first trajectory | Each trajectory | One coordinate set at the 2012 settings, as one process |
|---|---|---|---|---|
| choline, 21 atoms, 1+ | helium | 1.6 s | 0.27 ms | 2 min |
| choline, 21 atoms, 1+ | nitrogen | 2.7 s | 3.7 ms | 24 min |
| protein ion from PDB 2MLT, 433 atoms, 4+ | helium | 22 s | 5.0 ms | 34 min |
| protein ion from PDB 2MLT, 433 atoms, 4+ | nitrogen | 2.0 min | 0.12 s | 13 h |
| protein ion from PDB 1UBQ, 1,236 atoms, 5+ | helium | 1.0 min | 18 ms | 2.1 h |
| protein ion from PDB 1UBQ, 1,236 atoms, 5+ | nitrogen | 6.3 min | 0.41 s | 45 h |
| protein ion from PDB 1BSY, 5,220 atoms, 12+ | helium | 5.0 min | 0.11 s | 12 h |

Under the exp-6 methods each trajectory costs 1.5 to 1.6 times as much in the same ion and gas,
whereas `2018-he` and `2018-n2` run 10 and 20 times fewer of them. The table gives their costs at
their own settings, measured in the same way on the same workstation:

| Ion | Method | Before the first trajectory | Each trajectory | One coordinate set, as one process |
|---|---|---|---|---|
| choline, 21 atoms, 1+ | `2018-he` | 0.4 s | 0.40 ms | 16 s |
| choline, 21 atoms, 1+ | `2018-n2` | 3.5 s | 6.0 ms | 2 min |
| fluoxetine, 41 atoms, 1+ | `2018-he` | 0.7 s | 0.67 ms | 28 s |
| fluoxetine, 41 atoms, 1+ | `2018-n2` | 7.4 s | 10 ms | 3.4 min |
| protein ion from PDB 2MLT, 433 atoms, 4+ | `2018-he` | 9.4 s | 7.8 ms | 5.3 min |
| protein ion from PDB 2MLT, 433 atoms, 4+ | `2018-n2` | 3.0 min | 0.19 s | 67 min |

In nitrogen the time rises with the charge as well as with the size: on the same workstation,
choline with every partial charge multiplied by 12 cost 2.8 times as much for each trajectory as
choline itself.

Beyond the ions of the table, the time in helium grows in proportion to the number of atoms. On one
40-core workstation (Windows 11, MSYS2 gfortran 16.2.0, October 2026, with the slower programs of
that time), carbon globules of 1,000 and 10,000 atoms, each divided among 40 processes at the 2012
settings, took 7.9 min and 89 min, of which each process spent 1.3 min and 15 min before its first
trajectory. An ion at the bound of 200,000 atoms was not run. By that proportion it would have
taken those programs more than a day divided among 40 processes, and weeks as one process.

## Divided runs

To shorten a long calculation, the package runs it as several processes. This is a divided run,
and it reports the result of the run as one process exactly: the same cross sections, standard
deviation, and count of failed trajectories, to every printed digit. The window divides runs by
the rule of `--split auto` ([How a batch uses the cores](#how-a-batch-uses-the-cores)), and
`--split W` on the command line divides each run among W processes.

The trajectory method integrates its trajectories in blocks, one block of `imp` trajectories for
each velocity point in each cycle. That is `itn` × `inp` blocks per coordinate set, 400 at the
2012 values and up to 10,000 at the bounds, so `--split` takes any number of processes up to that
product. Each process of a divided run runs the program in a folder of its own inside the run
directory, `w01` to `wW`, with its own copy of the `.mfj`, of the run file, and of the two
rendered files; the program and the record call such a process a worker. A process integrates its
share of the blocks and reaches each with the random number stream in the state the run as one
process would have had ([Why there are two](random-numbers.md#why-there-are-two)). It writes a
file of 76 bytes for each block, which carries the sums of the block and the seed, the generator,
and the six settings it was integrated under.

With few blocks for each process, the costliest block can take longer than the even share, i.e.,
the time of all the trajectories divided by the number of processes, and the other processes would
wait for it. Where the package estimates that it would, the processes take every block in chunks,
at most 20 to a block, so that several of them integrate one block. The package writes the number
of trajectories per chunk into the file `block-chunks` in the run directory, and chooses it to keep
the costliest chunk within half the even share where 20 chunks to a block allow that. A process
then writes a file `chunk-*.dat` for each chunk in place of the file for each block, with the two
values that each trajectory adds to the sums, 24 bytes a trajectory. At the 2012 settings, a run
divided among 40 processes or fewer takes whole blocks. The result is that of the run as one
process either way.

When every block is written, the program runs once more in the run directory, as the combining run.
It integrates nothing, reads the block or chunk files back, and makes the sums, the averages, and
the SUMMARY with the statements that a run as one process uses. Its output is the output of the
run, and it refuses a block or a chunk from other settings as it refuses one from another seed or
generator. The test suite runs choline in helium at 3 cycles of 7 velocity points divided among
four processes, under both generators, and holds the combined output to that of one process line
for line, apart from the lines a divided run adds; the same holds at the 2012 settings ([What the
tests hold](mobcal-2012.md#what-the-tests-hold)).

The blocks are shared among the processes in one of two ways, `--dealing claimed`, the default, or
`--dealing static`. Claimed lets each process take the next block that no process has taken yet, so
a process that finishes its blocks early keeps working until none is left, and a process slowed by
other work on the computer does not set the time the run takes. Static gives each process a fixed
share of the blocks, every W-th one over an index that mixes the velocity points. The result is the
same under both: the trajectories of a block depend only on its place in the random stream, not on
which process computes them, so the combined output is the output of one process either way. Under
Philox a claiming process takes the slowest blocks first, which is what keeps the processes
finishing together, whereas under RANLUX it can only take them in the order of the stream. Only the
claimed dealing takes blocks in chunks: each process then takes the next chunk that no process has
taken. Under the static dealing every block is whole.

A divided run fails as a whole when a block, or a chunk of one, is missing. The message names the
process that owed or claimed it and gives the last line of its output, and the combining run never
starts. A run that fails or is stopped keeps every file its processes wrote. A run that succeeds
writes into its `record.json` what only the folders of its processes held ([The record of a
run](results-folder.md#the-record-of-a-run)) and then removes those folders, the claim files of the
claimed dealing, the block or chunk files, the file `block-chunks`, and the small files of the
search for b_max and of the projection and hard-sphere pass that its processes shared (below),
which leaves the eight files of a run as one process. With `--scratch zip` the block or chunk files,
`block-chunks`, and the files of the search and of the pass are packed into `blocks.zip` instead, and unpacked into the run directory they let the program
repeat the combining run there; with `--scratch keep` every file stays. `mobcal clean` removes the
same files from the divided runs already in a folder, and it lists what it would remove until it is
given `--apply` ([`mobcal clean`](command-line.md#mobcal-clean)).

Every process repeats the part of the calculation that precedes its first trajectory, and the
combining run repeats it once more, except for two steps: the projection and hard-sphere pass in
helium, and the search for b_max where that search is long.

One process makes the projection and hard-sphere pass of each coordinate set for the whole run. It
leaves the result in a small file in the run directory, `hspass-*.dat`, and then takes blocks with
the others, which have moved their random numbers past those of the pass and started on the
trajectories at once. The combining run reads the file and reports the cross sections of the pass,
which are those of the run as one process. If the process that makes the pass stops before it has
finished, the combining run makes the pass itself.

Where the search for b_max is long the processes make it once, between them: a process that has run
a trajectory of the search leaves its result in a small file in the run directory, `b2max-*.dat`, which the other
processes and the combining run read. The package decides this from the size of the ion, the gas,
and the potential. The processes share the search for nearly every ion in nitrogen, and in helium
for an ion of more than about 140 atoms, or of more than about 110 under `2018-he`. The files save
a smaller ion little or no time, so each process makes its own. The
result is that of the run as one process either way, and each process prints the search as that
run does. `record.json` says which was done ([The record of a
run](results-folder.md#the-record-of-a-run)). The files of the search go with the block files once
the run succeeds.

A divided run therefore falls short of its number of processes by the part that is repeated, and a
run of whole blocks cannot finish before its costliest block of trajectories. To measure this
before the processes shared the search or took blocks in chunks, choline in nitrogen was run at 2
cycles, i.e., 80,000 trajectories, from 1 to 72 processes on one 36-core workstation (Windows 11,
MSYS2 gfortran 16.2.0, November 2026, under Philox with the claimed dealing, each time the shorter
of two runs; lab record, task 32). It took 810 s as one process and 420, 217, 118, 97, 56, and 54 s
divided among 2, 4, 8, 10, 20, and 40 processes, i.e., it ran 1.9, 3.7, 6.9, 8.3, 14.5, and 15.0
times faster. From 20 processes up the time was a floor that no number of processes lowered: the
6.6 s before the first trajectory, paid twice, and the 41 s of the costliest block. Divided among
72 processes, two to a core, the run took 63 s.

A 433-atom protein ion (from PDB 2MLT, 4+) reached its floor in the same way in those measurements.
In nitrogen it ran 12.2 times faster than as one process from 20 processes up (28,272 s, from one
run, to 2,310 s). In helium it ran 7.1 times faster among 36 (741 s to 104 s), since there the part
that every process repeats was 5 % of the run as one process and was paid twice: these measurements were made before the
projection and hard-sphere pass was made once. The gain of a run of whole blocks is therefore set by the costliest block and the repeated part, as fractions of the run, and not by the
number of processes.

Sharing the search shortens the repeated part. To measure by how much, the same protein ion was
run in nitrogen at the same 2 cycles before and after the change (the same workstation, December
2026; lab record, task 91). The search took each process 331 s or more before, whereas the
processes together finished it in 59 s among 10, 41 s among 20, and 44 to 46 s among 40. The run
took 3,371 s before and 2,729 s after among 10 processes, 2,205 s and 1,565 s among 20, and 2,237
to 2,256 s and 1,628 to 1,713 s among 40, with the same output.

Taking the blocks in chunks removes the floor of the costliest block. The gain is then set by the
repeated part, by the even share of the trajectories, and by the costliest chunk, which is no
smaller than a twentieth of the costliest block. At those 2 cycles in nitrogen, the package divides
the protein ion above into whole blocks among 10 processes and into chunks among 20 or 40.

To measure the gain, that ion was run at those settings in whole blocks and in chunks, one run of
each (the same workstation, December 2026, with the search shared in every run; lab record, task
93). Among 20 processes the run took 1,561 s in whole blocks and 1,380 s in chunks of 446
trajectories. Among 40 it took 1,681 s in whole blocks and 796 s in chunks of 223, and among 36,
i.e., one process to a core, it took 816 s in chunks of 248. The five runs gave the same output.
In whole blocks the costliest block took 1,518 s among 20 processes and 1,634 s among 40, whereas
the even share of the trajectories among 40 processes is about 780 s.

The programs of MOBCAL 2.3.1 are faster than those of the measurements above. On one 36-core
workstation (Windows 11, MSYS2 gfortran 16.2.0, December 2026, one run of each), the same protein
ion at the same 2 cycles took 108, 49, 29, and 19.4 s in helium divided among 4, 10, 20, and 36
processes, and 484 and 299 s in nitrogen divided among 20 and 36. Other processes used 1.1 % of the
workstation during the run of 19.4 s, and less than 1 % during the others.

### Dividing a run by hand

`mobcal run --split` and the window do everything described here. To divide a run without them,
start the programs directly, in folders laid out as the package lays them out. The example divides
choline in nitrogen among four processes:

1. Make the run directory, copy `Choline.mfj` into it, and render the element table and the
   settings there with `mobcal render-parameters n2 path/to/run` ([The rendered
   file](settings.md#the-rendered-file)).
2. Write `mobcal.in` in the run directory. The fourth line gives the number of processes and then
   0, which marks the combining run:

   ```
   Choline.mfj
   mobcal.out
   5013489 philox
   4 0
   ```

3. Make the folders `w01` to `w04` in the run directory, each with a copy of the four files. In
   the `mobcal.in` of each, change the fourth line to the number of processes, the number of that
   process, and the word `claim`, from `4 1 claim` in `w01` to `4 4 claim` in `w04`. Without the
   word, each process takes a fixed share of the blocks.
4. To have the processes share the search for b_max, make a file named `b2max-shared` in the run
   directory, above the folders of the processes. Only its name matters, and it can be empty.
   Without it each process makes the whole search itself. The result is the same with the file and
   without it.
5. In helium, except under the exp-6 potential, make an empty file named `hspass-shared` beside it
   to have one process make the projection and hard-sphere pass for all of them, and leave it there
   for the combining run. Without it each process makes the pass, and the combining run makes it
   once more. The result is again the same. For the trajectory method alone, make `hspass-none`
   there instead: no process then makes the pass ([The trajectory method
   alone](settings.md#the-trajectory-method-alone)).
6. To have the processes take the blocks in chunks, make a file named `block-chunks` beside it that
   holds the number of trajectories per chunk, e.g., `250`, and leave it there for the combining
   run. Only a process with the word `claim` takes chunks. They shorten a run whose costliest block
   takes longer than the even share, which this example does not need. The result is again the same
   either way.
7. Start the program of the gas, `mobcal_he` or `mobcal_n2`, once in each of the four folders, and
   wait until all four have ended. It takes no arguments and reads the files of the folder it is
   started in. `mobcal self-check` prints the folder that holds the two programs.
8. Move the files `block-*.dat`, or `chunk-*.dat` for a run in chunks, from the four folders into
   the run directory, and start the program there. This is the combining run, and its `mobcal.out`
   is the output of the calculation.

Before a calculation is repeated in the same run directory, delete the files `claim-*`,
`block-*.dat`, `chunk-*`, `b2max-*`, and `hspass-*` that the earlier one left, and `block-chunks`
unless the repeat is to take the same chunks. Then make `b2max-shared` and `hspass-shared` again. A claim file that is left there keeps its block or chunk from
every process, and the combining run then stops for want of it.

### The output of a divided run

A divided run adds differences of its own to the output of the program, the same ones for any
ion. The combined output carries one line per coordinate set recording the blocks it read, such as

```
 blocks of imp trajectories: integrated    0, read from files  400, empty    0 (worker  0 of 20)
```

together with a blank line. When the run took its blocks in chunks, a second line follows, such as

```
 chunks of    223 trajectories: integrated       0, read from files     400
```

and the first line counts each block read from its chunks as one block read. The diagnostic of a
trajectory that failed energy conservation (`energy not conserved`, two lines and the blank line
before them) is printed by the process that integrated it, in the output of that process, instead
of in the combined output. A run that succeeds copies each of those pairs, with the number of its
process, into the `diagnostics` list of the `split` block of its `record.json` before it removes
the folders of its processes. The `trajectory lost` line of a trajectory of the Monte Carlo is
likewise printed by the process that integrated it and is absent from the combined output, and a
run that succeeds copies each into the `lost` list of the same block. The lines of trajectories
lost in the search for b_max stay in the combined output, where the run as one process prints them.
The count of failed trajectories in the SUMMARY, and every number, are those of the run as one
process.

## How a batch uses the cores

The window, by default, and `mobcal run --split auto` choose how many runs are in flight at once
and how many processes each run is divided among, in one of three modes. The count is of physical
cores, not the logical processors that hyperthreading doubles: on a 40-core workstation, 80 runs
at once gave 1.28 to 1.36 times the trajectories per second of 40, and each run took about half
as long again.

- **Balanced**, the default and `--mode balanced`, runs as many runs at once as keeps each divided
  run at least 70 % efficient, where the efficiency is the time of the run as one process over the
  product of its number of processes and its divided time. On a 40-core workstation that is one
  choline run at a time in either gas, divided among 40 processes; at 2 cycles in place of 10 it is
  four at once in helium, each divided among 10. On 8 cores, choline runs one at a time.
- **Finish in order**, `--mode in-order`, runs one at a time, divided among every core it can use,
  so runs complete one after another and **Pause queue** waits only for the run in flight. Cores
  that a run cannot use take a second run.
- **Most throughput**, `--mode throughput`, runs one process per run when there are at least as
  many runs as cores, and otherwise starts every run at once, each divided among its share of the
  cores. It finishes a long batch soonest, and no run finishes before the first wave does.

A batch of no more runs than Balanced would put in flight runs them all at once, as Most
throughput does.

In every mode a run is divided among at most 40 processes, and only when that saves at least a
fifth of its time. A divided run gives the result of one process exactly, so the choice changes how
long a batch takes and never a number. Every process and the combining run repeat the part that
precedes the first trajectory, apart from the projection and hard-sphere pass, which one process
makes for all of them, and a search for b_max that they share, so a divided run takes at least twice
what is repeated. In the example of the 2000 release, which runs 25 trajectories per block, the
first 10 coordinate sets took 247 s as one process and 72 s divided among 10 ([Reproducing MOBCAL
2000](mobcal-2000.md)). Under the static
dealing a divided run also cannot finish before its costliest block of trajectories, the one at the
slowest velocity point, which costs 2.2 to 3.1 times the average block in helium and 4.0 to 4.6
times in nitrogen, so such a run is never divided among more processes than that block lets it use.
Under the claimed dealing the processes take the blocks in chunks where that block would hold them
up ([Divided runs](#divided-runs)), so there the limits are the 40 processes, the number of blocks,
and the fifth of the time that dividing must save.

## The estimate

Before a batch runs, the window and `mobcal run` say how the batch will run and about how long it
will take. The estimate comes from the timings of the table above ([What a run
costs](#what-a-run-costs)) and, in helium, of carbon globules of 100 and 300 atoms, for ions from
21 to 5,220 atoms in helium and from 21 to 1,236 atoms in nitrogen. It is a guide, not a promise,
and a faster or slower machine scales it. It reads the number of atoms and not the charge, and in
nitrogen it follows the protein ions, so for a singly charged ion of 100 to 1,000 atoms it is high:
1.3 times the time of the trajectories for the one such ion measured, of 104 atoms. When a process
spends a minute or more before its first trajectory, the estimate says how long. For the exp-6
methods the estimate comes from the second table, for ions from 21 to 433 atoms, and in nitrogen it
is likewise 1.2 to 1.6 times the time of the trajectories for a singly charged ion of 100 to 300
atoms.
