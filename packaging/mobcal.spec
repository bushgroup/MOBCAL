# PyInstaller build spec for the mobcal command (Windows, macOS, Linux).
#
# Run through `tools/build_bundle.py` (on Windows, through `tools/build_exe.ps1`, which cuts PATH
# first), not `pyinstaller` directly: the tool also puts the Fortran binaries, their build.json
# and the examples beside the executable, and runs the self-check on the result.
#
# Onedir, not onefile: a onefile executable extracts itself to a temporary directory on every
# start, and Inno Setup wants a folder to copy. The result is dist/mobcal/, holding the mobcal
# executable and PyInstaller's _internal/; build_bundle.py adds fortran/ and examples/ beside it,
# where mobcal.fortran.binary_dir() and examples_dir() look in a frozen program.
#
# Four executables in the one folder: `mobcal`, the console program (the command line, whose
# `mobcal gui` also opens the window); `ccs-ion` and `ccs-result`, the console commands named
# for the file formats they work on, frozen from the same entry script and Analysis as `mobcal`
# (entrypoint.py runs the command of the executable's own name); and `mobcal-gui`, windowed,
# which opens the window and nothing else: on Windows the Start-menu shortcut's target, which
# must not open a console; on macOS the executable of MOBCAL.app, which BUNDLE wraps around the
# folder. Two Analyses of the same package, since the window's executable freezes its own entry
# script; COLLECT keeps one copy of what they share. The third-party runtime dependencies are cclib, which `ccs-ion import` loads
# to read an ORCA output, with numpy, scipy and periodictable under it (PyInstaller's own hooks
# cover numpy and scipy; periodictable's tables are collected here because no hook does), and
# RDKit, which `ccs-ion type` loads to assign MMFF94 types (the modules it imports and the
# libraries they link; Pillow and RDKit's data files stay out, and its license goes in), and
# PySide6-Essentials, which only mobcal.app imports and PyInstaller's hook collects with the
# Qt plugins QtCore, QtGui and QtWidgets need. On Linux, Qt >= 6.5's xcb platform plugin needs
# libxcb-cursor.so.0, which many desktops lack; the build machine's copy is collected beside
# the plugin. The package's data files are the element tables (each gas's default set and the
# named alternates) and the settings file, which the self-check verifies by SHA-256, the
# window's icon as PNGs, and the user's guide, docs/*.md, which Help > MOBCAL Help shows
# (mobcal.docs.docs_dir looks for it in docs/ under sys._MEIPASS). The executables carry
# packaging/icon/mobcal.ico on Windows, MOBCAL.app carries mobcal.icns; tools/make_icon.py
# draws all of them.

import os
import re
import sys

from PyInstaller.utils.hooks import collect_data_files

ROOT = os.path.dirname(SPECPATH)  # SPECPATH is injected by PyInstaller: packaging/
ICON = os.path.join(SPECPATH, "icon")

# MOBCAL.app's version, for Info.plist, read from this checkout's mobcal.__version__ (the spec is
# not a fourth declaration). Apple allows CFBundleShortVersionString and CFBundleVersion only one
# to three dot-separated integers, so both keys carry the release part alone: 2.1.2 for 2.1.2,
# 2.1.2rc1 and 2.1.2.dev0 alike. `mobcal version` gives the full string.
sys.path.insert(0, os.path.join(ROOT, "src"))
import mobcal  # noqa: E402

_release = re.match(r"\d+\.\d+\.\d+", mobcal.__version__)
if not _release:
    raise RuntimeError(f"Refusing to build: mobcal.__version__ {mobcal.__version__!r} does not "
                       "begin with three dot-separated integers, which Info.plist needs.")
APP_VERSION = _release.group()

XCB_CURSOR = "libxcb-cursor.so.0"
_binaries = []
if sys.platform.startswith("linux"):
    _found = [os.path.join(d, XCB_CURSOR) for d in ("/usr/lib/x86_64-linux-gnu",
                                                    "/usr/lib/aarch64-linux-gnu", "/usr/lib64",
                                                    "/usr/lib")
              if os.path.isfile(os.path.join(d, XCB_CURSOR))]
    if not _found:
        raise RuntimeError(f"Refusing to build: no {XCB_CURSOR} on this machine to ship beside "
                           "Qt's xcb plugin (apt-get install libxcb-cursor0), so the window "
                           "would not start on a desktop that lacks it.")
    _binaries.append((_found[0], "."))


