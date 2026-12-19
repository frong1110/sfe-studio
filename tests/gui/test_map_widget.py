# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.features.maps import MapCatalog

from .conftest import open_and_wait


@pytest.fixture(autouse=True)
def no_story_names(monkeypatch):
    monkeypatch.setattr("bcsfe_studio.gui.pages.story_pages.load_story_names",
                        lambda s: {"chapters": [], "stages": {}, "treasure": []})


@pytest.fixture
def fake_catalog(monkeypatch):
    cat = MapCatalog({0: "거대 강습", 2: "가푸라"}, {0: ["하나", "둘", "셋", "넷"]}, {0: 2})
    monkeypatch.setattr("bcsfe_studio.gui.pages.map_widget.load_map_catalog", lambda s, g: cat)
    return cat


def show(qtbot, win, path):
    from bcsfe.core.game.map.gauntlets import ChaptersStars

    open_and_wait(qtbot, win, path)
    win.session.save.gauntlets.chapters = [ChaptersStars.init(4, 3) for _ in range(3)]
    page = win.pages["stages"]
    win.navigate("stages")
    page.category.setCurrentIndex(page.category.findData("gauntlet"))
    w = page.map_widget
    qtbot.waitUntil(lambda: "gauntlet" in w.catalogs and not win.tasks.busy, timeout=10000)
    return page, w


def test_category_switch_hides_story_widgets(qtbot, win, save_file, fake_catalog):
    page, w = show(qtbot, win, save_file)
    assert not w.isHidden() and page.table.isHidden()
    page.category.setCurrentIndex(0)
    assert w.isHidden() and not page.table.isHidden()


def test_names_filter_and_star_limit(qtbot, win, save_file, fake_catalog):
    _page, w = show(qtbot, win, save_file)
    assert w.maps.count() == 2 and "거대 강습" in w.maps.item(0).text()
    w.maps.setCurrentRow(0)
    assert w.star.count() == 2                      # crown limit 2 < 3 stars in the save
    assert w.table.item(1, 1).text() == "둘"
    w.search.setText("가푸라")
    assert w.maps.count() == 1


def test_edit_and_clear_actions(qtbot, win, save_file, fake_catalog):
    _page, w = show(qtbot, win, save_file)
    w.maps.setCurrentRow(0)
    w.spins[1].setValue(3)
    w.spins[1].editingFinished.emit()
    assert win.ctx.maps.counts(w.group, 0, 0)[1] == 3 and win.session.modified
    w.table.selectRow(2)
    w.stars_spin.setValue(1)
    w.btn_to.click()
    assert win.ctx.maps.counts(w.group, 0, 0)[:3] == [1, 1, 1]
    w.stars_spin.setValue(2)
    w.btn_clear.click()
    assert win.ctx.maps.counts(w.group, 0, 1) == [1, 1, 1, 1]
    win.undo()
    win.undo()
    win.undo()
    assert not win.session.modified


def test_works_without_names(qtbot, win, save_file, monkeypatch):
    def boom(_s, _g):
        raise RuntimeError("offline")
    monkeypatch.setattr("bcsfe_studio.gui.pages.map_widget.load_map_catalog", boom)
    _page, w = show(qtbot, win, save_file)
    assert w.maps.count() == 3 and w.hint.text()
