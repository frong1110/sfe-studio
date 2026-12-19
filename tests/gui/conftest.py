# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

pytest.importorskip("pytestqt")


@pytest.fixture
def win(qtbot, core, tmp_path, monkeypatch):
    from bcsfe_studio import i18n
    from bcsfe_studio.gui.dialogs import UnsavedChoice
    from bcsfe_studio.gui.main_window import MainWindow
    from bcsfe_studio.service.backup_service import BackupService
    from bcsfe_studio.service.session import SessionContext
    from bcsfe_studio.settings import Settings

    # qtbot closes widgets at teardown; never let a modal dialog block the test run
    monkeypatch.setattr("bcsfe_studio.gui.main_window.ask_unsaved",
                        lambda _p: UnsavedChoice.DISCARD)
    i18n.set_language("ko")
    w = MainWindow(Settings(), SessionContext(BackupService(tmp_path / "bk")))
    qtbot.addWidget(w)
    return w


@pytest.fixture
def save_file(core, tmp_path):
    d = tmp_path / "한글 폴더"  # non-ASCII path on purpose
    d.mkdir()
    p = d / "SAVE_DATA"
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    p.write_bytes(sf.to_data().data)
    return p


@pytest.fixture
def errors(monkeypatch):
    """Capture error dialogs instead of blocking on them."""
    shown = []
    for mod in ("main_window", "pages.currency", "pages.save_manager"):
        monkeypatch.setattr(f"bcsfe_studio.gui.{mod}.show_error", lambda _p, e: shown.append(e))
    return shown


def open_and_wait(qtbot, win, path):
    assert win.open_path(path)
    qtbot.waitUntil(lambda: win.session.has_save and not win.tasks.busy, timeout=10000)
