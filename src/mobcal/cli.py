"""The ``mobcal``, ``ccs-ion`` and ``ccs-result`` commands.

``mobcal`` runs calculations and looks after the installation; ``ccs-ion`` and ``ccs-result``
work on the files of a calculation and are named for their formats (``mobcal.io.ion``,
``mobcal.io.result``), as the formats are named for the quantity and not the program. Each is
a console script of the package and an executable of the installed program; the frozen
executables share one entry script, which picks the command by its own name.

    mobcal version
    mobcal self-check [--choline] [--report PATH]
    mobcal build [--gas he|n2] [--out DIR]
    mobcal run INPUT [INPUT ...] [--method KEY|PATH] [--seeds N[,N...]]
               [--rng philox|ranlux] [--parameters PATH|NAME]
               [--workers N] [--split W|auto] [--mode in-order|balanced|throughput]
               [--dealing static|claimed] [--out DIR]
               [--skip-done] [--scratch delete|zip|keep] [--result-ion embed|reference]
               [--temperature T]
               [--imp N] [--itn N] [--inp N] [--inum N] [--inor N] [--tm-only]
    mobcal clean DIR [DIR ...] [--scratch delete|zip] [--apply]
    mobcal methods-text PATH [PATH ...]
    mobcal gui [--check]
    mobcal render-parameters he|n2 [DIR] [--method KEY|PATH] [--parameters PATH|NAME]
    ccs-ion import SOURCE [--charges KEY|uniform] [--net-charge Q] [--gas he|n2|both]
                   [--mmff94] [-o OUT.ion.json] [--force]
    ccs-ion type ION.ion.json --smiles SMILES [-o OUT.ion.json] [--force]
    ccs-ion export ION.ion.json [--gas he|n2|both] [--parameters PATH|NAME] [-o OUT.mfj]
                   [--force]
    ccs-result unpack RESULT.result.json [-o DIR] [--force]

``run`` takes input files, ``.mfj`` or ion files (paths or globs), makes one job per input and
seed, prints how they will use the cores and about how long they will take
(``mobcal.estimate``), runs them ``--workers`` at a time through ``mobcal.run``, prints each
as it lands, and writes
``summary.csv`` and ``summary.json`` covering every run in the output folder, which can hold a
whole study. It refuses a batch in which two inputs would take the same run directory and a run
whose directory holds a different input of the same name, and with ``--skip-done`` leaves out
the runs the folder already holds complete. Ctrl+C or SIGTERM
(``kill``, a batch scheduler's time limit or cancel) stops the batch as the window's Stop does:
the running binaries are killed, every run not finished is recorded stopped, the summary
files are written, and the exit status is 128 plus the signal's number; a second Ctrl+C ends
the program at once, a second SIGTERM is ignored. In a batch job's script it is started with
``exec``, or under a ``trap`` that waits for it: the scheduler kills what is left of a job step
the moment the script's own shell exits, and the shell exits on SIGTERM. With ``--split W``
each calculation runs across W processes and reports the serial result exactly; ``--split
auto`` lets ``mobcal.estimate.allocate`` choose the runs in flight and each run's split, in
the ``--mode`` given (balanced by default); ``--mode`` alone implies ``--split auto``, and with
``--split W`` it is refused.
``--method`` picks the method (``mobcal.methods``), which carries the gas: a shipped one by its
key, ``2012-philox-he`` by default, ``2012-he``, ``2012-n2``, ``2012-philox-n2``, ``2000-he``,
``2018-he`` or ``2018-n2`` (the exp-6 potential, whose runs refuse an input without the mass and
MMFF94 parameters of its atoms, ``mobcal.io.exp6``), or a method file, ``NAME.method.json``, by
its path. Both gases is two commands. A table,
generator or setting given beside it overrides it, and the run records ``custom``, or the
shipped method the fields make.
``--rng`` picks the random number generator: Philox4x32-10, or ``ranlux``, the 2012 generator,
which with the 2012 seed reproduces the 2012 numbers (``mobcal.run.DEFAULT_RNG`` says why the
driver's default is not the run file's). With ``--parameters PATH`` every run uses that element
table instead of the method's, checked the same way and recorded the same way; it must be a
table for the method's gas. ``--parameters NAME`` picks a shipped set by name (``2000``, the
Jarrold group's 2000 helium table; ``2018``, the constants of the exp-6 potential;
``2012``, the default for each gas, ``mobcal.parameters.tables``). The six single-value options
(the temperature and the five sampling counts, ``mobcal.settings``) override the method's
settings value by value; a set of settings to keep is a method file. ``--tm-only`` leaves the
projection and hard-sphere pass out of helium runs on an element table, which then report TM
alone, and changes nothing elsewhere (``mobcal.run.Job.tm_only``). Its exit status is 1 if
any run failed.
``import`` writes an ion file, ``OUT.ion.json`` (``mobcal.io.ion``), from an ORCA or Gaussian
output or an ``.xyz`` with the charges named by ``--charges`` (refused, listing what the file
holds, until one is named), its provenance record inside it; ``mobcal.io.structure`` says what
it reads and refuses, and an output of a version the import is not tested on is taken with a
warning. With ``--gas he`` or ``n2`` an element only that gas's table holds is taken; by default
the file must run in both. ``--mmff94``, for the exp-6 methods, asks instead that each element
have an MMFF94 type, which is the same for both gases. A ``.mfj``, the 2012 layout or the nine
columns of MobCal-MPI or of the 2018 MMFF94 programs, is
taken with its own charges (``--charges`` and ``--net-charge`` are refused), and written as
``SOURCE-STEM.ion.json`` by default.
``type`` writes the ion file again with the MMFF94 type of each atom, assigned by RDKit from a
SMILES of the ion (``mobcal.io.smiles``), and prints the types.
``export`` writes the ``.mfj`` the 2012 program reads from an ion file, each element's key from
the table of each gas asked for (both by default, which must agree), as a run stages it; with
``--parameters 2018``, the nine columns the 2018 exp-6 programs read, which are the same for
both gases.
``--scratch`` says what a split run that succeeds keeps of its workers' files
(``mobcal.run.SCRATCH_MODES``); ``clean`` applies the same rule to finished split runs already
on disk, a dry run unless ``--apply`` (``mobcal.clean``).
``--result-ion`` says whether each run's ``NAME.result.json`` embeds the ion document or
names the file alone (``mobcal.run.RESULT_ION_MODES``, docs/result-file.md).
``unpack`` writes a result file's ion and method back as an ion file and a method file,
checks them against the hashes the result recorded (``mobcal.io.result.unpack``), prints the
seed of the run on a line of its own, and prints the command that runs the calculation again,
which passes that seed; it refuses a result that names its ion by
reference, and every refusal exits 1.
``methods-text`` prints the methods paragraph and its references for the runs in the run
directories, folders or result files named (``mobcal.methods.text``).
``render-parameters`` writes ``parameters.tab`` and ``settings.tab`` into a directory, as the
driver does into each run directory, for running the program there by hand: the 2012 settings
and the gas's default table, or with ``--method`` that method's (which must be for the gas),
and with ``--parameters`` that table. ``self-check`` is
``mobcal.selfcheck``.
``build`` needs a source checkout; an installed copy carries binaries built in CI. ``gui``
opens the window (``mobcal.app``), which is imported only then: this module imports no Qt.
"""

