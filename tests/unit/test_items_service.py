# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.items import ItemListService


@pytest.fixture
def svc(core, session, tmp_path):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.catamins, sf.catseyes, sf.catfruit, sf.treasure_chests = [0] * 3, [0] * 6, [0] * 5, [0] * 4
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    session.open(p)
    return ItemListService(session)


def test_set_undo_and_persist(svc, session):
    assert svc.set("catseyes", 2, 7) == 7 and session.modified
    session.tracker.undo()
    assert svc.values("catseyes")[2] == 0 and not session.modified
    session.tracker.redo()
    session.save_to_disk()
    session.open(session.path)
    assert ItemListService(session).values("catseyes")[2] == 7


def test_range_validation(svc):
    with pytest.raises(StudioError):
        svc.set("catamins", 0, -1)
    with pytest.raises(StudioError):
        svc.set("catamins", 0, svc.max_for("catamins", 0) + 1)
    with pytest.raises(StudioError):
        svc.set("catamins", 0, "abc")


def test_unchanged_is_noop(svc, session):
    assert svc.set("catamins", 1, 0) is None and not session.tracker.can_undo


def test_catfruit_old_versions_are_cumulative(svc, session):
    session.save.game_version = type(session.save.game_version)(110000)
    mx = svc.max_for("catfruit", 0)
    svc.set("catfruit", 0, mx)
    assert svc.max_for("catfruit", 1) == 0           # budget spent
    assert svc.max_for("catfruit", 0) == mx          # own value stays editable


def test_bulk_max_and_zero_single_undo(svc, session):
    assert svc.set_all("treasure_chests", lambda i: svc.max_for("treasure_chests", i)) == 4
    assert all(v > 0 for v in svc.values("treasure_chests"))
    assert svc.set_all("treasure_chests", lambda _i: 0) == 4
    session.tracker.undo()
    assert all(v > 0 for v in svc.values("treasure_chests"))
