# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.gui.models.cat_model import (
    ICON_H,
    ICON_W,
    CatFilterProxy,
    CatTableModel,
    IconCache,
)
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import (
    RARITY_KEYS,
    CatCatalog,
    EditOptions,
    load_core_catalog,
)
from bcsfe_studio.service.images import CatImageStore

CONFIRM_ABOVE = 100  # ask before touching this many cats at once


class CatsPage(Page):
    key = "cats"

    def __init__(self, ctx: AppContext, store: CatImageStore | None = None) -> None:
        super().__init__(ctx)
        self.store = store or CatImageStore()
        self.icons = IconCache(self.store)
        self.model = CatTableModel(ctx.cats, self.icons)
        self.proxy = CatFilterProxy()
        self.proxy.setSourceModel(self.model)
        self._catalog_for: object | None = None   # OpenedSave the catalog belongs to
        self._loading = False

        # --- toolbar ---
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("cats.search"))
        self.search.setClearButtonEnabled(True)
        self.rarity = QComboBox()
        self.rarity.addItem(tr("cats.filter.rarity_all"), -2)
        for i, k in enumerate(RARITY_KEYS):
            self.rarity.addItem(tr(f"cats.rarity.{k}"), i)
        self.owned = QComboBox()
        for i, k in enumerate(("owned_all", "owned", "not_owned")):
            self.owned.addItem(tr(f"cats.filter.{k}"), i)
        self.count = QLabel()
        self.count.setObjectName("muted")
        self.icons_btn = QPushButton(tr("cats.btn.icons"))
        bar.addWidget(self.search, 1)
        bar.addWidget(self.rarity)
        bar.addWidget(self.owned)
        bar.addWidget(self.icons_btn)
        self.root.addLayout(bar)
        self.notice = QLabel()
        self.notice.setObjectName("muted")
        self.notice.setWordWrap(True)
        self.notice.setVisible(False)
        self.root.addWidget(self.notice)

        # --- table + side panel ---
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.setIconSize(QSize(ICON_W, ICON_H))
        self.table.setWordWrap(False)
        hh = self.table.horizontalHeader()
        hh.setStretchLastSection(False)
        for col, width in enumerate((46, ICON_W + 6, 0, 96, 48, 62, 84, 44)):
            if width:
                hh.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
                hh.resizeSection(col, width)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        side = QWidget()
        side.setObjectName("page")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        self.detail = QLabel(tr("cats.select_hint"))
        self.detail.setWordWrap(True)
        self.detail.setObjectName("muted")
        sl.addWidget(self.detail)
        self.buttons: dict[str, QPushButton] = {}
        sl.addWidget(self._own_card())
        sl.addWidget(self._form_card())
        sl.addWidget(self._level_card())
        self.talent_card = Card(tr("cats.group.talents"))
        self.talent_form = QFormLayout()
        self.talent_card.body.addLayout(self.talent_form)
        self.talent_spins: dict[int, QSpinBox] = {}
        self.talent_apply = QPushButton(tr("cats.detail.talent_apply"))
        self.talent_apply.clicked.connect(self._apply_talent_levels)
        self.talent_card.body.addWidget(self.talent_apply)
        self.talent_card.body.addWidget(self._btn("max_talents", self._max_talents))
        self.talent_card.body.addWidget(self._btn("remove_talents", self._remove_talents))
        sl.addWidget(self.talent_card)
        sl.addWidget(self._guide_card())
        sl.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(side)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(280)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        split = QSplitter()
        split.addWidget(self.table)
        split.addWidget(scroll)
        split.setSizes([760, 300])
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        self.root.addWidget(split, 1)
        self.root.addWidget(self.count)

        self.search.textChanged.connect(lambda t: self._filter(text=t))
        self.rarity.currentIndexChanged.connect(
            lambda _: self._filter(rarity=self.rarity.currentData()))
        self.owned.currentIndexChanged.connect(
            lambda _: self._filter(owned=self.owned.currentData()))
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._selection_changed())
        self.icons_btn.clicked.connect(self._icon_dialog)

    # --- building blocks ------------------------------------------------------------------
    def _btn(self, key: str, fn: Callable[[], None]) -> QPushButton:
        b = QPushButton(tr(f"cats.btn.{key}"))
        b.clicked.connect(fn)
        self.buttons[key] = b
        return b

    def _own_card(self) -> Card:
        c = Card(tr("cats.group.ownership"))
        row = QHBoxLayout()
        row.addWidget(self._btn("unlock", lambda: self._do("unlock", self.ctx.cats.unlock)))
        row.addWidget(self._btn("remove", lambda: self._do("remove", self.ctx.cats.remove)))
        c.body.addLayout(row)
        return c

    def _form_card(self) -> Card:
        c = Card(tr("cats.group.forms"))
        self.force = QCheckBox(tr("cats.btn.force"))
        c.body.addWidget(self.force)
        svc = self.ctx.cats
        c.body.addWidget(self._btn("true_form", lambda: self._do(
            "true_form", lambda ids: svc.true_form(ids, self.force.isChecked()))))
        c.body.addWidget(self._btn("fourth_form", lambda: self._do(
            "fourth_form", lambda ids: svc.fourth_form(ids, self.force.isChecked()))))
        c.body.addWidget(self._btn("remove_true_form", lambda: self._do(
            "remove_true_form", svc.remove_true_form)))
        c.body.addWidget(self._btn("remove_fourth_form", lambda: self._do(
            "remove_fourth_form", svc.remove_fourth_form)))
        return c

    def _level_card(self) -> Card:
        c = Card(tr("cats.group.level"))
        form = QFormLayout()
        self.base_chk = QCheckBox(tr("cats.level.base"))
        self.base_spin = QSpinBox()
        self.plus_chk = QCheckBox(tr("cats.level.plus"))
        self.plus_spin = QSpinBox()
        for spin in (self.base_spin, self.plus_spin):
            spin.setRange(0, 65535)
            spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.base_spin.setRange(1, 65535)
        form.addRow(self.base_chk, self.base_spin)
        form.addRow(self.plus_chk, self.plus_spin)
        c.body.addLayout(form)
        c.body.addWidget(self._btn("apply_level", self._apply_level))
        c.body.addWidget(self._btn("max_level", lambda: self._do(
            "max_upgrade", self.ctx.cats.max_upgrade)))
        return c

    def _guide_card(self) -> Card:
        c = Card(tr("cats.group.guide"))
        svc = self.ctx.cats
        row = QHBoxLayout()
        row.addWidget(self._btn("guide_on", lambda: self._do(
            "guide", lambda ids: svc.set_cat_guide(ids, True))))
        row.addWidget(self._btn("guide_off", lambda: self._do(
            "guide", lambda ids: svc.set_cat_guide(ids, False))))
        c.body.addLayout(row)
        return c

    # --- selection / filtering --------------------------------------------------------
    def _filter(self, **kw) -> None:
        self.proxy.set_filters(**kw)
        self._update_count()

    def selected_ids(self) -> list[int]:
        rows = {self.proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedRows()}
        return [self.model.cat_id(r) for r in sorted(rows)]

    def select_ids(self, ids: list[int]) -> None:
        sm = self.table.selectionModel()
        sm.clearSelection()
        for cid in ids:
            idx = self.proxy.mapFromSource(self.model.index(cid, 0))
            if idx.isValid():
                sm.select(idx, QItemSelectionModel.SelectionFlag.Select
                          | QItemSelectionModel.SelectionFlag.Rows)

    def _update_count(self) -> None:
        if not self.ctx.session.has_save:
            self.count.setText("")
            return
        self.count.setText(tr("cats.count", shown=self.proxy.rowCount(),
                              total=self.model.rowCount(), selected=len(self.selected_ids())))

    def _set_notice(self, text: str) -> None:
        self.notice.setText(text)
        self.notice.setVisible(bool(text))

    def _selection_changed(self) -> None:
        self._update_count()
        self._rebuild_detail()
        self._update_enabled()

    def _rebuild_detail(self) -> None:
        while self.talent_form.rowCount():
            self.talent_form.removeRow(0)
        self.talent_spins.clear()
        ids = self.selected_ids()
        svc = self.ctx.cats
        if not ids:
            self.detail.setText(tr("cats.select_hint"))
            return
        if len(ids) > 1:
            self.detail.setText(tr("cats.detail.multi", n=len(ids)))
            return
        cat = svc.by_id(ids[0])
        meta = svc.catalog.get(ids[0])
        if cat is None:
            return
        self.detail.setText(f"#{cat.id}  {meta.display_name() or ''}")
        self.base_spin.setMaximum((svc.limits(cat.id) or (65535, 0))[0])
        self.base_spin.setValue(cat.upgrade.get_base())
        self.plus_spin.setValue(cat.upgrade.plus)
        for t in meta.talents:
            spin = QSpinBox()
            spin.setRange(0, max(t.max_level, 1))
            spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            cur = next((x.level for x in (cat.talents or []) if x.id == t.id), 0)
            spin.setValue(cur)
            self.talent_spins[t.id] = spin
            self.talent_form.addRow(f"{t.name} (≤{max(t.max_level, 1)})", spin)

    def _update_enabled(self) -> None:
        has_sel = bool(self.ctx.session.has_save and self.selected_ids())
        have_stats = self.ctx.cats.catalog.has_stats
        have_tal = self.ctx.cats.catalog.has_talents
        free = {"unlock", "remove", "remove_true_form", "remove_fourth_form",
                "guide_on", "guide_off", "remove_talents"}
        for k, b in self.buttons.items():
            b.setEnabled(has_sel and (k in free or (k in ("true_form", "fourth_form")
                                                   and (have_stats or self.force.isChecked()))
                                      or (k in ("apply_level", "max_level") and have_stats)
                                      or (k == "max_talents" and have_tal)))
        self.talent_apply.setEnabled(has_sel and have_tal and bool(self.talent_spins)
                                     and len(self.selected_ids()) == 1)
        self.force.setEnabled(has_sel)

    # --- actions --------------------------------------------------------------------------
    def _do(self, op: str, fn: Callable[[list[int]], int]) -> None:
        ids = self.selected_ids()
        if not ids or not self.ctx.session.has_save:
            return
        action = tr(f"cats.op.{op}", n=len(ids))
        if len(ids) >= CONFIRM_ABOVE and not confirm(
                self, tr("cats.confirm_many", n=len(ids), action=action)):
            return
        try:
            n = fn(ids)
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("cats.done", action=action, n=n) if n
                        else tr("cats.nochange", action=action))

    def _apply_level(self) -> None:
        base = self.base_spin.value() if self.base_chk.isChecked() else None
        plus = self.plus_spin.value() if self.plus_chk.isChecked() else None
        if base is None and plus is None:
            self.ctx.notify(tr("cats.level.keep"))
            return
        self._do("upgrade", lambda ids: self.ctx.cats.set_upgrade(ids, base, plus))

    def _apply_talent_levels(self) -> None:
        levels = {tid: s.value() for tid, s in self.talent_spins.items()}
        self._do("talents", lambda ids: self.ctx.cats.set_talents(ids, levels))

    def _max_talents(self) -> None:
        self._do("talents", lambda ids: self.ctx.cats.set_talents(ids, maximum=True))

    def _remove_talents(self) -> None:
        self._do("remove_talents", self.ctx.cats.remove_talents)

    # --- game data -------------------------------------------------------------------
    def activated(self) -> None:
        """Called when the page is shown: load game data once per opened save."""
        s = self.ctx.session
        if not s.has_save or self._loading or self._catalog_for is s.opened:
            return
        opened = s.opened
        save = s.save
        self._loading = True
        self._set_notice(tr("cats.loading", done=0, total=len(save.cats.cats)))

        def work() -> CatCatalog:
            return load_core_catalog(save)

        def done(cat: CatCatalog) -> None:
            self._loading = False
            if self.ctx.session.opened is not opened:   # another save was opened meanwhile
                self.activated()
                return
            self._catalog_for = opened
            svc = self.ctx.cats
            svc.catalog = cat
            try:
                svc.options = EditOptions.from_core()
            except Exception:  # noqa: BLE001 - config unreadable: keep defaults
                pass
            self.icons.clear()
            self._set_notice("" if cat.has_stats else tr("cats.no_data"))
            self.ctx.notify(tr("cats.loaded", n=len(cat.meta)))
            self.proxy.invalidate()
            self.model.refresh_values()
            self._selection_changed()

        def failed(e: BaseException) -> None:
            self._loading = False
            self._catalog_for = opened
            self._set_notice(tr("cats.no_data"))

        if not self.ctx.tasks.run("cats.catalog", work, done, failed):
            self._loading = False
            self._set_notice("")

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        if not has:
            self._catalog_for = None
            self.ctx.cats.catalog = CatCatalog()
            self._set_notice(tr("cats.no_save"))
        elif self.notice.text() == tr("cats.no_save"):
            self._set_notice("")
        self.model.sync()
        self._update_count()
        self._update_enabled()
        self.table.setEnabled(has)

    # --- icons ----------------------------------------------------------------------------
    def _icon_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("cats.icons.title"))
        lay = QVBoxLayout(dlg)
        info = QLabel(tr("cats.icons.info", n=self.store.count()))
        info.setWordWrap(True)
        lay.addWidget(info)
        dl = QPushButton(tr("cats.icons.download"))
        im = QPushButton(tr("cats.icons.import"))
        lay.addWidget(dl)
        lay.addWidget(im)
        dl.clicked.connect(lambda: (dlg.accept(), self._download_icons()))
        im.clicked.connect(lambda: (dlg.accept(), self._import_icons()))
        dlg.exec()

    def _download_icons(self) -> None:
        def done(res: tuple[int, int]) -> None:
            self.icons.clear()
            self.model.refresh_values()
            self.ctx.notify(tr("cats.icons.done", got=res[0], failed=res[1]))

        def failed(e: BaseException) -> None:
            show_error(self, e if isinstance(e, StudioError) else StudioError("error.icons.download_failed", str(e)))

        self.ctx.notify(tr("cats.icons.downloading", done=0, total="?"))
        if not self.ctx.tasks.run("cats.icons", self.store.download_all, done, failed):
            self.ctx.notify(tr("status.busy"))

    def _import_icons(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("cats.icons.import"))
        if not d:
            return
        n = self.store.import_folder(Path(d))
        self.icons.clear()
        self.model.refresh_values()
        self.ctx.notify(tr("cats.icons.imported", n=n))