from __future__ import annotations

import argparse
import dataclasses
import glob
import os
import re
import signal
import sys
from pathlib import Path

from mobcal import ROOT, __version__, estimate, fortran, methods, options, parameters, settings
from mobcal.batch import AUTO, CLASH, DEFAULT_SEED, DONE, Batch, BatchError, prior, shared
from mobcal.io.infile import DEALINGS, DEFAULT_DEALING, GENERATORS
from mobcal.parameters import tables
from mobcal.run import (
    DEFAULT_RESULT_ION,
    DEFAULT_RNG,
    DEFAULT_SCRATCH,
    RESULT_ION_MODES,
    SCRATCH_MODES,
    Job,
    Result,
    Stop,
    run_many,
    stop_on_signals,
)

DEFAULT_OUT = Path("runs")


def _split(text: str) -> int | str:
    if text == AUTO:
        return AUTO
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--split takes a number of processes or {AUTO}, "
                                         f"not {text!r}") from None


def _seeds(text: str) -> list[int]:
    try:
        seeds = [int(s) for s in text.replace(",", " ").split()]
    except ValueError:
        raise argparse.ArgumentTypeError(f"seeds must be integers: {text!r}") from None
    if not seeds:
        raise argparse.ArgumentTypeError("no seeds given")
    return seeds


def expand_inputs(patterns: list[str]) -> list[Path]:
    """Each argument as a path if it exists, else as a glob; duplicates dropped, order kept."""
    found: list[Path] = []
    for pat in patterns:
        matches = [Path(pat)] if os.path.exists(pat) else [Path(m) for m in sorted(glob.glob(pat))]
        if not matches:
            raise FileNotFoundError(f"no input matches {pat!r}")
        found += [m for m in matches if m not in found]
    return found


def _settings_default() -> str:
    """The run settings without options, for the group's description."""
    d = settings.DEFAULTS

    def own(key: str) -> str:
        return f"under {key}, " + " and ".join(
            f"{v:g} K" if k == "temperature" else f"{k} {v}"
            for k, v in methods.get(key).overrides().items())

    return (f"temperature {d.temperature:g} K, "
            + ", ".join(f"{k} {getattr(d, k)}" for k in settings.COUNTS)
            + "); " + "; ".join(own(k) for k in ("2000-he", "2018-he"))
            + "; or " + own("2018-n2"))


def _commands(prog: str, description: str):
    """A parser for ``prog`` with a required subcommand, and the function that adds one."""
    ap = argparse.ArgumentParser(prog=prog, description=description)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def command(name: str, help: str, description: str | None = None) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help, description=description or help)
    return ap, command


