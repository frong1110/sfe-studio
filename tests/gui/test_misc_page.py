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
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.load_enemy_info",
                        lambda s: {"names": ["고양이", "", "멍멍이", "꿀꿀이"], "valid": [0, 2]})
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.load_rank_gifts",
                        lambda s: [(0, 10, "냥코 캔 100"), (1, 20, "고양이 눈"), (2, 999, "먼 보상")])
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.load_missions",
                        lambda s: [(1, "고양이 3마리 모으기", 3), (2, "스테이지 클리어", 1)])
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.load_scheme_items",
                        lambda s: [(1, "냥코 캔 100개"), (2, "고양이 눈 1개"), (3, "열매")])
    from bcsfe_studio.service.features.orbs import OrbCatalog, OrbEntry
    from bcsfe_studio.service.features.skills import SkillCatalog
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.load_orb_catalog",
                        lambda s: OrbCatalog([OrbEntry(0, "D", "적", "공격력", "D 적 공격력"),
                                              OrbEntry(1, "S", "", "체력", "S 체력")]))
    monkeypatch.setattr("bcsfe_studio.gui.pages.skills_widget.load_skill_catalog",
                        lambda s: SkillCatalog(["냥코포", "속도"], [20, 10], [30, 5]))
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

    from PySide6.QtWidgets import QApplication
    deadline = time.time() + 5
    while m.list.count() != 2 and time.time() < deadline:
        QApplication.processEvents()
    assert m.list.count() == 2 and "첫 메달" in m.list.item(0).text()
    # a late second population (refresh after activation) would reset the check state: let it settle
    settle = time.time() + 0.5
    while time.time() < settle or win.tasks.busy:
        QApplication.processEvents()
    assert m.list.count() == 2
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


def _settle(win, seconds=0.5):
    """Let late asynchronous list rebuilds finish so a test's check marks are not wiped."""
    import time

    from PySide6.QtWidgets import QApplication
    end = time.time() + seconds
    while time.time() < end or win.tasks.busy:
        QApplication.processEvents()


def _wait(w, cond):
    import time

    from PySide6.QtWidgets import QApplication
    t = time.time() + 5
    while not cond() and time.time() < t:
        QApplication.processEvents()
    assert cond()


def test_enemy_guide_tab(page, win):
    win.session.save.enemy_guide = [0, 0, 0, 0]
    e = page.enemies
    e.refresh()
    _wait(e, lambda: e._for is not None and e.list.count() == 2)   # valid-only: ids 0 and 2
    _settle(win)
    assert e.list.count() == 2
    assert "고양이" in e.list.item(0).text()
    e.list.item(1).setCheckState(Qt.CheckState.Checked)
    e.btn_a.click()
    assert win.ctx.misc.enemy_guide() == [0, 0, 1, 0]
    e.valid_only.setChecked(False)
    assert e.list.count() == 4 and e.list.item(1).text().endswith("#1")


def test_rank_rewards_tab(page, win, monkeypatch):
    from bcsfe.core.game.catbase.user_rank_rewards import Reward

    monkeypatch.setattr(win.session.save, "calculate_user_rank", lambda: 25)
    win.session.save.user_rank_rewards.rewards = [Reward(False), Reward(True), Reward(True)]
    r = page.rank
    r.refresh()
    _wait(r, lambda: r.list.count() == 2)           # rank 999 reward not reachable
    r.list.item(0).setCheckState(Qt.CheckState.Checked)
    r.btn_a.click()
    assert win.ctx.misc.rank_claimed()[0] is True
    r.btn_fix.click()                                # reward 2 (rank 999 > 25) unclaimed
    assert win.ctx.misc.rank_claimed() == [True, True, False]


def test_missions_tab(page, win):
    m = win.session.save.missions
    m.clear_states, m.requirements = {1: 0, 2: 4}, {}
    t = page.missions
    t.refresh()
    _wait(t, lambda: t.list.count() == 2)
    t.list.item(0).setCheckState(Qt.CheckState.Checked)
    t.btn_a.click()
    assert m.clear_states[1] == 2 and m.requirements[1] == 3
    assert t.list.item(0).text().startswith("🎁")


def test_scheme_items_tab(page, win):
    si = win.session.save.scheme_items
    si.to_obtain, si.received = [3], [1, 2]
    t = page.scheme
    t.refresh()
    _wait(t, lambda: t.list.count() == 3)
    assert t.list.item(0).text().startswith("✔") and t.list.item(2).text().startswith("🎁")
    t.list.item(0).setCheckState(Qt.CheckState.Checked)
    t.list.item(2).setCheckState(Qt.CheckState.Checked)
    t.btn_a.click()                                  # grant 1 and 3
    assert sorted(si.to_obtain) == [1, 3] and si.received == [2]
    win.undo()
    assert si.to_obtain == [3] and si.received == [1, 2]
    t.list.item(0).setCheckState(Qt.CheckState.Checked)
    t.btn_b.click()                                  # remove 1 and 3
    assert si.to_obtain == [] and si.received == [2]


