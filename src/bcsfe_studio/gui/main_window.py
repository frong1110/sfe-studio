# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio import __app_name__, __version__
from bcsfe_studio.gui import pages as P
from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import UnsavedChoice, ask_unsaved, show_error
from bcsfe_studio.gui.icons import make_icon
from bcsfe_studio.gui.tasks import TaskRunner
from bcsfe_studio.gui.theme import build_qss, palette
from bcsfe_studio.gui.theme.tokens import SPACE
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.backup_service import BackupService
from bcsfe_studio.service.core_config import CoreConfigService
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import CatService
from bcsfe_studio.service.features.currency import CurrencyService
from bcsfe_studio.service.features.flags import FlagService
from bcsfe_studio.service.features.gamoto import GamotoService
from bcsfe_studio.service.features.items import BattleItemService, ItemListService
from bcsfe_studio.service.features.maps import MapService
from bcsfe_studio.service.features.misc_data import MiscService
from bcsfe_studio.service.features.orbs import OrbService
from bcsfe_studio.service.features.scores import ScoreService
from bcsfe_studio.service.features.skills import SkillService
from bcsfe_studio.service.features.special_stages import SpecialStageService
from bcsfe_studio.service.features.storage import StorageService
from bcsfe_studio.service.features.story import StoryService
from bcsfe_studio.service.session import SessionContext
from bcsfe_studio.settings import Settings

log = logging.getLogger(__name__)

NAV = ["dashboard", "currency", "cats", "stages", "treasures", "items", "misc",
       "save_manager", "settings"]
