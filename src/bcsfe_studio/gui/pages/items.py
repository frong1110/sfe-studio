# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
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
from bcsfe_studio.service.features.items import SPECS, load_battle_names, load_names
from bcsfe_studio.service.features.storage import rare_ticket_trade, rare_ticket_trade_max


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
        self._build_battle()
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
            self._rebuild_battle()

        def failed(_e: BaseException) -> None:
            self._loading = False
            self._names_for = opened
            self.names = {}
            self._rebuild()
            self._rebuild_battle()

        if not self.ctx.tasks.run("items.names", lambda: {**load_names(save), "__battle": load_battle_names(save)}, done, failed):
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
        self._refresh_battle()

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

    # --- battle items / golden cat CPUs ------------------------------------------------------
    def _build_battle(self) -> None:
        self.battle_card = Card(tr("items.battle"))
        self.battle_form = QFormLayout()
        self.battle_card.body.addLayout(self.battle_form)
        self.battle_spins: list[QSpinBox] = []
        self.battle_status: list[QLabel] = []
        self.battle_checks: list[QCheckBox] = []
        row = QHBoxLayout()
        self.endless_minutes = QDoubleSpinBox()
        self.endless_minutes.setRange(0, 10_000_000)
        self.endless_minutes.setDecimals(1)
        self.endless_minutes.setValue(60)
        self.endless_inf = QCheckBox(tr("items.endless.infinity"))
        btn_on = QPushButton(tr("items.endless.apply"))
        btn_off = QPushButton(tr("items.endless.clear"))
        btn_on.clicked.connect(lambda: self._endless(True))
        btn_off.clicked.connect(lambda: self._endless(False))
        for w in (QLabel(tr("items.endless.minutes")), self.endless_minutes, self.endless_inf,
                  btn_on, btn_off):
            row.addWidget(w)
        row.addStretch(1)
        self.battle_card.body.addWidget(QLabel(tr("items.endless.hint")))
        self.battle_card.body.addLayout(row)
        self.body_layout.addWidget(self.battle_card)
        self.golden_card = Card(tr("items.golden"))
        self.golden_btn = QPushButton(tr("items.golden.reset"))
        self.golden_btn.clicked.connect(self._reset_golden)
        self.golden_card.body.addWidget(QLabel(tr("items.golden.hint")))
        self.golden_card.body.addWidget(self.golden_btn)
        self.body_layout.addWidget(self.golden_card)
        self.trade_card = Card(tr("trade.title"))
        self.trade_info = QLabel()
        self.trade_info.setObjectName("muted")
        self.trade_info.setWordWrap(True)
        self.trade_amount = QSpinBox()
        self.trade_amount.setMinimum(1)
        self.trade_btn = QPushButton(tr("trade.apply"))
        self.trade_btn.clicked.connect(self._trade)
        trow = QHBoxLayout()
        trow.addWidget(self.trade_amount)
        trow.addWidget(self.trade_btn)
        trow.addStretch(1)
        self.trade_card.body.addWidget(self.trade_info)
        self.trade_card.body.addLayout(trow)
        self.body_layout.addWidget(self.trade_card)
        self.battle_card.setVisible(False)
        self.golden_card.setVisible(False)
        self.trade_card.setVisible(False)

    def _rebuild_battle(self) -> None:
        has = self.ctx.session.has_save
        self.battle_card.setVisible(has)
        self.golden_card.setVisible(has)
        self.trade_card.setVisible(has)
        while self.battle_form.rowCount():
            self.battle_form.removeRow(0)
        self.battle_spins, self.battle_status, self.battle_checks = [], [], []
        if not has:
            return
        svc = self.ctx.battle
        names = self.names.get("__battle", [])
        for i, v in enumerate(svc.amounts()):
            spin = QSpinBox()
            spin.setKeyboardTracking(False)
            spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)
            spin.setRange(0, svc.max_amount())
            spin.setValue(v)
            spin.editingFinished.connect(lambda idx=i, sp=spin: self._commit_battle(idx, sp))
            chk = QCheckBox()
            status = QLabel(svc.endless_text(i))
            status.setObjectName("muted")
            line = QHBoxLayout()
            line.addWidget(spin)
            line.addWidget(chk)
            line.addWidget(status, 1)
            self.battle_form.addRow(names[i] if i < len(names) else f"#{i}", line)
            self.battle_spins.append(spin)
            self.battle_checks.append(chk)
            self.battle_status.append(status)

    def _refresh_trade(self) -> None:
        mx = rare_ticket_trade_max(self.ctx.session) if self.ctx.session.has_save else 0
        self.trade_amount.setRange(1, max(mx, 1))
        self.trade_btn.setEnabled(mx > 0)
        self.trade_info.setText(tr("trade.hint", max=mx))

    def _trade(self) -> None:
        try:
            rare_ticket_trade(self.ctx.session, self.trade_amount.value())
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("trade.done", n=self.trade_amount.value()))

    def _refresh_battle(self) -> None:
        self._refresh_trade()
        svc = self.ctx.battle
        if not self.ctx.session.has_save:
            self._rebuild_battle()
            return
        if len(self.battle_spins) != svc.count():
            self._rebuild_battle()
            return
        for i, v in enumerate(svc.amounts()):
            sp = self.battle_spins[i]
            sp.blockSignals(True)
            sp.setMaximum(svc.max_amount())
            sp.setValue(v)
            sp.blockSignals(False)
            self.battle_status[i].setText(svc.endless_text(i))

    def _commit_battle(self, index: int, spin: QSpinBox) -> None:
        try:
            self.ctx.battle.set_amount(index, spin.value())
        except StudioError as e:
            show_error(self, e)
            self._refresh_battle()

    def _endless(self, apply: bool) -> None:
        idx = [i for i, c in enumerate(self.battle_checks) if c.isChecked()]
        if not idx or not self.ctx.session.has_save:
            return
        try:
            if apply:
                self.ctx.battle.set_endless(
                    idx, None if self.endless_inf.isChecked() else self.endless_minutes.value())
            else:
                self.ctx.battle.clear_endless(idx)
        except StudioError as e:
            show_error(self, e)
        self._refresh_battle()

    def _reset_golden(self) -> None:
        if self.ctx.session.has_save and self.ctx.battle.reset_golden_cpus():
            self.ctx.notify(tr("items.golden.done"))
