# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.story import (
    PREREQ,
    StoryService,
    convert_stage_id,
)


@pytest.fixture
def svc(opened):
    return StoryService(opened)


def test_convert_stage_id_matches_upstream():
    assert [convert_stage_id(i) for i in (0, 1, 45, 46, 47)] == [45, 44, 0, 46, 47]
    assert all(convert_stage_id(convert_stage_id(i)) == i for i in range(48))


def test_stage_clear_updates_progress_and_undo(svc, opened):
    svc.set_stage_clear(0, 4, 3)
    assert svc.clear_times(0)[4] == 3 and svc.progress(0) == 5 and opened.modified
    svc.set_stage_clear(0, 4, 0)
    assert svc.progress(0) == 0
    opened.tracker.undo()
    assert svc.clear_times(0)[4] == 3
    opened.tracker.undo()
    assert svc.clear_times(0)[4] == 0 and not opened.modified


def test_set_progress_clears_and_unclears_consistently(svc):
    svc.set_progress(1, 10)
    assert svc.clear_times(1)[:10] == [1] * 10 and svc.progress(1) == 10
    svc.set_stage_clear(1, 3, 5)
    svc.set_progress(1, 6)                         # keeps existing counts
    assert svc.clear_times(1)[3] == 5 and svc.clear_times(1)[6:10] == [0] * 4
    assert svc.progress(1) == 6


def test_clear_chapter_with_prerequisites(svc):
    svc.clear_chapters([5])
    for i in (0, 3, 4, 5):
        assert svc.progress(i) == 48 and all(t >= 1 for t in svc.clear_times(i))
    assert svc.progress(1) == 0
    assert set(PREREQ[5]) == {0, 3, 4}


def test_clear_chapter_without_prerequisites(svc):
    svc.clear_chapters([2], with_prerequisites=False)
    assert svc.progress(2) == 48 and svc.progress(0) == 0


def test_validation(svc):
    with pytest.raises(StudioError):
        svc.set_stage_clear(0, 0, svc.max_clear_count() + 1)
    with pytest.raises(StudioError):
        svc.set_progress(0, 49)
    with pytest.raises(StudioError):
        svc.set_treasure([0], None, -1)


def test_treasure_levels(svc, opened):
    assert svc.set_treasure([0, 1], None, 3) == 96
    assert set(svc.treasures(1)) == {3}
    svc.set_treasure([0], [2, 5], 1)
    assert svc.treasures(0)[2] == 1 and svc.treasures(0)[3] == 3
    opened.tracker.undo()
    assert svc.treasures(0)[2] == 3


def test_tutorial_and_persistence(svc, opened):
    assert svc.clear_tutorial() > 0
    assert svc.clear_times(0)[0] == 1 and opened.save.tutorial_state >= 1
    assert svc.clear_tutorial() == 0                 # idempotent
    svc.set_treasure([2], [7], 2)
    opened.save_to_disk()
    opened.open(opened.path)
    s2 = StoryService(opened)
    assert s2.clear_times(0)[0] == 1 and s2.treasures(2)[7] == 2
    assert opened.save.new_dialogs_2[1] >= 2
