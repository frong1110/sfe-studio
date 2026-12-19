# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

pytest.importorskip("pytestqt")


@pytest.fixture
def win(qtbot, core, tmp_path, monkeypatch):
    # A modal QMessageBox would block the whole run forever (this hung the first Windows CI run):
    # record it and return instead, so the test fails/passes on its assertions.
    from PySide6.QtWidgets import QMessageBox

    from bcsfe_studio import i18n
    from bcsfe_studio.gui.dialogs import UnsavedChoice
    from bcsfe_studio.gui.main_window import MainWindow
    from bcsfe_studio.service.backup_service import BackupService
    from bcsfe_studio.service.session import SessionContext
    from bcsfe_studio.settings import Settings
    shown_boxes: list[str] = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown_boxes.append(self.text()) or 0)

    # qtbot closes widgets at teardown; never let a modal dialog block the test run
    monkeypatch.setattr("bcsfe_studio.gui.main_window.ask_unsaved",
                        lambda _p: UnsavedChoice.DISCARD)
    i18n.set_language("ko")
    from bcsfe_studio.service.recovery import RecoveryService
    w = MainWindow(Settings(), SessionContext(BackupService(tmp_path / "bk")),
                   RecoveryService(tmp_path / "recovery"))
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


@pytest.fixture
def cat_save_file(core, tmp_path):
    """Synthetic save with 30 cats (an empty SaveFile has none)."""
    from bcsfe.core.game.catbase.cat import Cat

    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.cats.cats = [Cat.init(i) for i in range(30)]
    for c in sf.cats.cats:
        c.talents = []
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    return p


@pytest.fixture
def fake_catalog(monkeypatch):
    """Network-free game data for the cats page."""
    from bcsfe_studio.service.features.cats import CatCatalog, CatMeta

    meta = {i: CatMeta(i, (f"고양이{i}", f"진화{i}", f"참{i}"), i % 6, 3, 40, 70, True)
            for i in range(30)}
    cat = CatCatalog(meta, True, True, False)
    monkeypatch.setattr("bcsfe_studio.gui.pages.cats.load_core_catalog", lambda _s: cat)
    return cat


@pytest.fixture
def item_save_file(core, tmp_path):
    """Synthetic save with item lists (empty in a fresh SaveFile)."""
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.catamins, sf.catseyes, sf.catfruit, sf.treasure_chests = [0] * 3, [0] * 6, [0] * 5, [0] * 4
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    return p
