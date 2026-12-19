# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path

import pytest

from bcsfe_studio.service.features.currency import SPECS

from .conftest import open_and_wait


def row(win, key):
    return next(r for r in win.pages["currency"].rows if r.spec.key == key)


def test_currency_page_disabled_without_save(win):
    page = win.pages["currency"]
    assert not page.hint.isHidden()
    assert all(not r.spin.isEnabled() for r in page.rows)


def test_currency_page_shows_all_specs_with_limits(qtbot, win, save_file):
    open_and_wait(qtbot, win, save_file)
    page = win.pages["currency"]
    assert len(page.rows) == len(SPECS) and page.hint.isHidden()
    r = row(win, "catfood")
    assert r.spin.isEnabled() and r.spin.maximum() == 45000 and "45,000" in r.max.text()


def test_editing_a_spinbox_commits_one_undo_step(qtbot, win, save_file):
    open_and_wait(qtbot, win, save_file)
    r = row(win, "xp")
    r.spin.setValue(1234)
    r.spin.editingFinished.emit()
    assert win.ctx.currency.get("xp") == 1234
    assert "0" in r.diff.text() and r.reset.isEnabled()  # shows original value
    r.reset.click()
    assert win.ctx.currency.get("xp") == 0 and r.diff.text() == ""


def test_risky_edit_requires_confirmation(qtbot, win, save_file, monkeypatch):
    open_and_wait(qtbot, win, save_file)
    r = row(win, "catfood")
    asked = []
    monkeypatch.setattr("bcsfe_studio.gui.pages.currency.confirm",
                        lambda _p, text, title: asked.append(text) or False)
    r.spin.setValue(100)
    r.spin.editingFinished.emit()
    assert win.ctx.currency.get("catfood") == 0 and r.spin.value() == 0  # declined -> reverted
    assert len(asked) == 1
    monkeypatch.setattr("bcsfe_studio.gui.pages.currency.confirm", lambda *_a: True)
    r.spin.setValue(100)
    r.spin.editingFinished.emit()
    assert win.ctx.currency.get("catfood") == 100


def test_bulk_max_is_one_undo_step_and_reset_all(qtbot, win, save_file, monkeypatch):
    open_and_wait(qtbot, win, save_file)
    monkeypatch.setattr("bcsfe_studio.gui.pages.currency.confirm", lambda *_a: True)
    page = win.pages["currency"]
    page.max_all.click()
    cur = win.ctx.currency
    assert cur.get("catfood") == cur.max_for("catfood") and cur.get("xp") == cur.max_for("xp")
    assert cur.get("platinum_shards") == 0  # intentionally excluded from bulk
    win.undo()
    assert cur.get("catfood") == 0 and cur.get("xp") == 0
    win.redo()
    page.reset_all.click()
    assert all(cur.get(s.key) == 0 for s in SPECS) and not win.session.modified


def test_dashboard_shows_data_and_changes(qtbot, win, save_file):
    open_and_wait(qtbot, win, save_file)
    win.ctx.currency.set("xp", 77)
    win.navigate("dashboard")
    texts = " ".join(lbl.text() for lbl in win.pages["dashboard"].grid_host.findChildren(
        __import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel))
    assert "77" in texts and "EN" in texts and str(save_file) in texts


