# SPDX-License-Identifier: GPL-3.0-or-later
from bcsfe.core.game.map.aku import ChaptersStars as AkuStars
from bcsfe.core.game.map.enigma import Stage
from bcsfe_studio.service.features.maps import MapCatalog

from .conftest import open_and_wait


def _setup(qtbot, win, path, monkeypatch):
    monkeypatch.setattr("bcsfe_studio.gui.pages.story_pages.load_story_names",
                        lambda s: {"chapters": [], "stages": {}, "treasure": []})
    monkeypatch.setattr("bcsfe_studio.gui.pages.special_widgets.load_map_catalog",
                        lambda s, g: MapCatalog({0: "정신과 시간의 둥지", 1: "둘"}, {}, {}))
    monkeypatch.setattr("bcsfe_studio.gui.pages.special_widgets.load_aku_names",
                        lambda s: ["아쿠1", "아쿠2", "아쿠3"])
    open_and_wait(qtbot, win, path)
    sf = win.session.save
    sf.enigma_clears.stages = []
    sf.aku.chapters = [AkuStars.init(3, 1)]
    page = win.pages["stages"]
    win.navigate("stages")
    return page


def _go(qtbot, win, page, key):
    page.category.setCurrentIndex(page.category.findData(key))
    w = page.specials[key]
    qtbot.waitUntil(lambda: not win.tasks.busy, timeout=10000)
    return w


def test_categories_exist_and_toggle(qtbot, win, save_file, monkeypatch):
    page = _setup(qtbot, win, save_file, monkeypatch)
    w = _go(qtbot, win, page, "aku")
    assert not w.isHidden() and page.table.isHidden() and page.map_widget.isHidden()
    page.category.setCurrentIndex(0)
    assert w.isHidden() and not page.table.isHidden()


def test_aku_progress_via_gui(qtbot, win, save_file, monkeypatch):
    page = _setup(qtbot, win, save_file, monkeypatch)
    w = _go(qtbot, win, page, "aku")
    qtbot.waitUntil(lambda: w.table.rowCount() == 3 and w.table.item(1, 1).text() == "아쿠2",
                    timeout=8000)
    w.progress.setValue(2)
    w.btn_progress.click()
    assert win.ctx.special.aku_counts() == [1, 1, 0] and win.session.modified


def test_enigma_widget_add_and_wipe(qtbot, win, save_file, monkeypatch):
    page = _setup(qtbot, win, save_file, monkeypatch)
    win.session.save.enigma_clears.stages = []
    w = _go(qtbot, win, page, "enigma")
    assert isinstance(Stage, type)
    w.refresh()
    assert w.btn_wipe.isEnabled()
    w.btn_wipe.click()          # nothing active -> no crash, no change
    assert win.ctx.special.enigma_active() == []
