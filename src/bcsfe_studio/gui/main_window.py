# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import datetime
import logging
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio import __app_name__, __version__, paths
from bcsfe_studio.gui import pages as P
from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import (
    RecoveryChoice,
    UnsavedChoice,
    ask_recovery,
    ask_unsaved,
    show_error,
)
from bcsfe_studio.gui.icons import app_icon, make_icon
from bcsfe_studio.gui.tasks import TaskRunner
from bcsfe_studio.gui.theme import build_qss, palette
from bcsfe_studio.gui.theme.tokens import SPACE
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.backup_service import BackupService
from bcsfe_studio.service.convert import ConvertService
from bcsfe_studio.service.core_config import CoreConfigService
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import CatService
from bcsfe_studio.service.features.currency import CurrencyService
from bcsfe_studio.service.features.event_tickets import EventTicketService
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
from bcsfe_studio.service.recovery import RecoveryService
from bcsfe_studio.service.server import ServerGate, ServerService
from bcsfe_studio.service.session import SessionContext
from bcsfe_studio.settings import Settings

log = logging.getLogger(__name__)

DRAFT_DELAY_MS = 5000      # recovery draft is written this long after the last edit

NAV = ["dashboard", "currency", "cats", "stages", "treasures", "items", "misc",
       "account", "save_manager", "settings"]
TOP = ("open", "save", "save_as", "backup", "undo", "redo")