def test_save_manager_lists_backs_up_and_restores(qtbot, win, save_file, monkeypatch):
    open_and_wait(qtbot, win, save_file)
    page = win.pages["save_manager"]
    page.refresh()
    assert page.table.rowCount() == 1  # the automatic backup made on open
    win.backup_now()  # identical bytes -> deduped, still exactly one "manual" entry
    page.refresh()
    kinds = {i.label for i in page.infos}
    assert kinds == {"open", "manual"}

    # modify the file on disk, then restore the 'open' backup over it
    save_file.write_bytes(b"corrupted")
    page.table.selectRow(next(i for i, x in enumerate(page.infos) if x.label == "open"))
    monkeypatch.setattr("bcsfe_studio.gui.pages.save_manager.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(save_file), ""))
    monkeypatch.setattr("bcsfe_studio.gui.pages.save_manager.confirm", lambda *_a: True)
    page.btn_restore.click()
    qtbot.waitUntil(lambda: not win.tasks.busy and win.session.has_save, timeout=10000)
    assert save_file.read_bytes() != b"corrupted"
    assert any(i.label == "pre-restore" for i in win.session.backups.list())


def test_task_runner_serializes(qtbot):
    from bcsfe_studio.gui.tasks import TaskRunner

    tr_ = TaskRunner()
    out = []
    assert tr_.run("a", lambda: 1, out.append, out.append)
    assert not tr_.run("b", lambda: 2, out.append, out.append)
    qtbot.waitUntil(lambda: out == [1], timeout=5000)
    assert not tr_.busy
    assert tr_.run("c", lambda: 1 / 0, out.append, out.append)
    qtbot.waitUntil(lambda: len(out) == 2, timeout=5000)
    assert isinstance(out[1], ZeroDivisionError)


def test_every_error_key_used_in_code_is_translated():
    import re

    from bcsfe_studio import i18n

    root = Path(__file__).parents[2] / "src" / "bcsfe_studio"
    keys = set()
    for f in root.rglob("*.py"):
        keys |= set(re.findall(r'["\'](error\.[a-z_.]+)["\']', f.read_text(encoding="utf-8")))
    ko = i18n.load("ko")
    assert keys and all(k in ko for k in keys), keys - set(ko)


def _flagged_save(core, tmp_path):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.show_ban_message = True
    p = tmp_path / "flagged"
    p.write_bytes(sf.to_data().data)
    return p


def test_ban_message_removed_on_open_by_default_and_visible_in_changes(qtbot, win, core, tmp_path):
    p = _flagged_save(core, tmp_path)
    open_and_wait(qtbot, win, p)
    assert win.session.save.show_ban_message is False
    assert win.session.modified  # visible, undoable edit - not silent
    assert [c.key for c in win.session.tracker.changes()] == ["flag.ban_message"]
    win.undo()
    assert win.session.save.show_ban_message is True


def test_ban_message_kept_when_setting_off(qtbot, win, core, tmp_path):
    win.settings.set("remove_ban_message_on_open", False)
    try:
        open_and_wait(qtbot, win, _flagged_save(core, tmp_path))
        assert win.session.save.show_ban_message is True and not win.session.modified
    finally:
        win.settings.set("remove_ban_message_on_open", True)  # settings file is shared in-session


def test_json_export_import_buttons(qtbot, win, save_file, tmp_path, monkeypatch):
    open_and_wait(qtbot, win, save_file)
    page = win.pages["save_manager"]
    out = tmp_path / "x.json"
    mod = "bcsfe_studio.gui.pages.save_manager.QFileDialog"
    monkeypatch.setattr(f"{mod}.getSaveFileName", lambda *a, **k: (str(out), ""))
    page.btn_export.click()
    assert out.exists() and page.cred.isChecked() is False
    dst = tmp_path / "CONVERTED"
    monkeypatch.setattr(f"{mod}.getOpenFileName", lambda *a, **k: (str(out), ""))
    monkeypatch.setattr(f"{mod}.getSaveFileName", lambda *a, **k: (str(dst), ""))
    page.btn_import.click()
    assert dst.exists() and win.session.path == save_file    # open save untouched
    monkeypatch.setattr("bcsfe_studio.gui.pages.save_manager.confirm", lambda *a: False)
    page.cred.setChecked(True)
    out.unlink()
    monkeypatch.setattr(f"{mod}.getSaveFileName", lambda *a, **k: (str(out), ""))
    page.btn_export.click()
    assert not out.exists()                                    # credentials not confirmed


def test_core_settings_card(qtbot, win, core, monkeypatch):
    from bcsfe_studio.service.core_config import CoreConfigService

    svc = CoreConfigService()
    before = svc.get("UNLOCK_CAT_ON_EDIT")
    page = win.pages["settings"]
    try:
        chk = page.core_widgets["UNLOCK_CAT_ON_EDIT"]
        chk.click()
        assert svc.get("UNLOCK_CAT_ON_EDIT") is (not before)
        assert win.ctx.cats.options.unlock_on_edit is (not before)   # applied immediately
        # dangerous option: declined -> unchanged and widget reverted
        monkeypatch.setattr("bcsfe_studio.gui.dialogs.confirm", lambda *a, **k: False)
        dm = page.core_widgets["DISABLE_MAXES"]
        dm.click()
        assert svc.get("DISABLE_MAXES") is False and not dm.isChecked()
    finally:
        svc.set("UNLOCK_CAT_ON_EDIT", before)
        svc.set("DISABLE_MAXES", False)


def test_convert_card_requires_acknowledgement(qtbot, win, save_file, monkeypatch):
    page = win.pages["save_manager"]
    assert not page.btn_version.isEnabled()                  # no save open
    open_and_wait(qtbot, win, save_file)
    page.refresh()
    assert not page.btn_version.isEnabled()                  # not acknowledged yet
    page.convert_ack.setChecked(True)
    assert page.btn_version.isEnabled() and page.region_box.count() >= 4
    monkeypatch.setattr("bcsfe_studio.gui.pages.save_manager.confirm", lambda *a: False)
    page.version_edit.setText("16.0.0")
    page.btn_version.click()
    assert win.ctx.convert.current()[1] == "15.0.0"          # declined -> unchanged
    monkeypatch.setattr("bcsfe_studio.gui.pages.save_manager.confirm", lambda *a: True)
    page.btn_version.click()
    assert win.ctx.convert.current()[1] == "16.0.0" and win.session.modified
    page.region_box.setCurrentIndex(page.region_box.findData("kr"))
    page.btn_region.click()
    assert win.ctx.convert.current()[0] == "kr"


def test_account_page_gate_and_upload(qtbot, win, save_file, monkeypatch):
    from tests.support.mock_server import MockServer

    page = win.pages["account"]
    shown = []
    monkeypatch.setattr("bcsfe_studio.gui.pages.account.show_error", lambda _p, e: shown.append(e))
    monkeypatch.setattr("bcsfe_studio.gui.pages.account.confirm", lambda *a: True)
    codes = []
    monkeypatch.setattr(type(page), "_show_codes", lambda self, res: codes.append(res))
    open_and_wait(qtbot, win, save_file)
    win.session.save.inquiry_code = "OLDIQ12345"
    mock = MockServer().install(monkeypatch)   # after opening: opening may probe game-data hosts
    page.refresh()
    assert not page.btn_upload.isEnabled() and not page.btn_tickets.isEnabled()   # gate off
    page._upload()                                                    # bypass disabled button
    assert shown and shown[-1].message_key == "server.error.disabled" and mock.requests == []
    page._enable()
    assert page.btn_upload.isEnabled() and win.ctx.server.gate.policy().allowed
    page.btn_upload.click()
    qtbot.waitUntil(lambda: bool(codes), timeout=10000)
    assert win.session.modified and mock.requests
    # credentials are masked on screen until revealed
    iq = win.ctx.server.account()[0]
    assert iq and page.field_edits["inquiry_code"].text() != iq
    page._toggle_reveal()
    assert page.field_edits["inquiry_code"].text() == iq
    page._disable()
    assert not page.btn_upload.isEnabled()


def test_keyboard_shortcuts_and_accessibility(qtbot, win):
    from PySide6.QtGui import QKeySequence

    from bcsfe_studio.gui.main_window import NAV

    seqs = {a.shortcut().toString(): a for a in win.actions()}
    for i, key in enumerate(NAV):
        a = seqs[QKeySequence(f"Ctrl+{(i + 1) % 10}").toString()]
        a.trigger()
        assert win.stack.currentWidget().widget() is win.pages[key]
        assert win.nav_buttons[key].isChecked()
        assert f"Ctrl+{(i + 1) % 10}" in win.nav_buttons[key].toolTip()
        assert win.nav_buttons[key].accessibleName()
    assert "Ctrl+S" in win.top_buttons["save"].toolTip()
    assert QKeySequence("Ctrl+B").toString() in seqs


def test_window_fits_small_screens_and_scaling():
    from bcsfe_studio.gui.main_window import fit_to_screen

    assert fit_to_screen((1180, 760), None) == (1180, 760)
    assert fit_to_screen((1180, 760), (1920, 1040)) == (1180, 760)
    w, h = fit_to_screen((1180, 760), (910, 512))            # 1366x768 laptop at 150%
    assert w <= 910 and h <= 512
    assert fit_to_screen((860, 560), (910, 512))[1] <= 512


@pytest.mark.parametrize("point_size", [9, 14, 20])
def test_sidebar_labels_are_not_clipped_at_large_fonts(qtbot, win, point_size):
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    old = app.font()
    f = QFont(old)
    f.setPointSize(point_size)
    app.setFont(f)
    try:
        win.apply_theme("dark")
        win.show()
        qtbot.wait(50)
        side = win.nav_buttons["dashboard"].parentWidget()
        for b in win.nav_buttons.values():
            assert b.sizeHint().width() <= side.width(), (point_size, b.text())
    finally:
        app.setFont(old)


def test_icons_render_at_screen_ratio(core):
    from bcsfe_studio.gui.icons import icon_scale, make_icon

    assert icon_scale() >= 2
    assert not make_icon("account", "#fff").isNull()


def test_page_content_never_dictates_the_window_minimum_size(qtbot, win):
    """Wide pages scroll; they must not force the window past its (screen-clamped) minimum."""
    win.resize(win.minimumSize())
    win.show()
    for key in win.pages:
        win.navigate(key)
        qtbot.wait(20)
        assert win.minimumSizeHint().width() <= 860, key
        assert win.width() <= 860, key


def test_about_card_and_app_icon(qtbot, win):
    from bcsfe_studio import __version__
    from bcsfe_studio.gui.pages.about_card import license_text

    about = win.pages["settings"].about
    assert __version__ in about.version_label.text()
    assert "GNU GENERAL PUBLIC LICENSE" in license_text()
    assert not win.windowIcon().isNull()


def test_packaging_files_are_consistent():
    """Spec points at files that exist; icon.ico holds the standard Windows sizes."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    spec = (root / "packaging" / "studio.spec").read_text(encoding="utf-8")
    assert 'SPEC_DIR / "icon.ico"' in spec and (root / "packaging" / "icon.ico").is_file()
    assert (root / "LICENSE").is_file() and (root / "src/bcsfe_studio/assets/icon.svg").is_file()
    data = (root / "packaging" / "icon.ico").read_bytes()
    assert data[:4] == b"\x00\x00\x01\x00"                    # ICO header
    count = int.from_bytes(data[4:6], "little")
    sizes = {data[6 + 16 * i] or 256 for i in range(count)}
    assert {16, 32, 48, 256} <= sizes
    assert re.search(r'__version__ = "[\d.a-z]+"', (root / "src/bcsfe_studio/__init__.py").read_text())


def test_account_receive_save_by_codes(qtbot, win, save_file, tmp_path, monkeypatch, core):
    from tests.support import mock_server as ms

    page = win.pages["account"]
    open_and_wait(qtbot, win, save_file)
    remote = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    remote.catfood = 777
    mock = ms.MockServer().install(monkeypatch)
    mock.transfer_save = remote.to_data().data
    shown = []
    monkeypatch.setattr("bcsfe_studio.gui.pages.account.show_error", lambda _p, e: shown.append(e))
    monkeypatch.setattr("bcsfe_studio.gui.pages.account.confirm", lambda *a: False)   # no auto-open
    target = tmp_path / "받은 세이브"
    monkeypatch.setattr("bcsfe_studio.gui.pages.account.QFileDialog.getSaveFileName",
                        staticmethod(lambda *a, **k: (str(target), "")))
    page.recv_code.setText(ms.TRANSFER_CODE)
    page.recv_pin.setText(ms.PIN)
    page.refresh()
    assert not page.btn_receive.isEnabled()                       # gate off
    page._receive()
    assert shown and shown[-1].message_key == "server.error.disabled" and mock.requests == []
    page._enable()                                                # confirm patched to False -> stays off
    assert not win.ctx.server.gate.policy().allowed
    monkeypatch.setattr("bcsfe_studio.gui.pages.account.confirm", lambda *a: True)
    page._enable()
    assert page.btn_receive.isEnabled()
    monkeypatch.setattr("bcsfe_studio.gui.pages.account.confirm",
                        lambda _p, text, *a: "열까요" not in text)       # accept the warning, decline open
    page.btn_receive.click()
    qtbot.waitUntil(lambda: target.exists(), timeout=10000)
    assert not shown[1:] and page.recv_code.text() == "" and page.recv_pin.text() == ""
    from bcsfe_studio.service.save_service import parse_bytes
    assert parse_bytes(target.read_bytes()).catfood == 777
    assert not win.session.modified                               # the open save was not touched
