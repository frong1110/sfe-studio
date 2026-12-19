# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from bcsfe_studio import __app_name__, __version__
from bcsfe_studio.gui.icons import make_icon
from bcsfe_studio.gui.pages import pages as P
from bcsfe_studio.gui.theme import build_qss, palette
from bcsfe_studio.gui.theme.tokens import SPACE
from bcsfe_studio.i18n import tr
from bcsfe_studio.settings import Settings

NAV = ["dashboard", "currency", "cats", "stages", "treasures", "items", "misc",
       "save_manager", "settings"]


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.setWindowTitle(__app_name__)
        self.resize(1180, 760)
        self.setMinimumSize(860, 560)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_topbar())

        mid = QHBoxLayout()
        mid.setSpacing(0)
        mid.addWidget(self._build_sidebar())
        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        self._add_pages()
        mid.addWidget(self.stack, 1)
        outer.addLayout(mid, 1)
        outer.addWidget(self._build_statusbar())
        self.setCentralWidget(central)

        self.apply_theme(settings.get("theme"))
        self.navigate("dashboard")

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
        for key in ("open", "save", "save_as", "backup"):
            b = QPushButton(tr(f"topbar.{key}"))
            b.setObjectName("primary" if key == "open" else "")
            b.setEnabled(False)  # Phase 2
            b.setToolTip(tr("topbar.not_available"))
            self.top_buttons[key] = b
            lay.addWidget(b)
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
        s = self.settings
        for page in (
            P.DashboardPage(), P.CurrencyPage(), P.CatsPage(), P.StagesPage(),
            P.TreasuresPage(), P.ItemsPage(), P.MiscPage(), P.SaveManagerPage(),
            P.SettingsPage(self._set_theme, self._set_language, s.get("theme"), s.get("language")),
        ):
            self.pages[page.key] = page
            self.stack.addWidget(page)

    # --- behaviour ----------------------------------------------------
    def navigate(self, key: str) -> None:
        self.stack.setCurrentWidget(self.pages[key])
        self.nav_buttons[key].setChecked(True)

    def apply_theme(self, name: str) -> None:
        p = palette(name)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(build_qss(p))
        icon_names = {k: k for k in NAV}
        for key, b in self.nav_buttons.items():
            color = p.accent_text if b.isChecked() else p.text
            b.setIcon(make_icon(icon_names[key], color))
        for key, b in self.top_buttons.items():
            b.setIcon(make_icon(key, p.accent_text if key == "open" and b.isEnabled() else p.text_muted))
        self._theme = name

    def _refresh_nav_icons(self) -> None:
        p = palette(self._theme)
        for key, b in self.nav_buttons.items():
            b.setIcon(make_icon(key, p.accent_text if b.isChecked() else p.text))

    def _set_theme(self, name: str) -> None:
        self.settings.set("theme", name)
        self.apply_theme(name)

    def _set_language(self, code: str) -> None:
        self.settings.set("language", code)
        self.status_text.setText(tr("settings.restart_hint"))

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        # Phase 2: unsaved-changes confirmation hooks in here.
        super().closeEvent(event)
