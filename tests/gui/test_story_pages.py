# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from .conftest import open_and_wait

NAMES = {"chapters": [f"챕터{i}" for i in range(9)],
         "stages": {0: [f"스테이지{i}" for i in range(48)]}, "treasure": ["하", "중", "상"]}


@pytest.fixture
def fake_names(monkeypatch):
    monkeypatch.setattr("bcsfe_studio.gui.pages.story_pages.load_story_names", lambda s: NAMES)
    monkeypatch.setattr("bcsfe_studio.gui.pages.story_pages.load_treasure_groups",
                        lambda s, t: {"groups": [("그룹A", [0, 1, 2]), ("그룹B", [3])]})


def show(qtbot, win, path, key):
    open_and_wait(qtbot, win, path)
    win.navigate(key)
    page = win.pages[key]
    qtbot.waitUntil(lambda: page._names_for is not None and not win.tasks.busy, timeout=10000)
    return page


def test_empty_without_save(win):
    assert not win.pages["stages"].hint.isHidden()
    assert not win.pages["treasures"].table.isEnabled()


def test_stage_table_edit_and_names(qtbot, win, save_file, fake_names):
    page = show(qtbot, win, save_file, "stages")
    assert page.chapter.itemText(0) == "챕터0" and page.table.item(3, 1).text() == "스테이지3"
    page.spins[2].setValue(4)
    page.spins[2].editingFinished.emit()
    assert win.ctx.story.clear_times(0)[2] == 4 and "3" in page.info.text()
    win.undo()
    assert page.spins[2].value() == 0


def test_clear_chapter_buttons_and_tutorial(qtbot, win, save_file, fake_names):
    page = show(qtbot, win, save_file, "stages")
    page.chapter.setCurrentIndex(4)
    page.buttons["clear"].click()
    assert win.ctx.story.progress(4) == 48 and win.ctx.story.progress(3) == 48
    page.prereq.setChecked(False)
    page.chapter.setCurrentIndex(8)
    page.buttons["clear"].click()
    assert win.ctx.story.progress(8) == 48 and win.ctx.story.progress(7) == 0
    page.buttons["tutorial"].click()
    assert win.session.save.tutorial_state >= 1


def test_progress_and_reset(qtbot, win, save_file, fake_names, monkeypatch):
    page = show(qtbot, win, save_file, "stages")
    page.progress_spin.setValue(12)
    page.buttons["progress"].click()
    assert win.ctx.story.progress(0) == 12
    monkeypatch.setattr("bcsfe_studio.gui.pages.story_pages.confirm", lambda *a, **k: True)
    page.buttons["reset"].click()
    assert win.ctx.story.progress(0) == 0


def test_treasure_page(qtbot, win, save_file, fake_names):
    page = show(qtbot, win, save_file, "treasures")
    assert "상" in page.info.text()
    page.level_btns[2].click()
    assert set(win.ctx.story.treasures(0)) == {2}
    page.spins[5].setValue(3)
    page.spins[5].editingFinished.emit()
    assert win.ctx.story.treasures(0)[5] == 3
    win.undo()
    win.undo()
    assert not win.session.modified


def test_works_without_game_data(qtbot, win, save_file, monkeypatch):
    def boom(_s):
        raise RuntimeError("offline")
    monkeypatch.setattr("bcsfe_studio.gui.pages.story_pages.load_story_names", boom)
    page = show(qtbot, win, save_file, "stages")
    assert page.table.item(0, 1).text() == "" and page.chapter.itemText(0)
    page.spins[0].setValue(1)
    page.spins[0].editingFinished.emit()
    assert win.ctx.story.clear_times(0)[0] == 1


def test_treasure_group_apply(qtbot, win, save_file, fake_names):
    page = show(qtbot, win, save_file, "treasures")
    qtbot.waitUntil(lambda: page.group_box.count() == 2, timeout=5000)
    assert "그룹A" in page.group_box.itemText(0)
    page.group_level.setValue(2)
    page.group_apply.click()
    assert win.ctx.story.treasures(0)[:4] == [2, 2, 2, 0]
    win.undo()
    assert win.ctx.story.treasures(0)[:3] == [0, 0, 0]
