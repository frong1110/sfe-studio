# SPDX-License-Identifier: GPL-3.0-or-later
"""About / license card (GPL: notice, no-warranty statement and where to get the source)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio import __app_name__, __version__
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr

STUDIO_URL = "https://github.com/frong1110/sfe-studio"
UPSTREAM_URL = "https://codeberg.org/fieryhenry/BCSFE-Python"


def license_text() -> str:
    """Full GPL text: bundled next to the package in a built app, repo root in a checkout."""
    here = Path(__file__).resolve()
    for p in (here.parents[2] / "assets" / "LICENSE", here.parents[4] / "LICENSE"):
        if p.is_file():
            return p.read_text(encoding="utf-8", errors="replace")
    return tr("about.license_missing")


def core_version() -> str:
    try:
        from bcsfe import __version__ as v

        return str(v)
    except Exception:  # noqa: BLE001 - informational only
        return "?"


class LicenseDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("about.license_title"))
        self.resize(720, 560)
        lay = QVBoxLayout(self)
        self.text = QPlainTextEdit(license_text())
        self.text.setReadOnly(True)
        lay.addWidget(self.text)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        box.rejected.connect(self.reject)
        box.accepted.connect(self.accept)
        lay.addWidget(box)


class AboutCard(Card):
    def __init__(self) -> None:
        super().__init__(tr("about.title"))
        self.version_label = QLabel(
            tr("about.version", name=__app_name__, version=__version__, core=core_version()))
        self.body.addWidget(self.version_label)
        for key in ("about.license", "about.warranty", "about.unofficial"):
            lbl = QLabel(tr(key))
            lbl.setWordWrap(True)
            lbl.setObjectName("muted")
            self.body.addWidget(lbl)
        row = QHBoxLayout()
        self.btn_license = QPushButton(tr("about.show_license"))
        self.btn_license.clicked.connect(lambda: LicenseDialog(self).exec())
        btn_src = QPushButton(tr("about.source"))
        btn_src.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(STUDIO_URL)))
        btn_up = QPushButton(tr("about.upstream"))
        btn_up.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(UPSTREAM_URL)))
        for b in (self.btn_license, btn_src, btn_up):
            row.addWidget(b)
        row.addStretch(1)
        self.body.addLayout(row)
