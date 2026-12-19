# SPDX-License-Identifier: GPL-3.0-or-later
import re
from pathlib import Path

import pytest

from bcsfe_studio.gui.main_window import NAV
from bcsfe_studio.settings import Settings

from .conftest import open_and_wait


def test_builds_with_all_nav_pages(win):
    assert set(win.pages) == set(NAV)
    assert win.stack.count() == len(NAV)
    assert win.nav_buttons["dashboard"].isChecked()


def test_navigation_switches_pages(win):
    for key in NAV:
        win.navigate(key)
        assert win.stack.currentWidget().widget() is win.pages[key]
        assert win.nav_buttons[key].isChecked()


def test_buttons_without_save(win):
    b = win.top_buttons
    assert b["open"].isEnabled()
    assert not any(b[k].isEnabled() for k in ("save", "save_as", "backup", "undo", "redo"))


def test_theme_switch_persists(win):
    win._set_theme("light")
    assert Settings().get("theme") == "light"
    win._set_theme("dark")
    assert Settings().get("theme") == "dark"


def test_no_hardcoded_korean_in_gui_code():
    root = Path(__file__).parents[2] / "src" / "bcsfe_studio" / "gui"
    for f in root.rglob("*.py"):
        assert not re.search(r"[가-힣]", f.read_text(encoding="utf-8")), f


def test_open_save_updates_ui(qtbot, win, save_file):
    open_and_wait(qtbot, win, save_file)
    assert "EN" in win.region_badge.text() and "15.0.0" in win.region_badge.text()
    assert win.top_buttons["save"].isEnabled() and win.top_buttons["backup"].isEnabled()
    assert win.modified_badge.isHidden()  # nothing edited yet
    assert win.windowTitle().startswith("SAVE_DATA")
    assert win.pages["dashboard"].empty.isHidden()
    assert win.session.backups.list()  # auto backup on open


def test_open_failure_reports_error_and_keeps_state(qtbot, win, tmp_path, errors):
    bad = tmp_path / "bad"
    bad.write_bytes(b"garbage" * 20)
    assert win.open_path(bad)
    qtbot.waitUntil(lambda: bool(errors) and not win.tasks.busy, timeout=10000)
    assert not win.session.has_save
    assert errors[0].message_key.startswith("error.save.")


def test_concurrent_open_rejected(qtbot, win, save_file):
    assert win.open_path(save_file)
    assert not win.open_path(save_file)  # second one while busy
    qtbot.waitUntil(lambda: not win.tasks.busy, timeout=10000)


def test_edit_marks_modified_and_undo_redo(qtbot, win, save_file):
    open_and_wait(qtbot, win, save_file)
    win.ctx.currency.set("xp", 500)
    assert not win.modified_badge.isHidden() and win.windowTitle().startswith("SAVE_DATA*")
    assert win.top_buttons["undo"].isEnabled()
    win.undo()
    assert not win.session.modified and win.top_buttons["redo"].isEnabled()
    win.redo()
    assert win.ctx.currency.get("xp") == 500


def test_save_clears_modified_and_persists(qtbot, win, save_file):
    open_and_wait(qtbot, win, save_file)
    win.ctx.currency.set("np", 42)
    win.save()
    qtbot.waitUntil(lambda: not win.session.modified and not win.tasks.busy, timeout=10000)
    win.session.open(save_file)
    assert win.session.save.np == 42


