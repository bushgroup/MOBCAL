"""The inputs: ion files (``.ion.json``) and ``.mfj`` files, which run where they are, or ORCA and
Gaussian outputs and ``.xyz`` files the window imports.

Every file is read on the thread pool as it is added: an ion file or an ``.mfj`` for its atom and
set counts (the estimate's) and its charge column, anything else through
``mobcal.io.structure.read`` (cclib for an ORCA or Gaussian output, whose first import takes
seconds). A ``.mfj`` in MobCal-MPI's nine-column layout is refused as ``mobcal run`` refuses it,
pointing at ``ccs-ion import``. An import's row shows its charge choice: an ESP fit
preselected when the file holds one (``PRESELECT``), otherwise nothing until the user picks, and
``uniform`` (Q/N, written as ``calc``) offered last and never preselected. An ``.xyz`` asks for the
ion's net charge; an output of a version the import is not tested on reads "ready (untested
version)", with the warning in its tooltip. At Add batch the import is written as ``mobcal
import`` writes it, an ``.ion.json``, into ``imported/`` in the results folder, and the batch runs
that file, so the study folder holds what was run; the ``.mfj`` each run reads is staged in its
run directory.
Under an exp-6 table a row says what the ion lacks of the mass and MMFF94 parameters of every
atom, and how to give them (``mobcal.io.exp6.problem``, asked on the thread pool as the file is
read), and an import's elements need MMFF94 types instead of rows in the element tables.
Under an element table the row of a ``.mfj`` whose atom lines carry the nine columns of the 2018
MMFF94 programs says that a 12-6 calculation does not read them (``mobcal.io.exp6.lj_problem``).
An ion file already there that holds the same ion is kept, not rewritten, so that its SHA-256,
which the earlier runs' records name, still matches and those runs read as done.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mobcal import options
from mobcal.app import tip
from mobcal.io import exp6, ion, mobcalmpi, structure
from mobcal.io.mfj import Mfj, MfjError

# The ESP fit preselected when the file holds it, first found: Merz-Kollman, the scheme of the
# 2012 choline column, then CHELPG.
PRESELECT = ("mk", "chelpg")
IMPORTED = "imported"
FILTER = ("Structures (*.ion.json *.mfj *.xyz *.out *.log);;"
          "MOBCAL inputs (*.ion.json *.mfj);;"
          "ORCA and Gaussian outputs (*.out *.log);;XYZ files (*.xyz);;All files (*)")
RUN_AS_IS = ("ion", "mfj")  # the kinds a run reads where they are
COLUMNS = ("File", "Atoms", "Sets", "Charges", "Net charge", "Status")

MINUS = "−"
NO_COLUMN = "—"
INTEGER_WITHIN = 0.01  # a sum this close to an integer is shown as the integer, in e
MODE_WORDS = {"calc": "from file", "equal": "uniform", "none": "none"}
# Under an exp-6 table the helium program reads equal as the nitrogen one does.
EQUAL_EXP6 = ("Line 5 reads equal: under an exp-6 table both programs give every atom the sum of "
              "the column over N.")
MODE_TIPS = {
    "calc": "Line 5 reads calc: the charges are the fifth column as given, in both gases.",
    "equal": "Line 5 reads equal: helium gives every atom 1/N, so the ion is +1 whatever the "
             "column sums to; nitrogen gives every atom the sum of the column over N.",
    "none": "Line 5 reads none: no charge enters the potential in either gas, so the ion is 0.",
}


def ion_charge_sums(i: ion.Ion) -> tuple[float, ...]:
    """Each conformer's sum of charges, or empty unless every atom of every conformer has one:
    what ``Mfj.net_charge`` gives, by set, for the ``.mfj`` the ion file is written as."""
    if any(c.charges is None or None in c.charges for c in i.conformers):
        return ()
    return tuple(sum(c.charges) for c in i.conformers)


def same_ion(a: ion.Ion, b: ion.Ion) -> bool:
    """The two hold the same ion, whenever and by whatever they were written."""
    return (dataclasses.replace(a, written=None, written_by={})
            == dataclasses.replace(b, written=None, written_by={}))


def format_charge(q: float) -> str:
    """A net charge as the cell shows it: the integer, signed, within 0.01 e of one, else the
    decimal to three places, signed."""
    n = round(q)
    if abs(q - n) <= INTEGER_WITHIN:
        return "0" if n == 0 else f"{n:+d}".replace("-", MINUS)
    return f"{q:+.3f}".replace("-", MINUS)


def mfj_charge_cells(mode: str, sums: tuple[float, ...],
                     exp6: bool = False) -> tuple[str, str, str, str]:
    """An ``.mfj`` or ion file row's Charges and Net charge cells, each with its tooltip, as
    (charges, tip, net charge, tip), from line 5 (an ion file's ``charge_mode``) and each set's
    column sum (empty when the file has no charge column). The mode decides which charge each
    gas uses; see ``mobcal.io.mfj``. Under an exp-6 table (``exp6``) they agree."""
    q = sums[0] if sums else None
    if mode == "calc" or (exp6 and mode == "equal" and q is not None):
        net = format_charge(q)
    elif mode == "equal":
        net = f"+1 He / {format_charge(q) if q is not None else NO_COLUMN} N2"
    else:
        net = "0"
    if q is None:
        tip = "The file has no charge column."
    else:
        tip = f"Σq of set 1 is {q:.6f} e."
        if any(abs(s - q) > INTEGER_WITHIN for s in sums[1:]):
            tip += " Σq by set: " + ", ".join(f"{s:.6f}" for s in sums) + "."
    how = EQUAL_EXP6 if exp6 and mode == "equal" else MODE_TIPS[mode]
    return MODE_WORDS[mode], how, net, tip.replace("-", MINUS)


@dataclass
class Input:
    path: Path
    kind: str  # "ion", "mfj", or "import" for an ORCA or Gaussian output or an .xyz
    state: str = "reading"  # reading | ready | error
    error: str = ""
    atoms: int | None = None
    sets: int | None = None
    structure: structure.Structure | None = field(default=None, repr=False)
    charges: str | None = None  # an import's choice
    net_charge: int | None = None  # an .xyz's, given by the user
    charge_mode: str | None = None  # an .mfj's line 5, an ion file's charge_mode
    charge_sums: tuple[float, ...] = ()  # each set's column sum; empty without a column

    exp6_problem: str = ""  # why it cannot run under an exp-6 table, or empty
    lj_problem: str = ""  # why it cannot run under an element table, or empty

    @property
    def needs_net_charge(self) -> bool:
        return self.structure is not None and self.structure.net_charge is None

    def problem(self, gas: str = "", exp6: bool = False) -> str:
        """What stops this input from running in ``gas`` (the batch's), under an exp-6 table or
        an element table, or empty."""
        if self.state == "reading":
            return f"{self.path.name} is still being read"
        if self.state == "error":
            return f"{self.path.name}: {self.error}"
        if exp6 and self.exp6_problem:
            return f"{self.path.name}: {self.exp6_problem}"
        if not exp6 and self.lj_problem:
            return f"{self.path.name}: {self.lj_problem}"
        if self.kind == "import" and self.charges is None:
            return f"{self.path.name}: choose its charges"
        if self.kind == "import" and self.needs_net_charge and self.net_charge is None:
            return f"{self.path.name}: give the net charge of the ion"
        if self.kind in RUN_AS_IS and gas == "n2" and not self.charge_sums:
            return (f"{self.path.name}: the nitrogen program needs a fifth column, the charge, "
                    "on every atom line")
        return ""

    def run_path(self, out_dir: Path) -> Path:
        """The file the run reads: the input itself, or the ion file its import is written as,
        ``imported/<stem>_<charges>.ion.json``."""
        if self.kind in RUN_AS_IS:
            return self.path
        return Path(out_dir) / IMPORTED / structure.default_name(self.path, self.charges)

    def write(self, out_dir: Path, gases: tuple[str, ...], exp6: bool = False) -> Path:
        """Write an import's ion file, replacing an earlier one of the same source and choice
        unless it holds the same ion (``same_ion``), which is kept as it is; an ion file or an
        ``.mfj`` is used where it is. The elements are checked against both gases' default
        tables where they are in both, so that a helium and a nitrogen batch of one import run
        one ion file, else against ``gases``', or for a batch on an exp-6 table (``exp6``) against
        the MMFF94 types. Raises StructureError."""
        if self.kind in RUN_AS_IS:
            return self.path
        try:
            imp = structure.convert(self.structure, self.charges, self.net_charge,
                                    structure.GASES)
        except structure.StructureError:
            imp = structure.convert(self.structure, self.charges, self.net_charge,
                                    (structure.MMFF94,) if exp6 else gases)
        out = self.run_path(out_dir)
        try:
            if same_ion(ion.Ion.read(out), imp.ion):
                return out
        except (OSError, ion.IonError):
            pass
        out.parent.mkdir(parents=True, exist_ok=True)
        return structure.write(imp, out, overwrite=True)


def _read_mfj(path: Path) -> tuple[Mfj, str]:
    """A ``.mfj`` as a run takes it, refused in MobCal-MPI's nine-column layout, and its text."""
    text = path.read_text(encoding="latin-1")
    if mobcalmpi.detect(text):
        raise MfjError("the nine-column layout of MobCal-MPI, which the 2012 program would "
                       "misread; `ccs-ion import` it into an ion file and add that")
    return Mfj.parse(text), text


class _Signals(QObject):
    # path; Ion, Mfj or Structure (None on error); error; what stops it under an exp-6 table;
    # what stops it under an element table
    read = Signal(str, object, str, str, str)


class _Read(QRunnable):
    def __init__(self, path: Path, kind: str, signals: _Signals) -> None:
        super().__init__()
        self.path, self.kind, self.signals = path, kind, signals

    def run(self) -> None:
        try:
            if self.kind == "ion":
                got = asked = ion.Ion.read(self.path)
            elif self.kind == "mfj":
                got, asked = _read_mfj(self.path)
            else:
                got = asked = structure.read(self.path)
            self.signals.read.emit(str(self.path), got, "", exp6.problem(asked),
                                   exp6.lj_problem(asked, got) if self.kind == "mfj" else "")
        except (OSError, MfjError, ion.IonError, structure.StructureError) as e:
            self.signals.read.emit(str(self.path), None, str(e), "", "")
        except Exception as e:  # cclib on a file it does not expect: shown, not lost
            self.signals.read.emit(str(self.path), None, f"{type(e).__name__}: {e}", "", "")


class InputsPanel(QWidget):
    changed = Signal()
    browse_dir_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None, pool: QThreadPool | None = None) -> None:
        super().__init__(parent)
        self.items: list[Input] = []
        self.start_dir = ""
        self.gas = ""
        self.exp6 = False
        self._pool = pool or QThreadPool.globalInstance()
        self._signals = _Signals()
        self._signals.read.connect(self._on_read)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        for c, name in enumerate(COLUMNS):
            self.table.horizontalHeaderItem(c).setToolTip(tip(options.COLUMNS["inputs"][name]))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader()
        for c in range(len(COLUMNS) - 1):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(len(COLUMNS) - 1, QHeaderView.ResizeMode.Stretch)
        h.setMinimumSectionSize(48)
        self.add_button = QPushButton("Add files…")
        self.remove_button = QPushButton("Remove")
        self.add_button.setToolTip(tip(options.tooltip("add_files")))
        self.remove_button.setToolTip(tip(options.tooltip("remove_inputs")))
        self.table.setToolTip(tip(options.tooltip("inputs")))
        self.add_button.clicked.connect(self._browse)
        self.remove_button.clicked.connect(self.remove_selected)
        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.table)
        lay.addLayout(buttons)
        self.setAcceptDrops(True)

    # --- adding and removing -------------------------------------------------------------

    def _browse(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Add structures", self.start_dir, FILTER)
        if paths:
            self.start_dir = str(Path(paths[0]).parent)
            self.browse_dir_changed.emit(self.start_dir)
            self.add_paths([Path(p) for p in paths])

    def dragEnterEvent(self, e) -> None:  # noqa: N802 -- Qt's name
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802 -- Qt's name
        self.add_paths([Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()])

    def add_paths(self, paths: list[Path]) -> None:
        for p in paths:
            p = p.resolve()
            if any(i.path == p for i in self.items):
                continue
            kind = ("ion" if ion.is_ion(p) else "mfj" if p.suffix.lower() == ".mfj"
                    else "import")
            self.items.append(Input(p, kind))
            self._pool.start(_Read(p, kind, self._signals))
        self._redraw()
        self.changed.emit()

    def remove_selected(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            del self.items[r]
        self._redraw()
        self.changed.emit()

    def clear(self) -> None:
        self.items.clear()
        self._redraw()
        self.changed.emit()

    def _on_read(self, path: str, got: object, error: str, exp6_problem: str,
                 lj_problem: str) -> None:
        item = next((i for i in self.items if str(i.path) == path), None)
        if item is None:  # removed while it was read
            return
        item.exp6_problem, item.lj_problem = exp6_problem, lj_problem
        if got is None:
            item.state, item.error = "error", error
        elif isinstance(got, ion.Ion):
            item.state, item.atoms, item.sets = "ready", got.atoms, len(got.conformers)
            item.charge_mode, item.charge_sums = got.charge_mode, ion_charge_sums(got)
        elif isinstance(got, Mfj):
            item.state, item.atoms, item.sets = "ready", got.atoms, got.coordinate_sets
            item.charge_mode = got.charge_mode
            if got.has_charge_column:
                item.charge_sums = tuple(got.net_charge(k) for k in range(got.coordinate_sets))
        else:
            item.state, item.structure = "ready", got
            item.atoms, item.sets = len(got.symbols), 1
            item.charges = next((k for k in PRESELECT if k in got.charges), None)
        self._redraw()
        self.changed.emit()

    # --- what the window asks -------------------------------------------------------------

    @property
    def busy(self) -> bool:
        return any(i.state == "reading" for i in self.items)

    def problems(self) -> list[str]:
        return [p for p in (self.problem(i) for i in self.items) if p]

    def problem(self, item: Input) -> str:
        """What stops an input from running in the batch the form describes, or empty."""
        return item.problem(self.gas, self.exp6)

    def set_gas(self, gas: str, exp6: bool = False) -> None:
        """Give the panel the batch's gas, which a four-column ``.mfj`` is refused in when it is
        nitrogen, and whether its table is an exp-6 one, and redraw the rows."""
        if (gas, exp6) != (self.gas, self.exp6):
            self.gas, self.exp6 = gas, exp6
            self._redraw()

    def sizes(self, out_dir: Path) -> dict:
        """(atoms, sets) by the path each run will read, for the estimate."""
        return {i.run_path(out_dir): (i.atoms, i.sets) for i in self.items
                if i.state == "ready" and i.atoms and (i.kind in RUN_AS_IS or i.charges)}

    # --- drawing --------------------------------------------------------------------------

    def _redraw(self) -> None:
        self.table.setRowCount(len(self.items))
        for r, item in enumerate(self.items):
            name = QTableWidgetItem(item.path.name)
            name.setToolTip(str(item.path))
            self.table.setItem(r, 0, name)
            self.table.setItem(r, 1, QTableWidgetItem("" if item.atoms is None else
                                                      f"{item.atoms:,}"))
            self.table.setItem(r, 2, QTableWidgetItem("" if item.sets is None else
                                                      str(item.sets)))
            self.table.removeCellWidget(r, 3)
            self.table.removeCellWidget(r, 4)
            self.table.setItem(r, 3, None)
            self.table.setItem(r, 4, None)
            if item.kind in RUN_AS_IS and item.charge_mode is not None:
                words, words_tip, net, net_tip = mfj_charge_cells(item.charge_mode,
                                                                  item.charge_sums, self.exp6)
                for c, (text, tooltip) in ((3, (words, words_tip)), (4, (net, net_tip))):
                    cell = QTableWidgetItem(text)
                    cell.setToolTip(tip(tooltip))
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight
                                          | Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(r, c, cell)
            else:
                self.table.setCellWidget(r, 3, self._charges_widget(item))
                self.table.setCellWidget(r, 4, self._net_charge_widget(item))
            warned = " ".join(item.structure.warnings) if item.structure else ""
            status = {"reading": "reading…", "error": item.error}.get(item.state, "") \
                or self.problem(item).split(": ", 1)[-1] \
                or ("ready (untested version)" if warned else "ready")
            cell = QTableWidgetItem(status)
            cell.setToolTip(item.error or self.problem(item) or warned)
            self.table.setItem(r, 5, cell)

    def _charges_widget(self, item: Input) -> QWidget | None:
        if item.kind in RUN_AS_IS or item.structure is None:
            return None
        combo = QComboBox()
        combo.setPlaceholderText("choose…")
        for key in item.structure.choices:
            label = f"{key} (Q/N on every atom)" if key == structure.UNIFORM else key
            combo.addItem(label, key)
        combo.setCurrentIndex(-1 if item.charges is None else combo.findData(item.charges))
        combo.setToolTip(tip(f"{options.tooltip('charges')} {item.structure.offer()}."))

        def chosen(i: int) -> None:
            item.charges = combo.itemData(i) if i >= 0 else None
            self.table.item(self.items.index(item), 5).setText(
                self.problem(item).split(": ", 1)[-1] or "ready")
            self.changed.emit()
        combo.currentIndexChanged.connect(chosen)
        return combo

    def _net_charge_widget(self, item: Input) -> QWidget | None:
        if item.structure is None:
            return None
        spin = QSpinBox()
        spin.setRange(-99, 99)
        if not item.needs_net_charge:
            spin.setValue(item.structure.net_charge)
            spin.setEnabled(False)
            spin.setToolTip(tip(f"{options.tooltip('net_charge')} "
                                f"{options.tooltip('net_charge_read')}"))
            return spin
        spin.setSpecialValueText("give…")
        spin.setRange(-100, 99)  # -100 is the "not given" value the special text shows
        spin.setValue(-100 if item.net_charge is None else item.net_charge)

        def given(v: int) -> None:
            item.net_charge = None if v == -100 else v
            self.table.item(self.items.index(item), 5).setText(
                self.problem(item).split(": ", 1)[-1] or "ready")
            self.changed.emit()
        spin.valueChanged.connect(given)
        spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        spin.setToolTip(tip(options.tooltip("net_charge")))
        return spin
