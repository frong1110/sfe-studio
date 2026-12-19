# SPDX-License-Identifier: GPL-3.0-or-later
import shutil

import pytest
from PySide6.QtWidgets import QApplication

from bcsfe_studio.service import game_data as gd

from .conftest import open_and_wait


@pytest.fixture
def card(win):
    c = win.pages["settings"].game_data
    yield c
    shutil.rmtree(gd.root() / "xx", ignore_errors=True)


def _wait(cond):
    import time
    t = time.time() + 5
    while not cond() and time.time() < t:
        QApplication.processEvents()
    assert cond()


def test_check_download_delete_flow(win, card, monkeypatch):
    raw = {"base_url": "https://example.invalid/", "versions": {
        "xx": {"1.0.0": "a.tar.xz", "2.0.0": "b.tar.xz"}}}
    monkeypatch.setattr(gd, "fetch_metadata", lambda: raw)
    made = []

    def fake_download(cc, version, progress=None, meta=None, fetch=None):
        (gd.root() / cc / version).mkdir(parents=True)
        (gd.root() / cc / version / "downloaded").write_bytes(b"")
        made.append((cc, version, meta is raw))
        if progress:
            progress(5, 10)
        return gd.Pack(cc, version, 0)

    monkeypatch.setattr(gd, "download", fake_download)
    card.btn_check.click()
    _wait(lambda: card.region.count() == 1)
    assert "2.0.0" in card.region.itemText(0) and card.version.itemText(0) == "2.0.0"
    card.btn_latest.click()
    _wait(lambda: made and not win.tasks.busy)
    assert made == [("xx", "2.0.0", True)]
    _wait(lambda: any(card.table.item(r, 0).text() == "xx" for r in range(card.table.rowCount())))
    monkeypatch.setattr("bcsfe_studio.gui.pages.game_data_card.confirm", lambda *a, **k: True)
    row = next(r for r in range(card.table.rowCount()) if card.table.item(r, 0).text() == "xx")
    card.table.selectRow(row)
    card.btn_delete.click()
    assert not (gd.root() / "xx" / "2.0.0").exists()


def test_save_line_mismatch(qtbot, win, card, save_file, monkeypatch):
    open_and_wait(qtbot, win, save_file)
    monkeypatch.setattr(gd, "used_for", lambda cc, gv: ("99.0.0", False))
    card.refresh()
    assert "99.0.0" in card.status.text()
    monkeypatch.setattr(gd, "used_for", lambda cc, gv: (None, False))
    card.refresh()
    assert "99.0.0" not in card.status.text()