def _analysis(script):
    return Analysis(
        [os.path.join(SPECPATH, script)],
        pathex=[os.path.join(ROOT, "src")],
        binaries=_binaries,
        # The element tables, beside mobcal/parameters/__init__ where mobcal.parameters looks,
        # the MMFF94 tables beside mobcal/mmff94/__init__,
        # the shipped methods beside mobcal/methods/__init__, the window's icon where mobcal.app.ICONS looks, and the
        # guide's pages in docs/ at the top of the bundle, where mobcal.docs looks, with their
        # pictures in docs/images, where the help viewer reads them beside the page. The three
        # published schemas (mobcal.run.SCHEMAS: the result file's and the ion and method
        # files' it refers to) beside the modules that name them, for other programs and
        # editors to check files against offline; the program itself never loads them.
        datas=[(os.path.join(ROOT, "src", "mobcal", "parameters", "*.toml"),
                os.path.join("mobcal", "parameters")),
               (os.path.join(ROOT, "src", "mobcal", "mmff94", "*.prm"),
                os.path.join("mobcal", "mmff94")),
               (os.path.join(ROOT, "src", "mobcal", "methods", "*.method.json"),
                os.path.join("mobcal", "methods")),
               (os.path.join(ROOT, "src", "mobcal", "methods", "*.schema.json"),
                os.path.join("mobcal", "methods")),
               (os.path.join(ROOT, "src", "mobcal", "io", "*.schema.json"),
                os.path.join("mobcal", "io")),
               (os.path.join(ROOT, "src", "mobcal", "app", "icons", "*.png"),
                os.path.join("mobcal", "app", "icons")),
               (os.path.join(ROOT, "docs", "*.md"), "docs"),
               (os.path.join(ROOT, "docs", "images", "*.png"), os.path.join("docs", "images"))]
              + collect_data_files("periodictable") + collect_data_files(
                  "rdkit", include_py_files=False, includes=["license.txt"]),
        # rdkit.Chem.rdForceFieldHelpers imports this one from compiled code, unseen by the Analysis.
        hiddenimports=["rdkit.ForceField.rdForceField"],
        hookspath=[],
        hooksconfig={},
        runtime_hooks=[],
        # scipy names pytest in its test helpers, which drags in pytest, pluggy and setuptools,
        # and with setuptools a runtime hook that imports it on every start (0.3 s on
        # Windows). Nothing mobcal runs reaches them; build_bundle.py's import check runs the
        # path that loads scipy. tkinter is not the window's toolkit.
        excludes=["tkinter", "_tkinter", "pytest", "_pytest", "pluggy", "setuptools",
                  "_distutils_hack", "pkg_resources", "PIL"],
        noarchive=False,
    )


a = _analysis("entrypoint.py")
g = _analysis("gui_entrypoint.py")

# PySide6's wheels carry Qt itself, built for glibc 2.28, and take the desktop's own glib,
# fontconfig, freetype, X11/xcb, xkbcommon, EGL/GL and D-Bus, which every desktop has. PyInstaller
# would otherwise copy the build machine's, which ask for its glibc (2.43 on ubuntu-latest, and
# `mobcal gui` stopped on Debian stable for it). Those stay the host's; libxcb-cursor is the
# exception, shipped because a desktop may lack it. The C++ runtime stays the host's too: the
# build machine's libstdc++ asked for glibc 2.38 (Qt would not load on Ubuntu 22.04), and every
# desktop has one Qt's wheels are built to use. Every other system library the bundle still
# carries is printed, so a build log says what the Linux archive assumes.
if sys.platform.startswith("linux"):
    _HOST = re.compile(r"^lib(glib-2|gobject-2|gio-2|gthread-2|gmodule-2|EGL|GL|GLX|GLdispatch|"
                       r"OpenGL|fontconfig|freetype|xkbcommon|X11|Xext|Xau|Xdmcp|Xrender|Xi\b|"
                       r"xcb(?!-cursor)|dbus-1|systemd|icu|png16|harfbuzz|graphite2|brotli|"
                       r"expat|pcre2|gcrypt|gpg-error|lz4|cap\b|selinux|mount|blkid|"
                       r"stdc\+\+|gcc_s|atomic)")
    _SYSTEM = ("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/")

    # Qt plugins the window never loads, which bring the build machine's GTK 3 stack (the gtk3
    # platform theme) and Kerberos (the network plugins), and the libraries only they need:
    # they took the Linux folder to 420 MB, and the GTK stack asks for the build machine's glibc.
    _UNUSED_PLUGIN = re.compile(r"plugins/(platformthemes/libqgtk3|tls/|networkinformation/)")
    _ONLY_THEIRS = re.compile(r"^lib(gtk-3|gdk-3|gdk_pixbuf|atk|atspi|cairo|pango|pixman|"
                              r"epoxy|fribidi|thai|datrie|glycin|lcms2|Xcomposite|Xdamage|"
                              r"Xinerama|Xrandr|Xcursor|XRes|gssapi_krb5|krb5|k5crypto|"
                              r"com_err|keyutils|seccomp)")

    def _host_libs_out(toc):
        return [e for e in toc
                if not (e[1].startswith(_SYSTEM) and (_HOST.match(os.path.basename(e[0]))
                                                      or _ONLY_THEIRS.match(
                                                          os.path.basename(e[0]))))
                and not _UNUSED_PLUGIN.search(e[0].replace("\\", "/"))]

    a.binaries = _host_libs_out(a.binaries)
    g.binaries = _host_libs_out(g.binaries)
    for _dest in sorted({e[0] for e in list(a.binaries) + list(g.binaries)
                         if e[1].startswith(_SYSTEM)}):
        print(f"mobcal.spec: system library kept in the bundle: {_dest}")

