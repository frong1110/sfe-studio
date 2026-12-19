# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.currency import SPECS, CurrencyService


@pytest.fixture
def cur(opened):
    return CurrencyService(opened)


def test_all_specs_resolve_to_real_fields_and_maxes(cur):
    for s in SPECS:
        assert isinstance(cur.get(s.key), int)
        assert cur.max_for(s.key) > 0, s.key


def test_default_maxes_match_upstream_values(cur):
    assert cur.max_for("catfood") == 45000
    assert cur.max_for("leadership") == 9999  # i16 bound is larger than 9999
    assert cur.max_for("platinum_tickets") == 9


def test_validation_rejects_bad_input_without_changing(cur):
    for bad in (-1, 10**12, "abc", ""):
        with pytest.raises(StudioError):
            cur.set("catfood", bad)
    assert cur.get("catfood") == 0 and not cur.session.modified


def test_set_undo_reset(cur):
    cur.set("xp", 1000)
    cur.set("xp", 2000)
    assert cur.get("xp") == 2000 and cur.original("xp") == 0
    cur.reset("xp")
    assert cur.get("xp") == 0 and not cur.session.modified
    cur.session.tracker.undo()
    assert cur.get("xp") == 2000


def test_same_value_is_noop(cur):
    assert cur.set("xp", 0) is None and not cur.session.tracker.can_undo


def test_clamp_mode_for_bulk_edit(cur):
    assert cur.set("np", 10**9, clamp=True) == cur.max_for("np")


def test_managed_items_recorded_like_upstream_and_reverted_on_undo(cur, core):
    meta = core.BackupMetaData(cur.session.save)
    assert meta.get_managed_items() == []
    cur.set("catfood", 100)
    items = meta.get_managed_items()
    assert len(items) == 1 and items[0].amount == 100
    assert items[0].managed_item_type == core.ManagedItemType.CATFOOD
    cur.set("rare_tickets", 5)
    assert len(meta.get_managed_items()) == 2
    cur.session.tracker.undo()
    assert len(meta.get_managed_items()) == 1
    cur.session.tracker.undo()
    assert meta.get_managed_items() == []
    cur.session.tracker.redo()
    assert len(meta.get_managed_items()) == 1


def test_non_managed_currency_records_nothing(cur, core):
    cur.set("xp", 5)
    assert core.BackupMetaData(cur.session.save).get_managed_items() == []


def test_platinum_shards_max_depends_on_tickets(cur):
    m0 = cur.max_for("platinum_shards")
    cur.set("platinum_tickets", 9)
    assert cur.max_for("platinum_shards") == 9 and m0 > 9


def test_edits_survive_save_and_reload_for_every_currency(cur, tmp_path):
    values = {s.key: min(7, cur.max_for(s.key)) for s in SPECS}
    for k, v in values.items():
        cur.set(k, v)
    cur.session.save_to_disk()
    cur.session.open(cur.session.path)
    for k, v in values.items():
        assert cur.get(k) == v, k
