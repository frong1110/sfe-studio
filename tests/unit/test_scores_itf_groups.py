# SPDX-License-Identifier: GPL-3.0-or-later
import random

import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.scores import ScoreService
from bcsfe_studio.service.features.story import StoryService


@pytest.fixture
def ctx(opened):
    return opened, StoryService(opened), ScoreService(opened)


def test_itf_exact_range_undo(ctx):
    s, story, _ = ctx
    assert story.set_itf_scores([3], [0, 5], 1234) == 2
    assert story.itf_scores(3)[0] == 1234 and story.itf_scores(3)[5] == 1234
    story.set_itf_scores([4, 5], None, 100, 200, rng=random.Random(1))
    assert all(100 <= v <= 200 for v in story.itf_scores(5))
    s.tracker.undo()
    assert story.itf_scores(5)[0] == 0
    s.tracker.undo()
    assert story.itf_scores(3)[0] == 0


def test_itf_validation(ctx):
    _, story, _ = ctx
    with pytest.raises(StudioError):
        story.set_itf_scores([0], None, 1)         # EoC is not ItF
    with pytest.raises(StudioError):
        story.set_itf_scores([3], None, -1)


def test_treasure_group_ignores_spare_slots(ctx):
    s, story, _ = ctx
    assert story.set_treasure_group(0, [0, 1, 2, 48, 50], 3) == 3
    assert story.treasures(0)[:3] == [3, 3, 3]
    s.tracker.undo()
    assert story.treasures(0)[:3] == [0, 0, 0]


def test_challenge_and_dojo_scores(ctx):
    s, _, sc = ctx
    save = s.save
    assert sc.set_challenge_score(777) >= 2
    assert sc.challenge_score() == 777 and save.challenge.shown_popup
    sc.set_dojo_score(55)
    assert sc.dojo_score() == 55
    s.tracker.undo()
    assert sc.dojo_score() == 0
    s.tracker.undo()
    assert sc.challenge_score() == 0 and not save.challenge.shown_popup
    with pytest.raises(StudioError):
        sc.set_dojo_score(-5)
