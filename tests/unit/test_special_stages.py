# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.special_stages import SpecialStageService


@pytest.fixture
def svc(opened):
    from bcsfe.core.game.map import aku
    from bcsfe.core.game.map.event import EventChapterGroup, EventStage
    from bcsfe.core.game.map.gauntlets import ChaptersStars
    from bcsfe.core.game.map.outbreaks import Chapter, Outbreak

    sf = opened.save
    sf.enigma_clears.chapters = [ChaptersStars.init(3, 1) for _ in range(5)]
    sf.event_stages.chapters = [EventChapterGroup.init(300, 2) for _ in range(3)]
    for grp in sf.event_stages.chapters:
        for stars in grp.chapters:
            for sc in stars.chapters:
                sc.stages = [EventStage.init() for _ in range(2)]
    sf.aku.chapters = [aku.ChaptersStars.init(5, 1)]
    sf.outbreaks.chapters = {
        0: Chapter(0, {5: Outbreak(False), 6: Outbreak(True)}),
        4: Chapter(4, {1: Outbreak(False)}),                     # true chapter 3 (id>=3 -> +1)
    }
    sf.outbreaks.current_outbreaks = {0: Chapter(0, {5: Outbreak(True)})}
    return SpecialStageService(opened, clock=lambda: 1234.9)


def test_enigma_add_wipe_and_undo(svc, opened):
    assert svc.enigma_add([1, 3]) > 0
    st = opened.save.enigma.stages
    assert [(s.stage_id, s.level, s.decoding_satus, s.start_time) for s in st] == [
        (25001, 3, 2, 1234), (25003, 3, 2, 1234)]
    assert svc.enigma_active() == [(1, 3, 2), (3, 3, 2)]
    svc.enigma_wipe()
    assert opened.save.enigma.stages == []
    opened.tracker.undo()
    assert len(opened.save.enigma.stages) == 2
    opened.tracker.undo()
    assert opened.save.enigma.stages == [] and not opened.modified


def test_enigma_replace_zeroes_old_counts(svc, opened):
    counts = opened.save.event_stages.chapter_completion_count
    svc.enigma_add([2])
    counts[25002] = 9
    svc.enigma_add([4], wipe_first=True)
    assert [s.stage_id for s in opened.save.enigma.stages] == [25004]
    assert counts[25002] == 0


def test_aku_progress_and_stage(svc):
    svc.aku_set_progress(3, 4)
    assert svc.aku_counts() == [4, 4, 4, 0, 0]
    svc.aku_set_stage(4, 2)
    assert svc.aku_counts()[4] == 2
    with pytest.raises(StudioError):
        svc.aku_set_progress(6)


def test_unlock_aku_realm_uses_event_type_1(svc, opened):
    assert svc.unlock_aku_realm() > 0
    ev = opened.save.event_stages.chapters[1].chapters
    assert all(ev[i].chapters[0].stages[0].clear_amount >= 1 for i in (255, 256, 268))
    assert opened.save.event_stages.chapters[0].chapters[255].chapters[0].stages[0].clear_amount == 0
    opened.tracker.undo()
    assert not opened.modified


def test_outbreaks_rules(svc, opened):
    assert svc.outbreak_chapters() == [0, 3]
    assert svc.outbreak_stages(0) == {5: False, 6: True}
    svc.outbreak_set([0], [5], True)
    ob = opened.save.outbreaks
    assert ob.chapters[0].outbreaks[5].cleared is True
    assert ob.current_outbreaks[0].outbreaks[5].cleared is False   # un-marked as upstream
    assert ob.chapters[0].outbreaks[6].cleared is True              # untouched
    svc.outbreak_set([0, 3], None, False)
    assert svc.outbreak_stages(0) == {5: False, 6: False} and svc.outbreak_stages(3) == {1: False}
    opened.tracker.undo()
    opened.tracker.undo()
    assert not opened.modified
