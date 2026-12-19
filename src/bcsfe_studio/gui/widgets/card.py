# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from bcsfe_studio.gui.theme.tokens import SPACE


class Card(QFrame):
    """Rounded container with an optional title; add content via `.body` layout."""

    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SPACE["md"], SPACE["md"], SPACE["md"], SPACE["md"])
        outer.setSpacing(SPACE["sm"])
        if title:
            t = QLabel(title)
            t.setObjectName("cardTitle")
            outer.addWidget(t)
        self.body = QVBoxLayout()
        self.body.setSpacing(SPACE["sm"])
        outer.addLayout(self.body)
