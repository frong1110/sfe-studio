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