TOP = ("open", "save", "save_as", "backup", "undo", "redo")


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, session: SessionContext | None = None) -> None:
        super().__init__()
        self.settings = settings
        session = session or SessionContext(
            BackupService(max_backups=int(settings.get("max_backups"))))
        self.session = session
        self.tasks = TaskRunner()
        self.ctx = AppContext(session, settings, self.tasks, CurrencyService(session),
                              FlagService(session), CatService(session),
                              ItemListService(session), StoryService(session),
                              MapService(session),
                              SpecialStageService(session),
                              ScoreService(session),
                              GamotoService(session),
                              MiscService(session),
                              BattleItemService(session),
                              SkillService(session),
                              StorageService(session),
                              OrbService(session),
                              CoreConfigService(),
                              notify=self.notify, reload_open_save=self._reload)
        self.setWindowTitle(__app_name__)
        self.resize(1180, 760)
        self.setMinimumSize(860, 560)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.topbar = self._build_topbar()
        outer.addWidget(self.topbar)
        self.mid = QWidget()
        mid = QHBoxLayout(self.mid)
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        mid.addWidget(self._build_sidebar())
        self.stack = QStackedWidget()
        self.pages: dict[str, P.Page] = {}
        self._add_pages()
        mid.addWidget(self.stack, 1)
        outer.addWidget(self.mid, 1)
        outer.addWidget(self._build_statusbar())
        self.setCentralWidget(central)
        self._build_shortcuts()

        session.subscribe(self.refresh_all)
        self.tasks.busy_changed.connect(self._busy_changed)
        self.apply_theme(settings.get("theme"))
        self.navigate("dashboard")
        self.refresh_all()

    # --- construction -------------------------------------------------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("topbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(SPACE["md"], SPACE["sm"], SPACE["md"], SPACE["sm"])
        title = QLabel(__app_name__)
        title.setObjectName("appTitle")
        lay.addWidget(title)
        lay.addSpacing(SPACE["lg"])
        self.top_buttons: dict[str, QPushButton] = {}
        for key in TOP:
            b = QPushButton(tr(f"topbar.{key}"))
            if key == "open":
                b.setObjectName("primary")
            self.top_buttons[key] = b
            lay.addWidget(b)
            if key == "backup":
                lay.addSpacing(SPACE["md"])
        self.top_buttons["open"].clicked.connect(self.open_dialog)
        self.top_buttons["save"].clicked.connect(self.save)
        self.top_buttons["save_as"].clicked.connect(self.save_as)
        self.top_buttons["backup"].clicked.connect(self.backup_now)
        self.top_buttons["undo"].clicked.connect(self.undo)
        self.top_buttons["redo"].clicked.connect(self.redo)
        lay.addStretch(1)
        self.region_badge = QLabel(tr("topbar.no_save"))
        self.region_badge.setObjectName("badge")
        lay.addWidget(self.region_badge)
        self.modified_badge = QLabel(tr("topbar.modified"))
        self.modified_badge.setObjectName("badgeWarn")
        self.modified_badge.setVisible(False)
        lay.addWidget(self.modified_badge)
        return bar

    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(210)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(SPACE["sm"], SPACE["md"], SPACE["sm"], SPACE["md"])
        lay.setSpacing(SPACE["xs"])
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        self.nav_group.buttonToggled.connect(lambda *_: self._refresh_nav_icons())
        for key in NAV:
            if key == "settings":
                lay.addStretch(1)
            b = QPushButton(" " + tr(f"nav.{key}"))
            b.setObjectName("navButton")
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, k=key: self.navigate(k))
            self.nav_group.addButton(b)
            self.nav_buttons[key] = b
            lay.addWidget(b)
        return side

    def _build_statusbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("statusbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(SPACE["md"], SPACE["xs"], SPACE["md"], SPACE["xs"])
        self.status_text = QLabel(tr("status.ready"))
        self.status_text.setObjectName("statusText")
        lay.addWidget(self.status_text, 1)
        ver = QLabel(tr("status.version", version=__version__))
        ver.setObjectName("statusText")
        lay.addWidget(ver)
        return bar

    def _add_pages(self) -> None:
        c = self.ctx
        for page in (
            P.DashboardPage(c), P.CurrencyPage(c), P.CatsPage(c), P.StagesPage(c),
            P.TreasuresPage(c), P.ItemsPage(c), P.MiscPage(c), P.SaveManagerPage(c),
            P.SettingsPage(c, self._set_theme, self._set_language),
        ):
            self.pages[page.key] = page
            self.stack.addWidget(page)

    def _build_shortcuts(self) -> None:
        def act(seq: str | QKeySequence.StandardKey, fn) -> None:
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(fn)
            self.addAction(a)

        act(QKeySequence.StandardKey.Open, self.open_dialog)
        act(QKeySequence.StandardKey.Save, self.save)
        act("Ctrl+Shift+S", self.save_as)
        act(QKeySequence.StandardKey.Undo, self.undo)
        act("Ctrl+Y", self.redo)
        act("Ctrl+Shift+Z", self.redo)

    # --- state ----------------------------------------------------------
    def notify(self, text: str) -> None:
        self.status_text.setText(text)

    def refresh_all(self) -> None:
        s = self.session
        has = s.has_save
        busy = self.tasks.busy
        tb = s.tracker
        self.top_buttons["open"].setEnabled(not busy)
        self.top_buttons["save"].setEnabled(has and not busy)
        self.top_buttons["save_as"].setEnabled(has and not busy)
        self.top_buttons["backup"].setEnabled(has and not busy)
        self.top_buttons["undo"].setEnabled(tb.can_undo and not busy)
        self.top_buttons["redo"].setEnabled(tb.can_redo and not busy)
        if has:
            save = s.save
            self.region_badge.setText(tr("topbar.region", cc=str(save.cc).upper(),
                                         version=save.game_version.to_string()))
        else:
            self.region_badge.setText(tr("topbar.no_save"))
        self.modified_badge.setVisible(has and s.modified)
        name = s.path.name if s.path else ""
        self.setWindowTitle(f"{name}{'*' if s.modified else ''} — {__app_name__}" if name
                            else __app_name__)
        for page in self.pages.values():
            page.refresh()
        self._refresh_top_icons()

    def _busy_changed(self, busy: bool) -> None:
        self.mid.setEnabled(not busy)
        self.refresh_all()

    # --- actions --------------------------------------------------------
    def _resolve_unsaved(self) -> bool:
        """True if it is OK to discard/replace the current state."""
        if not (self.session.has_save and self.session.modified):
            return True
        choice = ask_unsaved(self)
        if choice is UnsavedChoice.CANCEL:
            return False
        if choice is UnsavedChoice.SAVE:
            try:
                self.session.save_to_disk()
            except StudioError as e:
                show_error(self, e)
                return False
        return True

    def open_dialog(self) -> None:
        if self.tasks.busy or not self._resolve_unsaved():
            return
        start = self.settings.get("last_dir") or str(Path.home())
        path_s, _ = QFileDialog.getOpenFileName(self, tr("dialog.open_title"), start,
                                                tr("dialog.filter_all"))
        if path_s:
            self.open_path(Path(path_s))

    def open_path(self, path: Path) -> bool:
        self.notify(tr("status.opening"))

        def done(opened) -> None:
            self.session.adopt(opened)
            if self.settings.get("remove_ban_message_on_open") and self.ctx.flags.remove_ban_message():
                self.notify(tr("status.ban_removed"))
            self.settings.set("last_dir", str(path.parent))
            self.notify(tr("status.opened", name=path.name))

        def failed(e: BaseException) -> None:
            self.notify(tr("status.ready"))
            show_error(self, e)

        started = self.tasks.run("open", lambda: self.session.saves.open(path), done, failed)
        if not started:
            self.notify(tr("status.busy"))
        return started

    def _reload(self) -> None:
        if self.session.path is not None:
            self.session.tracker.clear()  # restored file replaces any edits
            self.open_path(self.session.path)

    def save(self) -> None:
        if self.session.has_save and not self.tasks.busy:
            self._write(None)

    def save_as(self) -> None:
        if not self.session.has_save or self.tasks.busy:
            return
        start = str(self.session.path or Path.home())
        path_s, _ = QFileDialog.getSaveFileName(self, tr("dialog.save_as_title"), start)
        if path_s:
            self._write(Path(path_s))

    def _write(self, target: Path | None) -> None:
        self.notify(tr("status.saving"))
        opened = self.session.opened

        def done(written: Path) -> None:
            self.session.after_saved()
            self.notify(tr("status.saved", name=written.name))

        def failed(e: BaseException) -> None:
            self.notify(tr("status.ready"))
            show_error(self, e)

        if not self.tasks.run("save", lambda: self.session.saves.write(opened, target), done, failed):
            self.notify(tr("status.busy"))

    def backup_now(self) -> None:
        try:
            info = self.session.manual_backup()
        except StudioError as e:
            show_error(self, e)
            return
        self.notify(tr("status.backup_done", name=info.path.name))
        self.pages["save_manager"].refresh()

    def undo(self) -> None:
        if not self.tasks.busy and self.session.tracker.undo():
            self.notify(tr("status.undo", name=self.session.tracker.log[-1].removeprefix("undo: ")))

    def redo(self) -> None:
        if not self.tasks.busy and self.session.tracker.redo():
            self.notify(tr("status.redo", name=self.session.tracker.log[-1].removeprefix("redo: ")))

    # --- theme / language ---------------------------------------------------
    def navigate(self, key: str) -> None:
        self.pages[key].refresh()
        self.pages[key].activated()
        self.stack.setCurrentWidget(self.pages[key])
        self.nav_buttons[key].setChecked(True)

    def apply_theme(self, name: str) -> None:
        self._theme = name
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(build_qss(palette(name)))
        self._refresh_nav_icons()
        self._refresh_top_icons()

    def _refresh_nav_icons(self) -> None:
        p = palette(getattr(self, "_theme", "dark"))
        for key, b in self.nav_buttons.items():
            b.setIcon(make_icon(key, p.accent_text if b.isChecked() else p.text))

    def _refresh_top_icons(self) -> None:
        p = palette(getattr(self, "_theme", "dark"))
        for key, b in self.top_buttons.items():
            color = p.accent_text if key == "open" and b.isEnabled() else (
                p.text if b.isEnabled() else p.text_muted)
            b.setIcon(make_icon(key, color))

    def _set_theme(self, name: str) -> None:
        self.settings.set("theme", name)
        self.apply_theme(name)

    def _set_language(self, code: str) -> None:
        self.settings.set("language", code)
        self.notify(tr("settings.restart_hint"))

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if self.tasks.busy:
            event.ignore()
            return
        if not self._resolve_unsaved():
            event.ignore()
            return
        super().closeEvent(event)
