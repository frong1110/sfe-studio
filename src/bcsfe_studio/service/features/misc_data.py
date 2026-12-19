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

    # --- unlocked slots (upstream LineUps.edit_unlocked_slots; max i8 capped by slot_names_length)
    def slots(self) -> tuple[int, int]:
        lu = self.save.lineups
        return int(lu.unlocked_slots), self.slots_limit()

    def slots_limit(self) -> int:
        from bcsfe.cli.dialog_creator import MaxValue

        return MaxValue.i8(self.save.lineups.slot_names_length).max

    def set_unlocked_slots(self, value: int) -> int:
        mx = self.slots_limit()
        if value < 0 or value > mx:
            raise StudioError("error.value.range", str(value), min=0, max=mx)
        plan = _Plan()
        plan.set("misc.slots", *_attr(self.save.lineups, "unlocked_slots"), value)
        return self._run("slots", plan)

    # --- gambling events (upstream GamblingEvent.reset_events) ------------------------------------
    def reset_gambling(self) -> int:
        plan = _Plan()
        for ev_name in ("wildcat_slots", "cat_scratcher"):
            ev = getattr(self.save, ev_name)
            for f in ("completed", "values", "start_times"):
                plan.set(f"misc.gambling.{ev_name}.{f}",
                         lambda o=ev, f=f: dict(getattr(o, f)),
                         lambda v, o=ev, f=f: setattr(o, f, dict(v)), {})
        return self._run("gambling", plan)

    # --- medals (upstream Medals.add_medal / remove_medal) ----------------------------------------
    def medals(self) -> set[int]:
        return set(self.save.medals.medal_data_1)

    def set_medals(self, ids: list[int], owned: bool) -> int:
        m = self.save.medals
        d1, d2 = list(m.medal_data_1), dict(m.medal_data_2)
        for i in ids:
            if owned and i not in d1:
                d1.append(i)
                d2[i] = 0
            elif not owned:
                d2.pop(i, None)
                if i in d1:
                    d1.remove(i)
        plan = _Plan()
        plan.set("misc.medals.list", lambda: list(m.medal_data_1),
                 lambda v: setattr(m, "medal_data_1", list(v)), d1)
        plan.set("misc.medals.data", lambda: dict(m.medal_data_2),
                 lambda v: setattr(m, "medal_data_2", dict(v)), d2)
        return self._run("medals_add" if owned else "medals_remove", plan, len(ids))

    # --- enemy guide (upstream Enemy.unlock_enemy_guide / reset_enemy_guide: 1 / 0) -------------
    def enemy_guide(self) -> list[int]:
        return [int(v) for v in self.save.enemy_guide]

    def set_enemy_guide(self, ids: list[int], unlocked: bool) -> int:
        guide = self.save.enemy_guide
        plan = _Plan()
        for i in ids:
            if not 0 <= i < len(guide):
                raise StudioError("error.value.range", str(i), min=0, max=len(guide) - 1)
            plan.set(f"misc.enemy.{i}", *_item(guide, i), 1 if unlocked else 0)
        return self._run("enemy_unlock" if unlocked else "enemy_remove", plan, len(ids))

    # --- user rank rewards (upstream UserRankRewards.edit: flags only, no items are granted) --
    def user_rank(self) -> int:
        return int(self.save.calculate_user_rank())

    def rank_claimed(self) -> list[bool]:
        return [bool(r.claimed) for r in self.save.user_rank_rewards.rewards]

    def set_rank_claimed(self, indices: list[int], claimed: bool) -> int:
        rewards = self.save.user_rank_rewards.rewards
        plan = _Plan()
        for i in indices:
            if not 0 <= i < len(rewards):
                raise StudioError("error.value.range", str(i), min=0, max=len(rewards) - 1)
            plan.set(f"misc.rank.{i}", *_attr(rewards[i], "claimed"), claimed)
        return self._run("rank_claim" if claimed else "rank_unclaim", plan, len(indices))

    def fix_rank_claimed(self, gifts: list[tuple[int, int]]) -> int:
        """gifts = (index, threshold); un-claim every reward above the current rank
        (upstream 'fix_claimed')."""
        rank = self.user_rank()
        rewards = self.save.user_rank_rewards.rewards
        plan = _Plan()
        for idx, thr in gifts:
            if thr > rank and 0 <= idx < len(rewards):
                plan.set(f"misc.rank.{idx}", *_attr(rewards[idx], "claimed"), False)
        return self._run("rank_fix", plan)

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


def load_medal_names(save: Any) -> dict[int, tuple[str, str]]:
    """Blocking. medal id -> (name, requirement); ids with empty rows are skipped."""
    import logging

    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
        rows = core.core_data.get_medal_names(save).medal_names or []
    except Exception:
        logging.getLogger(__name__).exception("medal names unavailable")
        return {}
    return {i: (r[0], r[1] if len(r) > 1 else "") for i, r in enumerate(rows) if len(r) >= 1}


def load_enemy_info(save: Any) -> dict[str, Any]:
    """Blocking. names: per enemy id (None if unavailable); valid: ids in the in-game dictionary."""
    import logging

    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    log = logging.getLogger(__name__)
    out: dict[str, Any] = {"names": None, "valid": None}
    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    try:
        out["names"] = core.core_data.get_enemy_names(save).names
    except Exception:
        log.exception("enemy names unavailable")
    try:
        out["valid"] = core.EnemyDictionary(save).get_valid_enemies()
    except Exception:
        log.exception("enemy dictionary unavailable")
    return out


def load_rank_gifts(save: Any) -> list[tuple[int, int, str]]:
    """Blocking. (reward index, required rank, description) sorted by rank."""
    import logging
    import re

    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    log = logging.getLogger(__name__)
    try:
        ensure_game_data_repo()
        gifts = core.core_data.get_rank_gifts(save).rank_gift or []
        descs = core.core_data.get_rank_gift_descriptions(save)
    except Exception:
        log.exception("rank gifts unavailable")
        return []
    out = []
    for g in gifts:
        text = g.get_name(descs) or ""
        text = re.sub(r"<[^>]*>", "", text.replace("<br>", " ")).strip()
        out.append((g.index, g.threshold, text))
    return sorted(out, key=lambda t: t[1])
