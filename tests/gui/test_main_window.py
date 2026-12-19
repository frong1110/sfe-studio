# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

pytest.importorskip("pytestqt")

from bcsfe_studio import i18n  # noqa: E402
from bcsfe_studio.gui.main_window import NAV, MainWindow  # noqa: E402
from bcsfe_studio.settings import Settings  # noqa: E402


@pytest.fixture
def win(qtbot):
    i18n.set_language("ko")
    w = MainWindow(Settings())
    qtbot.addWidget(w)
    return w


def test_builds_with_all_nav_pages(win):
    assert set(win.pages) == set(NAV)
    assert win.stack.count() == len(NAV)
    assert win.nav_buttons["dashboard"].isChecked()


def test_navigation_switches_pages(win):
    for key in NAV:
        win.navigate(key)
        assert win.stack.currentWidget() is win.pages[key]
        assert win.nav_buttons[key].isChecked()


def test_save_buttons_disabled_until_phase2(win):
    assert not any(b.isEnabled() for b in win.top_buttons.values())


def test_theme_switch_persists(win):
    win._set_theme("light")
    assert Settings().get("theme") == "light"
    win._set_theme("dark")
    assert Settings().get("theme") == "dark"


def test_no_hardcoded_korean_in_gui_code():
    import pathlib
    import re

    root = pathlib.Path(__file__).parents[2] / "src" / "bcsfe_studio" / "gui"
    for f in root.rglob("*.py"):
        assert not re.search(r"[가-힣]", f.read_text(encoding="utf-8")), f
