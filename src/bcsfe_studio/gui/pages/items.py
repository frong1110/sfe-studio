# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import show_error
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.items import SPECS, load_names


class ItemsPage(Page):
    key = "items"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.hint = QLabel(tr("items.no_save"))
        self.hint.setObjectName("muted")
        self.root.addWidget(self.hint)
        self.names: dict[str, list[str]] = {}
        self._names_for: object | None = None
        self._loading = False
        self.spins: dict[str, list[QSpinBox]] = {}
        body = QWidget()
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.cards: dict[str, Card] = {}
        self.forms: dict[str, QFormLayout] = {}
        for spec in SPECS:
            card = Card(tr(f"items.{spec.key}"))
            form = QFormLayout()
            card.body.addLayout(form)
            row = QHBoxLayout()
            mx = QPushButton(tr("items.set_max"))
            zero = QPushButton(tr("items.set_zero"))
            mx.clicked.connect(lambda _=False, k=spec.key: self._bulk(k, True))
            zero.clicked.connect(lambda _=False, k=spec.key: self._bulk(k, False))
            row.addWidget(mx)
            row.addWidget(zero)
            row.addStretch(1)
            card.body.addLayout(row)
            self.body_layout.addWidget(card)
            self.cards[spec.key], self.forms[spec.key] = card, form
        self.body_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(body)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.root.addWidget(scroll, 1)

    # --- loading -------------------------------------------------------------------
    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save or self._loading or self._names_for is s.opened:
            return
        opened, save = s.opened, s.save
        self._loading = True

        def done(names: dict[str, list[str]]) -> None:
            self._loading = False
            if self.ctx.session.opened is not opened:
                self.activated()
                return
            self.names, self._names_for = names, opened
            self._rebuild()

        def failed(_e: BaseException) -> None:
            self._loading = False
            self._names_for = opened
            self.names = {}
            self._rebuild()

        if not self.ctx.tasks.run("items.names", lambda: load_names(save), done, failed):
            self._loading = False

    def _rebuild(self) -> None:
        svc = self.ctx.items
        has = self.ctx.session.has_save
        self.hint.setVisible(not has)
        self.spins.clear()
        for spec in SPECS:
            form = self.forms[spec.key]
            while form.rowCount():
                form.removeRow(0)
            self.cards[spec.key].setVisible(has)
            if not has:
                continue
            spins = []
            names = self.names.get(spec.key, [])
            for i, v in enumerate(svc.values(spec.key)):
                spin = QSpinBox()
                spin.setKeyboardTracking(False)
                spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
                spin.setAlignment(Qt.AlignmentFlag.AlignRight)
                spin.setRange(0, svc.max_for(spec.key, i))
                spin.setValue(v)
                spin.editingFinished.connect(
                    lambda k=spec.key, idx=i, sp=spin: self._commit(k, idx, sp))
                spins.append(spin)
                form.addRow(names[i] if i < len(names) else f"#{i}", spin)
            self.spins[spec.key] = spins

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        if not has:
            self._names_for = None
        svc = self.ctx.items
        if has and self.spins and all(
                len(self.spins.get(s.key, [])) == len(svc.values(s.key)) for s in SPECS):
            for spec in SPECS:
                for i, (spin, v) in enumerate(zip(self.spins[spec.key], svc.values(spec.key),
                                                  strict=True)):
                    spin.blockSignals(True)
                    spin.setMaximum(svc.max_for(spec.key, i))
                    spin.setValue(v)
                    spin.blockSignals(False)
        else:
            self._rebuild()
            self.hint.setVisible(not has)

    # --- editing ---------------------------------------------------------------------
    def _commit(self, key: str, index: int, spin: QSpinBox) -> None:
        try:
            self.ctx.items.set(key, index, spin.value())
        except StudioError as e:
            show_error(self, e)
            self.refresh()

    def _bulk(self, key: str, maximum: bool) -> None:
        svc = self.ctx.items
        if not self.ctx.session.has_save:
            return
        svc.set_all(key, (lambda i: svc.max_for(key, i)) if maximum else (lambda _i: 0))
