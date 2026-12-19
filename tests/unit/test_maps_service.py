# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.maps import BY_KEY, MapService, snapshot


def _gauntlets(sf):
    from bcsfe.core.game.map.gauntlets import ChaptersStars

    sf.gauntlets.chapters = [ChaptersStars.init(4, 3) for _ in range(3)]
    sf.gauntlets.unknown = [0] * 3


def _events(sf):
    from bcsfe.core.game.map.event import EventChapterGroup, EventStage

    sf.event_stages.chapters = [EventChapterGroup.init(5, 2) for _ in range(3)]
    for grp in sf.event_stages.chapters:
        for stars in grp.chapters:
            for sc in stars.chapters:
                sc.stages = [EventStage.init() for _ in range(3)]


@pytest.fixture
def opened_maps(opened):
    """Event structures are injected in memory (an empty save has none and our synthetic
    event layout is not guaranteed to re-serialize), gauntlets also round-trip below."""
    _gauntlets(opened.save)
    _events(opened.save)
    return opened


def test_gauntlet_clear_to_stage_and_undo(opened_maps):
    s, g = MapService(opened_maps), BY_KEY["gauntlet"]
    assert s.total_maps(g) == 3 and s.total_stars(g, 0) == 3 and s.total_stages(g, 0, 0) == 4
    assert s.clear_to_stage(g, 1, 2, 1) > 0
    assert s.counts(g, 1, 0) == [1, 1, 1, 1] and s.counts(g, 1, 1) == [1, 1, 0, 0]
    assert s.counts(g, 0, 0) == [0] * 4 and opened_maps.modified
    opened_maps.tracker.undo()
    assert s.counts(g, 1, 0) == [0] * 4 and s.progress(g, 1, 0) == 0
    assert not opened_maps.modified


def test_clear_stars_keeps_counts_and_unclears_rest(opened_maps):
    s, g = MapService(opened_maps), BY_KEY["gauntlet"]
    s.set_stage_count(g, 0, 0, 2, 7)
    s.clear_stars(g, [0], 2)
    assert s.counts(g, 0, 0) == [1, 1, 7, 1]          # existing count preserved
    assert s.counts(g, 0, 1) == [1, 1, 1, 1] and s.counts(g, 0, 2) == [0] * 4
    s.clear_stars(g, [0], 0)
    assert all(c == 0 for st in range(3) for c in s.counts(g, 0, st))


def test_set_count_zero_unclears_and_validation(opened_maps):
    s, g = MapService(opened_maps), BY_KEY["gauntlet"]
    s.set_stage_count(g, 2, 0, 1, 3)
    assert s.counts(g, 2, 0)[1] == 3
    s.set_stage_count(g, 2, 0, 1, 0)
    assert s.counts(g, 2, 0)[1] == 0
    with pytest.raises(StudioError):
        s.set_stage_count(g, 2, 0, 1, s.max_clear_count() + 1)


def test_events_use_type_and_preserve_counts(opened_maps):
    s = MapService(opened_maps)
    ev = BY_KEY["event"]
    s.set_stage_count(ev, 1, 0, 0, 5)
    s.clear_stars(ev, [1], 2)
    assert s.counts(ev, 1, 0)[0] == 5                  # upstream would overwrite with 1
    assert s.counts(ev, 1, 0)[1:] == [1, 1] and s.counts(ev, 1, 1) == [1, 1, 1]
    assert s.counts(BY_KEY["sol"], 1, 0) == [0, 0, 0]  # other type untouched


def test_unlock_state_changes_are_tracked_and_reverted(opened_maps):
    s, ev = MapService(opened_maps), BY_KEY["sol"]
    before = snapshot(s._root(ev))
    s.clear_stars(ev, [0], 2)                          # finishing a star unlocks the next
    assert snapshot(s._root(ev)) != before
    opened_maps.tracker.undo()
    assert snapshot(s._root(ev)) == before


def test_persist_roundtrip(core, session, tmp_path):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    _gauntlets(sf)
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    session.open(p)
    s, g = MapService(session), BY_KEY["gauntlet"]
    s.clear_to_stage(g, 0, 1, 2)
    session.save_to_disk()
    session.open(session.path)
    assert MapService(session).counts(g, 0, 0) == [1, 1, 1, 0]
