# SPDX-License-Identifier: GPL-3.0-or-later
"""Generic map/star/stage editing for every "chapters" family of the save (Phase 4, slice 3).

Families (letter code / base index from upstream `core/game/map/*.py` call sites):
SoL N/0, events S/1000, collab C/2000 (all `EventChapters`, `type` 0/1/2), gauntlets A/24000,
collab gauntlets CA/27000, behemoth culling Q/31000, "H" stages H/25000, legend quest D/16000,
towers V/7000, uncanny NA/13000, catamin stages B/14000, zero legends ND/34000, catclaw
championships G/37000 (no "R" prefix on the stage-name file).

Rules are upstream's own non-interactive data methods (`clear_stage`, `unclear_stage`,
`unclear_rest`) driven the way `cli/edits/map.py` drives them. Because those methods touch
several fields (clear counts, clear_progress, unlock states of the next star/map), each
operation is run on the live object between two snapshots of every int/bool leaf under its
root; the live object is then restored and the differences are re-applied as tracked
`SetValue`s, so undo/redo and net-change detection stay exact.

Deviation (documented): upstream's module-level `clear_stage` drops `ensure_cleared_only` for
`EventChapters`, which makes "clear up to star N" overwrite existing event clear counts with 1.
Studio passes it through, so existing counts are preserved.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.changes import Composite, SetValue
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class MapGroup:
    key: str                    # i18n `map.group.<key>`
    attr: str                   # SaveFile attribute path ("tower.chapters")
    letter: str                 # MapNames code
    base_index: int
    event_type: int | None = None   # EventChapters only
    no_r_prefix: bool = False


GROUPS: tuple[MapGroup, ...] = (
    MapGroup("sol", "event_stages", "N", 0, 0),
    MapGroup("event", "event_stages", "S", 1000, 1),
    MapGroup("collab", "event_stages", "C", 2000, 2),
    MapGroup("gauntlet", "gauntlets", "A", 24000),
    MapGroup("collab_gauntlet", "collab_gauntlets", "CA", 27000),
    MapGroup("behemoth", "behemoth_culling", "Q", 31000),
    MapGroup("hard", "enigma_clears", "H", 25000),
    MapGroup("legend_quest", "legend_quest", "D", 16000),
    MapGroup("tower", "tower.chapters", "V", 7000),
    MapGroup("uncanny", "uncanny.chapters", "NA", 13000),
    MapGroup("catamin", "catamin_stages.chapters", "B", 14000),
    MapGroup("zero_legends", "zero_legends", "ND", 34000),
    MapGroup("catclaw", "dojo_chapters", "G", 37000, None, True),
)
BY_KEY = {g.key: g for g in GROUPS}


# --- snapshot / diff -------------------------------------------------------------------
_MISSING = object()
_SKIP_ATTRS = {"save_file", "save"}


def _walk(obj: Any, path: tuple, out: dict[tuple, Any], seen: set[int]) -> None:
    if isinstance(obj, (bool, int)):
        out[path] = obj
        return
    if obj is None or isinstance(obj, (str, bytes, float)):
        return
    oid = id(obj)
    if oid in seen:
        return
    seen.add(oid)
    if isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk(v, (*path, ("i", i)), out, seen)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, (int, str)):
                _walk(v, (*path, ("k", k)), out, seen)
    elif hasattr(obj, "__dict__"):
        for k, v in vars(obj).items():
            if k not in _SKIP_ATTRS:
                _walk(v, (*path, ("a", k)), out, seen)


def snapshot(root: Any) -> dict[tuple, Any]:
    out: dict[tuple, Any] = {}
    _walk(root, (), out, set())
    return out


def _parent(root: Any, path: tuple) -> tuple[Any, tuple[str, Any]]:
    cur = root
    for kind, key in path[:-1]:
        cur = getattr(cur, key) if kind == "a" else cur[key]
    return cur, path[-1]


def _get(root: Any, path: tuple) -> Any:
    try:
        parent, (kind, key) = _parent(root, path)
        return getattr(parent, key) if kind == "a" else parent[key]
    except (KeyError, IndexError, AttributeError):
        return _MISSING


def _set(root: Any, path: tuple, value: Any) -> None:
    parent, (kind, key) = _parent(root, path)
    if kind == "a":
        setattr(parent, key, value)
    elif value is _MISSING:
        parent.pop(key, None)
    else:
        parent[key] = value


def _path_key(group: str, path: tuple) -> str:
    return "map." + group + "." + ".".join(str(k) for _, k in path)


# --- game data (blocking) -------------------------------------------------------------------
@dataclass
class MapCatalog:
    names: dict[int, str | None] = field(default_factory=dict)       # map id -> name
    stage_names: dict[int, list[str]] = field(default_factory=dict)  # map id -> stage names
    crowns: dict[int, int] = field(default_factory=dict)             # map id -> max stars


def load_map_catalog(save: Any, group: MapGroup) -> MapCatalog:
    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    cat = MapCatalog()
    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    try:
        mn = core.MapNames(save, group.letter, base_index=group.base_index,
                           no_r_prefix=group.no_r_prefix)
        cat.names = dict(mn.map_names or {})
        for mid, names in (mn.stage_names or {}).items():
            cat.stage_names[mid] = [n for n in names if n and n != "＠"]
    except Exception:
        log.exception("map names unavailable: %s", group.key)
    try:
        opt = core.MapOption.from_save(save)
        if opt is not None:
            for mid in cat.names:
                line = opt.get_map(group.base_index + mid)
                if line is not None:
                    cat.crowns[mid] = line.crown_count
    except Exception:
        log.exception("map option unavailable")
    return cat


# --- service ------------------------------------------------------------------------------------
class MapService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    # --- structure access ---------------------------------------------------------------------
    def _holder(self, g: MapGroup) -> Any:
        obj = self.session.save
        for part in g.attr.split("."):
            obj = getattr(obj, part)
        return obj

    def _root(self, g: MapGroup) -> Any:
        h = self._holder(g)
        return h.chapters[g.event_type] if g.event_type is not None else h

    def _maps(self, g: MapGroup) -> list[Any]:
        r = self._root(g)
        return r.chapters

    def total_maps(self, g: MapGroup) -> int:
        try:
            return len(self._maps(g))
        except IndexError:
            return 0

    def total_stars(self, g: MapGroup, m: int) -> int:
        return len(self._maps(g)[m].chapters)

    def total_stages(self, g: MapGroup, m: int, star: int) -> int:
        return len(self._maps(g)[m].chapters[star].stages)

    def counts(self, g: MapGroup, m: int, star: int) -> list[int]:
        out = []
        for s in self._maps(g)[m].chapters[star].stages:
            out.append(int(s.clear_amount if hasattr(s, "clear_amount") else s.clear_times))
        return out

    def progress(self, g: MapGroup, m: int, star: int) -> int:
        return int(self._maps(g)[m].chapters[star].clear_progress)

    @staticmethod
    def max_clear_count() -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        return MaxValue.i16(core.core_data.max_value_manager.stage_clear_count).max

    # --- upstream drivers ---------------------------------------------------------------------------
    def _clear(self, g: MapGroup, m: int, star: int, stage: int, amount: int = 1,
               overwrite: bool = False, ensure: bool = False) -> None:
        h = self._holder(g)
        if g.event_type is not None:
            h.clear_stage(g.event_type, m, star, stage, amount, overwrite, ensure)
        else:
            h.clear_stage(m, star, stage, amount, overwrite, ensure_cleared_only=ensure)

    def _unclear_rest(self, g: MapGroup, stages: list[int], stars: int, m: int) -> None:
        h = self._holder(g)
        if g.event_type is not None:
            h.unclear_rest(stages, stars, m, g.event_type)
        else:
            h.unclear_rest(stages, stars, m)

    def _mutate(self, g: MapGroup, label: str, fn: Callable[[], None], n: int = 1) -> int:
        root = self._root(g)
        before = snapshot(root)
        fn()
        after = snapshot(root)
        changed = {p for p in before.keys() | after.keys()
                   if before.get(p, _MISSING) != after.get(p, _MISSING)}
        for p in changed:                    # restore; tracker re-applies as commands
            _set(root, p, before.get(p, _MISSING))
        cmds = [SetValue(_path_key(g.key, p), _path_key(g.key, p),
                         lambda p=p: _get(root, p), lambda v, p=p: _set(root, p, v),
                         after.get(p, _MISSING)) for p in sorted(changed, key=str)]
        if cmds:
            self.session.tracker.execute(Composite(tr(f"map.op.{label}", n=n), cmds))
        return len(cmds)

    def _check_count(self, v: int) -> int:
        if v < 0 or v > self.max_clear_count():
            raise StudioError("error.value.range", str(v), min=0, max=self.max_clear_count())
        return v

    # --- operations -------------------------------------------------------------------------------
    def set_stage_count(self, g: MapGroup, m: int, star: int, stage: int, amount: int) -> int:
        amount = self._check_count(amount)
        h = self._holder(g)

        def run() -> None:
            if amount > 0:
                self._clear(g, m, star, stage, amount)
            elif g.event_type is not None:
                h.unclear_stage(g.event_type, m, star, stage)
            else:
                h.unclear_stage(m, star, stage)

        return self._mutate(g, "stage", run)

    def set_star_counts(self, g: MapGroup, m: int, star: int, amount: int) -> int:
        """Every stage of one star set to `amount` (upstream clear_whole_chapter)."""
        amount = self._check_count(amount)

        def run() -> None:
            for s in range(self.total_stages(g, m, star)):
                self._clear(g, m, star, s, amount) if amount else None

        return self._mutate(g, "counts", run)

    def clear_stars(self, g: MapGroup, maps: Sequence[int], stars: int) -> int:
        """upstream clear_whole_chapter_unclear: stars [0, stars) fully cleared, later
        stars un-cleared (stars=0 un-clears the whole map). Like upstream, the last cleared star
        is reset to count 1 (unclear_rest starts at star `stars-1`); earlier stars keep counts."""
        def run() -> None:
            for m in maps:
                self._unclear_rest(g, [0], max(stars - 1, 0), m)
                for star in range(min(stars, self.total_stars(g, m))):
                    for s in range(self.total_stages(g, m, star)):
                        self._clear(g, m, star, s, ensure=True)

        return self._mutate(g, "clear", run, len(maps))

    def clear_to_stage(self, g: MapGroup, m: int, stars: int, stage_id: int) -> int:
        """upstream clear_specific_stage_unclear: clear everything up to (stars, stage_id)."""
        def run() -> None:
            self._unclear_rest(g, list(range(stage_id)), max(stars - 1, 0), m)
            for star in range(stars - 1):
                for s in range(self.total_stages(g, m, star)):
                    self._clear(g, m, star, s, ensure=True)
            if stars > 0:
                for s in range(stage_id + 1):
                    self._clear(g, m, stars - 1, s, ensure=True)

        return self._mutate(g, "clear_to", run)
