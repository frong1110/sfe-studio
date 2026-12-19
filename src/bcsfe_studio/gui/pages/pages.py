# SPDX-License-Identifier: GPL-3.0-or-later
"""Phase 1 pages. Only Dashboard (empty state) and Settings are functional."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel

from bcsfe_studio import i18n
from bcsfe_studio.gui.pages.base import Page, PlaceholderPage
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr


class DashboardPage(Page):
    key = "dashboard"

    def __init__(self) -> None:
        super().__init__()
        card = Card()
        msg = QLabel(tr("page.dashboard.empty"))
        msg.setObjectName("muted")
        card.body.addWidget(msg)
        self.root.addWidget(card)
        self.finish()


class CurrencyPage(PlaceholderPage):
    key, phase = "currency", "Phase 2"


class CatsPage(PlaceholderPage):
    key, phase = "cats", "Phase 3"


class StagesPage(PlaceholderPage):
    key, phase = "stages", "Phase 4"


class TreasuresPage(PlaceholderPage):
    key, phase = "treasures", "Phase 4"


class ItemsPage(PlaceholderPage):
    key, phase = "items", "Phase 4"


class MiscPage(PlaceholderPage):
    key, phase = "misc", "Phase 4"


class SaveManagerPage(PlaceholderPage):
    key, phase = "save_manager", "Phase 2"


class SettingsPage(Page):
    key = "settings"

    def __init__(self, on_theme: Callable[[str], None], on_language: Callable[[str], None],
                 theme: str, language: str) -> None:
        super().__init__()
        card = Card(tr("settings.appearance"))

        row = QHBoxLayout()
        row.addWidget(QLabel(tr("settings.theme")))
        self.theme_box = QComboBox()
        self.theme_box.addItem(tr("settings.theme.dark"), "dark")
        self.theme_box.addItem(tr("settings.theme.light"), "light")
        self.theme_box.setCurrentIndex(self.theme_box.findData(theme))
        self.theme_box.currentIndexChanged.connect(
            lambda _i: on_theme(self.theme_box.currentData()))
        row.addWidget(self.theme_box)
        row.addStretch(1)
        card.body.addLayout(row)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel(tr("settings.language")))
        self.lang_box = QComboBox()
        for code in i18n.available():
            self.lang_box.addItem(code, code)
        self.lang_box.setCurrentIndex(max(0, self.lang_box.findData(language)))
        self.lang_box.currentIndexChanged.connect(
            lambda _i: on_language(self.lang_box.currentData()))
        row2.addWidget(self.lang_box)
        row2.addStretch(1)
        card.body.addLayout(row2)

        hint = QLabel(tr("settings.restart_hint"))
        hint.setObjectName("muted")
        card.body.addWidget(hint)
        self.root.addWidget(card)
        self.finish()