if not any(name == "mobcal.selfcheck" for name, *_ in a.pure):
    raise RuntimeError("Refusing to build: mobcal.selfcheck is not in the bundle, so the "
                       "installed program could not check itself. The Analysis did not follow "
                       "cli.py's import of it.")

_pure = {name for name, *_ in a.pure}
_import = {"mobcal.io.structure", "cclib.io.ccio", "cclib.parser.orcaparser",
           "cclib.parser.gaussianparser", "mobcal.io.smiles", "rdkit.Chem",
           "rdkit.ForceField"}
if not _import <= _pure:
    raise RuntimeError(f"Refusing to build: {sorted(_import - _pure)} are not in the bundle, so "
                       "`ccs-ion import` could not read an ORCA output or recognize a Gaussian "
                       "one, or `ccs-ion type` could not assign MMFF94 types. The Analysis did "
                       "not follow cli.py's import of mobcal.io.structure or mobcal.io.smiles, or "
                       "theirs of cclib or RDKit.")

# The window's modules are pure Python; Qt's are extension modules, so among the binaries.
_window = {"mobcal.app", "mobcal.app.window"}
_qt = {os.path.splitext(os.path.basename(dest))[0].split(".")[0] for dest, *_ in g.binaries
       if os.path.dirname(dest).replace("\\", "/").endswith("PySide6")}
_missing = sorted(_window - {name for name, *_ in g.pure}) + sorted(
    {"QtCore", "QtGui", "QtWidgets"} - _qt)
if _missing:
    raise RuntimeError(f"Refusing to build: {_missing} are not in the bundle, so `mobcal gui` "
                       "could not open the window.")

_tables = {os.path.basename(dest) for dest, *_ in a.datas
           if dest.endswith((".toml", ".prm", ".method.json", ".schema.json"))
           and dest.startswith("mobcal")}
_want = {"mobcal_He.toml", "mobcal_He_2000.toml", "mobcal_N2.toml",
         "mobcal_He_exp6.toml", "mobcal_N2_exp6.toml", "vdw.prm", "mass.prm",
         "2012-he.method.json", "2012-n2.method.json", "2012-philox-he.method.json",
         "2012-philox-n2.method.json", "2000-he.method.json",
         "2018-he.method.json", "2018-n2.method.json",
         "result.schema.json", "ion.schema.json", "method.schema.json"}
if _tables != _want:
    raise RuntimeError(f"Refusing to build: the data files in the bundle are {_tables}, not "
                       f"{_want}; no run could start without the tables or the methods, a "
                       "named set missing would be refused, and the published schemas are "
                       "what docs/result-file.md tells a reader to check a result file with.")

_icons = {os.path.basename(dest) for dest, *_ in g.datas
          if dest.replace("\\", "/").startswith("mobcal/app/icons/")}
if not _icons:
    raise RuntimeError("Refusing to build: no window icon in the bundle (src/mobcal/app/icons/, "
                       "which tools/make_icon.py writes), so the window would open without one.")

_pages = {os.path.basename(dest) for dest, *_ in g.datas
          if os.path.dirname(dest.replace("\\", "/")) == "docs"}
_want_pages = {f for f in os.listdir(os.path.join(ROOT, "docs")) if f.endswith(".md")}
if _pages != _want_pages:
    raise RuntimeError(f"Refusing to build: the help pages in the bundle are {sorted(_pages)}, "
                       f"not every page of docs/ ({sorted(_want_pages)}), so Help > MOBCAL Help "
                       "would show a guide with pages missing.")
