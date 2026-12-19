# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout

from bcsfe.core.game.gamoto.base_materials import Material
from bcsfe.core.game.gamoto.ototo import Cannon, Cannons
from bcsfe_studio.service.features.gamoto import GamotoCatalog

from .conftest import open_and_wait


@pytest.fixture
def page(qtbot, win, save_file, monkeypatch):
    cat = GamotoCatalog(
        engineers_max=5, material_names=["철", "목재"], gamatoto_xp_needed=[100, 300, 700],
        gamatoto_max_level=3, shrine_boundaries=[10, 30, 60],
        cannon_names={0: "기본", 1: "슬로우"}, cannon_max={(1, 0): 20, (1, 1): 5, (1, 2): 5,
                                                         (0, 0): 10})
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.load_gamoto_catalog", lambda s: cat)
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.load_medal_names",
                        lambda s: {0: ("첫 메달", "조건A"), 2: ("둘째", "조건B")})
    open_and_wait(qtbot, win, save_file)
    sf = win.session.save
    sf.ototo.base_materials.materials = [Material(0), Material(2)]
    sf.ototo.cannons = Cannons({0: Cannon(3, [0]), 1: Cannon(0, [0, 0, 0])}, [])
    win.navigate("misc")
    p = win.pages["misc"]
    qtbot.waitUntil(lambda: p.gamoto._cat_for is not None and not win.tasks.busy, timeout=8000)
    return p


def test_engineers_and_materials(page, win):
    g = page.gamoto
    assert len(g.mats) == 2 and g.mat_form.itemAt(0, QFormLayout.ItemRole.LabelRole).widget().text() == "철"
    g.engineers.setValue(4)
    g.btn_eng.click()
    assert win.ctx.gamoto.engineers() == 4 and win.session.modified
    g.mats[1].setValue(9)
    g.mats[1].editingFinished.emit()
    assert win.ctx.gamoto.materials() == [0, 9]
    win.undo()
    assert win.ctx.gamoto.materials() == [0, 2]


def test_levels_and_shrine(page, win):
    g = page.gamoto
    g.g_level.setValue(3)
    g.btn_glv.click()
    assert win.ctx.gamoto.gamatoto_xp() == 300
    g.s_level.setValue(2)
    g.btn_slv.click()
    assert win.ctx.gamoto.shrine_xp() == 10
    g.btn_hide.click()
    assert not win.ctx.gamoto.shrine_visible()


def test_cannon_edit(page, win):
    g = page.gamoto
    g.cannon.setCurrentIndex(1)
    assert g.cannon.currentText() == "슬로우"
    g.parts[0].setValue(7)
    g.parts[1].setValue(2)
    g.parts[2].setValue(1)
    g.btn_parts.click()
    assert win.ctx.gamoto.cannons()[1] == (3, [7, 2, 1])
    g.cannon.setCurrentIndex(0)
    assert not g.btn_dev.isEnabled()


def test_misc_data_tab(page, win, monkeypatch):
    d = page.data
    d.h.setValue(1)
    d.m.setValue(2)
    d.s.setValue(3)
    d.btn_time.click()
    assert win.ctx.misc.playtime() == (1, 2, 3)
    d.seeds["rare_seed"].setValue(-1)
    d.seeds["rare_seed"].parent().findChildren(type(d.btn_time))[0].click()
    assert win.ctx.misc.seed("rare_seed") == 2**32 - 1
    d.btns["fix_gamatoto"].click()
    assert win.session.save.gamatoto.skin == 2
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.confirm", lambda *a, **k: False)
    win.session.save.officer_pass.play_time = 60
    d.btns["fix_officer"].click()                   # declined -> unchanged
    assert win.session.save.officer_pass.play_time == 60
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.confirm", lambda *a, **k: True)
    d.btns["fix_officer"].click()
    assert win.session.save.officer_pass.play_time == 0


def test_medals_and_slots(page, win, monkeypatch):
    m = page.medals
    import time
    deadline = time.time() + 5
    while m.list.count() != 2 and time.time() < deadline:
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
    assert m.list.count() == 2 and "첫 메달" in m.list.item(0).text()
    m.list.item(1).setCheckState(Qt.CheckState.Checked)
    m.btn_add.click()
    assert win.ctx.misc.medals() == {2} and m.list.item(1).text().startswith("✔")
    m.search.setText("첫")
    assert m.list.item(1).isHidden() and not m.list.item(0).isHidden()
    win.session.save.lineups.slot_names_length = 6
    page.data.refresh()
    page.data.slots.setValue(3)
    page.data.btn_slots.click()
    assert win.ctx.misc.slots() == (3, 6)
