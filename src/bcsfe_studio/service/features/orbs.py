# SPDX-License-Identifier: GPL-3.0-or-later
"""Talent orbs (Phase 4, slice 16). Rules from upstream `core/game/catbase/talent_orbs.py`:

* `save.talent_orbs.orbs` maps orb id -> `TalentOrb(id, value)` (value = owned count); stored as
  a byte for game versions < 11.4.0 and as a short otherwise, so Studio caps the count at 127
  resp. 32767 in addition to `max_value_manager.talent_orbs`;
* the orb list/names come from `DataLocal/equipmentlist.json` (grade id, effect id, optional
  target attribute), `equipmentgrade.csv`, `attribute_explonation.tsv` and
  `equipment_explonation.tsv`; the effect text has two `%@` placeholders (grade, target);
* orbs missing from the game data are shown as unknown ("???").

Only the data/rules are used; the interactive `SaveOrbs.edit` is not called.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from bcsfe_studio.service.changes import Composite, SetValue
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class OrbEntry:
    id: int
    grade: str
    target: str
    effect: str
    text: str          # effect sentence with grade/target filled in


@dataclass
class OrbCatalog:
    orbs: list[OrbEntry] = field(default_factory=list)


def load_orb_catalog(save: Any) -> OrbCatalog:
    """Blocking (game data download)."""
    from bcsfe.core.game.catbase.talent_orbs import OrbInfoList
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
        info = OrbInfoList.create(save)
    except Exception:
        log.exception("talent orb data unavailable")
        return OrbCatalog()
    if info is None:
        return OrbCatalog()
    out: list[OrbEntry] = []
    for o in info.orb_info_list:
        target = o.target or ""
        text = o.effect.replace("%@", "\0")
        parts = text.split("\0")
        fills = [o.rank, target]
        text = parts[0]
        for i, p in enumerate(parts[1:]):
            text += (fills[i] if i < 2 else "") + p
        out.append(OrbEntry(o.raw_orb_info.orb_id, o.rank, target, o.effect,
                            " ".join(text.split())))
    return OrbCatalog(out)


class OrbService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    @property
    def orbs(self) -> dict[int, Any]:
        return self.session.save.talent_orbs.orbs

    def counts(self) -> dict[int, int]:
        return {int(k): int(v.value) for k, v in self.orbs.items()}

    def max_count(self) -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        storage = 127 if self.session.save.game_version < 110400 else 32767
        return min(MaxValue.i32(core.core_data.max_value_manager.talent_orbs).max, storage)

    def set_counts(self, ids: list[int], count: int) -> int:
        """Set the owned count of every orb in `ids` as one undo step."""
        from bcsfe import core

        mx = self.max_count()
        if not 0 <= count <= mx:
            raise StudioError("error.value.range", str(count), min=0, max=mx)
        orbs = self.orbs
        cmds = []
        for i in dict.fromkeys(ids):
            cur = orbs[i].value if i in orbs else None
            if cur == count or (cur is None and count == 0):
                continue

            def get(i: int = i) -> int | None:
                return orbs[i].value if i in orbs else None

            def set_(v: int | None, i: int = i) -> None:
                if v is None:
                    orbs.pop(i, None)
                else:
                    orbs[i] = core.TalentOrb(i, v)

            cmds.append(SetValue(f"orbs.{i}", f"orbs.{i}", get, set_, count))
        if cmds:
            self.session.tracker.execute(Composite("orbs.set", cmds))
        return len(cmds)
