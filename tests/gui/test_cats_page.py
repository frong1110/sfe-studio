# SPDX-License-Identifier: GPL-3.0-or-later
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from bcsfe_studio.service.images import CatImageStore, icon_name

from .conftest import open_and_wait


def show_cats(qtbot, win, path):
    open_and_wait(qtbot, win, path)
    win.navigate("cats")
    page = win.pages["cats"]
    qtbot.waitUntil(lambda: page._catalog_for is not None and not win.tasks.busy, timeout=10000)
    return page


def test_page_empty_without_save(win):
    page = win.pages["cats"]
    assert page.model.rowCount() == 0 and not page.table.isEnabled()


def test_lists_all_cats_with_names_and_rarity(qtbot, win, cat_save_file, fake_catalog):
    page = show_cats(qtbot, win, cat_save_file)
    assert page.model.rowCount() == 30 and page.proxy.rowCount() == 30
    name_col = 2
    assert page.proxy.index(0, name_col).data() == "고양이0"
    assert page.notice.text() == ""


def test_search_rarity_and_owned_filters(qtbot, win, cat_save_file, fake_catalog):
    page = show_cats(qtbot, win, cat_save_file)
    page.search.setText("고양이1")
    assert page.proxy.rowCount() == 11   # 1, 10..19
    page.search.setText("#7")
    assert page.proxy.rowCount() == 1 and page.proxy.index(0, 0).data() == "7"
    page.search.setText("")
    page.rarity.setCurrentIndex(page.rarity.findData(2))
    assert page.proxy.rowCount() == 5    # ids 2, 8, 14, 20, 26
    page.rarity.setCurrentIndex(0)
    page.owned.setCurrentIndex(1)
    assert page.proxy.rowCount() == 0
    page.owned.setCurrentIndex(2)
    assert page.proxy.rowCount() == 30


def test_sorting_uses_raw_values(qtbot, win, cat_save_file, fake_catalog):
    page = show_cats(qtbot, win, cat_save_file)
    page.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    assert page.proxy.index(0, 0).data() == "29"   # numeric, not "9"


def test_batch_unlock_then_undo(qtbot, win, cat_save_file, fake_catalog):
    page = show_cats(qtbot, win, cat_save_file)
    page.select_ids([1, 2, 3])
    assert page.selected_ids() == [1, 2, 3]
    assert page.buttons["unlock"].isEnabled()
    page.buttons["unlock"].click()
    assert [c.unlocked for c in win.session.save.cats.cats[:5]] == [0, 1, 1, 1, 0]
    assert win.session.modified
    assert page.proxy.index(page.proxy.mapFromSource(page.model.index(1, 0)).row(), 4).data()
    win.undo()
    assert not win.session.modified and win.session.save.cats.cats[1].unlocked == 0


def test_level_edit_respects_limits(qtbot, win, cat_save_file, fake_catalog):
    page = show_cats(qtbot, win, cat_save_file)
    page.select_ids([4])
    page.base_chk.setChecked(True)
    page.base_spin.setValue(page.base_spin.maximum())
    assert page.base_spin.maximum() == 40
    page.buttons["apply_level"].click()
    assert win.session.save.cats.cats[4].upgrade.get_base() == 40
    page.select_ids([5, 6])
    page.buttons["max_level"].click()
    assert win.session.save.cats.cats[6].upgrade.plus == 70


def test_large_batch_asks_for_confirmation(qtbot, win, cat_save_file, fake_catalog, monkeypatch):
    page = show_cats(qtbot, win, cat_save_file)
    monkeypatch.setattr("bcsfe_studio.gui.pages.cats.CONFIRM_ABOVE", 5)
    asked = []
    monkeypatch.setattr("bcsfe_studio.gui.pages.cats.confirm", lambda *_a, **_k: asked.append(1) or False)
    page.table.selectAll()
    page.buttons["unlock"].click()
    assert asked and not win.session.modified


def test_without_game_data_ids_only_and_level_edit_disabled(qtbot, win, cat_save_file, monkeypatch):
    def boom(_save):
        raise RuntimeError("offline")

    monkeypatch.setattr("bcsfe_studio.gui.pages.cats.load_core_catalog", boom)
    open_and_wait(qtbot, win, cat_save_file)
    win.navigate("cats")
    page = win.pages["cats"]
    qtbot.waitUntil(lambda: page._catalog_for is not None and not win.tasks.busy, timeout=10000)
    assert page.notice.text() and page.proxy.index(0, 2).data() == "#0"
    page.select_ids([0])
    assert page.buttons["unlock"].isEnabled()
    assert not page.buttons["apply_level"].isEnabled() and not page.buttons["max_level"].isEnabled()
    page.buttons["unlock"].click()
    assert win.session.save.cats.cats[0].unlocked == 1


def test_reopening_other_save_reloads_catalog(qtbot, win, cat_save_file, fake_catalog):
    page = show_cats(qtbot, win, cat_save_file)
    first = page._catalog_for
    open_and_wait(qtbot, win, cat_save_file)
    win.navigate("cats")
    qtbot.waitUntil(lambda: page._catalog_for is not first and not win.tasks.busy, timeout=10000)


def test_image_store_and_icon_cache(tmp_path, qtbot):
    from bcsfe_studio.gui.models.cat_model import IconCache

    assert icon_name(5, 0) == "005_1.png" and icon_name(1000, 0) is None and icon_name(5, 4) is None
    store = CatImageStore(tmp_path / "cats")
    assert store.find(5, 2) is None
    src = tmp_path / "src"
    src.mkdir()
    pm = QPixmap(10, 10)
    pm.fill(Qt.GlobalColor.red)
    pm.save(str(src / "005_1.png"), "PNG")
    (src / "readme.txt").write_text("x")
    assert store.import_folder(src) == 1 and store.count() == 1
    assert store.find(5, 2).name == "005_1.png"   # falls back to a lower form
    cache = IconCache(store, capacity=2)
    assert cache.get(5, 0) is not None and cache.get(6, 0) is None
    cache.get(7, 0)
    assert len(cache._cache) == 2   # LRU eviction


def test_dashboard_names_cat_changes(qtbot, win, cat_save_file, fake_catalog):
    page = show_cats(qtbot, win, cat_save_file)
    page.select_ids([2])
    page.buttons["unlock"].click()
    from bcsfe_studio.gui.pages.dashboard import _change_name

    assert "#2" in _change_name("cat.2.unlocked")
