# SPDX-License-Identifier: GPL-3.0-or-later
import random

import pytest

from bcsfe.core.game.gamoto.ototo import Cannon, Cannons
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.misc_data import MiscService


@pytest.fixture
def svc(opened):
    return MiscService(opened, clock=lambda: 1_700_000_000.0, rng=random.Random(3))


def test_playtime_roundtrip_and_undo(svc, opened):
    svc.set_playtime(2, 30, 15)
    assert svc.playtime() == (2, 30, 15)
    assert opened.save.officer_pass.play_time == (2 * 3600 + 30 * 60 + 15) * 30
    opened.tracker.undo()
    assert svc.playtime() == (0, 0, 0)
    with pytest.raises(StudioError):
        svc.set_playtime(10**9, 0, 0)


def test_seeds(svc, opened):
    svc.set_seed("rare_seed", 4_000_000_000)
    assert svc.seed("rare_seed") == 4_000_000_000
    with pytest.raises(StudioError):
        svc.set_seed("rare_seed", 2**32)
    with pytest.raises(StudioError):
        svc.set_seed("bogus", 1)


def test_one_click_unlocks(svc, opened):
    svc.allow_filibuster_reclear()
    assert opened.save.filibuster_stage_enabled and 0 <= opened.save.filibuster_stage_id <= 47
    svc.give_restart_pack()
    assert opened.save.restart_pack == 1
    opened.save.menu_unlocks = [0, 0, 0, 0]
    svc.unlock_equip_menu()
    assert opened.save.menu_unlocks[2] == 1
    assert svc.unlock_equip_menu() == 0          # already unlocked -> no change


def test_fixes(svc, opened):
    svc.fix_gamatoto()
    assert opened.save.gamatoto.skin == 2
    svc.fix_time()
    assert opened.save.timestamp == 1_700_000_000.0
    assert opened.save.energy_penalty_timestamp == 1_700_000_000.0
    opened.save.ototo.cannons = Cannons({1: Cannon(3, [5, 5, 5])}, [])
    svc.fix_ototo()
    assert opened.save.ototo.cannons.cannons == {}
    opened.tracker.undo()
    assert 1 in opened.save.ototo.cannons.cannons


def test_fix_officer_pass_undo(svc, opened):
    op = opened.save.officer_pass
    op.play_time, op.cat_id, op.cat_form = 900, 5, 2
    op.gold_pass.officer_id = 7
    assert svc.fix_officer_pass() >= 4
    assert (op.play_time, op.cat_id, op.cat_form, op.gold_pass.officer_id) == (0, 0, 0, -1)
    opened.tracker.undo()
    assert (op.play_time, op.cat_id, op.cat_form, op.gold_pass.officer_id) == (900, 5, 2, 7)


def test_slots(svc, opened):
    opened.save.lineups.slot_names_length = 5
    assert svc.set_unlocked_slots(4) == 1 and svc.slots() == (4, 5)
    with pytest.raises(StudioError):
        svc.set_unlocked_slots(6)


def test_reset_gambling_undo(svc, opened):
    ev = opened.save.wildcat_slots
    ev.completed, ev.values = {1: True}, {2: 3}
    assert svc.reset_gambling() >= 2
    assert ev.completed == {} and ev.values == {}
    opened.tracker.undo()
    assert ev.completed == {1: True} and ev.values == {2: 3}


def test_medals_add_remove_undo(svc, opened):
    assert svc.set_medals([3, 5], True) == 2
    assert svc.medals() == {3, 5} and opened.save.medals.medal_data_2 == {3: 0, 5: 0}
    svc.set_medals([3], False)
    assert svc.medals() == {5}
    opened.tracker.undo()
    assert svc.medals() == {3, 5}


def test_enemy_guide(svc, opened):
    opened.save.enemy_guide = [0, 0, 0, 1]
    assert svc.set_enemy_guide([0, 1], True) == 2
    assert svc.enemy_guide() == [1, 1, 0, 1]
    svc.set_enemy_guide([3], False)
    assert svc.enemy_guide()[3] == 0
    opened.tracker.undo()
    assert svc.enemy_guide()[3] == 1
    with pytest.raises(StudioError):
        svc.set_enemy_guide([4], True)


def test_rank_rewards(svc, opened, monkeypatch):
    from bcsfe.core.game.catbase.user_rank_rewards import Reward

    opened.save.user_rank_rewards.rewards = [Reward(False), Reward(True), Reward(True)]
    monkeypatch.setattr(opened.save, "calculate_user_rank", lambda: 100)
    svc.set_rank_claimed([0], True)
    assert svc.rank_claimed() == [True, True, True]
    assert svc.fix_rank_claimed([(0, 50), (1, 150), (2, 100)]) == 1
    assert svc.rank_claimed() == [True, False, True]
    opened.tracker.undo()
    assert svc.rank_claimed() == [True, True, True]
    with pytest.raises(StudioError):
        svc.set_rank_claimed([9], True)


def test_missions_modes_and_undo(svc, opened):
    m = opened.save.missions
    m.clear_states, m.requirements = {1: 0, 2: 4}, {2: 9}
    assert svc.set_missions([1], "reward", {1: 5}) == 2
    assert m.clear_states[1] == 2 and m.requirements[1] == 5
    svc.set_missions([2], "reset", {})
    assert m.clear_states[2] == 0 and m.requirements[2] == 0
    opened.tracker.undo()
    assert m.clear_states[2] == 4 and m.requirements[2] == 9
    opened.tracker.undo()
    assert m.clear_states[1] == 0 and 1 not in m.requirements        # created key removed again
    with pytest.raises(StudioError):
        svc.set_missions([99], "reward", {})
    with pytest.raises(StudioError):
        svc.set_missions([1], "bogus", {})


def test_gold_pass_grant_remove_undo(svc, opened):
    gp = opened.save.officer_pass.gold_pass
    assert svc.gold_pass_id() == gp.officer_id
    before = gp.officer_id
    assert svc.grant_gold_pass(1234, 30) >= 3
    assert gp.officer_id == 1234 and gp.end_date_total > gp.start_date_now > 0
    assert gp.total_renewal_times == 2
    assert svc.remove_gold_pass() >= 3
    assert gp.officer_id == -1 and gp.total_renewal_times == 0
    opened.tracker.undo()
    assert gp.officer_id == 1234
    opened.tracker.undo()
    assert gp.officer_id == before
    with pytest.raises(StudioError):
        svc.grant_gold_pass(0, 30)
    with pytest.raises(StudioError):
        svc.grant_gold_pass(5, 0)
