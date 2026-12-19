# SPDX-License-Identifier: GPL-3.0-or-later
"""Special skills tab (Phase 4, slice 14): base/plus level per skill, apply / max all."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import show_error
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.skills import SkillCatalog, load_skill_catalog


class SpecialSkillsWidget(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.cat = SkillCatalog()
        self._for: object | None = None
        self._loading = False
        self.rows: list[tuple[QSpinBox, QSpinBox]] = []
        lay = QVBoxLayout(self)
        self.hint = QLabel(tr("skills.hint"))
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.form = QFormLayout()
        lay.addLayout(self.form)
        bar = QHBoxLayout()
        self.btn_apply = QPushButton(tr("skills.apply"))
        self.btn_max = QPushButton(tr("skills.max_all"))
        self.btn_apply.clicked.connect(self._apply)
        self.btn_max.clicked.connect(self._max_all)
        bar.addWidget(self.btn_apply)
        bar.addWidget(self.btn_max)
        bar.addStretch(1)
        lay.addLayout(bar)
        lay.addStretch(1)

    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save or self._loading or self._for is s.opened:
            return
        opened, save = s.opened, s.save
        self._loading = True

        def finish(cat: SkillCatalog | None) -> None:
            if not isValid(self):
                return
            self._loading = False
            if self.ctx.session.opened is not opened:
                return
            self._for, self.cat = opened, cat or SkillCatalog()
            self._rebuild()

        if not self.ctx.tasks.run("misc.skills", lambda: load_skill_catalog(save), finish,
                                  lambda _e: finish(None)):
            self._loading = False
            QTimer.singleShot(300, self.activated)

    def _rebuild(self) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        self.rows = []
        has = self.ctx.session.has_save
        self.setEnabled(has and bool(self.cat.names))
        self.hint.setText(tr("skills.hint") if self.cat.names or not has
                          else tr("skills.no_data"))
        if not has:
            return
        levels = self.ctx.skills.levels()
        for i in range(min(len(levels), len(self.cat.names))):
            base, plus = QSpinBox(), QSpinBox()
            base.setRange(1, max(self.cat.max_base[i], 1))
            plus.setRange(0, self.cat.max_plus[i])
            base.setValue(levels[i][0])
            plus.setValue(levels[i][1])
            line = QHBoxLayout()
            line.addWidget(QLabel(tr("skills.base")))
            line.addWidget(base)
            line.addWidget(QLabel(tr("skills.plus")))
            line.addWidget(plus)
            line.addStretch(1)
            self.form.addRow(self.cat.names[i], line)
            self.rows.append((base, plus))

    def refresh(self) -> None:
        if not self.ctx.session.has_save:
            self._for = None
        if self._for is self.ctx.session.opened and self._for is not None:
            self._rebuild()
        else:
            self._rebuild()
            self.activated()

    def _run(self, changes: dict[int, tuple[int, int]]) -> None:
        try:
            n = self.ctx.skills.set_levels(self.cat, changes)
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("skills.done", n=n) if n else tr("skills.nochange"))
        self._rebuild()

    def _apply(self) -> None:
        self._run({i: (b.value(), p.value()) for i, (b, p) in enumerate(self.rows)})

    def _max_all(self) -> None:
        self._run({i: (self.cat.max_base[i], self.cat.max_plus[i])
                   for i in range(len(self.rows))})
