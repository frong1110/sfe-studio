# SPDX-License-Identifier: GPL-3.0-or-later
"""Enigma stages, Aku Realm and zombie outbreaks (Phase 4, slice 4).

Sources (upstream, read from source):
* enigma  — `core/game/map/enigma.py::Enigma.edit_enigma`: the save keeps a list of *active*
  enigma stages (`save.enigma.stages`, absolute ids 25000+map). Adding one appends
  `Stage(level=3, stage_id, decoding_status=2, start_time=now)` and sets
  `event_stages.chapter_completion_count[id] = 0`; "wipe" empties the list and zeroes the counts
  of the removed stages. (Upstream TODO: levels above 3 exist; Studio keeps 3.)
* aku     — `cli/edits/aku_realm.py::unlock_aku_realm` clears event maps (type 1) 255, 256, 257,
  258, 265, 266, 268 once (`clear_map(1, id, 0, False)`); `AkuChapters.edit_aku_chapters` sets the
  clear count of the first N stages of `aku.chapters[0].chapters[0]` and zeroes the rest.
* outbreaks — `Outbreaks.clear_outbreak`: only outbreak entries that already exist in the save
  are changed; clearing also un-marks the same stage in `current_outbreaks`.
  The chapter key for story chapter `t` is `t` if `t < 3` else `t + 1` (`get_chapter_from_true_id`).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _attr, _Plan
from bcsfe_studio.service.features.maps import BY_KEY, MapService
from bcsfe_studio.service.session import SessionContext

ENIGMA_BASE = 25000
AKU_UNLOCK_MAPS = (255, 256, 257, 258, 265, 266, 268)


class SpecialStageService:
    def __init__(self, session: SessionContext, maps: MapService | None = None,
                 clock: Callable[[], float] = time.time) -> None:
        self.session = session
        self.maps = maps or MapService(session)
        self.clock = clock

    def _run(self, label: str, plan: _Plan, n: int = 0) -> int:
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite(tr(f"special.op.{label}", n=n), cmds))
        return len(cmds)

    # --- enigma ----------------------------------------------------------------------------
    def enigma_active(self) -> list[tuple[int, int, int]]:
        """(map id, level, decoding status) of the active enigma stages."""
        return [(s.stage_id - ENIGMA_BASE, s.level, s.decoding_satus)
                for s in self.session.save.enigma.stages]

    def enigma_total_maps(self) -> int:
        return self.maps.total_maps(BY_KEY["hard"])

    def _enigma_plan(self, keep: list[Any], zero_ids: list[int]) -> _Plan:
        save = self.session.save
        plan = _Plan()
        plan.set("special.enigma.stages", lambda: list(save.enigma.stages),
                 lambda v: setattr(save.enigma, "stages", list(v)), keep)
        counts = save.event_stages.chapter_completion_count
        for sid in zero_ids:
            plan.set(f"special.enigma.count.{sid}", lambda sid=sid: counts.get(sid, 0),
                     lambda v, sid=sid: counts.__setitem__(sid, v), 0)
        return plan

    def enigma_add(self, map_ids: Sequence[int], wipe_first: bool = False) -> int:
        from bcsfe.core.game.map.enigma import Stage

        save = self.session.save
        keep = [] if wipe_first else list(save.enigma.stages)
        zero = [s.stage_id for s in save.enigma.stages] if wipe_first else []
        now = int(self.clock())
        for mid in map_ids:
            if mid < 0:
                raise StudioError("error.value.range", str(mid), min=0, max=0)
            abs_id = mid + ENIGMA_BASE
            zero.append(abs_id)
            keep.append(Stage(3, abs_id, 2, now))
        return self._run("enigma", self._enigma_plan(keep, zero), len(map_ids))

    def enigma_wipe(self) -> int:
        save = self.session.save
        return self._run("enigma_wipe", self._enigma_plan(
            [], [s.stage_id for s in save.enigma.stages]), len(save.enigma.stages))

    # --- aku realm --------------------------------------------------------------------------------
    def unlock_aku_realm(self) -> int:
        g = BY_KEY["event"]
        h = self.maps._holder(g)
        total = self.maps.total_maps(g)
        ids = [i for i in AKU_UNLOCK_MAPS if i < total]
        if not ids:
            return 0

        def run() -> None:
            for i in ids:
                h.clear_map(1, i, 0, False)

        return self.maps._mutate(g, "unlock_aku", run, len(ids))

    def _aku_stages(self) -> list[Any]:
        return self.session.save.aku.chapters[0].chapters[0].stages

    def aku_counts(self) -> list[int]:
        try:
            return [int(s.clear_times) for s in self._aku_stages()]
        except IndexError:
            return []

    def aku_set_progress(self, progress: int, clear_count: int = 1) -> int:
        """First `progress` stages get `clear_count`, the rest 0 (upstream edit_aku_chapters)."""
        stages = self._aku_stages()
        if not 0 <= progress <= len(stages):
            raise StudioError("error.value.range", str(progress), min=0, max=len(stages))
        counts = self.maps._check_count(clear_count)
        plan = _Plan()
        for i, s in enumerate(stages):
            plan.set(f"special.aku.{i}", *_attr(s, "clear_times"), counts if i < progress else 0)
        return self._run("aku", plan, progress)

    def aku_set_stage(self, stage: int, clear_count: int) -> int:
        s = self._aku_stages()[stage]
        plan = _Plan()
        plan.set(f"special.aku.{stage}", *_attr(s, "clear_times"),
                 self.maps._check_count(clear_count))
        return self._run("aku", plan, 1)

    # --- outbreaks -------------------------------------------------------------------------------------
    @staticmethod
    def _key(true_id: int) -> int:
        return true_id if true_id < 3 else true_id + 1

    def outbreak_chapters(self) -> list[int]:
        """True (story) chapter ids that have outbreak data."""
        ob = self.session.save.outbreaks
        return sorted(c.get_true_id() for c in ob.chapters.values())

    def outbreak_stages(self, true_id: int) -> dict[int, bool]:
        ch = self.session.save.outbreaks.chapters.get(self._key(true_id))
        return {sid: bool(o.cleared) for sid, o in sorted((ch.outbreaks if ch else {}).items())}

    def outbreak_set(self, true_ids: Sequence[int], stages: Sequence[int] | None,
                     cleared: bool) -> int:
        """stages=None -> every existing outbreak of those chapters."""
        ob = self.session.save.outbreaks
        plan = _Plan()
        for tid in true_ids:
            ch = ob.chapters.get(self._key(tid))
            if ch is None:
                continue
            cur = ob.current_outbreaks.get(self._key(tid))
            for sid, o in ch.outbreaks.items():
                if stages is not None and sid not in stages:
                    continue
                plan.set(f"special.outbreak.{tid}.{sid}", *_attr(o, "cleared"), cleared)
                if cleared and cur is not None and sid in cur.outbreaks:
                    plan.set(f"special.outbreak.current.{tid}.{sid}",
                             *_attr(cur.outbreaks[sid], "cleared"), False)
        return self._run("outbreak", plan, len(true_ids))


def load_aku_names(save: Any) -> list[str]:
    """Blocking: Aku Realm stage names (StageName_DM, 49 max, as upstream)."""
    import logging

    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
        return [str(n) for n in (core.StageNames(save, "DM", 49).stage_names or [])]
    except Exception:
        logging.getLogger(__name__).exception("aku names unavailable")
        return []
