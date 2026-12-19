# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from .conftest import open_and_wait


@pytest.fixture
def no_names(monkeypatch):
    monkeypatch.setattr("bcsfe_studio.gui.pages.items.load_names",
                        lambda s: {"catseyes": [f"눈{i}" for i in range(6)]})
    monkeypatch.setattr("bcsfe_studio.gui.pages.items.load_battle_names",
                        lambda s: [f"전투{i}" for i in range(6)])


def show(qtbot, win, path):
    open_and_wait(qtbot, win, path)
    win.navigate("items")
    page = win.pages["items"]
    qtbot.waitUntil(lambda: page._names_for is not None and not win.tasks.busy, timeout=10000)
    return page


def test_empty_without_save(win):
    assert not win.pages["items"].hint.isHidden() and not win.pages["items"].spins


def test_page_lists_and_edits(qtbot, win, item_save_file, no_names):
    page = show(qtbot, win, item_save_file)
    assert [len(page.spins[k]) for k in ("catamins", "catseyes", "catfruit", "treasure_chests")] \
        == [3, 6, 5, 4]
    page.spins["catseyes"][1].setValue(9)
    page.spins["catseyes"][1].editingFinished.emit()
    assert win.ctx.items.values("catseyes")[1] == 9 and win.session.modified
    win.undo()
    assert page.spins["catseyes"][1].value() == 0


def test_failed_name_load_still_usable(qtbot, win, item_save_file, monkeypatch):
    def boom(_s):
        raise RuntimeError("offline")
    monkeypatch.setattr("bcsfe_studio.gui.pages.items.load_names", boom)
    page = show(qtbot, win, item_save_file)
    assert len(page.spins["catamins"]) == 3


def test_battle_items_and_golden_cpu(qtbot, win, item_save_file, no_names):
    page = show(qtbot, win, item_save_file)
    assert len(page.battle_spins) == 6 and not page.battle_card.isHidden()
    page.battle_spins[2].setValue(12)
    page.battle_spins[2].editingFinished.emit()
    assert win.ctx.battle.amounts()[2] == 12 and win.session.modified
    page.battle_checks[0].setChecked(True)
    page.endless_inf.setChecked(True)
    page._endless(True)
    assert win.ctx.battle.items[0].endless_item.active
    win.undo()
    assert not win.ctx.battle.items[0].endless_item.active
    win.session.save.golden_cpu_count = 3
    page._reset_golden()
    assert win.session.save.golden_cpu_count == 0


def test_rare_ticket_trade(qtbot, win, item_save_file, no_names, monkeypatch):
    from bcsfe.core.game.catbase.cat import StorageItem
    page = show(qtbot, win, item_save_file)
    sf = win.session.save
    sf.cats.storage_items = [StorageItem.init() for _ in range(2)]
    sf.rare_tickets = 0
    page._refresh_battle()
    page.trade_amount.setValue(3)
    page.trade_btn.click()
    assert sf.gatya.trade_progress == 15
    assert (sf.cats.storage_items[0].item_type, sf.cats.storage_items[0].item_id) == (2, 1)
    page.trade_amount.setValue(2)
    page.trade_btn.click()                           # reuses the same slot
    assert sf.gatya.trade_progress == 10 and sf.cats.storage_items[1].item_type == 0
    win.undo()
    assert sf.gatya.trade_progress == 15
    sf.cats.storage_items = [StorageItem.init() for _ in range(1)]
    sf.cats.storage_items[0].item_type = 1
    monkeypatch.setattr("bcsfe_studio.gui.pages.items.show_error", lambda *a: None)
    page.trade_btn.click()
    assert sf.gatya.trade_progress == 15              # storage full -> unchanged
