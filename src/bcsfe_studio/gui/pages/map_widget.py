# SPDX-License-Identifier: GPL-3.0-or-later
"""Map/star/stage editor for one MapGroup (events, gauntlets, towers, ...)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import show_error
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.maps import MapCatalog, MapGroup, load_map_catalog


class MapGroupWidget(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.group: MapGroup | None = None
        self.catalogs: dict[str, MapCatalog] = {}
        self._cat_for: object | None = None
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("map.search"))
        self.search.setClearButtonEnabled(True)
        self.maps = QListWidget()
        self.maps.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        ll.addWidget(self.search)
        ll.addWidget(self.maps, 1)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.star = QComboBox()
        self.stars_spin = QSpinBox()
        self.stars_spin.setRange(0, 10)
        self.stars_spin.setValue(1)
        self.btn_clear = QPushButton(tr("map.btn.clear_stars"))
        self.btn_to = QPushButton(tr("map.btn.clear_to"))
        self.count_spin = QSpinBox()
        self.count_spin.setRange(0, 65535)
        self.count_spin.setValue(1)
        self.btn_counts = QPushButton(tr("map.btn.set_counts"))
        for w in (QLabel(tr("map.star")), self.star, QLabel(tr("map.stars_to_clear")),
                  self.stars_spin, self.btn_clear):
            bar.addWidget(w)
        bar.addStretch(1)
        rl.addLayout(bar)
        bar2 = QHBoxLayout()          # two rows: one wide row squeezed the map list to nothing
        for w in (self.btn_to, self.count_spin, self.btn_counts):
            bar2.addWidget(w)
        bar2.addStretch(1)
        rl.addLayout(bar2)
        self.info = QLabel()
        self.info.setObjectName("muted")
        rl.addWidget(self.info)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("story.col.no"), tr("story.col.name"), tr("story.col.clear")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hh.resizeSection(0, 50)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hh.resizeSection(2, 120)
        rl.addWidget(self.table, 1)
        self.spins: list[QSpinBox] = []

        split = QSplitter()
        left.setMinimumWidth(240)
        split.addWidget(left)
        split.addWidget(right)
        split.setChildrenCollapsible(False)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([300, 680])
        lay.addWidget(split, 1)

        self.search.textChanged.connect(lambda _: self._fill_maps())
        self.maps.itemSelectionChanged.connect(self._map_changed)
        self.star.currentIndexChanged.connect(lambda _: self._fill_table())
        self.btn_clear.clicked.connect(self._clear_stars)
        self.btn_to.clicked.connect(self._clear_to)
        self.btn_counts.clicked.connect(self._set_counts)

    # --- data --------------------------------------------------------------------------
    @property
    def svc(self):
        return self.ctx.maps

    def catalog(self) -> MapCatalog:
        return self.catalogs.get(self.group.key, MapCatalog()) if self.group else MapCatalog()

    def set_group(self, group: MapGroup) -> None:
        self.group = group
        self.activated()
        self.refresh()

    def activated(self) -> None:
        s = self.ctx.session
        if self._cat_for is not s.opened:
            self.catalogs.clear()
            self._cat_for = s.opened
        if (not s.has_save or self.group is None or self._loading
                or self.group.key in self.catalogs):
            return
        group, save, opened = self.group, s.save, s.opened
        self._loading = True

        def done(cat: MapCatalog) -> None:
            self._loading = False
            if self.ctx.session.opened is not opened:
                return
            self.catalogs[group.key] = cat
            if self.group is group:
                self.refresh()

        def failed(_e: BaseException) -> None:
            self._loading = False
            self.catalogs[group.key] = MapCatalog()
            if self.group is group:
                self.refresh()

        if not self.ctx.tasks.run("maps.catalog", lambda: load_map_catalog(save, group),
                                  done, failed):
            self._loading = False
            QTimer.singleShot(300, self.activated)   # another task is running: retry shortly

    def _map_ids(self) -> list[int]:
        g = self.group
        total = self.svc.total_maps(g)
        names = self.catalog().names
        ids = [i for i in sorted(names) if i < total] if names else list(range(total))
        return ids

    def _fill_maps(self) -> None:
        sel = self.selected_maps()
        text = self.search.text().strip().lower()
        self.maps.blockSignals(True)
        self.maps.clear()
        names = self.catalog().names
        for mid in self._map_ids():
            name = names.get(mid) or tr("map.unnamed", id=mid)
            label = f"{mid}  {name}"
            if text and text not in label.lower():
                continue
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, mid)
            self.maps.addItem(it)
            if mid in sel:
                it.setSelected(True)
        self.maps.blockSignals(False)
        self._map_changed()

    def selected_maps(self) -> list[int]:
        return [i.data(Qt.ItemDataRole.UserRole) for i in self.maps.selectedItems()]

    def _current_map(self) -> int | None:
        sel = self.selected_maps()
        return sel[0] if sel else None

    def _max_stars(self, mid: int) -> int:
        total = self.svc.total_stars(self.group, mid)
        c = self.catalog().crowns.get(mid)
        return min(total, c) if c else total

    def _map_changed(self) -> None:
        mid = self._current_map()
        self.star.blockSignals(True)
        self.star.clear()
        if mid is not None:
            for s in range(self._max_stars(mid)):
                self.star.addItem(tr("map.star_n", n=s + 1), s)
            self.stars_spin.setMaximum(max(self._max_stars(mid), 1))
        self.star.blockSignals(False)
        self._fill_table()

    def _fill_table(self) -> None:
        mid, star = self._current_map(), self.star.currentData()
        self.table.setRowCount(0)
        self.spins = []
        has = self.ctx.session.has_save and mid is not None and star is not None
        for b in (self.btn_clear, self.btn_to, self.btn_counts):
            b.setEnabled(bool(has))
        if not has:
            self.info.setText("")
            return
        counts = self.svc.counts(self.group, mid, star)
        names = self.catalog().stage_names.get(mid, [])
        self.table.setRowCount(len(counts))
        mx = self.svc.max_clear_count()
        for i, c in enumerate(counts):
            it = QTableWidgetItem(str(i + 1))
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(names[i] if i < len(names) else ""))
            sp = QSpinBox()
            sp.setKeyboardTracking(False)
            sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            sp.setAlignment(Qt.AlignmentFlag.AlignRight)
            sp.setRange(0, mx)
            sp.setValue(c)
            sp.editingFinished.connect(lambda idx=i, s=sp: self._commit(idx, s))
            self.table.setCellWidget(i, 2, sp)
            self.spins.append(sp)
        self.info.setText(tr("map.progress", p=self.svc.progress(self.group, mid, star),
                             total=len(counts)))

    def refresh(self) -> None:
        s = self.ctx.session
        if self.group is None:
            return
        if not s.has_save:
            self.hint.setText(tr("story.no_save"))
            self.hint.setVisible(True)
            self.maps.clear()
            self.table.setRowCount(0)
            return
        total = self.svc.total_maps(self.group)
        if total == 0:
            self.hint.setText(tr("map.empty"))
        elif not self.catalog().names and self.group.key not in self.catalogs:
            self.hint.setText(tr("map.loading"))
        elif not self.catalog().names:
            self.hint.setText(tr("map.no_names"))
        else:
            self.hint.setText("")
        self.hint.setVisible(bool(self.hint.text()))
        self._fill_maps()

    # --- actions -------------------------------------------------------------------------
    def _do(self, label: str, fn) -> None:
        try:
            n = fn()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("story.done", action=label, n=n) if n
                        else tr("story.nochange", action=label))
        self._fill_table()

    def _commit(self, stage: int, spin: QSpinBox) -> None:
        mid, star = self._current_map(), self.star.currentData()
        if mid is None or star is None:
            return
        self._do(tr("story.op.stage"), lambda: self.svc.set_stage_count(
            self.group, mid, star, stage, spin.value()))

    def _clear_stars(self) -> None:
        maps = self.selected_maps()
        stars = self.stars_spin.value()
        if maps:
            self._do(tr("map.btn.clear_stars"),
                     lambda: self.svc.clear_stars(self.group, maps, stars))

    def _clear_to(self) -> None:
        mid, row = self._current_map(), self.table.currentRow()
        if mid is None or row < 0:
            self.ctx.notify(tr("map.pick_stage"))
            return
        stars = max(self.stars_spin.value(), 1)
        self._do(tr("map.btn.clear_to"),
                 lambda: self.svc.clear_to_stage(self.group, mid, stars, row))

    def _set_counts(self) -> None:
        mid, star = self._current_map(), self.star.currentData()
        if mid is not None and star is not None:
            self._do(tr("map.btn.set_counts"), lambda: self.svc.set_star_counts(
                self.group, mid, star, self.count_spin.value()))