def parser() -> argparse.ArgumentParser:
    ap, command = _commands("mobcal", "Collision cross sections by the trajectory method: the "
                            "2012 MOBCAL Fortran, run many calculations at a time.")

    command("version", "Print the package version and the commit it was built from.")

    c = command("self-check", "Check that this copy can compute a cross section.")
    c.add_argument("--choline", action="store_true",
                   help="Also run the 2012 choline input in helium and compare it with the 2012 "
                        "output, about 2 min.")
    c.add_argument("--report", type=Path, metavar="PATH",
                   help="Write the report to this file as well.")

    b = command("build", "Compile the helium and nitrogen programs with gfortran, from a "
                "source checkout.",
                "Compile the helium and nitrogen programs with gfortran, from a source "
                "checkout. An installed copy carries its programs and refuses this command.")
    b.add_argument("--gas", choices=fortran.GASES, help="One gas. Default: both.")
    b.add_argument("--out", type=Path, default=ROOT / "build" / "fortran",
                   metavar="DIR",
                   help="The output directory. Default: build/fortran/.")

    r = command("run", "Run calculations in parallel.",
                "Run calculations in parallel. Ctrl+C, or SIGTERM from kill or from a batch "
                "scheduler at a time limit or a cancel, stops the batch: the programs running "
                "are ended, every run that did not finish is recorded stopped, the summary files "
                "are written, and the command exits with status 128 plus the number of the "
                "signal. The same command with --skip-done runs what is left. Before a batch "
                "starts, the program of its gas is checked: it must be the file recorded when it "
                "was built, from the sources this version of MOBCAL carries. One that does not "
                "check is refused with exit status 2, and the message says to run mobcal build "
                "or, in an installed copy, to reinstall. A program in the directory that "
                "MOBCAL_BIN_DIR names runs all the same, with a warning, and the record of each "
                "run lists what does not check.")
    r.add_argument("inputs", nargs="+", metavar="INPUT", help=options.cli_help("inputs"))
    r.add_argument("--method", default=methods.DEFAULT, metavar="KEY|PATH",
                   help=options.cli_help("method", methods.DEFAULT))
    r.add_argument("--seeds", type=_seeds, default=None, metavar="N[,N...]",
                   help=options.cli_help("seeds", f"the seed of the method, {DEFAULT_SEED} under a "
                                         "method without one"))
    r.add_argument("--rng", choices=sorted(GENERATORS, key=lambda g: g != DEFAULT_RNG),
                   default=None,
                   help=options.cli_help("rng", f"that of the method, {DEFAULT_RNG} under "
                                         f"{methods.DEFAULT}"))
    r.add_argument("--workers", type=int, default=None, metavar="N",
                   help=options.cli_help("workers", "the number of cores divided by the "
                                         "processes per run, or under --split auto, the "
                                         "number it chooses"))
    r.add_argument("--split", type=_split, default=None, metavar="W|auto",
                   help=options.cli_help("split", "1, one process per calculation"))
    r.add_argument("--mode", choices=list(estimate.MODES), default=None,
                   help=options.cli_help("mode", estimate.DEFAULT_MODE))
    r.add_argument("--dealing", choices=list(DEALINGS), default=None,
                   help=options.cli_help("dealing", DEFAULT_DEALING))
    r.add_argument("--parameters", default=None, metavar="PATH|NAME",
                   help=options.cli_help("parameters",
                                         f"that of the method, {parameters.DEFAULT} under "
                                         f"{methods.DEFAULT}"))
    r.add_argument("--out", type=Path, default=DEFAULT_OUT, metavar="DIR",
                   help=options.cli_help("out", f"{DEFAULT_OUT}/"))
    r.add_argument("--skip-done", action="store_true",
                   help="Leave out the runs the results folder already holds complete.")
    r.add_argument("--scratch", choices=SCRATCH_MODES, default=DEFAULT_SCRATCH,
                   help="What a divided run that succeeds keeps of the files its processes "
                        "wrote. Delete removes the folder of each process, the claim files, "
                        "the block files, each for a whole block or a chunk of one, and the "
                        "files of the search for b_max and of the projection and hard-sphere "
                        "pass that the processes shared, with the file block-chunks, after "
                        "writing what only those folders held into the record.json of the run. "
                        "Zip does the same but packs the block files, those of the search and of "
                        "the pass, and block-chunks into blocks.zip, which unpacked into the "
                        "run directory lets the program redo the combining step there. Keep "
                        "leaves every file. A run that fails or is stopped keeps every file "
                        "whatever this says. delete, zip, or keep. "
                        f"Default: {DEFAULT_SCRATCH}.")
    r.add_argument("--result-ion", choices=RESULT_ION_MODES, default=DEFAULT_RESULT_ION,
                   help=options.cli_help("result_ion", DEFAULT_RESULT_ION))
    r.add_argument("--tm-only", action="store_true", help=options.cli_help("tm_only"))
    s = r.add_argument_group(
        "run settings", "The temperature and the five sampling counts the 2012 programs "
        "compiled in. Without these, every run uses the values of its method: the 2012 values ("
        f"{_settings_default()}.")
    s.add_argument("--temperature", type=float, default=None, metavar="T",
                   help=options.cli_help("temperature"))
    for name in settings.COUNTS:
        s.add_argument(f"--{name}", type=int, default=None, metavar="N",
                       help=options.cli_help(name))

    k = command("clean", "Remove the files the processes of finished divided runs left, as a "
                "run does itself when it succeeds.")
    k.add_argument("paths", nargs="+", type=Path, metavar="DIR",
                   help="Run directories, or folders of them.")
    k.add_argument("--scratch", choices=("delete", "zip"), default="delete",
                   help="Delete the block files, each for a whole block or a chunk of one, and "
                        "the files of the search for b_max and of the projection and "
                        "hard-sphere pass that the processes shared, with the file "
                        "block-chunks, or pack them into blocks.zip in each run directory. "
                        "The folder of each process and the claim files go either way. "
                        "Default: delete.")
    k.add_argument("--apply", action="store_true",
                   help="Remove the files. Without it, the command lists what it would remove "
                        "and removes nothing.")

    g = command("gui", "Open the window.")
    g.add_argument("--check", action="store_true",
                   help="Open the window, close it, and exit 0: a test that it starts.")

    t = command("methods-text", "Print the methods paragraph for runs.",
                options.cli_help("methods_text"))
    t.add_argument("paths", nargs="+", type=Path, metavar="PATH",
                   help="Run directories, folders of them, result files (NAME.result.json), "
                        "or folders of result files.")

    p = command("render-parameters", "Write the table and the settings the program "
                "reads into a directory, for running the program there by hand.")
    p.add_argument("gas", choices=fortran.GASES, metavar="GAS",
                   help="The gas whose table is written: he or n2.")
    p.add_argument("dir", type=Path, nargs="?", default=Path("."), metavar="DIR",
                   help="Where to write parameters.tab and settings.tab. Default: the current "
                        "directory.")
    p.add_argument("--method", default=None, metavar="KEY|PATH",
                   help="Write the table and settings of this method, a shipped method by its key "
                        "or a method file by its path; it must be a method for the gas. Default: "
                        "the default table for the gas and the 2012 settings.")
    p.add_argument("--parameters", default=None, metavar="PATH|NAME",
                   help="Write this TOML file, or this shipped table by name "
                        f"({options.set_names()}), instead of the table of the method or the "
                        "default table for the gas.")
    return ap


