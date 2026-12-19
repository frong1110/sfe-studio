# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QWidget,
)

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.theme.tokens import SPACE
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.currency import SPECS


class _Row:
    def __init__(self, page: CurrencyPage, grid: QGridLayout, r: int, spec) -> None:
        self.page, self.spec = page, spec
        self.name = QLabel(tr(f"currency.{spec.key}"))
        self.spin = QSpinBox()
        self.spin.setKeyboardTracking(False)  # commit on Enter/focus-out, one undo step per edit
        self.spin.setMinimumWidth(150)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.max = QLabel()
        self.max.setObjectName("muted")
        self.diff = QLabel()
        self.diff.setObjectName("muted")
        self.reset = QPushButton(tr("currency.reset"))
        for c, w in enumerate((self.name, self.spin, self.max, self.diff, self.reset)):
            grid.addWidget(w, r, c)
        self.spin.editingFinished.connect(self.commit)
        self.reset.clicked.connect(lambda: page.ctx.currency.reset(spec.key))

    def commit(self) -> None:
        svc = self.page.ctx.currency
        if not self.page.ctx.session.has_save:
            return
        new = self.spin.value()
        if new == svc.get(self.spec.key):
            return
        if self.spec.warning and self.spec.key not in self.page.confirmed:
            warning = tr(self.spec.warning)
            hint = {"rare_tickets": "currency.rare_hint",
                    "platinum_tickets": "currency.platinum_hint"}.get(self.spec.key)
            if hint:
                warning += "\n" + tr(hint)
            text = tr("currency.risk_confirm", name=tr(f"currency.{self.spec.key}"), warning=warning)
            if not confirm(self.page, text, "dialog.risk_title"):
                self.refresh()
                return
            self.page.confirmed.add(self.spec.key)
        try:
            svc.set(self.spec.key, new)
        except StudioError as e:
            show_error(self.page, e)
            self.refresh()

    def refresh(self) -> None:
        ctx = self.page.ctx
        has = ctx.session.has_save
        for w in (self.spin, self.reset):
            w.setEnabled(has)
        if not has:
            self.spin.blockSignals(True)
            self.spin.setRange(0, 0)
            self.spin.setValue(0)
            self.spin.blockSignals(False)
            self.max.setText("")
            self.diff.setText("")
            return
        svc = ctx.currency
        key = self.spec.key
        mx = svc.max_for(key)
        self.spin.blockSignals(True)
        self.spin.setRange(0, mx)
        self.spin.setValue(svc.get(key))
        self.spin.blockSignals(False)
        self.max.setText(tr("currency.max", max=f"{mx:,}"))
        original = svc.original(key)
        changed = original is not None and original != svc.get(key)
        self.diff.setText(tr("currency.original", value=f"{original:,}") if changed else "")
        self.reset.setEnabled(changed)


class CurrencyPage(Page):
    key = "currency"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.confirmed: set[str] = set()  # risk notices already acknowledged this session
        self.hint = QLabel(tr("currency.no_save"))
        self.hint.setObjectName("muted")
        self.root.addWidget(self.hint)

        bar = QHBoxLayout()
        self.max_all = QPushButton(tr("currency.max_all"))
        self.reset_all = QPushButton(tr("currency.reset_all"))
        self.max_all.clicked.connect(self._max_all)
        self.reset_all.clicked.connect(self._reset_all)
        bar.addWidget(self.max_all)
        bar.addWidget(self.reset_all)
        bar.addStretch(1)
        self.root.addLayout(bar)

        card = Card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(SPACE["md"])
        grid.setVerticalSpacing(SPACE["sm"])
        grid.setColumnStretch(3, 1)
        self.rows = [_Row(self, grid, i, s) for i, s in enumerate(SPECS)]
        grid.setRowStretch(len(SPECS), 1)  # keep rows packed at the top
        card.body.addLayout(grid)
        holder = QWidget()
        holder.setObjectName("page")
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(card)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(holder)
        self.root.addWidget(scroll, 1)
        self.refresh()

    def _risky_ok(self, keys: list[str]) -> bool:
        needed = [k for k in keys if k not in self.confirmed
                  and next(s for s in SPECS if s.key == k).warning == "warn.ban"]
        if not needed:
            return True
        names = ", ".join(tr(f"currency.{k}") for k in needed)
        if not confirm(self, tr("currency.risk_confirm", name=names, warning=tr("warn.ban")),
                       "dialog.risk_title"):
            return False
        self.confirmed.update(needed)
        return True

    def _max_all(self) -> None:
        if not self.ctx.session.has_save:
            return
        if not self._risky_ok([s.key for s in SPECS]):
            return
        from bcsfe_studio.service.changes import Composite

        # one undo step for the whole bulk edit
        svc = self.ctx.currency
        cmds = []
        for s in SPECS:
            if s.key == "platinum_shards":
                continue  # its max depends on platinum tickets; edit it individually
            target = svc.max_for(s.key)
            if svc.get(s.key) != target:
                cmds.append(svc.command_for(s.key, target))
        if cmds:
            self.ctx.session.tracker.execute(Composite("currency.max_all", cmds))

    def _reset_all(self) -> None:
        if not self.ctx.session.has_save:
            return
        for s in SPECS:
            self.ctx.currency.reset(s.key)

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        self.hint.setVisible(not has)
        self.max_all.setEnabled(has)
        self.reset_all.setEnabled(has)
        for r in self.rows:
            r.refresh()
