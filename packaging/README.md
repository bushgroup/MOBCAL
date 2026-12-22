# packaging/

How the installable program is built. The user-facing side, what a person downloads and how to
check it, is [`docs/install.md`](../docs/install.md).

## What is built

One layout on every platform, PyInstaller's onedir folder plus two folders the build adds:

```
mobcal/
  mobcal(.exe)        the command, frozen with its own Python; `mobcal gui` opens the window
  ccs-ion(.exe)       `ccs-ion import`, `ccs-ion type` and `ccs-ion export`, the ion file's commands
  ccs-result(.exe)    `ccs-result unpack`, the command of the result file
  mobcal-gui(.exe)    the window alone, without a console: the Start-menu shortcut's target
  _internal/          PyInstaller's runtime and the mobcal package, with the element tables
                      in mobcal/parameters/, the MMFF94 tables in mobcal/mmff94/, the seven shipped methods in mobcal/methods/,
                      the window's icon in mobcal/app/icons/, the user's guide (docs/*.md,
                      which Help, MOBCAL Help shows) in docs/,
                      cclib with numpy, scipy and periodictable for `ccs-ion import`,
                      RDKit's core with its license (rdkit/license.txt) for `ccs-ion type`, and
                      PySide6-Essentials (QtCore, QtGui, QtWidgets and their plugins) for the
                      window; on Linux, libxcb-cursor.so.0, which Qt's xcb plugin needs
  fortran/            mobcal_he(.exe), mobcal_n2(.exe), build.json
  examples/           Choline.mfj, sample-output/Choline_He.out, sample-output/Choline_N2.out,
                      choline_sp.out (an ORCA 6.1.1 output) and choline_2012_mk.log (a
                      Gaussian 16 output), from tests/data/qm/
  LICENSE
```

cclib and what it brings are most of the folder: on Windows (2026-10-26, local binaries) it went
from 23.6 MB to 124.3 MB, of which scipy is 67 MB and the OpenBLAS libraries that numpy and scipy
each carry are 40 MB together, and the installer from 8.7 MB to 34.1 MB. Only `ccs-ion import`
loads them. The window's Qt (PySide6-Essentials, 73 MB, and shiboken6) and the second executable
took the Windows folder from 124.3 MB to 207.6 MB (2026-10-26, local binaries); only `mobcal
gui` and `mobcal-gui` load Qt. `mobcal.spec` leaves out pytest, pluggy and setuptools, which scipy's test helpers
name: with setuptools in the bundle, PyInstaller adds a runtime hook that imports it on every
start of the program. `ccs-ion` and `ccs-result` are two more executables of the console
Analysis, frozen from the same entry script as `mobcal`, which runs the command of the
executable's own name. Each embeds its own copy of the Python archive, 9.7 MB on Windows, so the
two took the Windows folder from 207.9 MB to 227.4 MB and the installer from 62.0 MB to 80.9 MB
(2026-11-14, local binaries).

`mobcal.fortran.binary_dir()` and `examples_dir()` look in `fortran/` and `examples/` beside the
executable when the program is frozen, so the frozen program and a source checkout run the same
code. On Windows, Inno Setup (`mobcal.iss`) installs the folder per user, with the window first
in the Start menu. On Linux the folder is shipped as `mobcal-<version>-linux-x86_64.tar.gz`, whose
top folder is `mobcal-<version>/`. On macOS the spec wraps the folder in `MOBCAL.app`, whose
executable is `mobcal-gui`, and `build_bundle.py` puts `fortran/`, `examples/` and `LICENSE` in
`Contents/Resources/` (codesign takes any file in `Contents/MacOS/` for code; `mobcal.fortran.
payload_dir` looks there), seals the bundle again, ad hoc and without `--deep`, because adding
files breaks the seal of the ad-hoc signature PyInstaller applied and `--deep` would re-sign
the Fortran binaries and change the bytes `build.json` records, and ships
`mobcal-<version>-macos-arm64.tar.gz` holding `MOBCAL.app`. Nothing is signed with a developer
identity on either platform. Onedir rather than onefile, because a onefile program unpacks itself into
a temporary directory on every start.