def ion_parser() -> argparse.ArgumentParser:
    ap, command = _commands("ccs-ion", "Ion files, the ccs-ion format: write one from a "
                            "structure, or the .mfj the programs read from one.")

    m = command("import", "Write an ion file from an ORCA output, a Gaussian output, or an "
                ".xyz file, with the charges you name, or from a .mfj, with its own.")
    m.add_argument("source", type=Path, metavar="SOURCE",
                   help="An ORCA output, a Gaussian output, an .xyz file (a Tinker .xyz with "
                        "MMFF94 atom types included, with the .key beside it), or a .mfj (the "
                        "2012 layout, or the nine columns of MobCal-MPI or of the 2018 MMFF94 "
                        "programs).")
    m.add_argument("--charges", metavar="KEY", help=options.cli_help("charges"))
    m.add_argument("--net-charge", type=int, default=None, metavar="Q",
                   help=options.cli_help("net_charge"))
    m.add_argument("--gas", choices=(*fortran.GASES, "both"), default="both",
                   help="Whose element table the atoms must be in. Default: both.")
    m.add_argument("--mmff94", action="store_true",
                   help="Check that each element has an MMFF94 type, which the methods 2018-he "
                        "and 2018-n2 need, instead of a row in the element table of a gas. "
                        "Chlorine, bromine, and iodine have types and no row.")
    m.add_argument("-o", "--out", type=Path, default=None, metavar="OUT.ion.json",
                   help="The ion file to write. Default: SOURCE-STEM_KEY.ion.json in the "
                        "current directory, or SOURCE-STEM.ion.json for a .mfj.")
    m.add_argument("--force", action="store_true",
                   help="Replace OUT.ion.json if it exists.")

    t = command("type", "Assign the MMFF94 type of each atom of an ion file from a SMILES of the "
                "ion, with RDKit, for the exp-6 potential.")
    t.add_argument("ion", type=Path, metavar="ION.ion.json", help="The ion file.")
    t.add_argument("--smiles", required=True, metavar="SMILES",
                   help="A SMILES of the ion as charged, its protonation site included, in quotes. "
                        "It gives the bond orders and formal charges; the geometry must have the "
                        "same bonds.")
    t.add_argument("-o", "--out", type=Path, default=None, metavar="OUT.ion.json",
                   help="The ion file to write. Default: ION_mmff94.ion.json beside the ion file.")
    t.add_argument("--force", action="store_true", help="Replace OUT.ion.json if it exists.")

    x = command("export", "Write the .mfj the programs read from an ion file.")
    x.add_argument("ion", type=Path, metavar="ION.ion.json", help="The ion file.")
    x.add_argument("--gas", choices=(*fortran.GASES, "both"), default="both",
                   help="Whose element table gives each element its key; with both, each "
                        "element must be in both tables. Default: both.")
    x.add_argument("--parameters", default=None, metavar="PATH|NAME",
                   help="This TOML file, or this shipped table by name "
                        f"({options.set_names()}), instead of the default table for the gas. "
                        "With 2018, the file has the nine columns the 2018 programs read: x, y, "
                        "z, mass, charge, and the MMFF94 parameters alpha, N, A, and G, as the "
                        "ion file gives them or looked up from its MMFF94 types.")
    x.add_argument("-o", "--out", type=Path, default=None, metavar="OUT.mfj",
                   help="The file to write. Default: ION.mfj beside the ion file.")
    x.add_argument("--force", action="store_true", help="Replace OUT.mfj if it exists.")
    return ap


