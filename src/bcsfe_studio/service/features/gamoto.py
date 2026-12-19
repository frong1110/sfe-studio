# SPDX-License-Identifier: GPL-3.0-or-later
"""Gamatoto expedition / Ototo base / Cat Shrine editing (Phase 4, slice 6).

Rules from upstream (read from source): `cli/edits/basic_items.py:346,350` (engineers,
base materials), `core/game/gamoto/gamatoto.py` (XP <-> level via GamatotoExpedition.csv),
`ototo.py` (cannons: development 0..3, part levels), `cat_shrine.py` (jinja_level.csv boundaries).

* engineers max = CastleCustomLimit.csv first cell (5 when the file is missing); i32 otherwise;
* base materials: one int per entry of Gatyaitembuy category 7, max `base_materials` (i32);
* Gamatoto level -> XP uses upstream `get_xp_from_level` unchanged (XP needed to *reach* the
  level; level 1 -> 0). Level/XP tables are read once into a `GamotoCatalog`;
* cannon part 0 ("effect") is stored as level-1 (display = stored + 1); parts 1, 2 are raw.
  Editing levels raises development to at least 3 (as upstream); development of cannon 0 is
  not editable. Per-part maxima come from CastleRecipeUnlock;
* cat shrine: level -> XP via jinja_level.csv cumulative boundaries; after a level/XP edit
  upstream sets `dialogs = level - 1` (done here too).

Not ported yet (listed in FEATURE_MATRIX): Gamatoto helpers by rarity.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _attr, _item, _Plan
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)

I32_MAX = 2**31 - 1


@dataclass
class GamotoCatalog:
    """Game-data derived tables. Every field may be empty/None when data is unavailable."""
    engineers_max: int = 5
    material_names: list[str] = field(default_factory=list)
    gamatoto_xp_needed: list[int] = field(default_factory=list)   # index = level-1
    gamatoto_max_level: int | None = None
    shrine_boundaries: list[int] | None = None
    cannon_names: dict[int, str] = field(default_factory=dict)
    cannon_part_names: dict[int, list[str]] = field(default_factory=dict)
    cannon_max: dict[tuple[int, int], int] = field(default_factory=dict)   # (cannon, part)
    part_max: dict[int, int] = field(default_factory=dict)


def load_gamoto_catalog(save: Any) -> GamotoCatalog:
    """Blocking (game data download)."""
    from bcsfe import core
    from bcsfe.core.game.gamoto.cat_shrine import CatShrineLevels
    from bcsfe.core.game.gamoto.gamatoto import GamatotoLevels
    from bcsfe.core.game.gamoto.ototo import CannonDescriptions, CastleRecipeUnlock, Ototo
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    cat = GamotoCatalog()
    try:
        cat.engineers_max = int(Ototo.get_max_engineers(save))
    except Exception:
        log.exception("engineer limit unavailable")
    try:
        items = core.core_data.get_gatya_item_buy(save).get_by_category(7) or []
        gn = core.core_data.get_gatya_item_names(save)
        cat.material_names = [str(gn.get_name(i.id) or f"#{i.id}") for i in items]
    except Exception:
        log.exception("material names unavailable")
    try:
        lv = GamatotoLevels(save)
        if lv.levels:
            cat.gamatoto_xp_needed = [x.xp_needed for x in lv.levels]
            cat.gamatoto_max_level = lv.get_max_level()
    except Exception:
        log.exception("gamatoto levels unavailable")
    try:
        cat.shrine_boundaries = CatShrineLevels(save).boundaries
    except Exception:
        log.exception("shrine levels unavailable")
    try:
        descs = CannonDescriptions(save).cannon_descriptions or []
        rec = CastleRecipeUnlock(save)
        for d in descs:
            cat.cannon_names[d.cannon_id] = str(d.get_cannon_name())
            cat.cannon_part_names[d.cannon_id] = [str(n) for n in d.get_part_names()]
            for p in range(3):
                m = rec.get_max_level(d.cannon_id, p)
                if m is not None:
                    cat.cannon_max[(d.cannon_id, p)] = int(m)
        for p in range(3):
            m = rec.get_max_part_level(p)
            if m is not None:
                cat.part_max[p] = int(m)
    except Exception:
        log.exception("cannon data unavailable")
    return cat


class GamotoService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    # --- helpers -------------------------------------------------------------------------
    @property
    def save(self) -> Any:
        return self.session.save

    @staticmethod
    def _i32(name: str | None = None) -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        v = getattr(core.core_data.max_value_manager, name) if name else None
        return MaxValue.i32(v).max

    def _run(self, label: str, plan: _Plan, n: int = 0) -> int:
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite(tr(f"gamoto.op.{label}", n=n), cmds))
        return len(cmds)

    @staticmethod
    def _range(v: int, lo: int, hi: int) -> int:
        if v < lo or v > hi:
            raise StudioError("error.value.range", str(v), min=lo, max=hi)
        return v

    # --- engineers ------------------------------------------------------------------------
    def engineers(self) -> int:
        return int(self.save.ototo.engineers)

    def engineers_limit(self, cat: GamotoCatalog) -> int:
        from bcsfe.cli.dialog_creator import MaxValue

        return MaxValue.i32(cat.engineers_max).max

    def set_engineers(self, value: int, cat: GamotoCatalog) -> int:
        self._range(value, 0, self.engineers_limit(cat))
        plan = _Plan()
        plan.set("gamoto.engineers", *_attr(self.save.ototo, "engineers"), value)
        return self._run("engineers", plan)

    # --- base materials -------------------------------------------------------------------
    def materials(self) -> list[int]:
        return [int(m.amount) for m in self.save.ototo.base_materials.materials]

    def set_materials(self, values: dict[int, int]) -> int:
        mx = self._i32("base_materials")
        mats = self.save.ototo.base_materials.materials
        plan = _Plan()
        for i, v in values.items():
            if not 0 <= i < len(mats):
                raise StudioError("error.value.range", str(i), min=0, max=len(mats) - 1)
            self._range(v, 0, mx)
            plan.set(f"gamoto.material.{i}", *_attr(mats[i], "amount"), v)
        return self._run("materials", plan, len(values))

    # --- gamatoto ---------------------------------------------------------------------------
    def gamatoto_xp(self) -> int:
        return int(self.save.gamatoto.xp)

    @staticmethod
    def gamatoto_level(xp: int, cat: GamotoCatalog) -> int | None:
        """upstream GamatotoLevels.get_level_from_xp"""
        need, mx = cat.gamatoto_xp_needed, cat.gamatoto_max_level
        if not need or mx is None:
            return None
        for i, n in enumerate(need):
            if i + 1 >= mx:
                break
            if n == -1:
                continue
            if xp < n:
                return i + 1
        return len(need) if mx >= len(need) else mx

    @staticmethod
    def gamatoto_xp_for_level(level: int, cat: GamotoCatalog) -> int | None:
        """upstream GamatotoLevels.get_xp_from_level"""
        if not cat.gamatoto_xp_needed:
            return None
        lv = level - 1
        return 0 if lv < 1 else cat.gamatoto_xp_needed[lv - 1]

    def set_gamatoto_xp(self, xp: int) -> int:
        self._range(xp, 0, I32_MAX)
        plan = _Plan()
        plan.set("gamoto.gamatoto.xp", *_attr(self.save.gamatoto, "xp"), xp)
        return self._run("gamatoto_xp", plan)

    def set_gamatoto_level(self, level: int, cat: GamotoCatalog) -> int:
        mx = cat.gamatoto_max_level
        if mx is None or not cat.gamatoto_xp_needed:
            raise StudioError("gamoto.error.no_data")
        self._range(level, 1, min(mx, len(cat.gamatoto_xp_needed)))
        xp = self.gamatoto_xp_for_level(level, cat)
        assert xp is not None
        return self.set_gamatoto_xp(xp)

    # --- cat shrine --------------------------------------------------------------------------
    def shrine_xp(self) -> int:
        return int(self.save.cat_shrine.xp_offering)

    @staticmethod
    def shrine_level(xp: int, cat: GamotoCatalog) -> int | None:
        b = cat.shrine_boundaries
        if not b:
            return None
        for i, bound in enumerate(b):
            if xp < bound:
                return i + 1
        return len(b)

    @staticmethod
    def shrine_xp_for_level(level: int, cat: GamotoCatalog) -> int | None:
        b = cat.shrine_boundaries
        if not b:
            return None
        if level < 1:
            return 0
        return max(b) if level > len(b) else (0 if level == 1 else b[level - 2])

    def _set_shrine_xp(self, xp: int, cat: GamotoCatalog) -> int:
        shrine = self.save.cat_shrine
        plan = _Plan()
        plan.set("gamoto.shrine.xp", *_attr(shrine, "xp_offering"), xp)
        lv = self.shrine_level(xp, cat)
        if lv is not None:
            plan.set("gamoto.shrine.dialogs", *_attr(shrine, "dialogs"), lv - 1)
        return self._run("shrine", plan)

    def set_shrine_xp(self, xp: int, cat: GamotoCatalog) -> int:
        b = cat.shrine_boundaries
        if not b:
            raise StudioError("gamoto.error.no_data")
        return self._set_shrine_xp(self._range(xp, 0, max(b)), cat)

    def set_shrine_level(self, level: int, cat: GamotoCatalog) -> int:
        b = cat.shrine_boundaries
        if not b:
            raise StudioError("gamoto.error.no_data")
        self._range(level, 1, len(b))
        xp = self.shrine_xp_for_level(level, cat)
        assert xp is not None
        return self._set_shrine_xp(xp, cat)

    def shrine_visible(self) -> bool:
        return not self.save.cat_shrine.shrine_gone

    def set_shrine_visible(self, visible: bool) -> int:
        shrine = self.save.cat_shrine
        plan = _Plan()
        plan.set("gamoto.shrine.gone", *_attr(shrine, "shrine_gone"), not visible)
        if visible:                                  # upstream CatShrine.appear()
            plan.set("gamoto.shrine.stamp1", *_attr(shrine, "stamp_1"), 0.0)
            plan.set("gamoto.shrine.stamp2", *_attr(shrine, "stamp_2"), 0.0)
        return self._run("shrine_visible", plan)

    # --- cannons ------------------------------------------------------------------------------
    def cannons(self) -> dict[int, tuple[int, list[int]]]:
        """id -> (development, display levels) (part 0 shown as stored + 1)."""
        c = self.save.ototo.cannons
        if c is None:
            return {}
        return {i: (cn.development, [lv + 1 if p == 0 else lv for p, lv in enumerate(cn.levels)])
                for i, cn in c.cannons.items()}

    def set_cannon(self, cannon_id: int, cat: GamotoCatalog, development: int | None = None,
                   levels: list[int] | None = None) -> int:
        c = self.save.ototo.cannons
        if c is None or cannon_id not in c.cannons:
            raise StudioError("gamoto.error.no_cannon", str(cannon_id), id=cannon_id)
        cn = c.cannons[cannon_id]
        plan = _Plan()
        dev = cn.development
        if development is not None:
            if cannon_id == 0:
                raise StudioError("gamoto.error.cannon0_dev")
            dev = self._range(development, 0, 3)
        if levels is not None:
            if len(levels) > len(cn.levels):
                raise StudioError("error.value.range", str(len(levels)), min=0, max=len(cn.levels))
            dev = max(dev, 3)
            for p, v in enumerate(levels):
                mx = cat.cannon_max.get((cannon_id, p))
                if mx is None:
                    raise StudioError("gamoto.error.no_data")
                self._range(v, 1 if p == 0 else 0, mx)
                plan.set(f"gamoto.cannon.{cannon_id}.level.{p}", *_item(cn.levels, p),
                         v - 1 if p == 0 else v)
        plan.set(f"gamoto.cannon.{cannon_id}.development", *_attr(cn, "development"), dev)
        return self._run("cannon", plan, 1)

