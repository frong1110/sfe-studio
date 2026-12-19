# SPDX-License-Identifier: GPL-3.0-or-later
"""Special skills ("Cat Base" upgrades; Phase 4, slice 14).

Rules from upstream (`core/game/catbase/special_skill.py`, read from source):

* `save.special_skills.skills` holds 11 entries; index 1 is a *hidden* mirror of the cat cannon
  power skill (valid skill 0). "Valid" skills are the list without index 1;
* each skill has an `Upgrade(plus, base)` stored as u16; the displayed base level is `base + 1`;
* maxima come from `DataLocal/AbilityData.csv` (`max_base_level - 1` for the stored base,
  `max_plus_level` for plus). Names: Gatyaitembuy category 2 + `GatyaItemNames`;
* setting valid skill 0 mirrors the upgrade to the hidden skill 1;
* after editing skills upstream sets `rank_up_sale_value = 0x7FFFFFFF` (done here too).

Studio edits the fields directly (no random ranges: upstream's `Upgrade` ranges are unused here)
and refuses to edit when AbilityData is unavailable (no maxima -> no safe limit).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _attr, _Plan
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)

RANK_UP_SALE_MAX = 0x7FFFFFFF


@dataclass
class SkillCatalog:
    names: list[str] = field(default_factory=list)
    max_base: list[int] = field(default_factory=list)    # displayed max base level (1-based)
    max_plus: list[int] = field(default_factory=list)


def load_skill_catalog(save: Any) -> SkillCatalog:
    """Blocking (game data download)."""
    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
        items = core.core_data.get_gatya_item_buy(save).get_by_category(2) or []
        gn = core.core_data.get_gatya_item_names(save)
        names = [gn.get_name(i.id) or f"#{n}" for n, i in enumerate(items)]
        data = core.core_data.get_ability_data(save).ability_data or []
    except Exception:
        log.exception("special skill data unavailable")
        return SkillCatalog()
    n = min(len(names), len(data))
    return SkillCatalog(names[:n], [d.max_base_level for d in data[:n]],
                        [d.max_plus_level for d in data[:n]])


class SkillService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    @property
    def _all(self) -> list[Any]:
        return self.session.save.special_skills.skills

    def valid(self) -> list[Any]:
        return [s for i, s in enumerate(self._all) if i != 1]

    def levels(self) -> list[tuple[int, int]]:
        """(displayed base level, plus level) per valid skill."""
        return [(s.upgrade.base + 1, s.upgrade.plus) for s in self.valid()]

    def set_levels(self, catalog: SkillCatalog, changes: dict[int, tuple[int, int]]) -> int:
        """changes: valid skill id -> (displayed base level >= 1, plus >= 0). One undo step."""
        valid = self.valid()
        plan = _Plan()
        for vid, (base, plus) in changes.items():
            if not 0 <= vid < min(len(valid), len(catalog.names)):
                raise StudioError("error.value.range", str(vid), min=0,
                                  max=min(len(valid), len(catalog.names)) - 1)
            if not 1 <= base <= max(catalog.max_base[vid], 1):
                raise StudioError("error.value.range", str(base), min=1,
                                  max=max(catalog.max_base[vid], 1))
            if not 0 <= plus <= catalog.max_plus[vid]:
                raise StudioError("error.value.range", str(plus), min=0,
                                  max=catalog.max_plus[vid])
            targets = [valid[vid]] + ([self._all[1]] if vid == 0 and len(self._all) > 1 else [])
            for t, sk in enumerate(targets):
                plan.set(f"skills.{vid}.{t}.base", *_attr(sk.upgrade, "base"), base - 1)
                plan.set(f"skills.{vid}.{t}.plus", *_attr(sk.upgrade, "plus"), plus)
        cmds = plan.commands()
        if not cmds:
            return 0
        sale = _Plan()
        sale.set("skills.rank_up_sale", *_attr(self.session.save, "rank_up_sale_value"),
                 RANK_UP_SALE_MAX)
        cmds += sale.commands()
        self.session.tracker.execute(Composite("skills.edit", cmds))
        return len(changes)
