# SPDX-License-Identifier: GPL-3.0-or-later
"""Cat storage tab (Phase 4, slice 15)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import CatCatalog, load_core_catalog
from bcsfe_studio.service.features.skills import SkillCatalog, load_skill_catalog
from bcsfe_studio.service.features.storage import CAT, SKILL


def _load(save: Any) -> tuple[CatCatalog, SkillCatalog]:
    return load_core_catalog(save), load_skill_catalog(save)


class StorageWidget(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.cats = CatCatalog()
        self.skills = SkillCatalog()
        self._for: object | None = None
        self._loading = False
        lay = QVBoxLayout(self)
        self.info = QLabel()
        self.info.setObjectName("muted")
        lay.addWidget(self.info)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.btn_remove = QPushButton(tr("storage.remove"))
        self.btn_clear = QPushButton(tr("storage.clear"))
        self.btn_remove.clicked.connect(self._remove)
        self.btn_clear.clicked.connect(self._clear)
        row.addWidget(self.btn_remove)
        row.addWidget(self.btn_clear)
        row.addStretch(1)
        lay.addLayout(row)
        # add cat
        self.cat_combo = QComboBox()
        self.cat_combo.setEditable(True)
        self.cat_qty = QSpinBox()
        self.cat_qty.setRange(1, 999)
        self.btn_add_cat = QPushButton(tr("storage.add_cat"))
        self.btn_add_cat.clicked.connect(self._add_cat)
        lay.addLayout(self._line(tr("storage.cat"), self.cat_combo, self.cat_qty,
                                 self.btn_add_cat))
        self.skill_combo = QComboBox()
        self.skill_qty = QSpinBox()
        self.skill_qty.setRange(1, 999)
        self.btn_add_skill = QPushButton(tr("storage.add_skill"))
        self.btn_add_skill.clicked.connect(self._add_skill)
        lay.addLayout(self._line(tr("storage.skill"), self.skill_combo, self.skill_qty,
                                 self.btn_add_skill))

    @staticmethod
    def _line(label: str, combo: QComboBox, qty: QSpinBox, btn: QPushButton) -> QHBoxLayout:
        h = QHBoxLayout()
        h.addWidget(QLabel(label))
        h.addWidget(combo, 1)
        h.addWidget(QLabel(tr("storage.qty")))
        h.addWidget(qty)
        h.addWidget(btn)
        return h

    # --- loading -----------------------------------------------------------------------------
    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save or self._loading or self._for is s.opened:
            return
        opened, save = s.opened, s.save
        self._loading = True

        def finish(res: tuple[CatCatalog, SkillCatalog] | None) -> None:
            if not isValid(self):
                return
            self._loading = False
            if self.ctx.session.opened is not opened:
                return
            self._for = opened
            self.cats, self.skills = res or (CatCatalog(), SkillCatalog())
            self._fill_combos()
            self.refresh()

        if not self.ctx.tasks.run("misc.storage", lambda: _load(save), finish,
                                  lambda _e: finish(None)):
            self._loading = False
            QTimer.singleShot(300, self.activated)

    def _cat_name(self, cid: int) -> str:
        n = self.cats.get(cid).display_name()
        return f"{cid}  {n}" if n else f"#{cid}"

    def _skill_name(self, sid: int) -> str:
        return self.skills.names[sid] if 0 <= sid < len(self.skills.names) else f"#{sid}"

    def _fill_combos(self) -> None:
        self.cat_combo.clear()
        ids = sorted(self.cats.meta) if self.cats.meta else []
        if not ids and self.ctx.session.has_save:
            ids = [c.id for c in self.ctx.session.save.cats.cats]
        for cid in ids:
            self.cat_combo.addItem(self._cat_name(cid), cid)
        self.skill_combo.clear()
        for i, n in enumerate(self.skills.names):
            self.skill_combo.addItem(n, i)

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        self.setEnabled(has)
        self.list.clear()
        if not has:
            self.info.setText("")
            return
        svc = self.ctx.storage
        for slot, t, ident in svc.used():
            if t == CAT:
                text = tr("storage.row.cat", name=self._cat_name(ident))
            elif t == SKILL:
                text = tr("storage.row.skill", name=self._skill_name(ident))
            elif t == 3:
                text = tr("storage.row.item", id=ident)
            else:
                text = tr("storage.row.unknown", type=t, id=ident)
            self.list.addItem(text)
            self.list.item(self.list.count() - 1).setData(0x100, slot)
        self.info.setText(tr("storage.info", free=svc.free(), total=svc.capacity()))
        if self._for is None:
            self.activated()

    # --- actions -----------------------------------------------------------------------------
    def _do(self, fn: Any) -> None:
        try:
            n = fn()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("storage.done", n=n))
        self.refresh()

    def _add_cat(self) -> None:
        cid = self.cat_combo.currentData()
        if cid is None:
            txt = self.cat_combo.currentText().strip().lstrip("#").split()[0:1]
            if not txt or not txt[0].isdigit():
                return
            cid = int(txt[0])
        self._do(lambda: self.ctx.storage.add(CAT, int(cid), self.cat_qty.value()))

    def _add_skill(self) -> None:
        sid = self.skill_combo.currentData()
        if sid is None:
            return
        self._do(lambda: self.ctx.storage.add(SKILL, int(sid), self.skill_qty.value()))

    def _remove(self) -> None:
        slots = [it.data(0x100) for it in self.list.selectedItems()]
        if slots:
            self._do(lambda: self.ctx.storage.remove(slots))

    def _clear(self) -> None:
        if self.ctx.session.has_save and confirm(self, tr("storage.clear.confirm")):
            self._do(self.ctx.storage.clear)
