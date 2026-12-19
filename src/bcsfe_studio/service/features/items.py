# SPDX-License-Identifier: GPL-3.0-or-later
"""Item lists stored as plain int lists on the save (Phase 4, slice 1).

Rules from upstream `cli/edits/basic_items.py` (edit_catamins / edit_catseyes /
edit_treasure_chests / edit_catfruit), read from source:

* names come from the game data (`Gatyaitembuy.csv` by category + `GatyaItemNames`);
  unknown names fall back to "#<index>" (upstream: "unknown_*_name");
* per-entry max is `max_value_manager.<name>` as i32 (honours DISABLE_MAXES);
* catfruit: max is `catfruit_old` for game versions < 110400 and **cumulative** (the sum of all
  fruit may not exceed it), otherwise `catfruit_new` per entry;
* treasure chests: names are limited to the number of chests in the save.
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


SPECS: tuple[ItemListSpec, ...] = (
    ItemListSpec("catamins", "catamins", "catamins", 6),
    ItemListSpec("catseyes", "catseyes", "catseyes", 5),
    ItemListSpec("treasure_chests", "treasure_chests", "treasure_chests", 12),
    ItemListSpec("catfruit", "catfruit", "catfruit_new", None),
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
        return MaxValue.i32(getattr(mvm, BY_KEY[key].max_name)).max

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
