# SPDX-License-Identifier: GPL-3.0-or-later
"""Item lists stored as plain int lists on the save (Phase 4, slice 1).

Rules from upstream `cli/edits/basic_items.py` (edit_catamins / edit_catseyes /
edit_treasure_chests / edit_catfruit), read from source:

* names come from the game data (`Gatyaitembuy.csv` by category + `GatyaItemNames`);
  unknown names fall back to "#<index>" (upstream: "unknown_*_name");
* per-entry max is `max_value_manager.<name>` as i32 (honours DISABLE_MAXES);
* catfruit: max is `catfruit_old` for game versions < 110400 and **cumulative** (the sum of all
  fruit may not exceed it), otherwise `catfruit_new` per entry;
* treasure chests: names are limited to the number of chests in the save;
* labyrinth medals (Gatyaitembuy category 11): stored as i16 on disk, so Studio also caps
  the value at 32767 (upstream allows i32 when DISABLE_MAXES is set, which would overflow).

Battle items (`BattleItemService`, upstream `core/game/battle/battle_items.py`): 6 amounts
(max `battle_items`, i32), names from Gatyaitembuy category 3, "endless" timers via
`EndlessItem.set_duration_mins(minutes, 0)` (minutes or infinity), and
`golden_cpu_count = 0` (`reset_golden_cat_cpus`).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from bcsfe_studio.service.changes import SetValue
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ItemListSpec:
    key: str                 # i18n `items.<key>`
    attr: str                # SaveFile attribute (list[int])
    max_name: str            # attribute on core_data.max_value_manager
    category: int | None     # Gatyaitembuy category, None -> special names (catfruit)
    hard_max: int = 2**31 - 1   # storage limit (labyrinth medals are stored as i16)


SPECS: tuple[ItemListSpec, ...] = (
    ItemListSpec("catamins", "catamins", "catamins", 6),
    ItemListSpec("catseyes", "catseyes", "catseyes", 5),
    ItemListSpec("treasure_chests", "treasure_chests", "treasure_chests", 12),
    ItemListSpec("catfruit", "catfruit", "catfruit_new", None),
    ItemListSpec("labyrinth_medals", "labyrinth_medals", "labyrinth_medals", 11, 2**15 - 1),
)
BY_KEY = {s.key: s for s in SPECS}


def load_names(save: Any) -> dict[str, list[str]]:
    """Blocking (game data download): names per list, same length as the save's list.
    Missing data -> "#<index>" for every entry."""
    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    out: dict[str, list[str | None]] = {}
    for spec in SPECS:
        values = getattr(save, spec.attr)
        names: list[str | None] = []
        try:
            if spec.category is None:
                names = list(core.Matatabi(save).get_names() or [])
            else:
                items = core.core_data.get_gatya_item_buy(save).get_by_category(spec.category)
                gn = core.core_data.get_gatya_item_names(save)
                names = [gn.get_name(i.id) for i in items or []]
        except Exception:
            log.exception("item names unavailable: %s", spec.key)
        names = (names + [None] * len(values))[: len(values)]
        out[spec.key] = [n or f"#{i}" for i, n in enumerate(names)]
    return {k: [str(n) for n in v] for k, v in out.items()}


class ItemListService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    def specs(self) -> tuple[ItemListSpec, ...]:
        return SPECS

    def values(self, key: str) -> list[int]:
        return list(getattr(self.session.save, BY_KEY[key].attr))

    def _cumulative(self, key: str) -> bool:
        return key == "catfruit" and self.session.save.game_version < 110400

    def max_for(self, key: str, index: int) -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import CumulativeMax, MaxValue

        mvm = core.core_data.max_value_manager
        if self._cumulative(key):
            cur = self.values(key)
            return CumulativeMax.new(MaxValue.i32(mvm.catfruit_old)).get(cur, index).max
        spec = BY_KEY[key]
        return min(MaxValue.i32(getattr(mvm, spec.max_name)).max, spec.hard_max)

    def validate(self, key: str, index: int, value: Any) -> int:
        try:
            v = int(str(value).strip())
        except ValueError as e:
            raise StudioError("error.value.not_int", str(value)) from e
        mx = self.max_for(key, index)
        if v < 0 or v > mx:
            raise StudioError("error.value.range", str(v), min=0, max=mx)
        return v

    def command(self, key: str, index: int, value: int) -> SetValue:
        lst = getattr(self.session.save, BY_KEY[key].attr)

        def set_(v: int) -> None:
            lst[index] = v

        return SetValue(f"items.{key}.{index}", f"items.{key}.{index}",
                        lambda: lst[index], set_, self.validate(key, index, value))

    def set(self, key: str, index: int, value: Any) -> int | None:
        """Returns the new value or None if unchanged."""
        lst = getattr(self.session.save, BY_KEY[key].attr)
        cmd = self.command(key, index, value)
        if lst[index] == cmd.new:
            return None
        self.session.tracker.execute(cmd)
        return cmd.new

    def set_all(self, key: str, fn: Callable[[int], int]) -> int:
        """Apply fn(index) -> value to every entry as one undo step (e.g. max / zero)."""
        from bcsfe_studio.service.changes import Composite

        cmds: list[SetValue] = []
        lst = getattr(self.session.save, BY_KEY[key].attr)
        planned = list(lst)
        for i in range(len(lst)):
            # cumulative lists: validate against the plan so far, not the untouched state
            if self._cumulative(key):
                mx = self.max_for_planned(key, i, planned)
                v = min(max(fn(i), 0), mx)
            else:
                v = min(max(fn(i), 0), self.max_for(key, i))
            planned[i] = v
            if lst[i] != v:
                cmds.append(self._raw(key, i, v))
        if cmds:
            self.session.tracker.execute(Composite(f"items.{key}", cmds))
        return len(cmds)

    def max_for_planned(self, key: str, index: int, planned: list[int]) -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import CumulativeMax, MaxValue

        mvm = core.core_data.max_value_manager
        return CumulativeMax.new(MaxValue.i32(mvm.catfruit_old)).get(planned, index).max

    def _raw(self, key: str, index: int, v: int) -> SetValue:
        lst = getattr(self.session.save, BY_KEY[key].attr)

        def set_(x: int) -> None:
            lst[index] = x

        return SetValue(f"items.{key}.{index}", f"items.{key}.{index}",
                        lambda: lst[index], set_, v)


BATTLE_ITEM_COUNT = 6


def load_battle_names(save: Any) -> list[str]:
    """Blocking. Names of the 6 battle items; "#<i>" when unavailable."""
    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    names: list[str | None] = []
    try:
        ensure_game_data_repo()
        items = core.core_data.get_gatya_item_buy(save).get_by_category(3)
        gn = core.core_data.get_gatya_item_names(save)
        names = [gn.get_name(i.id) for i in items or []]
    except Exception:
        log.exception("battle item names unavailable")
    names = (names + [None] * BATTLE_ITEM_COUNT)[:BATTLE_ITEM_COUNT]
    return [n or f"#{i}" for i, n in enumerate(names)]


class BattleItemService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    @property
    def items(self) -> list[Any]:
        return self.session.save.battle_items.items

    def count(self) -> int:
        return len(self.items)

    def amounts(self) -> list[int]:
        return [i.amount for i in self.items]

    def max_amount(self) -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        return MaxValue.i32(core.core_data.max_value_manager.battle_items).max

    def _validate(self, value: Any) -> int:
        try:
            v = int(str(value).strip())
        except ValueError as e:
            raise StudioError("error.value.not_int", str(value)) from e
        mx = self.max_amount()
        if v < 0 or v > mx:
            raise StudioError("error.value.range", str(v), min=0, max=mx)
        return v

    def set_amounts(self, values: list[Any]) -> int:
        """Set several amounts as one undo step; returns the number of changed entries."""
        from bcsfe_studio.service.changes import Composite
        from bcsfe_studio.service.features.cats import _attr, _Plan

        plan = _Plan()
        for i, raw in enumerate(values[: self.count()]):
            g, s = _attr(self.items[i], "amount")
            plan.set(f"items.battle.{i}", g, s, self._validate(raw))
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite("items.battle", cmds))
        return len(cmds)

    def set_amount(self, index: int, value: Any) -> int:
        vals: list[Any] = self.amounts()
        vals[index] = value
        return self.set_amounts(vals)

    # --- endless timers -------------------------------------------------------------------
    def endless_text(self, index: int) -> str:
        it = self.items[index].endless_item
        if not it.active:
            return ""
        return str(it.get_endless_duration_formatted())

    def set_endless(self, indexes: list[int], minutes: float | None) -> int:
        """Activate endless mode for the given items: `minutes=None` means infinite.
        Mirrors upstream `set_duration_mins(mins, 0)` (start = now, amount = 0), applied to a
        deep copy and re-applied as tracked field edits."""
        import copy
        import math

        from bcsfe_studio.service.changes import Composite
        from bcsfe_studio.service.features.cats import _attr, _Plan

        if minutes is not None and (math.isnan(minutes) or minutes < 0):
            raise StudioError("error.value.range", str(minutes), min=0, max="inf")
        mins = math.inf if minutes is None else float(minutes)
        plan = _Plan()
        for i in indexes:
            live = self.items[i].endless_item
            new = copy.deepcopy(live)
            new.set_duration_mins(mins, 0)
            for name in ("active", "unknown", "amount", "start", "end"):
                g, s = _attr(live, name)
                plan.set(f"items.endless.{i}.{name}", g, s, getattr(new, name))
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite("items.endless", cmds))
        return len(indexes)

    def clear_endless(self, indexes: list[int]) -> int:
        from bcsfe_studio.service.changes import Composite
        from bcsfe_studio.service.features.cats import _attr, _Plan

        plan = _Plan()
        for i in indexes:
            live = self.items[i].endless_item
            for name, val in (("active", False), ("unknown", False), ("amount", 0),
                              ("start", 0.0), ("end", 0.0)):
                g, s = _attr(live, name)
                plan.set(f"items.endless.{i}.{name}", g, s, val)
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite("items.endless_clear", cmds))
        return len(cmds)

    # --- golden cat cpus ------------------------------------------------------------------
    def reset_golden_cpus(self) -> bool:
        from bcsfe_studio.service.features.cats import _attr, _Plan

        plan = _Plan()
        g, s = _attr(self.session.save, "golden_cpu_count")
        plan.set("items.golden_cpu_count", g, s, 0)
        cmds = plan.commands()
        for c in cmds:
            self.session.tracker.execute(c)
        return bool(cmds)
