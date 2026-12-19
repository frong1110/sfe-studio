# SPDX-License-Identifier: GPL-3.0-or-later
"""Misc save data and crash fixes (Phase 4, slice 7).

Rules from upstream (read from source): `core/game/catbase/playtime.py` (30 fps frames),
`gatya.py` (rare/normal/event seeds, u32), `cli/edits/basic_items.py` (restart pack = 1,
unlock_equip_menu, filibuster re-clearing = enabled + random stage 0..47), `cli/edits/fixes.py`
and `officer_pass.py:75` (fix_*). Fixes are applied as tracked field edits (undoable):

* fix_gamatoto_crash: `gamatoto.skin = 2`
* fix_ototo_crash: `ototo.cannons = Cannons.init(game_version)` (RESETS cannon levels)
* fix_time_errors: `date_3`, `timestamp`, `energy_penalty_timestamp` = now
* fix_officer_pass: upstream `OfficerPass.reset` (clears play time, cat id/form AND removes the
  gold pass). Studio runs it on a deep copy and re-applies only the differing fields.
"""

from __future__ import annotations

import copy
import datetime
import random
import time
from collections.abc import Callable
from typing import Any

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _attr, _item, _Plan
from bcsfe_studio.service.session import SessionContext

I32_MAX = 2**31 - 1
U32_MAX = 2**32 - 1
FPS = 30
SEEDS = ("rare_seed", "normal_seed", "event_seed")


class MiscService:
    def __init__(self, session: SessionContext, clock: Callable[[], float] = time.time,
                 rng: random.Random | None = None) -> None:
        self.session = session
        self.clock = clock
        self.rng = rng or random.Random()

    @property
    def save(self) -> Any:
        return self.session.save

    def _run(self, label: str, plan: _Plan, n: int = 0) -> int:
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite(tr(f"misc.op.{label}", n=n), cmds))
        return len(cmds)

    # --- play time ----------------------------------------------------------------------------
    def playtime(self) -> tuple[int, int, int]:
        sec = int(self.save.officer_pass.play_time) // FPS
        return sec // 3600, sec // 60 % 60, sec % 60

    def set_playtime(self, hours: int, minutes: int, seconds: int) -> int:
        for v in (hours, minutes, seconds):
            if v < 0:
                raise StudioError("error.value.range", str(v), min=0, max=I32_MAX)
        frames = (hours * 3600 + minutes * 60 + seconds) * FPS
        if frames > I32_MAX:
            raise StudioError("error.value.range", str(frames), min=0, max=I32_MAX)
        plan = _Plan()
        plan.set("misc.playtime", *_attr(self.save.officer_pass, "play_time"), frames)
        return self._run("playtime", plan)

    # --- gatya seeds ----------------------------------------------------------------------------
    def seed(self, name: str) -> int:
        return int(getattr(self.save.gatya, name))

    def set_seed(self, name: str, value: int) -> int:
        if name not in SEEDS:
            raise StudioError("error.value.range", name, min=0, max=U32_MAX)
        if value < 0 or value > U32_MAX:
            raise StudioError("error.value.range", str(value), min=0, max=U32_MAX)
        plan = _Plan()
        plan.set(f"misc.seed.{name}", *_attr(self.save.gatya, name), value)
        return self._run("seed", plan)

    # --- one-click unlocks ----------------------------------------------------------------------
    def allow_filibuster_reclear(self) -> int:
        plan = _Plan()
        plan.set("misc.filibuster.enabled", *_attr(self.save, "filibuster_stage_enabled"), True)
        plan.set("misc.filibuster.id", *_attr(self.save, "filibuster_stage_id"),
                 self.rng.randint(0, 47))
        return self._run("filibuster", plan)

    def unlock_equip_menu(self) -> int:
        plan = _Plan()
        mu = self.save.menu_unlocks
        plan.set("misc.equip_menu", *_item(mu, 2), max(mu[2], 1))
        return self._run("equip_menu", plan)

    def give_restart_pack(self) -> int:
        plan = _Plan()
        plan.set("misc.restart_pack", *_attr(self.save, "restart_pack"), 1)
        return self._run("restart_pack", plan)

    # --- fixes ----------------------------------------------------------------------------------
    def fix_gamatoto(self) -> int:
        plan = _Plan()
        plan.set("misc.fix.gamatoto", *_attr(self.save.gamatoto, "skin"), 2)
        return self._run("fix_gamatoto", plan)

    def fix_ototo(self) -> int:
        """Resets the cannon data (levels are lost) — GUI must confirm."""
        from bcsfe.core.game.gamoto.ototo import Cannons

        ototo = self.save.ototo
        plan = _Plan()
        # compare by serialised form so an equal structure is not recorded as a change
        fresh = Cannons.init(self.save.game_version)
        cur = ototo.cannons
        same = cur is not None and _cannons_eq(cur, fresh)
        if not same:
            plan.set("misc.fix.ototo", *_attr(ototo, "cannons"), fresh)
        return self._run("fix_ototo", plan)

    def fix_time(self) -> int:
        now = self.clock()
        dt = datetime.datetime.fromtimestamp(now)
        plan = _Plan()
        plan.set("misc.fix.date_3", *_attr(self.save, "date_3"), dt)
        plan.set("misc.fix.timestamp", *_attr(self.save, "timestamp"), now)
        plan.set("misc.fix.energy_penalty", *_attr(self.save, "energy_penalty_timestamp"), now)
        return self._run("fix_time", plan)

    def fix_officer_pass(self) -> int:
        """Upstream OfficerPass.reset: play time, cat id/form and the gold pass are cleared."""
        live = self.save.officer_pass
        tmp = copy.deepcopy(live)
        tmp.reset(self.save)
        plan = _Plan()
        _diff(plan, "misc.fix.officer", live, tmp)
        return self._run("fix_officer", plan)


def _cannons_eq(a: Any, b: Any) -> bool:
    return (sorted((k, v.development, tuple(v.levels)) for k, v in a.cannons.items())
            == sorted((k, v.development, tuple(v.levels)) for k, v in b.cannons.items())
            and a.selected_parts == b.selected_parts)


def _diff(plan: _Plan, prefix: str, live: Any, new: Any) -> None:
    """Record every differing attribute of two same-typed objects (one nesting level of
    plain objects handled recursively; lists/dicts compared whole and replaced by copies)."""
    for name, nv in vars(new).items():
        lv = getattr(live, name)
        key = f"{prefix}.{name}"
        if hasattr(nv, "__dict__") and not isinstance(nv, (list, dict)):
            _diff(plan, key, lv, nv)
        else:
            plan.set(key, lambda o=live, n=name: copy.deepcopy(getattr(o, n)),
                     lambda v, o=live, n=name: setattr(o, n, copy.deepcopy(v)),
                     copy.deepcopy(nv))
