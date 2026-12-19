# SPDX-License-Identifier: GPL-3.0-or-later
"""Enigma stages, Aku Realm and zombie outbreaks editors (shown inside the Stages page)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.maps import BY_KEY, MapCatalog, load_map_catalog
from bcsfe_studio.service.features.special_stages import load_aku_names


class _Base(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        self.lay.addWidget(self.hint)
        self._loaded_for: object | None = None
        self._loading = False

    @property
    def svc(self):
        return self.ctx.special

    def _do(self, label: str, fn: Callable[[], int]) -> None:
        try:
            n = fn()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("story.done", action=label, n=n) if n
                        else tr("story.nochange", action=label))
        self.refresh()

    def _load(self, key: str, work: Callable[[], Any], done: Callable[[Any], None]) -> None:
        """Run `work` once per opened save in the worker thread."""
        s = self.ctx.session
        if not s.has_save or self._loading or self._loaded_for is s.opened:
            return
        opened = s.opened
        self._loading = True

        def ok(res: Any) -> None:
            if not isValid(self):       # window closed while the worker ran
                return
            self._loading = False
            if self.ctx.session.opened is not opened:
                return
            self._loaded_for = opened
            done(res)
            self.refresh()

        def bad(_e: BaseException) -> None:
            if not isValid(self):
                return
            self._loading = False
            self._loaded_for = opened
            done(None)
            self.refresh()

        if not self.ctx.tasks.run(key, work, ok, bad):
            self._loading = False
            from PySide6.QtCore import QTimer

            QTimer.singleShot(300, self.activated)

    def activated(self) -> None:  # overridden
        pass

    def refresh(self) -> None:  # overridden
        pass


class EnigmaWidget(_Base):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.catalog = MapCatalog()
        self.active = QLabel()
        self.active.setWordWrap(True)
        self.lay.addWidget(self.active)
        self.maps = QListWidget()
        self.lay.addWidget(self.maps, 1)
        row = QHBoxLayout()
        self.btn_add = QPushButton(tr("special.enigma.add"))
        self.btn_replace = QPushButton(tr("special.enigma.replace"))
        self.btn_wipe = QPushButton(tr("special.enigma.wipe"))
        for b in (self.btn_add, self.btn_replace, self.btn_wipe):
            row.addWidget(b)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.btn_add.clicked.connect(lambda: self._apply(False))
        self.btn_replace.clicked.connect(lambda: self._apply(True))
        self.btn_wipe.clicked.connect(lambda: self._do(
            tr("special.enigma.wipe"), self.svc.enigma_wipe))

    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save:
            return
        save = s.save
        self._load("special.enigma", lambda: load_map_catalog(save, BY_KEY["hard"]),
                   lambda c: setattr(self, "catalog", c or MapCatalog()))

    def _selected(self) -> list[int]:
        return [self.maps.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.maps.count())
                if self.maps.item(i).checkState() == Qt.CheckState.Checked]

    def _apply(self, wipe: bool) -> None:
        ids = self._selected()
        if not ids and not wipe:
            return
        self._do(tr("special.enigma.replace" if wipe else "special.enigma.add"),
                 lambda: self.svc.enigma_add(ids, wipe_first=wipe))

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        for b in (self.btn_add, self.btn_replace, self.btn_wipe):
            b.setEnabled(has)
        self.maps.setEnabled(has)
        if not has:
            self.hint.setText(tr("story.no_save"))
            self.maps.clear()
            self.active.setText("")
            return
        total = self.svc.enigma_total_maps()
        names = self.catalog.names
        self.hint.setText(tr("map.empty") if total == 0 else ("" if names else tr("map.no_names")))
        self.hint.setVisible(bool(self.hint.text()))
        act = self.svc.enigma_active()
        self.active.setText(tr("special.enigma.active", n=len(act), items=", ".join(
            f"{names.get(m) or '#' + str(m)} (Lv.{lv})" for m, lv, _d in act) or "-"))
        checked = set(self._selected())
        self.maps.clear()
        ids = [i for i in sorted(names) if i < total] if names else list(range(total))
        for mid in ids:
            it = QListWidgetItem(f"{mid}  {names.get(mid) or tr('map.unnamed', id=mid)}")
            it.setData(Qt.ItemDataRole.UserRole, mid)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if mid in checked else Qt.CheckState.Unchecked)
            self.maps.addItem(it)


class AkuWidget(_Base):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.names: list[str] = []
        row = QHBoxLayout()
        self.btn_unlock = QPushButton(tr("special.aku.unlock"))
        self.progress = QSpinBox()
        self.count = QSpinBox()
        self.count.setRange(0, 65535)
        self.count.setValue(1)
        self.btn_progress = QPushButton(tr("special.aku.progress"))
        for w in (self.btn_unlock, QLabel(tr("special.aku.n_stages")), self.progress,
                  QLabel(tr("special.aku.count")), self.count, self.btn_progress):
            row.addWidget(w)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("story.col.no"), tr("story.col.name"), tr("story.col.clear")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.lay.addWidget(self.table, 1)
        self.spins: list[QSpinBox] = []
        self.btn_unlock.clicked.connect(self._unlock)
        self.btn_progress.clicked.connect(lambda: self._do(
            tr("special.aku.progress"),
            lambda: self.svc.aku_set_progress(self.progress.value(), self.count.value())))

    def activated(self) -> None:
        save = self.ctx.session.save if self.ctx.session.has_save else None
        if save is not None:
            self._load("special.aku", lambda: load_aku_names(save),
                       lambda n: setattr(self, "names", n or []))

    def _unlock(self) -> None:
        if confirm(self, tr("special.aku.confirm")):
            self._do(tr("special.aku.unlock"), self.svc.unlock_aku_realm)

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        counts = self.svc.aku_counts() if has else []
        self.btn_unlock.setEnabled(has)
        for w in (self.btn_progress, self.progress, self.count):
            w.setEnabled(has and bool(counts))
        self.hint.setText(tr("story.no_save") if not has else ("" if counts else tr("map.empty")))
        self.hint.setVisible(bool(self.hint.text()))
        self.progress.setRange(0, len(counts))
        self.table.setRowCount(len(counts))
        self.spins = []
        mx = self.ctx.maps.max_clear_count()
        for i, c in enumerate(counts):
            it = QTableWidgetItem(str(i + 1))
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(self.names[i] if i < len(self.names) else ""))
            sp = QSpinBox()
            sp.setRange(0, mx)
            sp.setValue(c)
            sp.setKeyboardTracking(False)
            sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            sp.editingFinished.connect(lambda idx=i, s=sp: self._do(
                tr("story.op.stage"), lambda: self.svc.aku_set_stage(idx, s.value())))
            self.table.setCellWidget(i, 2, sp)
            self.spins.append(sp)


class OutbreakWidget(_Base):
    def __init__(self, ctx: AppContext, stage_names: Callable[[int], list[str]]) -> None:
        super().__init__(ctx)
        self.stage_names = stage_names
        row = QHBoxLayout()
        self.chapter = QComboBox()
        self.btn_clear = QPushButton(tr("special.outbreak.clear_all"))
        self.btn_unclear = QPushButton(tr("special.outbreak.unclear_all"))
        self.all_chapters = QCheckBox(tr("special.outbreak.all_chapters"))
        for w in (self.chapter, self.all_chapters, self.btn_clear, self.btn_unclear):
            row.addWidget(w)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("story.col.no"), tr("story.col.name"), tr("special.outbreak.cleared")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.lay.addWidget(self.table, 1)
        self.boxes: dict[int, QCheckBox] = {}
        self.chapter.currentIndexChanged.connect(lambda _: self._fill())
        self.btn_clear.clicked.connect(lambda: self._bulk(True))
        self.btn_unclear.clicked.connect(lambda: self._bulk(False))

    def _tid(self) -> int | None:
        return self.chapter.currentData()

    def _bulk(self, clear: bool) -> None:
        tids = self.svc.outbreak_chapters() if self.all_chapters.isChecked() else (
            [self._tid()] if self._tid() is not None else [])
        self._do(tr("special.outbreak.clear_all" if clear else "special.outbreak.unclear_all"),
                 lambda: self.svc.outbreak_set(tids, None, clear))

    def _toggle(self, stage: int, box: QCheckBox) -> None:
        tid = self._tid()
        if tid is not None:
            self._do(tr("special.op.outbreak", n=1),
                     lambda: self.svc.outbreak_set([tid], [stage], box.isChecked()))

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        tids = self.svc.outbreak_chapters() if has else []
        keep = self._tid()
        self.chapter.blockSignals(True)
        self.chapter.clear()
        for t in tids:
            self.chapter.addItem(tr("story.chapter_n", n=t + 1), t)
        if keep in tids:
            self.chapter.setCurrentIndex(tids.index(keep))
        self.chapter.blockSignals(False)
        for w in (self.chapter, self.btn_clear, self.btn_unclear, self.all_chapters):
            w.setEnabled(bool(tids))
        self.hint.setText(tr("story.no_save") if not has else ("" if tids else
                                                                tr("special.outbreak.none")))
        self.hint.setVisible(bool(self.hint.text()))
        self._fill()

    def _fill(self) -> None:
        tid = self._tid()
        stages = self.svc.outbreak_stages(tid) if tid is not None else {}
        names = self.stage_names(tid) if tid is not None else []
        self.table.setRowCount(len(stages))
        self.boxes = {}
        for r, (sid, cleared) in enumerate(stages.items()):
            it = QTableWidgetItem(str(sid + 1))
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(names[sid] if sid < len(names) else ""))
            box = QCheckBox()
            box.setChecked(cleared)
            box.clicked.connect(lambda _=False, s=sid, b=box: self._toggle(s, b))
            self.table.setCellWidget(r, 2, box)
            self.boxes[sid] = box


class ItfWidget(_Base):
    """ItF timed scores (real chapters 3..5)."""

    def __init__(self, ctx: AppContext, stage_names: Callable[[int], list[str]]) -> None:
        super().__init__(ctx)
        self.stage_names = stage_names
        self.hint.setText(tr("special.itf.hint"))
        row = QHBoxLayout()
        self.chapter = QComboBox()
        for i, real in enumerate(ctx.story.ITF):
            self.chapter.addItem(tr("special.itf.chapter", n=i + 1), real)
        mx = ctx.story.max_itf_score()
        self.low, self.high = QSpinBox(), QSpinBox()
        for sp in (self.low, self.high):
            sp.setRange(0, mx)
            sp.setKeyboardTracking(False)
        self.btn_chapter = QPushButton(tr("special.itf.apply_chapter"))
        self.btn_all = QPushButton(tr("special.itf.apply_all"))
        for w in (self.chapter, QLabel(tr("special.itf.min")), self.low,
                  QLabel(tr("special.itf.max")), self.high, self.btn_chapter, self.btn_all):
            row.addWidget(w)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("story.col.no"), tr("story.col.name"), tr("special.itf.col")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.lay.addWidget(self.table, 1)
        self.spins: list[QSpinBox] = []
        self.chapter.currentIndexChanged.connect(lambda _: self.refresh())
        self.btn_chapter.clicked.connect(lambda: self._do(
            tr("special.itf.apply_chapter"), lambda: self.ctx.story.set_itf_scores(
                [self.chapter.currentData()], None, self.low.value(), self.high.value())))
        self.btn_all.clicked.connect(lambda: self._do(
            tr("special.itf.apply_all"), lambda: self.ctx.story.set_itf_scores(
                list(self.ctx.story.ITF), None, self.low.value(), self.high.value())))

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        for w in (self.chapter, self.low, self.high, self.btn_chapter, self.btn_all):
            w.setEnabled(has)
        self.hint.setText(tr("special.itf.hint") if has else tr("story.no_save"))
        idx = self.chapter.currentData()
        scores = self.ctx.story.itf_scores(idx) if has else []
        names = self.stage_names(idx)
        self.table.setRowCount(len(scores))
        self.spins = []
        mx = self.ctx.story.max_itf_score()
        for r, v in enumerate(scores):
            it = QTableWidgetItem(str(r + 1))
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(names[r] if r < len(names) else ""))
            sp = QSpinBox()
            sp.setRange(0, mx)
            sp.setValue(v)
            sp.setKeyboardTracking(False)
            sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            sp.editingFinished.connect(lambda s=r, b=sp: self._do(
                tr("special.itf.col"),
                lambda: self.ctx.story.set_itf_scores([self.chapter.currentData()], [s],
                                                      b.value())))
            self.table.setCellWidget(r, 2, sp)
            self.spins.append(sp)


class ScoresWidget(_Base):
    """Challenge battle + Dojo scores."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.hint.setText(tr("special.scores.hint"))
        self.sc = ctx.scores
        self.challenge, self.dojo = QSpinBox(), QSpinBox()
        self.btn_challenge = QPushButton(tr("special.scores.apply"))
        self.btn_dojo = QPushButton(tr("special.scores.apply"))
        for label, spin, btn in ((tr("special.scores.challenge"), self.challenge,
                                  self.btn_challenge),
                                 (tr("special.scores.dojo"), self.dojo, self.btn_dojo)):
            spin.setRange(0, 2**31 - 1)
            spin.setKeyboardTracking(False)
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addWidget(spin, 1)
            row.addWidget(btn)
            self.lay.addLayout(row)
        self.lay.addStretch(1)
        self.btn_challenge.clicked.connect(lambda: self._do(
            tr("special.scores.challenge"),
            lambda: self.sc.set_challenge_score(self.challenge.value())))
        self.btn_dojo.clicked.connect(lambda: self._do(
            tr("special.scores.dojo"), lambda: self.sc.set_dojo_score(self.dojo.value())))

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        for w in (self.challenge, self.dojo, self.btn_challenge, self.btn_dojo):
            w.setEnabled(has)
        if has:
            self.challenge.setValue(self.sc.challenge_score())
            self.dojo.setValue(self.sc.dojo_score())
