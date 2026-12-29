# Running on a cluster

To run a batch on a computing cluster, submit `mobcal run` as a job that holds one node, or part
of one, under the batch scheduler of the cluster. The command starts its programs as processes
on the node it runs on and needs no MPI, so one job is one node at most; a study larger than a
node splits into jobs by input or by seed, each with the same results folder. The examples on
this page are for Slurm, and the rules they follow hold for any scheduler that confines a job to
the processors it allocates.

## Installing on a cluster

To install MOBCAL for every node, unpack the Linux archive on a filesystem the nodes share, such
as your home directory, as on any Linux machine ([Installing MOBCAL](install.md#linux-x86-64)).
The compute nodes need no compiler, no Python, and no network connection: the helium and
nitrogen programs are linked statically, and the `mobcal` command carries its own Python. They do
need a processor with the AVX2 and FMA instructions ([Installing MOBCAL](install.md#linux-x86-64)).
Then check the installation on a compute node:

```
srun --cpus-per-task=1 --time=10 $HOME/mobcal-<version>/mobcal self-check --choline
```

The check runs the 2012 choline input in helium and compares the cross sections with those of
the 2012 release, in a few minutes on one core.

## A job script

A job script for one batch on 16 cores of a node:

```bash
#!/bin/bash
#SBATCH --job-name=ccs
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --time=1-00:00:00

export PATH="$HOME/mobcal-<version>:$PATH"
cd "$SLURM_SUBMIT_DIR"
exec mobcal run ions/*.mfj --seeds 1,2,3 --out runs --skip-done
```

Submitted with `sbatch` from the folder that holds `ions/`, it runs every ion at three seeds, 16
runs at a time, into `runs/` beside them. For a whole node, replace `--cpus-per-task=16` with
`--exclusive`. The options are those of `mobcal run` on any machine ([The command
line](command-line.md#mobcal-run)), and `--split auto` divides runs among the cores of the job as
it does among the cores of a workstation ([Divided runs](large-ions.md#divided-runs)).

The script starts `mobcal run` with `exec`, and it must, or a time limit loses the batch
([Time limits and resuming](#time-limits-and-resuming)). With `--skip-done` on the command, the
same script submitted again finishes whatever an earlier job left.

## How many runs at once

On Linux, `mobcal run` counts the processors that the job may use, not those of the node: by
default it starts one run per physical core in the processor set of the job. The count is of
physical cores for the reason it is on a workstation, where twice as many runs as cores gave 1.28
to 1.36 times the trajectories per second and made each run take about half as long again ([How
a batch uses the cores](large-ions.md#how-a-batch-uses-the-cores)). In a 4-core job on a node of
2 × 14 cores with hyperthreading, the job holds both hardware threads of each of its 4 cores, 8
logical processors, and `mobcal run` starts 4 runs; on the same node in a whole-node job, 28.

How a core is counted depends on the scheduler. Where it counts a core as a CPU, as above,
`--cpus-per-task=16` is 16 cores and 16 runs. Where it counts each hardware thread as a CPU,
`--cpus-per-task=16` can be 8 cores with both threads each, and `mobcal run` starts 8;
`--hint=nomultithread` asks for one thread of each core, so that 16 CPUs are 16 cores.
`--workers N` sets the count outright, whatever the scheduler counts.

A scheduler that does not confine a job to its processors lets every job see the whole node, and
`mobcal run` then counts the cores of the node. To tell which kind a cluster is, run
`srun --cpus-per-task=4 nproc`: a confined job prints 4, or 8 where each core brings two
threads, and an unconfined one prints the processors of the node. On an unconfined cluster, give
the count to every batch:

```
exec mobcal run ions/*.mfj --out runs --skip-done --workers "$SLURM_CPUS_PER_TASK"
```

## Where the results folder lives

Keep the results folder on the shared filesystem, as in the script above. Node-local scratch
space is faster for the files that the processes of a divided run write, but by little: a choline
run divided among 28 processes took 13.0 to 13.4 s with its results folder on a shared
filesystem and 12.0 s on the local disk of the node, and a nitrogen run 194 s against 193 s, a
fixed 1 to 2 s per divided run. These runs were made before the processes of a divided run shared
the search for b_max, which in nitrogen adds files to the results folder ([Divided
runs](large-ions.md#divided-runs)). Note that a scheduler usually deletes the scratch folder of a job
when the job ends, however it ends, so a results folder there is lost at a time limit, with the
records that `--skip-done` resumes from, unless the script copies it back in time.

For a batch of many short divided runs, where those seconds add up, a script can run in scratch
and copy the folder back as the job ends. `$TMPDIR` is the scratch folder of the job on clusters
that set it:

```bash
export PATH="$HOME/mobcal-<version>:$PATH"
cd "$SLURM_SUBMIT_DIR"
mkdir -p runs && cp -r runs "$TMPDIR/"
mobcal run ions/*.mfj --split auto --out "$TMPDIR/runs" --skip-done &
pid=$!
trap 'kill -TERM $pid; wait $pid; cp -r "$TMPDIR/runs/." runs/; exit' TERM
wait $pid
cp -r "$TMPDIR/runs/." runs/
```

The copy back has to finish in the time the scheduler allows between its first signal and the
end of the job, 30 s by default in Slurm (`KillWait`).

## Time limits and resuming

When a job reaches its time limit or is cancelled with `scancel`, Slurm sends SIGTERM to every
process of the job, and `mobcal run` stops the batch as the **Stop** of the window does
([Running, the queue and stopping](window.md#running-the-queue-and-stopping)): it ends the
programs running, records every run that did not finish as `stopped`, writes `summary.csv` and
`summary.json`, and exits with status 143. In a batch of 8 choline runs stopped by `scancel`, the
summary was written 0.14 s after the signal. Ctrl+C in a terminal, or `srun` in one, does the
same and exits with status 130. To finish the batch, submit the same script again: `--skip-done`
leaves out the runs that are complete, and every stopped run starts again from its first
trajectory. A run that takes longer than the time limit therefore never finishes, so set
`--time` above the longest run, or divide the run among more processes.

The `exec` matters because of the shell. A job script runs in a shell, the shell exits on
SIGTERM, and Slurm then ends every process left in the job at once, before `mobcal run` has
written anything. Started on a plain line of the script, a cancelled batch left neither a summary
nor a single record; started with `exec`, `mobcal run` replaces the shell and has the whole
interval until the end of the job. The script with a `trap` above serves where the shell has
more to do afterwards: the shell waits for `mobcal run` under the trap and exits only when it
has. `mobcal run` ignores a second SIGTERM, which a trap or `srun` sends on top of that of the
scheduler.

`mobcal run` exits with status 0 when every run completed, 1 when any run failed, and 128 plus the
number of the signal when a signal stopped it, so a script that goes on to further commands with
`&&` stops after a batch that did not finish ([The results folder](results-folder.md#a-run-that-fails)).