_pictures = {os.path.basename(dest) for dest, *_ in g.datas
             if os.path.dirname(dest.replace("\\", "/")) == "docs/images"}
_want_pictures = {f for f in os.listdir(os.path.join(ROOT, "docs", "images"))
                  if f.endswith(".png")}
if _pictures != _want_pictures:
    raise RuntimeError(f"Refusing to build: the pictures in the bundle are {sorted(_pictures)}, "
                       f"not every picture of docs/images ({sorted(_want_pictures)}), so a page "
                       "of MOBCAL Help would show a picture missing.")

# --- Provenance guard (Windows) -------------------------------------------------------------
# PyInstaller resolves a collected binary's DLL dependencies through the binary's own directory,
# then sys.path, then PATH. A PATH carrying another Python distribution substitutes its DLLs
# quietly (a sibling project once shipped a build that died on start this way).
# tools/build_exe.ps1 cuts PATH down to the Windows directories and uv's; this refuses to ship
# anything that still gets through. Legitimate sources are the venv, the interpreter it was
# made from, and this repo. Not applied on macOS and Linux, where the interpreter's own system
# libraries are legitimately outside all three.
if sys.platform == "win32":
    def _real(path):
        # realpath through uv's junctioned interpreter directory returns a file with the \\?\
        # prefix and the directory without it.
        p = os.path.realpath(path)
        return os.path.normcase(p[4:] if p.startswith("\\\\?\\") else p)

    allowed = tuple(_real(p).rstrip(os.sep) + os.sep for p in (sys.prefix, sys.base_prefix, ROOT))
    foreign = [e for e in list(a.binaries) + list(a.datas) + list(g.binaries) + list(g.datas)
               if not _real(e[1]).startswith(allowed)]
    if foreign:
        raise RuntimeError(
            "Refusing to build: these files come from outside the venv, its base interpreter "
            "and this repo (a foreign directory on PATH, most likely another Python "
            "distribution):\n" + "\n".join(f"  {dest}  <-  {src}" for dest, src, *_ in foreign))

def _exe(analysis, name, console):
    return EXE(
        PYZ(analysis.pure, analysis.zipped_data),
        analysis.scripts,
        [],
        exclude_binaries=True,
        name=name,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=console,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=os.path.join(ICON, "mobcal.ico") if sys.platform == "win32" else None,
    )


exe = _exe(a, "mobcal", console=True)
exe_ion = _exe(a, "ccs-ion", console=True)
exe_result = _exe(a, "ccs-result", console=True)
exe_gui = _exe(g, "mobcal-gui", console=False)

if sys.platform == "darwin":
    # The .app's executable is mobcal-gui; the console programs sit beside it in Contents/MacOS,
    # and build_bundle.py puts fortran/ and examples/ in Contents/Resources. BUNDLE's own choice
    # of CFBundleExecutable is the first EXECUTABLE of the COLLECT's normalized TOC, which is not
    # the order given here (ccs-ion, in the first build that read it back), and it takes
    # `console` from the last EXE given, a console program, writing LSBackgroundOnly = true: an
    # app that macOS starts with no window, Dock icon or menu bar. info_plist is merged over
    # BUNDLE's keys, so both are set here, and NSHighResolutionCapable, which BUNDLE writes only
    # for a windowed app. BUNDLE writes `version` as CFBundleShortVersionString (0.0.0 when none
    # is given, as through 2.1.1) and no CFBundleVersion; info_plist sets that one too.
    coll = COLLECT(exe_gui, exe, exe_ion, exe_result, a.binaries, a.datas, g.binaries, g.datas, strip=False,
                   upx=False, upx_exclude=[], name="mobcal")
    app = BUNDLE(coll, name="MOBCAL.app", icon=os.path.join(ICON, "mobcal.icns"),
                 bundle_identifier="edu.uw.bushgroup.mobcal", version=APP_VERSION,
                 info_plist={"CFBundleName": "MOBCAL", "CFBundleDisplayName": "MOBCAL",
                             "CFBundleExecutable": "mobcal-gui", "LSBackgroundOnly": False,
                             "NSHighResolutionCapable": True, "CFBundleVersion": APP_VERSION})
else:
    coll = COLLECT(exe, exe_ion, exe_result, exe_gui, a.binaries, a.datas, g.binaries, g.datas, strip=False,
                   upx=False, upx_exclude=[], name="mobcal")
