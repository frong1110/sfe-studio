# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings card: manage downloaded game data packs (upstream `manage_game_data`)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)
from shiboken6 import isValid

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr
from bcsfe_studio.service import game_data as gd
from bcsfe_studio.service.errors import StudioError


class _Progress(QObject):
    changed = Signal(int, int)


def fmt_size(n: int) -> str:
    return f"{n / (1024 * 1024):.1f} MB"


class GameDataCard(Card):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__(tr("gamedata.title"))
        self.ctx = ctx
        self.meta: list[gd.Available] = []
        self.raw: dict[str, Any] | None = None
        self._prog = _Progress()
        self._prog.changed.connect(self._on_progress)
        note = QLabel(tr("gamedata.note"))
        note.setObjectName("muted")
        note.setWordWrap(True)
        self.body.addWidget(note)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("gamedata.col.region"), tr("gamedata.col.version"), tr("gamedata.col.size")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setMinimumHeight(140)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.body.addWidget(self.table)
        row = QHBoxLayout()
        self.btn_delete = QPushButton(tr("gamedata.delete"))
        self.keep = QSpinBox()
        self.keep.setRange(1, 99)
        self.keep.setValue(2)
        self.btn_clean = QPushButton(tr("gamedata.clean"))
        for w in (self.btn_delete, QLabel(tr("gamedata.keep")), self.keep, self.btn_clean):
            row.addWidget(w)
        row.addStretch(1)
        self.body.addLayout(row)
        row2 = QHBoxLayout()
        self.btn_check = QPushButton(tr("gamedata.check"))
        self.region = QComboBox()
        self.version = QComboBox()
        self.btn_get = QPushButton(tr("gamedata.get"))
        self.btn_latest = QPushButton(tr("gamedata.get_latest"))
        row2.addWidget(self.btn_check)
        row2.addStretch(1)
        self.body.addLayout(row2)
        row3 = QHBoxLayout()                      # separate row: five widgets in one row need ~700px
        for w in (self.region, self.version, self.btn_get, self.btn_latest):
            row3.addWidget(w)
        row3.addStretch(1)
        self.body.addLayout(row3)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.body.addWidget(self.bar)
        self.status = QLabel()
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self.btn_delete.clicked.connect(self._delete)
        self.btn_clean.clicked.connect(self._clean)
        self.btn_check.clicked.connect(self._check)
        self.btn_get.clicked.connect(lambda: self._get(self.region.currentData(),
                                                       self.version.currentText()))
        self.btn_latest.clicked.connect(self._get_latest)
        self.region.currentIndexChanged.connect(lambda _: self._fill_versions())
        self.refresh()

    # --- state ------------------------------------------------------------------------------
    def refresh(self) -> None:
        packs = gd.downloaded()
        self.table.setRowCount(len(packs))
        for r, p in enumerate(packs):
            for c, text in enumerate((p.cc, p.version, fmt_size(p.size))):
                self.table.setItem(r, c, QTableWidgetItem(text))
        online = bool(self.meta)
        busy = self.ctx.tasks.busy
        for b in (self.btn_get, self.btn_latest):
            b.setEnabled(online and not busy)
        self.btn_check.setEnabled(not busy)
        for b in (self.btn_delete, self.btn_clean):
            b.setEnabled(bool(packs) and not busy)
        self._save_line()

    def _save_line(self) -> None:
        s = self.ctx.session
        if not s.has_save:
            self.status.setText(tr("gamedata.no_save"))
            return
        cc, gv = s.save.cc.get_code(), s.save.game_version
        used, exact = gd.used_for(cc, gv.game_version)
        if used is None:
            msg = tr("gamedata.save_none", cc=cc, ver=gv.to_string())
        elif exact:
            msg = tr("gamedata.save_ok", cc=cc, ver=gv.to_string())
        else:
            msg = tr("gamedata.save_mismatch", cc=cc, ver=gv.to_string(), used=used)
        self.status.setText(msg)

    def _fill_versions(self) -> None:
        cc = self.region.currentData()
        self.version.clear()
        for a in self.meta:
            if a.cc == cc:
                self.version.addItems(reversed(a.versions))

    # --- actions ----------------------------------------------------------------------------
    def _selected(self) -> tuple[str, str] | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        r = rows[0].row()
        return self.table.item(r, 0).text(), self.table.item(r, 1).text()

    def _delete(self) -> None:
        sel = self._selected()
        if sel is None or self.ctx.tasks.busy:
            return
        if not confirm(self, tr("gamedata.confirm_delete", cc=sel[0], ver=sel[1])):
            return
        try:
            gd.delete(*sel)
        except StudioError as e:
            show_error(self, e)
        self.ctx.notify(tr("gamedata.deleted", cc=sel[0], ver=sel[1]))
        self.refresh()

    def _clean(self) -> None:
        if self.ctx.tasks.busy or not confirm(self, tr("gamedata.confirm_clean",
                                                        n=self.keep.value())):
            return
        try:
            n = gd.delete_old(self.keep.value())
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("gamedata.cleaned", n=n))
        self.refresh()

    def _check(self) -> None:
        self.status.setText(tr("gamedata.checking"))

        def done(raw: dict[str, Any]) -> None:
            if not isValid(self):
                return
            self.raw = raw
            av = self.meta = gd.available(raw)
            self.region.blockSignals(True)
            self.region.clear()
            for a in av:
                self.region.addItem(tr("gamedata.region_item", cc=a.cc, latest=a.latest or "-"), a.cc)
            self.region.blockSignals(False)
            self._fill_versions()
            self.refresh()

        self._run("gamedata.check", gd.fetch_metadata, done)

    def _get_latest(self) -> None:
        cc = self.region.currentData()
        latest = next((a.latest for a in self.meta if a.cc == cc), None)
        if cc and latest:
            self._get(cc, latest)

    def _get(self, cc: str | None, version: str) -> None:
        if not cc or not version or self.raw is None:
            return
        have = {(p.cc, p.version) for p in gd.downloaded()}
        if (cc, version) in have and not confirm(self, tr("gamedata.confirm_redownload",
                                                          cc=cc, ver=version)):
            return
        meta = self.raw
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.status.setText(tr("gamedata.downloading", cc=cc, ver=version))

        def done(pack: gd.Pack) -> None:
            if not isValid(self):
                return
            self.bar.setVisible(False)
            self.status.setText(tr("gamedata.downloaded", cc=pack.cc, ver=pack.version,
                                   size=fmt_size(pack.size)))
            self.ctx.notify(tr("gamedata.downloaded", cc=pack.cc, ver=pack.version,
                               size=fmt_size(pack.size)))
            self.refresh()

        self._run("gamedata.download",
                  lambda: gd.download(cc, version, lambda d, t: self._prog.changed.emit(d, t),
                                      meta=meta), done)

    def _on_progress(self, done: int, total: int) -> None:
        if total:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(done * 1000 / total))
        else:
            self.bar.setRange(0, 0)

    def _run(self, key: str, fn: Any, done: Any) -> None:
        def failed(e: BaseException) -> None:
            if not isValid(self):
                return
            self.bar.setVisible(False)
            self.refresh()
            if isinstance(e, StudioError):
                show_error(self, e)
            else:
                self.status.setText(tr("gamedata.error.unexpected", err=str(e)))

        if not self.ctx.tasks.run(key, fn, done, failed):
            self.status.setText(tr("gamedata.busy"))
        self.refresh()