def fit_to_screen(size: tuple[int, int], avail: tuple[int, int] | None,
                  margin: float = 0.95) -> tuple[int, int]:
    """Never ask for a window bigger than the usable screen (e.g. 1366x768 at 150% scaling is
    only 910x512 logical pixels)."""
    if not avail:
        return size
    return (min(size[0], int(avail[0] * margin)), min(size[1], int(avail[1] * margin)))


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, session: SessionContext | None = None,
                 recovery: RecoveryService | None = None) -> None:
        super().__init__()
        self.settings = settings
        session = session or SessionContext(
            BackupService(max_backups=int(settings.get("max_backups"))))
        self.session = session
        self.recovery = recovery or RecoveryService(paths.recovery_dir())
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(DRAFT_DELAY_MS)
        self._draft_timer.timeout.connect(self._write_draft)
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
                              ConvertService(session),
                              ServerService(session, ServerGate(settings)),
                              EventTicketService(session),
                              notify=self.notify, reload_open_save=self._reload)
        self.setWindowTitle(__app_name__)
        self.setWindowIcon(app_icon())
        avail = self._available_size()
        w, h = fit_to_screen((1180, 760), avail)
        self.setMinimumSize(*fit_to_screen((860, 560), avail))
        self.resize(w, h)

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
        self._wrappers: dict[str, QScrollArea] = {}
        self.pages: dict[str, P.Page] = {}
        self._add_pages()
        mid.addWidget(self.stack, 1)
        outer.addWidget(self.mid, 1)
        outer.addWidget(self._build_statusbar())
        self.setCentralWidget(central)
        self._build_shortcuts()

        session.subscribe(self.refresh_all)
        session.subscribe(self._schedule_draft)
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
        title.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        lay.addWidget(title)
        lay.addSpacing(SPACE["lg"])
        self.top_buttons: dict[str, QPushButton] = {}
        for key in TOP:
            b = QPushButton(tr(f"topbar.{key}"))
            if key == "open":
                b.setObjectName("primary")
            b.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)   # never clip labels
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
        self.region_badge.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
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
            P.TreasuresPage(c), P.ItemsPage(c), P.MiscPage(c), P.AccountPage(c), P.SaveManagerPage(c),
            P.SettingsPage(c, self._set_theme, self._set_language),
        ):
            self.pages[page.key] = page
            # Pages are scrolled, not squeezed: a page's content may be wider/taller than a small
            # window (or a 150% scaled laptop screen) and must never dictate the window's minimum size.
            wrap = QScrollArea()
            wrap.setWidgetResizable(True)
            wrap.setFrameShape(QFrame.Shape.NoFrame)
            wrap.setWidget(page)
            self._wrappers[page.key] = wrap
            self.stack.addWidget(wrap)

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
        act("Ctrl+B", self.backup_now)
        # Ctrl+1..9 / Ctrl+0: jump to a page (sidebar order), also usable while a field has focus
        for i, key in enumerate(NAV):
            act(f"Ctrl+{(i + 1) % 10}", lambda _c=False, k=key: self.navigate(k))
        self._apply_accessibility()

    def _apply_accessibility(self) -> None:
        """Tooltips with the shortcut, accessible names, and a sensible keyboard focus order."""
        top_seq = {"open": "Ctrl+O", "save": "Ctrl+S", "save_as": "Ctrl+Shift+S",
                   "backup": "Ctrl+B", "undo": "Ctrl+Z", "redo": "Ctrl+Y"}
        for key, b in self.top_buttons.items():
            name = tr(f"topbar.{key}")
            b.setAccessibleName(name)
            b.setToolTip(tr("shortcut.hint", name=name, keys=top_seq[key]))
        for i, key in enumerate(NAV):
            b = self.nav_buttons[key]
            name = tr(f"nav.{key}")
            b.setAccessibleName(name)
            b.setToolTip(tr("shortcut.hint", name=name, keys=f"Ctrl+{(i + 1) % 10}"))
        self.region_badge.setAccessibleName(tr("topbar.no_save"))
        self.status_text.setAccessibleName(tr("status.ready"))
        # Tab order: top bar -> sidebar (the page content follows in creation order)
        chain = [*self.top_buttons.values(), *self.nav_buttons.values()]
        for a, b in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(a, b)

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
        self.stack.setCurrentWidget(self._wrappers[key])
        self.nav_buttons[key].setChecked(True)

    @staticmethod
    def _available_size() -> tuple[int, int] | None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return None
        g = screen.availableGeometry()
        return g.width(), g.height()

    COMPACT_BELOW = 1000      # logical px: below this the top bar shows icons only

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._set_compact(self.width() < self.COMPACT_BELOW)

    def _set_compact(self, compact: bool) -> None:
        if compact == getattr(self, "_compact", None):
            return
        self._compact = compact
        for key, b in self.top_buttons.items():
            b.setText("" if compact else tr(f"topbar.{key}"))
        self._fit_topbar()

    def _fit_topbar(self) -> None:
        for b in self.top_buttons.values():       # sizeHint ignores the icon until the QSS is applied
            b.setMinimumWidth(0)
            b.setMinimumWidth(b.sizeHint().width() + 8)

    def _fit_sidebar(self) -> None:
        """Wide enough for the longest label at the current font/scale (translations differ)."""
        need = max(b.sizeHint().width() for b in self.nav_buttons.values())
        side = self.nav_buttons[NAV[0]].parentWidget()
        if side is not None:
            side.setFixedWidth(max(210, need + 2 * SPACE["sm"] + 4))

    def apply_theme(self, name: str) -> None:
        self._theme = name
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(build_qss(palette(name)))
        self._refresh_nav_icons()
        self._refresh_top_icons()
        self._fit_sidebar()
        self._fit_topbar()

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

    # --- crash recovery draft -------------------------------------------------------------------
    def _schedule_draft(self) -> None:
        if self.session.has_save and self.session.modified:
            self._draft_timer.start()           # debounce: restart on every edit
        else:
            self._draft_timer.stop()
            self.recovery.discard()

    def _write_draft(self) -> None:
        s = self.session
        if not (s.has_save and s.modified):
            return
        if self.tasks.busy:
            self._draft_timer.start()
            return
        try:
            data = s.save.to_data().data
        except Exception:
            log.exception("could not serialise recovery draft")
            return
        self.recovery.write(data, s.path.name if s.path else "")

    def check_recovery(self) -> None:
        """Offer a draft left by a crashed session. Call once after the window is shown."""
        draft = self.recovery.pending()
        if draft is None:
            return
        when = datetime.datetime.fromtimestamp(draft.saved_at).strftime("%Y-%m-%d %H:%M:%S")
        choice = ask_recovery(self, draft.original, when)
        name = draft.original or "SAVE_DATA"
        if choice is RecoveryChoice.EXPORT:
            start = str(Path(self.settings.get("last_dir") or Path.home()) / f"{name}.recovered")
            target_s, _ = QFileDialog.getSaveFileName(self, tr("recovery.export_title"), start)
            if target_s:
                try:
                    self.recovery.export(Path(target_s))
                except StudioError as e:
                    show_error(self, e)
                    self._keep_draft(name)       # damaged/unwritable: do not lose it silently
                    return
                self.notify(tr("recovery.exported", name=Path(target_s).name))
                self.recovery.discard()
                return
            choice = RecoveryChoice.KEEP         # no target chosen: do not lose the data
        if choice is RecoveryChoice.DELETE:
            self.recovery.discard()
            return
        self._keep_draft(name)

    def _keep_draft(self, name: str) -> None:
        try:
            info = self.session.backups.create(self.recovery.read(), "recovery", name)
        except (StudioError, OSError, ValueError) as e:
            log.error("could not move recovery draft to backups: %r", e)
            return                               # leave the draft where it is
        self.recovery.discard()
        self.notify(tr("recovery.kept", name=info.path.name))

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if self.tasks.busy:
            self.notify(tr("status.busy_close"))
            event.ignore()
            return
        if not self._resolve_unsaved():
            event.ignore()
            return
        self._draft_timer.stop()
        self.recovery.discard()                  # clean exit: nothing to recover
        super().closeEvent(event)
