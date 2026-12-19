# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.theme.tokens import SPACE
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr


class Page(QWidget):
    """Base page: title + vertical content area. `refresh()` is called when state changes."""

    key = ""  # nav key, also i18n `nav.<key>`

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(SPACE["xl"], SPACE["lg"], SPACE["xl"], SPACE["lg"])
        self.root.setSpacing(SPACE["md"])
        title = QLabel(tr(f"nav.{self.key}"))
        title.setObjectName("pageTitle")
        self.root.addWidget(title)

    def refresh(self) -> None:
        """Re-read state from the session. Default: nothing to do."""

    def activated(self) -> None:
        """The page was navigated to (lazy loading hook). Default: nothing."""

    def finish(self) -> None:
        self.root.addStretch(1)


class PlaceholderPage(Page):
    """Honest empty state for pages not implemented yet (never fake data)."""

    phase = ""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        card = Card()
        msg = QLabel(tr("page.coming", phase=self.phase))
        msg.setObjectName("muted")
        msg.setAlignment(Qt.AlignmentFlag.AlignLeft)
        card.body.addWidget(msg)
        self.root.addWidget(card)
        self.finish()