## The icon

`tools/make_icon.py` draws it from `fortran/Choline.mfj`: three helium trajectories past the
choline cation, space-filling at van der Waals radii, one missing, one bent by the long-range
potential and one scattered off a methyl hydrogen. It writes `icon/mobcal.svg` and
`icon/mobcal-small.svg` (heavier strokes, for 16 to 32 px), `icon/mobcal.ico` (the Windows
executables, through `mobcal.spec`, and the installer, through `mobcal.iss`), `icon/mobcal.icns`
(`MOBCAL.app`, drawn on Apple's smaller grid) and `src/mobcal/app/icons/mobcal-<n>.png`, which
the window sets as its icon. All of them are committed; run the script again after changing it
and commit what it writes. `mobcal gui --check` fails when the window finds no icon, so a bundle
without the PNGs fails its build.

## The banner

The same script draws the icon's scene as a banner, full-bleed on the tile's navy, with the ion
near the right edge, the trajectories running in from the left edge and the wordmark MOBCAL on
the open left. It writes `banner/mobcal-banner.svg` (2:1) with PNGs at 1280×640, the
repository's social preview, and 2560×1280, the README's head, and
`banner/mobcal-banner-16x9.svg` (16:9) with a PNG at 1920×1080 for slides. The wordmark is IBM
Plex Sans SemiBold (`fonts/IBMPlexSans-SemiBold.ttf`, under the SIL Open Font License in
`fonts/OFL.txt`), written into the SVGs as outlines, so they render the same on a machine
without the font. Neither the banner nor the font is shipped in the installer. GitHub takes the
social preview only through the repository's Settings, under General, Social preview, so a new
1280×640 PNG is uploaded there by hand.

## The Fortran inside is built in CI

The two binaries are the ones the `build` job of the `ci` workflow compiled and ran the
regression gate with, carried to the `package` job as that job's artifact; nothing in the
package job compiles. `mobcal build` writes `build.json` beside the binaries (compiler, flags,
platform, commit, and the SHA-256 of each source and binary; the commit ends in `-dirty` when
the checkout had changes or untracked files that no commit holds), and `tools/build_bundle.py`
refuses binaries that do not match it, that were built from anything but the pinned sources, or
that need a gfortran runtime: a program interpreter on Linux, a library outside `/usr/lib` and
`/System` on macOS, a MinGW runtime DLL on Windows. The link flags that make that true are in
`mobcal.fortran.LINK_FLAGS` and are part of the recipe the gate tests: `-static` on Windows and
Linux, and `-static-libgfortran -static-libgcc -static-libquadmath` on macOS, where Apple's
linker has no fully static mode.

## Building locally

To try the chain on a workstation, build the binaries first, or download a `ci` run's
`mobcal-<os>-<arch>` artifact into `build/fortran/`:

```
uv run mobcal build
```

then, on Windows,

```
powershell -ExecutionPolicy Bypass -File tools/build_exe.ps1
```

and on macOS or Linux,

```
uv run tools/build_bundle.py --archive
```

`build_bundle.py` checks the binaries, runs PyInstaller on `mobcal.spec`, adds `fortran/`,
`examples/` and `LICENSE`, and runs the built program's `self-check` with `PATH` cut to the
operating system's own directories, so a program that works only because something on the
build machine's `PATH` helps it fails here. The report is also written to
`build/self-check.log`. It also opens and closes the built window and its Help viewer (`mobcal
gui --check`, on Qt's offscreen platform), so a bundle missing Qt, a plugin it needs or the
guide's pages fails here; `mobcal.spec` refuses to build without every page of `docs/`. It then times two starts of `mobcal version`, and has the built program
import `examples/choline_sp.out` with its CHELPG charges and `examples/choline_2012_mk.log` with
its MK charges as ion files and export each as a `.mfj`, each of which must hold what the source
tree's import holds and give the `.mfj` the source tree gives, byte for byte, so a bundle
missing any part of cclib fails here and not on a user's first import. It has the built program
assign the MMFF94 types of choline from a SMILES too, against the source tree's, so a bundle
missing part of RDKit fails here as well. RDKit is in the dev dependency group, which `uv sync`
installs and the build takes it from; for a Python install it is the optional extra `mmff94`.

`build_exe.ps1` runs the same with `PATH` cut to the Windows directories and uv's for the whole
build, then compiles the installer with Inno Setup 6's `ISCC.exe` into `dist\installer\`
(`winget install JRSoftware.InnoSetup --scope user` puts it under
`%LOCALAPPDATA%\Programs\Inno Setup 6\`, where the script looks first). PyInstaller resolves DLL
dependencies through `PATH` as a last resort, and a `PATH` carrying another toolchain or Python
distribution substitutes its DLLs quietly; `mobcal.spec` refuses to build on Windows if any
collected file comes from outside the virtual environment, its base interpreter and this
repository, which on a typical workstation `PATH` it does. `build_bundle.py` also drops
`PYTHONPATH` for the PyInstaller run.

## In CI

The `package` job of the `ci` workflow runs on each platform after `build`: it downloads that
platform's binaries, builds the folder and the installer or archive as above, and then tests the
result where no compiler and no Python are visible. The Linux archive is unpacked into
AlmaLinux 8 (glibc 2.28), Ubuntu 20.04 and Debian stable containers; the macOS archive is run
with an empty environment and `PATH=/usr/bin:/bin`; the Windows installer is run silently, its
`PATH` entry checked, the installed program run with `PATH` cut to `System32`, and the
uninstaller run and checked to remove both the program and the `PATH` entry. Each runs
`mobcal self-check --choline`, which compares the 2012 choline input in helium with the 2012
output. The packages are kept as the run's `package-<os>-<arch>` artifacts.

## Releasing

The version is declared in three places, `pyproject.toml`, `mobcal.__version__` and
`MyAppVersion` in `mobcal.iss`, in PEP 440's normalized spelling (`2.0.0rc1`, not
`2.0.0-rc.1`), and recorded in `uv.lock` by `uv lock`. The macOS download in `docs/install.md`
and `docs/tutorial-macos.md` sets the release it fetches in a `v=` line: at a release, that
release; while `main` carries a development version, the last release, which is what a reader
can download. `tools/check_public.py` fails unless all of these agree by those rules, and
`tests/test_docs.py` holds the same rule for the `v=` lines. A search for the version string
finds the declarations; a search for the previous release finds the `v=` lines. A commit that
adds a place the version appears lists it here and adds its check to `tools/check_public.py`.

1. One commit that changes the version and nothing else, in the three declarations, `uv.lock`
   (`uv lock`) and, for a release, the two `v=` lines. `uv run tools/check_public.py` and
   `uv run pytest` pass before it is pushed.
2. Once `ci` is green on that commit, an annotated tag on it, pushed:
   `git tag -a v<version> <commit> -m "MOBCAL <version>"`, `git push origin v<version>`.
3. The tag runs `ci` again, and its `release` job checks that the tag names the version in
   `pyproject.toml` and drafts a GitHub release holding the three packages; a version with
   `a`, `b`, `rc` or `dev` in it is marked as a pre-release. Install the Windows package on a
   machine with no development tools on it, run `mobcal self-check --choline`, and
   publish the draft by hand.
4. A second version-only commit moves `main` to the next development version (`2.0.1.dev0`
   after `2.0.0`), so that no later build carries the released number. It changes the three
   declarations and `uv.lock`; the `v=` lines stay at the release just made.

A pushed tag is never moved or deleted; a mistake in a release is fixed by the next version.

## Not done

- **Signing.** Neither the Windows installer nor the macOS program is signed, so SmartScreen
  warns about the first and Gatekeeper refuses a browser-downloaded copy of the second until its
  quarantine flag is removed (`docs/install.md`). Signing needs a code-signing certificate and
  an Apple Developer ID.
- **Intel Macs.** The macOS package is built on an Apple silicon runner and is arm64 only.
- **A window.** The program is a console executable; `mobcal.app` and its PySide6 dependencies
  join the spec when the window does.
