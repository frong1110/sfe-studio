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

    # --- scheme items (upstream SchemeItems.add/remove_scheme_items) ------------------------------
    def scheme_state(self) -> dict[int, str]:
        """scheme id -> 'pending' (to obtain) / 'received'."""
        si = self.save.scheme_items
        out = {int(i): "received" for i in si.received}
        out.update({int(i): "pending" for i in si.to_obtain})
        return out

    def set_scheme(self, ids: list[int], grant: bool) -> int:
        """grant: add to `to_obtain` (removed from `received`); else remove from both lists."""
        si = self.save.scheme_items
        to_obtain, received = list(si.to_obtain), list(si.received)
        for i in ids:
            if grant:
                if i not in to_obtain:
                    to_obtain.append(i)
                if i in received:
                    received.remove(i)
            else:
                to_obtain = [x for x in to_obtain if x != i]
                received = [x for x in received if x != i]
        plan = _Plan()
        plan.set("misc.scheme.to_obtain", *_attr(si, "to_obtain"), to_obtain)
        plan.set("misc.scheme.received", *_attr(si, "received"), received)
        return self._run("scheme_grant" if grant else "scheme_remove", plan, len(ids))

    # --- missions (upstream Missions.edit_missions) -----------------------------------------------
    MISSION_STATES = {"reward": 2, "claimed": 4, "reset": 0}

    def mission_states(self) -> dict[int, int]:
        return {int(k): int(v) for k, v in self.save.missions.clear_states.items()}

    def set_missions(self, ids: list[int], mode: str, progress: dict[int, int]) -> int:
        """mode: 'reward' (state 2, reward waiting), 'claimed' (state 4), 'reset' (state 0,
        requirement 0 when present). `progress` = required count per mission id (game data)."""
        if mode not in self.MISSION_STATES:
            raise StudioError("error.value.range", mode, min=0, max=0)
        m = self.save.missions
        plan = _Plan()
        for i in ids:
            if i not in m.clear_states:
                raise StudioError("error.value.range", str(i), min=0, max=0)
            plan.set(f"misc.mission.{i}.state", *_dict_item(m.clear_states, i),
                     self.MISSION_STATES[mode])
            if mode == "reset":
                if i in m.requirements:
                    plan.set(f"misc.mission.{i}.req", *_dict_item(m.requirements, i), 0)
            elif i in progress:
                plan.set(f"misc.mission.{i}.req", *_dict_item(m.requirements, i), progress[i])
        return self._run("missions", plan, len(ids))

    # --- gold pass (upstream NyankoClub.get_gold_pass / remove_gold_pass) -------------------------
    def gold_pass_id(self) -> int:
        return int(self.save.officer_pass.gold_pass.officer_id)

    def _gold_pass_apply(self, label: str, fn: Callable[[Any, Any], None]) -> int:
        """Run an upstream gold-pass method on copies, then record only the differences."""
        from types import SimpleNamespace

        live = self.save.officer_pass.gold_pass
        club = copy.deepcopy(live)
        logins = copy.deepcopy(self.save.logins)
        fn(club, SimpleNamespace(logins=logins))
        plan = _Plan()
        _diff(plan, "misc.goldpass", live, club)
        real, fake = self.save.logins.get_login(5100), logins.get_login(5100)
        if real is not None and fake is not None:
            plan.set("misc.goldpass.login", *_attr(real, "count"), fake.count)
        return self._run(label, plan)

    def grant_gold_pass(self, officer_id: int | None = None, days: int = 30) -> int:
        if days < 1 or days > 3650:
            raise StudioError("error.value.range", str(days), min=1, max=3650)
        oid = officer_id if officer_id is not None else random.randint(1, 2**16 - 1)
        if oid < 1 or oid > I32_MAX:
            raise StudioError("error.value.range", str(oid), min=1, max=I32_MAX)
        return self._gold_pass_apply("gold_pass", lambda c, s: c.get_gold_pass(oid, days, s))

    def remove_gold_pass(self) -> int:
        return self._gold_pass_apply("gold_pass_remove", lambda c, s: c.remove_gold_pass(s))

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


_MISSING = object()


def _dict_item(d: dict[int, int], key: int):
    def set_(v: Any) -> None:
        if v is _MISSING:
            d.pop(key, None)
        else:
            d[key] = v
    return (lambda: d.get(key, _MISSING)), set_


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
    import re

    def clean(t: str) -> str:            # medal requirement texts contain <br> / markup
        return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", t)).strip()

    return {i: (clean(r[0]), clean(r[1]) if len(r) > 1 else "")
            for i, r in enumerate(rows) if len(r) >= 1}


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


def load_missions(save: Any) -> list[tuple[int, str, int]]:
    """Blocking. (mission id, name, required count) for the save's missions (as upstream)."""
    import logging

    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
        names = core.core_data.get_mission_names(save).names
        conds = core.core_data.get_mission_conditions(save).conditions
    except Exception:
        logging.getLogger(__name__).exception("mission data unavailable")
        return []
    if names is None or conds is None:
        return []
    out = []
    for mid, name in names.items():
        if mid not in save.missions.clear_states:
            continue
        c = conds.get(mid)
        if not c:
            continue
        text = name.split("<br>")[0].replace("%d", str(c.progress_count))
        if "%@" in text and len(c.conditions_value) > 2:
            text = text.replace("%@", str(c.conditions_value[2]))
        out.append((mid, text, c.progress_count))
    return out


def load_scheme_items(save: Any) -> list[tuple[int, str]]:
    """Blocking. (scheme id, description) from `DataLocal/schemeItemData.tsv` + localizable
    `scheme_popup_<id>` (upstream `SchemeItems.edit`). Entries without a popup text are skipped
    (upstream aborts the whole dialog in that case)."""
    import logging
    import re

    from bcsfe import core
    from bcsfe.core.game.catbase.scheme_items import SchemeDataItem
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    log = logging.getLogger(__name__)
    try:
        ensure_game_data_repo()
        item_names = core.core_data.get_gatya_item_names(save)
        loc = save.get_localizable()
        raw = core.core_data.get_game_data_getter(save).download("DataLocal", "schemeItemData.tsv")
        if raw is None:
            return []
        csv = core.CSV(raw, "\t")
        out: list[tuple[int, str]] = []
        for line in csv.lines[1:]:
            vals = [c.to_int() for c in line[:11]]
            if len(vals) < 5:
                continue
            it = SchemeDataItem(*vals)
            name = it.get_name(loc)
            if name is None:
                continue
            if it.is_cat():
                cats = core.Cat.get_names(it.item_id, save)
                text = name.replace("%@", cats[0]) if cats else name
            else:
                iname = item_names.get_name(it.item_id) or f"#{it.item_id}"
                a = name.find("%@")             # upstream: text between the two %@ is dropped
                b = name.find("%@", a + 1) if a >= 0 else -1
                text = (name[:a] + f"{it.number} {iname}" + name[b + 2:]) if b >= 0 else name
            text = re.sub(r"<[^>]*>", " ", text.replace("<br>", " "))
            out.append((it.id, " ".join(text.split())))
        return out
    except Exception:
        log.exception("scheme items unavailable")
        return []
