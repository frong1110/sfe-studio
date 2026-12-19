# SPDX-License-Identifier: GPL-3.0-or-later
"""Page registry. Pages not implemented yet are explicit placeholders (never fake data)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio import i18n
from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.pages.about_card import AboutCard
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

        self.core_card = Card(tr("settings.core.title"))
        cn = QLabel(tr("settings.core.note"))
        cn.setObjectName("muted")
        cn.setWordWrap(True)
        self.core_card.body.addWidget(cn)
        self.core_widgets: dict[str, QWidget] = {}
        self._build_core_card()

        hint = QLabel(tr("settings.restart_hint"))
        hint.setObjectName("muted")
        card.body.addWidget(hint)
        self.game_data = GameDataCard(ctx)
        self.about = AboutCard()
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(self.root.spacing())
        for c in (card, card2, self.core_card, self.game_data, self.about):
            bl.addWidget(c)
        bl.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(body)
        self.root.addWidget(scroll, 1)

    # --- upstream (core) settings ----------------------------------------------------------
    def _build_core_card(self) -> None:
        from PySide6.QtWidgets import QLineEdit, QPushButton, QSpinBox

        from bcsfe_studio.service.core_config import SETTINGS

        for spec in SETTINGS:
            label = tr(f"settings.core.{spec.name.lower()}")
            row = QHBoxLayout()
            if spec.kind == "bool":
                w: QWidget = QCheckBox(label)
                w.setChecked(self.ctx.core_config.get(spec.name))
                w.clicked.connect(lambda v, n=spec.name, ww=w: self._core_set(n, bool(v), ww))
                row.addWidget(w)
            else:
                title = QLabel(label)             # label on its own line: label + field + button
                title.setWordWrap(True)           # side by side needs ~740px
                self.core_card.body.addWidget(title)
                if spec.kind == "int":
                    w = QSpinBox()
                    w.setRange(spec.lo, spec.hi)
                    w.setValue(self.ctx.core_config.get(spec.name))
                    w.editingFinished.connect(
                        lambda n=spec.name, ww=w: self._core_set(n, ww.value(), ww))
                else:
                    w = QLineEdit(self.ctx.core_config.get(spec.name))
                    w.setMinimumWidth(240)
                    w.editingFinished.connect(
                        lambda n=spec.name, ww=w: self._core_set(n, ww.text(), ww))
                row.addWidget(w)
                btn = QPushButton(tr("settings.core.default"))
                btn.clicked.connect(lambda _=False, n=spec.name: self._core_reset(n))
                row.addWidget(btn)
                row.addStretch(1)
            self.core_card.body.addLayout(row)
            note = tr(f"settings.core.{spec.name.lower()}.note")
            if note and not note.startswith("settings.core"):
                nl = QLabel(note)
                nl.setObjectName("muted")
                nl.setWordWrap(True)
                self.core_card.body.addWidget(nl)
            self.core_widgets[spec.name] = w

    def _core_set(self, name: str, value: object, widget: QWidget) -> None:
        from bcsfe_studio.gui.dialogs import confirm, show_error
        from bcsfe_studio.service.core_config import BY_NAME
        from bcsfe_studio.service.errors import StudioError

        svc = self.ctx.core_config
        spec = BY_NAME[name]
        try:
            if spec.danger and value != svc.get(name) and (
                    spec.kind != "bool" or value is True) and not confirm(
                        self, tr(f"settings.core.{name.lower()}.confirm")):
                self._core_sync(name)
                return
            changed = svc.set(name, value)
        except StudioError as e:
            show_error(self, e)
            self._core_sync(name)
            return
        if changed:
            self._core_apply(name)

    def _core_reset(self, name: str) -> None:
        if self.ctx.core_config.reset(name):
            self._core_apply(name)
        self._core_sync(name)

    def _core_sync(self, name: str) -> None:
        from PySide6.QtWidgets import QLineEdit, QSpinBox

        w, v = self.core_widgets[name], self.ctx.core_config.get(name)
        w.blockSignals(True)
        if isinstance(w, QCheckBox):
            w.setChecked(v)
        elif isinstance(w, QSpinBox):
            w.setValue(v)
        elif isinstance(w, QLineEdit):
            w.setText(v)
        w.blockSignals(False)

    def _core_apply(self, name: str) -> None:
        """Make the new value effective immediately where Studio caches it."""
        from bcsfe import core
        from bcsfe_studio.service.features.cats import EditOptions

        self.ctx.cats.options = EditOptions.from_core()
        if name == "GAME_DATA_REPO":
            core.core_data.game_data_getter = None
        self.ctx.notify(tr("settings.core.saved"))
        if self.ctx.session.has_save:
            self.ctx.session.refresh_views()

    def refresh(self) -> None:
        self.game_data.refresh()