def test_save_as_korean_path(qtbot, win, save_file, tmp_path, monkeypatch):
    open_and_wait(qtbot, win, save_file)
    win.ctx.currency.set("xp", 9)
    target = tmp_path / "새 폴더" / "내 세이브"
    target.parent.mkdir()
    monkeypatch.setattr("bcsfe_studio.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(target), ""))
    win.save_as()
    qtbot.waitUntil(lambda: target.exists() and not win.tasks.busy, timeout=10000)
    assert win.session.path == target and not win.session.modified


def test_close_with_unsaved_changes(qtbot, win, save_file, monkeypatch):
    from PySide6.QtGui import QCloseEvent

    from bcsfe_studio.gui.dialogs import UnsavedChoice

    open_and_wait(qtbot, win, save_file)
    win.ctx.currency.set("xp", 1)
    for choice, accepted in ((UnsavedChoice.CANCEL, False), (UnsavedChoice.DISCARD, True)):
        monkeypatch.setattr("bcsfe_studio.gui.main_window.ask_unsaved", lambda _p, c=choice: c)
        ev = QCloseEvent()
        win.closeEvent(ev)
        assert ev.isAccepted() is accepted


def test_close_save_choice_writes_file(qtbot, win, save_file, monkeypatch):
    from PySide6.QtGui import QCloseEvent

    from bcsfe_studio.gui.dialogs import UnsavedChoice

    open_and_wait(qtbot, win, save_file)
    win.ctx.currency.set("xp", 31337)
    monkeypatch.setattr("bcsfe_studio.gui.main_window.ask_unsaved",
                        lambda _p: UnsavedChoice.SAVE)
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert ev.isAccepted()
    win.session.open(save_file)
    assert win.session.save.xp == 31337


def test_draft_written_after_edit_and_removed_on_save_and_close(qtbot, win, save_file, monkeypatch):
    from PySide6.QtGui import QCloseEvent

    open_and_wait(qtbot, win, save_file)
    assert win.recovery.pending() is None
    win.ctx.currency.set("xp", 5)
    assert win._draft_timer.isActive()
    win._write_draft()                            # what the timer does after the debounce
    d = win.recovery.pending()
    assert d and d.original == "SAVE_DATA"
    win.session.save_to_disk()                    # saving clears the modified flag
    assert win.recovery.pending() is None
    win.ctx.currency.set("xp", 6)
    win._write_draft()
    assert win.recovery.pending() is not None
    monkeypatch.setattr("bcsfe_studio.gui.main_window.ask_unsaved",
                        lambda _p: __import__("bcsfe_studio.gui.dialogs", fromlist=["x"]
                                              ).UnsavedChoice.DISCARD)
    win.closeEvent(QCloseEvent())
    assert win.recovery.pending() is None         # clean exit leaves nothing behind


def test_close_refused_while_busy_tells_user(qtbot, win, monkeypatch):
    from PySide6.QtGui import QCloseEvent

    monkeypatch.setattr(type(win.tasks), "busy", property(lambda self: True))
    ev = QCloseEvent()
    win.closeEvent(ev)
    assert not ev.isAccepted()


@pytest.mark.parametrize("choice,expect", [("export", "file"), ("keep", "backup"),
                                           ("delete", "gone")])
def test_check_recovery_choices(qtbot, win, core, tmp_path, monkeypatch, choice, expect):
    from bcsfe_studio.gui.dialogs import RecoveryChoice

    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    win.recovery.write(sf.to_data().data, "SAVE_DATA")
    monkeypatch.setattr("bcsfe_studio.gui.main_window.ask_recovery",
                        lambda *a: RecoveryChoice(choice))
    out = tmp_path / "recovered"
    monkeypatch.setattr("bcsfe_studio.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(out), ""))
    win.check_recovery()
    assert win.recovery.pending() is None
    assert out.exists() is (expect == "file")
    assert any(b.label == "recovery" for b in win.session.backups.list()) is (expect == "backup")


def test_export_failure_keeps_data(qtbot, win, tmp_path, monkeypatch):
    from bcsfe_studio.gui.dialogs import RecoveryChoice

    win.recovery.write(b"garbage", "SAVE_DATA")
    monkeypatch.setattr("bcsfe_studio.gui.main_window.ask_recovery",
                        lambda *a: RecoveryChoice.EXPORT)
    monkeypatch.setattr("bcsfe_studio.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "o"), ""))
    monkeypatch.setattr("bcsfe_studio.gui.main_window.show_error", lambda *a: None)
    win.check_recovery()
    assert not (tmp_path / "o").exists()
    assert any(b.label == "recovery" for b in win.session.backups.list())   # not lost
