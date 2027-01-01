"""Help ▸ About MOBCAL: what the program computes, what to cite, the licence, and the funding.

The one citation is the preprint, from ``mobcal.methods.REFERENCES``, the source the methods text
cites from, never restated here; the papers behind each method are the methods text's to give.
The programs are named only when ``mobcal.fortran.verify_binaries`` finds them not to be the files
recorded when they were built; ``mobcal self-check`` says where they are.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLayout,
    QVBoxLayout,
)

import mobcal
from mobcal import fortran, methods
from mobcal.app import window_icon


def programs() -> str:
    """Nothing when the Fortran programs check against their pins; otherwise a paragraph
    saying where they are and what fails, as rich text."""
    d = fortran.binary_dir()
    problems = fortran.verify_binaries(d)
    if not problems:
        return ""
    return (f"<p>The helium and nitrogen programs in {html.escape(str(d))} do not check: "
            + html.escape("; ".join(problems)) + ".</p>")


def _link(url: str, label: str | None = None) -> str:
    """A link reading ``label``, or the address without its scheme."""
    shown = url.removeprefix("https://") if label is None else label
    return f'<a href="{html.escape(url)}">{html.escape(shown)}</a>'


def _release(year: str) -> str:
    """The year of a reference release, linked to the repository that keeps it as distributed."""
    return _link(f"{methods.REPOSITORY}-{year}", year)


def text() -> str:
    """The About box's body, as rich text."""
    e = html.escape
    cite, _, doi = methods.REFERENCES[methods.PREPRINT].rpartition(" ")
    return (
        f"<h3>MOBCAL {e(mobcal.__version__)}</h3>"
        "<p>MOBCAL calculates the collision cross sections of ions in helium and nitrogen, with "
        f"the models of the {_release('2000')}, {_release('2012')}, and {_release('2018')} "
        "releases as reference methods.</p>"
        "<p>Research that uses MOBCAL should cite:</p>"
        f"<blockquote>{e(cite)} {_link(doi)}</blockquote>"
        "<p><b>Copy methods text</b> also gives the papers behind the method of each "
        "calculation.</p>"
        f"<p>Source and releases: {_link(methods.REPOSITORY)}</p>"
        "<p>GNU General Public License, version 3. Copyright University of Washington. "
        "Supported by the US National Science Foundation (CHE-2603156) and the ACS Petroleum "
        "Research Fund (68949-ND6).</p>"
        f"{programs()}")


class AboutDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About MOBCAL")
        icon = QLabel()
        icon.setPixmap(window_icon().pixmap(64, 64))
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.body = QLabel(text())
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.TextFormat.RichText)
        self.body.setOpenExternalLinks(True)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.body.setFixedWidth(560)
        row = QHBoxLayout()
        row.addWidget(icon)
        row.addSpacing(12)
        row.addWidget(self.body, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(row)
        lay.addWidget(buttons)
        # Sized from the label's height for its width: a dialog sized from its size hint cuts
        # wrapped rich text short where the fonts differ (seen on Linux).
        lay.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