def result_parser() -> argparse.ArgumentParser:
    ap, command = _commands("ccs-result", "Result files, the ccs-result format: write the "
                            "inputs of a calculation back from its result file.")

    u = command("unpack", "Write the ion and method of a result file back as files, to run the "
                "calculation again.",
                "The ion file and the method file of a calculation, written from its result file, "
                "which holds both, so that the calculation can be run again from the result file "
                "alone. Each file is checked against the SHA-256 the result file records, and the "
                "ion against the input the program read. A result file that names its ion by "
                "reference holds no ion to write and is refused. Writes NAME.ion.json and "
                "NAME.method.json, and prints the seed of the run and the command that runs the "
                "calculation again at that seed.")
    u.add_argument("result", type=Path, metavar="RESULT.result.json", help="The result file.")
    u.add_argument("-o", "--out", type=Path, default=Path("."), metavar="DIR",
                   help="The folder to write the two files into. Default: the current "
                        "directory.")
    u.add_argument("--force", action="store_true",
                   help="Replace a file of the same name that holds something else.")
    return ap


REFERENCE = Path("docs") / "command-line.md"
REFERENCE_WIDTH = 88  # the usage lines' wrap, fixed so the page does not follow the terminal
REFERENCE_OPENING = (
    "`mobcal` is the command line of MOBCAL, one command with a subcommand for each task. "
    "Everything the window does, the command line does too, by the same rules and with the "
    "same records ([The window](window.md)), and it also checks an installation and builds "
    "the programs from source. Two more commands work on the files of a calculation, and "
    "each is named for its format, as the formats are named for the quantity and not the "
    "program: `ccs-ion` writes an ion file from a structure and a `.mfj` from an ion file, "
    "and `ccs-result` writes the ion and the method of a result file back as files. The three "
    "run in any terminal once the installation folder is on the `PATH`, which the Windows "
    "installer offers to do, and in the **MOBCAL command prompt** of the Windows Start menu "
    "either way ([Installing MOBCAL](install.md)). On a cluster, `mobcal run` is the command of "
    "a batch job on one node ([Running on a cluster](cluster.md)). The options of `mobcal run` and "
    "`ccs-ion import` that the window also sets carry the same descriptions as its tooltips, "
    "from one table in the package, so the two say the same thing about every setting they "
    "share. A command and its subcommand with `-h`, such as `mobcal run -h`, print the "
    "section of this page for that subcommand.")


def programs() -> dict[str, argparse.ArgumentParser]:
    """The three commands' parsers, by the name a user types."""
    return {"mobcal": parser(), "ccs-ion": ion_parser(), "ccs-result": result_parser()}


def _code(help: str) -> str:
    """A help string for the page: argparse's escapes undone, option names as code."""
    return re.sub(r"(?<![\w`])(--[a-z][\w-]*)", r"`\1`", help.replace("%%", "%"))


