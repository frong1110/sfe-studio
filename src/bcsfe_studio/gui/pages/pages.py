# SPDX-License-Identifier: GPL-3.0-or-later
"""Page registry. Pages not implemented yet are explicit placeholders (never fake data)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel

from bcsfe_studio import i18n
from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.pages.cats import CatsPage
from bcsfe_studio.gui.pages.currency import CurrencyPage
from bcsfe_studio.gui.pages.dashboard import DashboardPage
from bcsfe_studio.gui.pages.game_data_card import GameDataCard
from bcsfe_studio.gui.pages.items import ItemsPage
from bcsfe_studio.gui.pages.misc import MiscPage
from bcsfe_studio.gui.pages.save_manager import SaveManagerPage
from bcsfe_studio.gui.pages.story_pages import StagesPage, TreasuresPage
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr

__all__ = ["MiscPage", "CatsPage", "CurrencyPage", "ItemsPage", "StagesPage", "TreasuresPage", "DashboardPage", "SaveManagerPage"]


class SettingsPage(Page):
    key = "settings"

    def __init__(self, ctx: AppContext, on_theme: Callable[[str], None],
                 on_language: Callable[[str], None]) -> None:
        super().__init__(ctx)
        card = Card(tr("settings.appearance"))

        row = QHBoxLayout()
        row.addWidget(QLabel(tr("settings.theme")))
        self.theme_box = QComboBox()
        self.theme_box.addItem(tr("settings.theme.dark"), "dark")
        self.theme_box.addItem(tr("settings.theme.light"), "light")
        self.theme_box.setCurrentIndex(self.theme_box.findData(ctx.settings.get("theme")))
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
        self.lang_box.setCurrentIndex(max(0, self.lang_box.findData(ctx.settings.get("language"))))
        self.lang_box.currentIndexChanged.connect(
            lambda _i: on_language(self.lang_box.currentData()))
        row2.addWidget(self.lang_box)
        row2.addStretch(1)
        card.body.addLayout(row2)

        card2 = Card(tr("settings.editing"))
        self.ban_check = QCheckBox(tr("settings.remove_ban_message"))
        self.ban_check.setChecked(bool(ctx.settings.get("remove_ban_message_on_open")))
        self.ban_check.toggled.connect(
            lambda v: ctx.settings.set("remove_ban_message_on_open", bool(v)))
        card2.body.addWidget(self.ban_check)
        note = QLabel(tr("settings.remove_ban_message_note"))
        note.setObjectName("muted")
        note.setWordWrap(True)
        card2.body.addWidget(note)

        hint = QLabel(tr("settings.restart_hint"))
        hint.setObjectName("muted")
        card.body.addWidget(hint)
        self.root.addWidget(card)
        self.root.addWidget(card2)
        self.game_data = GameDataCard(ctx)
        self.root.addWidget(self.game_data)
        self.finish()

    def refresh(self) -> None:
        self.game_data.refresh()
