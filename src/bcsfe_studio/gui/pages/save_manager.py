# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.json_io import export_json, import_json


def human_size(n: int) -> str:
    return f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


class SaveManagerPage(Page):
    key = "save_manager"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        card = Card(tr("save.manager.backups"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("save.manager.col_time"), tr("save.manager.col_kind"),
                                              tr("save.manager.col_name"), tr("save.manager.col_size")])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._sel_changed)
        card.body.addWidget(self.table, 1)
        self.empty = QLabel(tr("save.manager.none"))
        self.empty.setObjectName("muted")
        card.body.addWidget(self.empty)

        bar = QHBoxLayout()
        self.btn_backup = QPushButton(tr("save.manager.backup_now"))
        self.btn_restore = QPushButton(tr("save.manager.restore"))
        self.btn_delete = QPushButton(tr("save.manager.delete"))
        self.btn_folder = QPushButton(tr("save.manager.open_folder"))
        for b in (self.btn_backup, self.btn_restore, self.btn_delete, self.btn_folder):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(QLabel(tr("save.manager.max_backups")))
        self.max_spin = QSpinBox()
        self.max_spin.setRange(1, 1000)
        self.max_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.max_spin.setValue(int(ctx.settings.get("max_backups")))
        self.max_spin.editingFinished.connect(self._max_changed)
        bar.addWidget(self.max_spin)
        card.body.addLayout(bar)
        self.root.addWidget(card, 1)

        jcard = Card(tr("json.title"))
        warn = QLabel(tr("json.hint"))
        warn.setObjectName("muted")
        warn.setWordWrap(True)
        jcard.body.addWidget(warn)
        self.cred = QCheckBox(tr("json.include_credentials"))
        jcard.body.addWidget(self.cred)
        jbar = QHBoxLayout()
        self.btn_export = QPushButton(tr("json.export"))
        self.btn_import = QPushButton(tr("json.import"))
        jbar.addWidget(self.btn_export)
        jbar.addWidget(self.btn_import)
        jbar.addStretch(1)
        jcard.body.addLayout(jbar)
        self.root.addWidget(jcard)
        self.btn_export.clicked.connect(self._export_json)
        self.btn_import.clicked.connect(self._import_json)

        self.btn_backup.clicked.connect(self._backup_now)
        self.btn_restore.clicked.connect(self._restore)
        self.btn_delete.clicked.connect(self._delete)
        self.btn_folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(ctx.session.backups.root))))
        self.infos: list = []
        self.last_import_warnings: list[str] = []
        self.refresh()

    def _selected(self):
        rows = self.table.selectionModel().selectedRows()
        return self.infos[rows[0].row()] if rows else None

    def _sel_changed(self) -> None:
        has = self._selected() is not None
        self.btn_restore.setEnabled(has)
        self.btn_delete.setEnabled(has)

    def _max_changed(self) -> None:
        self.ctx.settings.set("max_backups", self.max_spin.value())
        self.ctx.session.backups.max_backups = self.max_spin.value()
        self.ctx.session.backups.prune()
        self.refresh()

    def _backup_now(self) -> None:
        try:
            info = self.ctx.session.manual_backup()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("status.backup_done", name=info.path.name))
        self.refresh()

    def _restore(self) -> None:
        info = self._selected()
        if info is None:
            return
        s = self.ctx.session
        start = str(s.path or Path(self.ctx.settings.get("last_dir") or Path.home()) / info.original_name)
        target_s, _ = QFileDialog.getSaveFileName(self, tr("save.manager.restore_title"), start)
        if not target_s:
            return
        target = Path(target_s)
        if not confirm(self, tr("save.manager.restore_confirm", target=str(target))):
            return
        try:
            s.backups.restore(info, target)
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("save.manager.restored", name=target.name))
        if s.path is not None and target == s.path:
            self.ctx.reload_open_save()
        self.refresh()

    def _start_dir(self) -> Path:
        return Path(self.ctx.settings.get("last_dir") or Path.home())

    def _export_json(self) -> None:
        s = self.ctx.session
        if not s.has_save:
            self.ctx.notify(tr("items.no_save"))
            return
        creds = self.cred.isChecked()
        if creds and not confirm(self, tr("json.credentials_confirm")):
            return
        start = str(self._start_dir() / "SAVE_DATA.json")
        target_s, _ = QFileDialog.getSaveFileName(self, tr("json.export_title"), start,
                                                  tr("json.filter"))
        if not target_s:
            return
        try:
            export_json(s.save, Path(target_s), creds)
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("json.exported", name=Path(target_s).name))

    def _import_json(self) -> None:
        src_s, _ = QFileDialog.getOpenFileName(self, tr("json.import_title"),
                                               str(self._start_dir()), tr("json.filter"))
        if not src_s:
            return
        dst_s, _ = QFileDialog.getSaveFileName(self, tr("json.import_target"),
                                               str(self._start_dir() / "SAVE_DATA"))
        if not dst_s:
            return
        s = self.ctx.session
        try:
            target, warnings = import_json(Path(src_s), s.backups, Path(dst_s))
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("json.imported", name=target.name))
        self.last_import_warnings = warnings
        if warnings:
            show_error(self, StudioError("json.warning.version"))
        self.refresh()

    def _delete(self) -> None:
        info = self._selected()
        if info is None or not confirm(self, tr("save.manager.delete_confirm")):
            return
        self.ctx.session.backups.delete(info)
        self.refresh()

    def refresh(self) -> None:
        self.infos = self.ctx.session.backups.list()
        self.table.setRowCount(len(self.infos))
        for r, i in enumerate(self.infos):
            vals = [f"{i.time:%Y-%m-%d %H:%M:%S}", tr(f"backup.kind.{i.label}"),
                    i.original_name, human_size(i.size)]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(v))
        self.empty.setVisible(not self.infos)
        self.table.setVisible(bool(self.infos))
        self._sel_changed()