def reference() -> str:
    """``docs/command-line.md``: every subcommand's usage and arguments, from the parser.
    ``tools/make_command_line.py`` writes it and a test holds the committed page to it."""
    # argparse keeps its subcommands and groups in private attributes, stable since 2.7.
    subs = {}
    for prog, ap in programs().items():
        sub = next(a for a in ap._actions if isinstance(a, argparse._SubParsersAction))
        short = {a.dest: a.help for a in sub._choices_actions}
        subs.update({(prog, name): (p, short[name]) for name, p in sub.choices.items()})
    lines = ["# The command line", "",
             "<!-- Generated by tools/make_command_line.py from the argument parsers in "
             "src/mobcal/cli.py and the descriptions in src/mobcal/options.py. Edit those and "
             "run the tool; a test fails while this page differs from what it writes. -->", "",
             REFERENCE_OPENING, ""]
    lines += [f"- [`{prog} {name}`](#{prog}-{name}): {short}"
              for (prog, name), (_, short) in subs.items()]
    for (prog, name), (p, _) in subs.items():
        p.formatter_class = lambda prog: argparse.HelpFormatter(prog, width=REFERENCE_WIDTH)
        lines += ["", f"## {prog} {name}", "", _code(p.description), "", "```",
                  p.format_usage().strip(), "```"]
        fmt = argparse.HelpFormatter(p.prog)
        for g in p._action_groups:
            acts = [a for a in g._group_actions if a.dest != "help"]
            if not acts:
                continue
            if g.title not in ("positional arguments", "options"):
                lines += ["", f"### {g.title[0].upper()}{g.title[1:]}"]
                if g.description:
                    lines += ["", g.description]
                lines.append("")
            elif lines[-1] == "```":
                lines.append("")
            lines += [f"- `{fmt._format_action_invocation(a)}`: {_code(a.help or '')}"
                      for a in acts]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)

    if args.cmd == "version":
        commit = fortran.short_commit(fortran._commit())
        print(f"{__version__} ({commit})" if commit else __version__)
        return 0

    if args.cmd == "self-check":
        from mobcal import selfcheck
        return selfcheck.run(choline=args.choline, report=args.report)

    if args.cmd == "build":
        if fortran.frozen():
            print("error: this is an installed copy, which carries the binaries built for it "
                  f"in {fortran.binary_dir()}; `mobcal build` needs a source checkout",
                  file=sys.stderr)
            return 2
        problems = fortran.verify_sources()
        if problems:
            print("refusing to build: fortran/ is not the pinned code", file=sys.stderr)
            for p in problems:
                print("  " + p, file=sys.stderr)
            return 2
        print(fortran.describe())
        for gas in ([args.gas] if args.gas else fortran.GASES):
            try:
                b = fortran.build(gas, args.out)
            except FileNotFoundError as e:
                print(f"error: {e}", file=sys.stderr)
                return 2
            print(f"built {b.binary}" + (f" ({b.warnings} warnings)" if b.warnings else ""))
        return 0

    if args.cmd == "run":
        return _run(args)

    if args.cmd == "clean":
        return _clean(args)

    if args.cmd == "gui":
        from mobcal.app import main as gui
        return gui(sys.argv[:1], check=args.check)

    if args.cmd == "methods-text":
        try:
            print(methods.text(methods.read_records(args.paths)), end="")
        except (OSError, ValueError, KeyError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        return 0

    if args.cmd == "render-parameters":
        try:
            st, table = settings.DEFAULTS, args.parameters
            if args.method is not None:
                m = methods.get(args.method)
                if m.gas != args.gas:
                    raise methods.MethodError(
                        f"{m.title} is a method for {parameters.GAS[m.gas]}, not "
                        f"{parameters.GAS[args.gas]}")
                st = m.settings
                if table is None:
                    table = m.job_table()
            ps = table if isinstance(table, tables.Table) else \
                tables.load(tables.path_for(table, args.gas), gas=args.gas)
            args.dir.mkdir(parents=True, exist_ok=True)
            out = ps.render(args.dir)
            out_s = st.render(args.dir)
        except (parameters.ParameterError, methods.MethodError, OSError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        held = "the exp-6 constants" if tables.is_exp6(ps) else f"{len(ps.elements)} elements"
        print(f"wrote {out}: {ps.name}, {held}, from "
              + (str(ps.path) if ps.path is not None else f"the method {args.method}"))
        print(f"wrote {out_s}: " + ("the 2012 settings" if st.is_default else
                                    " ".join(f"{k}={v:g}" for k, v in st.values().items())))
        return 0

    return 1


def ccs_ion(argv: list[str] | None = None) -> int:
    """The ``ccs-ion`` command."""
    args = ion_parser().parse_args(argv)
    return {"import": _import, "type": _type, "export": _export}[args.cmd](args)


def ccs_result(argv: list[str] | None = None) -> int:
    """The ``ccs-result`` command."""
    return _unpack(result_parser().parse_args(argv))


COMMANDS = {"mobcal": main, "ccs-ion": ccs_ion, "ccs-result": ccs_result}  # by executable name


def _checked(gases: tuple[str, ...]) -> str:
    """How ``ccs-ion import`` says what it checked the elements in."""
    from mobcal.io import structure
    if structure.MMFF94 in gases:
        return "with an MMFF94 type"
    return (f"in the {' and '.join(parameters.GAS[g] for g in gases)} table"
            f"{'s' if len(gases) > 1 else ''}")


def _import(args: argparse.Namespace) -> int:
    from mobcal.io import structure
    gases = tuple(fortran.GASES) if args.gas == "both" else (args.gas,)
    if args.mmff94:
        gases = (structure.MMFF94,)
    if args.source.suffix.lower() == ".mfj":
        return _import_mfj(args, gases)
    try:
        s = structure.read(args.source)
        imp = structure.convert(s, args.charges, args.net_charge, gases)
        out = structure.write(imp, args.out or structure.default_name(args.source, args.charges),
                              overwrite=args.force)
    except (structure.StructureError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    for w in s.warnings:
        print(f"warning: {w}", file=sys.stderr)
    c = imp.record["charges"]
    print(f"wrote {out}: {imp.ion.atoms} atoms from {s.path.name}"
          + (f" ({s.program} {s.version})" if s.version else "")
          + f", {c['choice']} charges summing to {c['sum']:+.6f} (net charge "
          f"{c['net_charge']:+d}), every element {_checked(gases)}")
    return 0


def _import_mfj(args: argparse.Namespace, gases: tuple[str, ...]) -> int:
    from mobcal.io import structure
    given = [f for f, v in (("--charges", args.charges), ("--net-charge", args.net_charge))
             if v is not None]
    try:
        if given:
            raise structure.StructureError(
                f"{args.source.name}: a .mfj carries its charges, which the ion file keeps as "
                f"read; {' and '.join(given)} {'is' if len(given) == 1 else 'are'} not taken")
        imp = structure.from_mfj(args.source, gases)
        out = structure.write(imp, args.out or structure.default_name(args.source, None),
                              overwrite=args.force)
    except (structure.StructureError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    i = imp.ion
    layout = imp.record["source"]["program"]
    print(f"wrote {out}: {i.atoms} atoms, {len(i.conformers)} conformer"
          f"{'s' if len(i.conformers) > 1 else ''} from {args.source.name}"
          + (" (MobCal-MPI layout)" if layout == "MobCal-MPI" else
             " (2018 MMFF94 layout)" if i.per_atom else "")
          + f", {i.charge_mode} mode, "
          + (f"net charge {i.molecular_charge:+d}" if i.molecular_charge is not None
             else "no integer net charge")
          + f", every element {_checked(gases)}")
    return 0


def _type(args: argparse.Namespace) -> int:
    from mobcal.io import ion, smiles
    out = args.out or args.ion.with_name(f"{ion.stem(args.ion)}_mmff94{ion.SUFFIX}")
    try:
        if not ion.is_ion(args.ion) or not ion.is_ion(out):
            raise ion.IonError(f"{args.ion if not ion.is_ion(args.ion) else out}: `ccs-ion type` "
                               f"reads and writes ion files, named X{ion.SUFFIX}; `ccs-ion import` "
                               "makes one")
        typed = smiles.assign(ion.Ion.read(args.ion), args.smiles)
        i = dataclasses.replace(typed.ion, written=ion.now(), written_by=ion.written_by())
        i.write(out, overwrite=args.force)
    except (ion.IonError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"wrote {out}: the MMFF94 type of {i.atoms} atoms, assigned by {typed.program} from "
          f"{typed.smiles}\n  atom      type\n{typed.table()}")
    for atoms in typed.interchangeable:
        types = ", ".join(str(i.per_atom["mmff94_types"][k - 1]) for k in atoms)
        print(f"note: atoms {', '.join(map(str, atoms))} have the same bonds and got types "
              f"{types}; the SMILES does not say which atom is which", file=sys.stderr)
    return 0


def _export(args: argparse.Namespace) -> int:
    from mobcal.io import exp6, ion
    gases = tuple(fortran.GASES) if args.gas == "both" else (args.gas,)
    out = args.out or args.ion.with_name(ion.stem(args.ion) + ".mfj")
    try:
        i = ion.Ion.read(args.ion)
        held = [tables.load(tables.path_for(args.parameters, g), gas=g) for g in gases]
        written = {t.name: exp6.staged(i, t) for t in held}
        first = next(iter(written.values()))
        if any(text != first for text in written.values()):
            raise ion.IonError(f"the tables {' and '.join(written)} give an element different "
                               "keys; export for one gas")
        if out.exists() and not args.force:
            raise ion.IonError(f"{out} exists; not replacing it")
        out.write_bytes(first.encode("latin-1"))
    except (ion.IonError, parameters.ParameterError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    how = ("the nine columns of the 2018 MMFF94 programs" if tables.is_exp6(held[0]) else
           f"keys of the {' and '.join(repr(t.name) for t in held)} table"
           f"{'s' if len(held) > 1 else ''}")
    print(f"wrote {out}: {i.atoms} atoms, {len(i.conformers)} conformer"
          f"{'s' if len(i.conformers) > 1 else ''}, {how}")
    return 0


def _unpack(args: argparse.Namespace) -> int:
    from mobcal.io import result
    try:
        u = result.unpack(result.Result.read(args.result), args.out, args.force)
    except (result.ResultError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    def said(w: result.Written, what: str, mfj: bool = False) -> str:
        state = "found unchanged" if w.existed else "wrote"
        if mfj:
            check = "converted from the .mfj of the run, whose SHA-256 no ion file can have"
        elif w.recorded is None:
            check = "the run was given no file of it, only its values"
        elif w.renamed is not None:
            check = (f"the document of the file the run was given, renamed from {w.renamed!r} "
                     f"(SHA-256 {w.sha256[:12]}, that of the given file {w.recorded[:12]})")
        elif w.identical:
            check = "the same bytes as the file the run was given (SHA-256 matches)"
        else:
            check = (f"the same document as the file the run was given, laid out as MOBCAL "
                     f"writes it (SHA-256 {w.sha256[:12]}, that of the given file "
                     f"{w.recorded[:12]})")
        return f"{state} {w.path}: {what}, {check}"

    print(said(u.ion, "the ion", u.converted_from == "mfj"))
    print(said(u.method, "the method"))
    print(f"seed: {u.seed}, the seed of the run, which the command below passes as --seeds")
    if u.staged:
        print("checked: the .mfj this ion file gives for the element table of the method is the "
              "one the program read (SHA-256 matches)")
    for n in u.notes:
        print(f"note: {n}")
    print("to run it again:\n  " + u.command)
    return 0


class UsageError(ValueError):
    """Options that cannot make a batch; the message is the one the command prints."""


def batch_from_args(args: argparse.Namespace) -> Batch:
    """The batch ``mobcal run``'s options describe, checked but not run: what the window's
    form makes too. Raises UsageError."""
    try:
        inputs = expand_inputs(args.inputs)
    except FileNotFoundError as e:
        raise UsageError(str(e)) from None
    try:
        method = methods.get(args.method)
    except methods.MethodError as e:
        raise UsageError(str(e)) from None
    gas = method.gas
    # A shipped set's name stands for the gas's set of that name; a path, for one gas's table.
    try:
        tables.path_for(args.parameters, gas)
    except parameters.ParameterError as e:
        raise UsageError(str(e)) from None
    if args.parameters is not None and args.parameters not in tables.names():
        try:
            ps = tables.load(args.parameters)
        except parameters.ParameterError as e:
            raise UsageError(str(e)) from None
        if ps.gas != gas:
            raise UsageError(f"{args.parameters} is a table for {parameters.GAS[ps.gas]} and "
                             f"{method.title} is a method for {parameters.GAS[gas]}; run it "
                             f"with a {parameters.GAS[ps.gas]} method")
    # The method's settings, then single values.
    given = {k: getattr(args, k) for k in settings.NAMES}
    try:
        if any(v is not None for v in given.values()) or method.overrides():
            st = settings.resolve(**{**method.overrides(),
                                           **{k: v for k, v in given.items() if v is not None}})
        else:
            st = None
    except settings.SettingsError as e:
        raise UsageError(str(e)) from None
    s = st or settings.DEFAULTS
    if isinstance(args.split, int) and args.mode is not None:
        raise UsageError(f"--mode chooses under --split {AUTO}; --split {args.split} sets the "
                         "processes per run itself")
    if args.mode is not None and args.split is None:
        args.split = AUTO
    if isinstance(args.split, int) and not 1 <= args.split <= s.blocks_per_set:
        raise UsageError(f"--split takes a number of processes from 1 to {s.blocks_per_set} "
                         f"(itn {s.itn} * inp {s.inp} blocks per coordinate set) or {AUTO}")
    try:
        batch = Batch(tuple(inputs), args.out, method.ref,
                      seeds=None if args.seeds is None else tuple(args.seeds),
                      parameters=args.parameters, generator=args.rng, settings=st,
                      split=args.split, workers=args.workers, dealing=args.dealing,
                      result_ion=args.result_ion, tm_only=args.tm_only)
        batch.jobs()
    except (BatchError, ValueError) as e:
        raise UsageError(str(e)) from None
    return batch


def _run(args: argparse.Namespace) -> int:
    try:
        batch = batch_from_args(args)
        fortran.find_binary(batch.resolved_gas)
    except (UsageError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    programs = fortran.check_programs(batch.resolved_gas)
    if programs.refused:
        print(f"error: {programs.message}", file=sys.stderr)
        return 2
    if programs.problems:
        print(f"warning: {programs.message}", file=sys.stderr, flush=True)
    jobs = batch.jobs()

    same = shared(jobs)
    if same:
        for s in same:
            print(f"error: {s}", file=sys.stderr)
        print("error: rename the inputs or run them into different --out folders",
              file=sys.stderr)
        return 2
    found = prior(jobs)
    clashes = [f for f in found if f.kind == CLASH]
    if clashes:
        for f in clashes:
            print(f"error: {f.job.run_dir} {f.detail}", file=sys.stderr)
        print("error: rename the input or choose another --out", file=sys.stderr)
        return 2
    if args.skip_done:
        done = {f.job.label for f in found if f.kind == DONE}
        if done:
            print(f"skipping {len(done)} run{'s' if len(done) != 1 else ''} the folder holds "
                  "complete", flush=True)
        jobs = [j for j in jobs if j.label not in done]
        if not jobs:
            print(f"nothing to run; {args.out}/ holds every run complete")
            return 0
    jobs = [dataclasses.replace(j, scratch=args.scratch, program_problems=programs.problems)
            for j in jobs]
    plan = batch.plan(jobs=jobs, mode=args.mode or estimate.DEFAULT_MODE)
    gen = batch.resolved_generator
    st = batch.resolved_settings
    changed = " ".join(f"{k}={v:g}" for k, v in st.values().items()
                       if v != getattr(settings.DEFAULTS, k))
    print(f"method {batch.title()}, generator {gen}"
          + (f", settings {changed}" if changed else ", the 2012 settings")
          + (f", table {args.parameters}" if args.parameters else "")
          + (", trajectory method only" if any(j.skips_pass for j in jobs) else "")
          + f", binaries from {fortran.binary_dir()}, output under {args.out}/", flush=True)
    print(estimate.describe(plan), flush=True)

    def progress(r: Result, done: int, total: int) -> None:
        print(f"[{done}/{total}] {r}", flush=True)
        if r.warning:
            print(f"warning: {r.job.label}: {r.warning}", file=sys.stderr, flush=True)

    def blocks(job: Job, n: int, total: int) -> None:
        if n and n % 40 == 0 or n == total:
            print(f"    {job.label}: {n}/{total} blocks", flush=True)

    stop = Stop()
    with stop_on_signals(stop) as signalled:  # Ctrl+C, kill, a scheduler's time limit or cancel
        summary = run_many(plan.jobs, plan.workers, progress, blocks=blocks, stop=stop)
        csv_path, json_path = summary.write(args.out)
    print(f"{summary}; wrote {csv_path} and {json_path}")
    if signalled.signum is not None:
        print(f"stopped by {signal.Signals(signalled.signum).name}; the same command with "
              "--skip-done runs what is left", flush=True)
        return 128 + signalled.signum
    return 1 if summary.failed else 0


def _clean(args: argparse.Namespace) -> int:
    from mobcal import clean
    todo = clean.plan(args.paths)
    if not todo:
        print("nothing to clean: no finished divided run here holds files of its processes")
        return 0
    files = sum(c.files for c in todo)
    for c in todo:
        print(c, flush=True)
        if args.apply:
            entry = clean.apply(c, args.scratch)
            if entry["left"]:
                print(f"    left {len(entry['left'])}: {', '.join(entry['left'][:5])}",
                      flush=True)
    n = len(todo)
    runs = f"{n} run{'s' if n != 1 else ''}"
    if args.apply:
        print(f"cleaned {runs}, {files} files")
    else:
        print(f"{runs}, {files} files would be removed; run again with --apply to remove them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
