# SPDX-License-Identifier: GPL-3.0-or-later
"""Cat edit rules on a synthetic save with a fake catalog (no network)."""

import pytest

from bcsfe_studio.service.features.cats import (
    CatCatalog,
    CatMeta,
    CatService,
    EditOptions,
    TalentMeta,
)


@pytest.fixture
def opened_cats(core, session, tmp_path):
    """Synthetic save with 20 cats (an empty SaveFile has none)."""
    from bcsfe.core.game.catbase.cat import Cat

    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.cats.cats = [Cat.init(i) for i in range(20)]
    for c in sf.cats.cats:
        c.talents = []
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    session.open(p)
    return session


@pytest.fixture
def svc(opened_cats):
    opened = opened_cats
    cats = opened.save.cats.cats
    assert len(cats) > 10
    meta = {
        0: CatMeta(0, ("A", "B"), 0, 2, 20, 0, True, drop_save_ids=(0,)),
        1: CatMeta(1, ("C", "D", "E"), 2, 3, 30, 60, True),
        2: CatMeta(2, ("F", "G", "H", "I"), 4, 4, 50, 90, True,
                   talents=(TalentMeta(7, "t", 5),)),
    }
    cat = CatCatalog(meta, True, True, True)
    return CatService(opened, cat, EditOptions(True, False, True))


def test_unlock_and_undo(svc, opened_cats):
    opened = opened_cats
    assert svc.unlock([1]) > 0
    c = svc.by_id(1)
    assert c.unlocked == 1 and c.gatya_seen == 1 and opened.modified
    opened.tracker.undo()
    assert c.unlocked == 0 and not opened.modified


def test_unlock_idempotent_makes_no_command(svc, opened_cats):
    opened = opened_cats
    svc.unlock([1])
    opened.tracker.clear()
    assert svc.unlock([1]) == 0 and not opened.tracker.can_undo


def test_remove_without_reset_keeps_data(svc):
    svc.unlock([1])
    svc.set_upgrade([1], 10, 5)
    svc.remove([1])
    c = svc.by_id(1)
    assert c.unlocked == 0 and c.upgrade.base == 9 and c.upgrade.plus == 5


def test_remove_with_reset(svc):
    svc.options = EditOptions(True, True, True)
    svc.unlock([1])
    svc.set_upgrade([1], 10, 5)
    svc.remove([1])
    c = svc.by_id(1)
    assert (c.unlocked, c.upgrade.base, c.upgrade.plus, c.gatya_seen) == (0, 0, 0, 0)


def test_true_form_follows_total_forms(svc):
    svc.true_form([0, 1, 2])
    assert (svc.by_id(0).unlocked_forms, svc.by_id(0).current_form) == (0, 1)  # 2 forms
    assert (svc.by_id(1).unlocked_forms, svc.by_id(1).current_form) == (3, 2)
    assert svc.by_id(2).fourth_form == 0
    assert svc.by_id(1).unlocked == 1  # UNLOCK_CAT_ON_EDIT


def test_fourth_form(svc):
    svc.fourth_form([2])
    c = svc.by_id(2)
    assert (c.current_form, c.unlocked_forms, c.fourth_form) == (3, 3, 2)
    svc.remove_fourth_form([2])
    assert c.fourth_form == 0 and c.current_form == 2
    svc.remove_true_form([2])
    assert c.unlocked_forms == 0 and c.current_form == 1


def test_forced_forms_ignore_catalog(svc):
    svc.fourth_form([5], force=True)  # id 5 has no catalog data
    assert svc.by_id(5).fourth_form == 2


def test_upgrade_is_clamped_and_one_indexed(svc):
    svc.set_upgrade([1], 999, 999)
    c = svc.by_id(1)
    assert c.upgrade.get_base() == 30 and c.upgrade.plus == 60
    svc.set_upgrade([1], 0, -3)
    assert c.upgrade.get_base() == 1 and c.upgrade.plus == 0


def test_upgrade_needs_game_data(svc):
    assert svc.set_upgrade([5], 10, 1) == 0 and svc.by_id(5).upgrade.base == 0


def test_max_upgrade(svc):
    svc.max_upgrade([2])
    assert (svc.by_id(2).upgrade.get_base(), svc.by_id(2).upgrade.plus) == (50, 90)


def test_talents(svc):
    from bcsfe.core.game.catbase.cat import Talent
    c = svc.by_id(2)
    c.talents = [Talent(7, 0)]
    svc.set_talents([2], {7: 99})
    assert c.talents[0].level == 5
    svc.remove_talents([2])
    assert c.talents[0].level == 0
    svc.set_talents([2], maximum=True)
    assert c.talents[0].level == 5


def test_cat_guide(svc):
    svc.set_cat_guide([1], True)
    assert svc.by_id(1).catguide_collected and svc.by_id(1).unlocked == 1
    svc.set_cat_guide([1], False)
    assert not svc.by_id(1).catguide_collected


def test_batch_is_single_undo_and_survives_save(svc, opened_cats):
    opened = opened_cats
    svc.unlock([0, 1, 2])
    svc.set_upgrade([1], 12, 3)
    opened.save_to_disk()
    opened.open(opened.path)
    c = opened.save.cats.get_cat_by_id(1)
    assert c.unlocked == 1 and c.upgrade.get_base() == 12 and c.upgrade.plus == 3