def test_special_skills_tab(page, win):
    sk = win.session.save.special_skills.skills
    for x in sk:
        x.upgrade.base = x.upgrade.plus = 0
    t = page.skills
    t.refresh()
    _wait(t, lambda: len(t.rows) == 2)
    t.rows[0][0].setValue(7)
    t.rows[0][1].setValue(3)
    t.btn_apply.click()
    assert (sk[0].upgrade.base, sk[0].upgrade.plus) == (6, 3)
    assert (sk[1].upgrade.base, sk[1].upgrade.plus) == (6, 3)     # hidden mirror
    assert win.session.save.rank_up_sale_value == 0x7FFFFFFF
    t.btn_max.click()
    assert (sk[2].upgrade.base, sk[2].upgrade.plus) == (9, 5)
    win.undo()
    assert (sk[2].upgrade.base, sk[2].upgrade.plus) == (0, 0)
    assert win.ctx.skills.set_levels(t.cat, {0: (8, 3)}) == 1
    import pytest as _p

    from bcsfe_studio.service.errors import StudioError
    with _p.raises(StudioError):
        win.ctx.skills.set_levels(t.cat, {1: (11, 0)})


def test_storage_tab(page, win, monkeypatch):
    from bcsfe.core.game.catbase.cat import StorageItem
    from bcsfe_studio.service.features.cats import CatCatalog, CatMeta
    from bcsfe_studio.service.features.skills import SkillCatalog

    win.session.save.cats.storage_items = [StorageItem.init() for _ in range(4)]
    t = page.storage
    t.cats = CatCatalog({5: CatMeta(5, ("별냥이",))}, True)
    t.skills = SkillCatalog(["냥코포", "속도"], [1, 1], [0, 0])
    t._for = win.session.opened
    t._fill_combos()
    t.refresh()
    assert t.skill_combo.count() == 2 and t.cat_combo.count() >= 1
    t.cat_qty.setValue(2)
    t.btn_add_cat.click()
    assert [(s.item_type, s.item_id) for s in win.session.save.cats.storage_items][:2] \
        == [(1, t.cat_combo.currentData())] * 2
    t.skill_qty.setValue(3)                           # needs 3, only 2 free -> refused, no partial
    monkeypatch.setattr("bcsfe_studio.gui.pages.storage_widget.show_error", lambda *a: None)
    t.btn_add_skill.click()
    assert win.ctx.storage.free() == 2
    t.skill_qty.setValue(1)
    t.btn_add_skill.click()
    assert win.ctx.storage.free() == 1 and "냥코포" in t.list.item(2).text()
    t.list.item(0).setSelected(True)
    t.btn_remove.click()
    assert win.ctx.storage.free() == 2
    win.undo()
    assert win.ctx.storage.free() == 1
    monkeypatch.setattr("bcsfe_studio.gui.pages.storage_widget.confirm", lambda *a, **k: True)
    t.btn_clear.click()
    assert win.ctx.storage.free() == 4


def test_talent_orbs_tab(page, win):
    from bcsfe.core.game.catbase.talent_orbs import TalentOrb

    orbs = win.session.save.talent_orbs.orbs
    orbs.clear()
    orbs[1] = TalentOrb(1, 4)
    orbs[9] = TalentOrb(9, 2)                       # not in game data -> unknown row
    t = page.orbs
    t.refresh()
    _wait(t, lambda: t.list.count() == 3)
    assert t.list.item(1).text().startswith("[4]") and "???" in t.list.item(2).text()
    t.list.item(0).setCheckState(Qt.CheckState.Checked)
    t.list.item(1).setCheckState(Qt.CheckState.Checked)
    t.count.setValue(7)
    t.btn_a.click()
    assert orbs[0].value == 7 and orbs[1].value == 7
    t.btn_b.click()                                  # zero: orb 0 stays (0), orb 1 -> 0
    assert orbs[0].value == 0
    win.undo()
    assert orbs[0].value == 7
    win.undo()
    assert 0 not in orbs and orbs[1].value == 4       # created orb removed again
    from bcsfe_studio.service.errors import StudioError
    with pytest.raises(StudioError):
        win.ctx.orbs.set_counts([0], 10**6)


def test_gold_pass_buttons(page, win, monkeypatch):
    d = page.data
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.confirm", lambda *a, **k: False)
    d.btn_gp.click()
    assert win.ctx.misc.gold_pass_id() != 4321
    monkeypatch.setattr("bcsfe_studio.gui.pages.misc.confirm", lambda *a, **k: True)
    d.gp_id.setValue(4321)
    d.btn_gp.click()
    assert win.ctx.misc.gold_pass_id() == 4321 and "4321" in d.gp_info.text()
    d.btn_gp_off.click()
    assert win.ctx.misc.gold_pass_id() == -1
