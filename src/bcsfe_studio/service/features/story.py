# SPDX-License-Identifier: GPL-3.0-or-later
"""Story chapters: clear counts / progress and treasure levels (Phase 4, slice 2).

Rules from upstream `core/game/map/story.py` (read from source):

* the save holds 10 chapters; `get_real_chapters()` skips index 3 -> 9 real chapters
  (EoC 1-3, ItF 1-3, CotC 1-3); 48 valid stages per chapter (+3 spare slots);
* clearing a stage sets `clear_times` and `progress = max(progress, index + 1)`;
  the whole-chapter "clear" sets progress 48 and every stage cleared once;
* prerequisites (upstream `clear_previous_chapters`): EoC2 <- EoC1; EoC3 <- EoC1,2;
  ItF1 <- EoC1; ItF2 <- EoC1, ItF1; ItF3 <- EoC1, ItF1, ItF2; CotC1 <- EoC1, ItF1;
  CotC2 <- EoC1, ItF1, CotC1; CotC3 <- EoC1, ItF1, CotC1, CotC2;
* clear count max = i16(stage_clear_count); treasure level max = i32(treasure_level);
  treasure level 0 = none, 1..3 = the three treasure texts, higher = custom;
* `clear_tutorial` mirrors `StoryChapters.clear_tutorial`.

Deliberate deviation (documented in FEATURE_MATRIX): upstream `apply_progress(p)` leaves stage
index `p` untouched when lowering progress; Studio un-clears every stage >= p so clear counts and
`progress` never disagree.

Unconfirmed: upstream labels storage stage `i` with `names[convert_stage_id(i)]` when clearing but
sets treasures on storage `convert_stage_id(s)` for the display slot `s` labelled the same way.
The two are inconsistent. KR game data shows storage stage 0 is labelled "한국" (the first
EoC stage) under the clear mapping, so Studio uses that mapping for both clear counts and
treasures (a treasure edit therefore hits the stage shown in the row). Not verified in-game.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Sequence
from typing import Any

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _attr, _Plan
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)

STAGES = 48
CHAPTERS = 9
PREREQ: dict[int, tuple[int, ...]] = {
    1: (0,), 2: (0, 1), 3: (0,), 4: (0, 3), 5: (0, 3, 4),
    6: (0, 3), 7: (0, 3, 6), 8: (0, 3, 6, 7),
}


def convert_stage_id(index: int) -> int:
    """upstream StoryChapters.convert_stage_id (names file order <-> storage order)."""
    return index if index >= 46 else 45 - index


def chapter_type(index: int) -> int:
    return 0 if index < 3 else (1 if index < 6 else 2)


def load_story_names(save: Any) -> dict[str, Any]:
    """Blocking (game data). chapters: 9 names; stages: per chapter 48 names in storage order;
    treasure: texts for levels 1..3. Missing parts -> empty/None (UI falls back to numbers)."""
    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    out: dict[str, Any] = {"chapters": [], "stages": {}, "treasure": []}
    try:
        out["chapters"] = core.StoryChapters.get_chapter_names(
            save, list(range(CHAPTERS))) or []
    except Exception:
        log.exception("chapter names unavailable")
    for ctype in (0, 1, 2):
        try:
            names = core.StageNames(save, str(ctype)).stage_names
        except Exception:
            names = None
        if names and len(names) >= STAGES:
            out["stages"][ctype] = [names[convert_stage_id(i)] for i in range(STAGES)]
    try:
        tt = core.core_data.get_treasure_text(save).treasure_text
        out["treasure"] = list(tt[:3]) if tt else []
    except Exception:
        log.exception("treasure text unavailable")
    return out


def load_treasure_groups(save: Any, ctype: int) -> dict[str, Any]:
    """Blocking. {"groups": [(name, [stage ids]), ...]}; empty when game data is missing."""
    from bcsfe import core
    from bcsfe.core.game.map.story import TreasureGroupData, TreasureGroupNames
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    del core
    try:
        data = TreasureGroupData(save, ctype).treasure_group_data
        names = TreasureGroupNames(save, ctype).treasure_group_names
    except Exception:
        log.exception("treasure groups unavailable")
        return {"groups": []}
    if not data:
        return {"groups": []}
    names = names or []
    return {"groups": [(names[i] if i < len(names) else "", list(g))
                       for i, g in enumerate(data)]}


class StoryService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    # --- reading ------------------------------------------------------------------------
    def chapter(self, idx: int) -> Any:
        return self.session.save.story.get_real_chapters()[idx]

    def clear_times(self, idx: int) -> list[int]:
        return [s.clear_times for s in self.chapter(idx).stages[:STAGES]]

    def treasures(self, idx: int) -> list[int]:
        return [s.treasure for s in self.chapter(idx).stages[:STAGES]]

    def progress(self, idx: int) -> int:
        return int(self.chapter(idx).progress)

    @staticmethod
    def max_clear_count() -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        return MaxValue.i16(core.core_data.max_value_manager.stage_clear_count).max

    @staticmethod
    def max_treasure() -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        return MaxValue.i32(core.core_data.max_value_manager.treasure_level).max

    # --- planning helpers ------------------------------------------------------------------
    def _plan_chapter(self, plan: _Plan, idx: int, times: list[int]) -> None:
        ch = self.chapter(idx)
        for i, t in enumerate(times):
            plan.set(f"story.{idx}.{i}.clear", *_attr(ch.stages[i], "clear_times"), t)
        cleared = [i for i, t in enumerate(times) if t > 0]
        plan.set(f"story.{idx}.progress", *_attr(ch, "progress"),
                 (max(cleared) + 1) if cleared else 0)

    def _run(self, label: str, plan: _Plan, n: int = 0) -> int:
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite(tr(f"story.op.{label}", n=n), cmds))
        return len(cmds)

    def _check_count(self, v: int) -> int:
        if v < 0 or v > self.max_clear_count():
            raise StudioError("error.value.range", str(v), min=0, max=self.max_clear_count())
        return v

    # --- clear counts / progress ------------------------------------------------------------
    def set_stage_clear(self, idx: int, stage: int, times: int) -> int:
        """Set one stage's clear count; progress follows the highest cleared stage."""
        t = self.clear_times(idx)
        t[stage] = self._check_count(times)
        plan = _Plan()
        self._plan_chapter(plan, idx, t)
        return self._run("stage", plan, 1)

    def set_progress(self, idx: int, progress: int, clear_amount: int = 1,
                     keep_counts: bool = True) -> int:
        """Stages [0, progress) cleared (`clear_amount` times, or their existing count when
        keep_counts), the rest un-cleared."""
        if not 0 <= progress <= STAGES:
            raise StudioError("error.value.range", str(progress), min=0, max=STAGES)
        amount = self._check_count(clear_amount)
        cur = self.clear_times(idx)
        times = [(cur[i] if keep_counts and cur[i] > 0 else amount) if i < progress else 0
                 for i in range(STAGES)]
        plan = _Plan()
        self._plan_chapter(plan, idx, times)
        return self._run("progress", plan, progress)

    def clear_chapters(self, idxs: Sequence[int], with_prerequisites: bool = True) -> int:
        todo: list[int] = []
        for i in idxs:
            for p in (PREREQ.get(i, ()) if with_prerequisites else ()):
                if p not in todo:
                    todo.append(p)
        for i in idxs:
            if i not in todo:
                todo.append(i)
        plan = _Plan()
        for i in todo:
            cur = self.clear_times(i)
            self._plan_chapter(plan, i, [max(c, 1) for c in cur])
        return self._run("clear_chapters", plan, len(todo))

    def reset_chapter(self, idx: int) -> int:
        plan = _Plan()
        self._plan_chapter(plan, idx, [0] * STAGES)
        return self._run("reset", plan, 1)

    # --- treasures ----------------------------------------------------------------------------
    def set_treasure(self, idxs: Sequence[int], stages: Sequence[int] | None,
                     level: int) -> int:
        """stages=None -> all 48 valid stages. Level 0 none, 1..3 texts, up to max_treasure."""
        mx = self.max_treasure()
        if level < 0 or level > mx:
            raise StudioError("error.value.range", str(level), min=0, max=mx)
        plan = _Plan()
        for i in idxs:
            ch = self.chapter(i)
            for s in (range(STAGES) if stages is None else stages):
                plan.set(f"story.{i}.{s}.treasure", *_attr(ch.stages[s], "treasure"), level)
        return self._run("treasure", plan, len(idxs))

    # --- ItF timed scores (upstream edit_itf_timed_scores; real chapters 3..5 = ItF 1-3) -----
    ITF = (3, 4, 5)

    def itf_scores(self, idx: int) -> list[int]:
        return [s.itf_timed_score for s in self.chapter(idx).stages[:STAGES]]

    @staticmethod
    def max_itf_score() -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        return MaxValue.i32(core.core_data.max_value_manager.itf_timed_score).max

    def set_itf_scores(self, idxs: Sequence[int], stages: Sequence[int] | None,
                       low: int, high: int | None = None,
                       rng: random.Random | None = None) -> int:
        """Score = `low`, or (like upstream) a random value in [low, high] per stage."""
        hi = low if high is None else high
        mx = self.max_itf_score()
        for v in (low, hi):
            if v < 0 or v > mx:
                raise StudioError("error.value.range", str(v), min=0, max=mx)
        if hi < low:
            low, hi = hi, low
        r = rng or random
        plan = _Plan()
        for i in idxs:
            if i not in self.ITF:
                raise StudioError("error.value.range", str(i), min=3, max=5)
            ch = self.chapter(i)
            for s in (range(STAGES) if stages is None else stages):
                plan.set(f"story.{i}.{s}.itf", *_attr(ch.stages[s], "itf_timed_score"),
                         r.randint(low, hi))
        return self._run("itf", plan, len(idxs))

    # --- treasure groups (treasureData*.csv rows 11..21; names Treasure3_*.csv) --------------
    def set_treasure_group(self, idx: int, stage_ids: Sequence[int], level: int) -> int:
        valid = [s for s in stage_ids if 0 <= s < STAGES]
        return self.set_treasure([idx], valid, level)

    # --- tutorial -------------------------------------------------------------------------
    def clear_tutorial(self) -> int:
        """Same fields as upstream StoryChapters.clear_tutorial, as tracked edits."""
        save = self.session.save
        plan = _Plan()
        plan.set("story.tutorial_state", *_attr(save, "tutorial_state"),
                 max(save.tutorial_state, 1))
        plan.set("story.korea_superior", *_attr(save, "koreaSuperiorTreasureState"),
                 max(save.koreaSuperiorTreasureState, 2))
        plan.set("story.ui6", *_attr(save, "ui6"), max(save.ui6, 1))
        d = list(save.new_dialogs_2) + [0] * max(0, 6 - len(save.new_dialogs_2))
        d[1], d[5] = max(d[1], 2), max(d[5], 2)
        plan.set("story.new_dialogs_2", lambda: list(save.new_dialogs_2),
                 lambda v: setattr(save, "new_dialogs_2", list(v)), d)
        first = save.story.chapters[0].stages[0]
        if first.clear_times == 0:
            plan.set("story.0.0.clear", *_attr(first, "clear_times"), 1)
            plan.set("story.0.progress", *_attr(save.story.chapters[0], "progress"),
                     max(save.story.chapters[0].progress, 1))
        return self._run("tutorial", plan, 1)
