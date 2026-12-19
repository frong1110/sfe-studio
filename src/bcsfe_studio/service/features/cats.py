# SPDX-License-Identifier: GPL-3.0-or-later
"""Cat management (Phase 3).

The rules re-implement upstream `cli/edits/cat_editor.py` + `core/game/catbase/cat.py`
(read from source, never called interactively):

* unlock       -> unlocked=1, gatya_seen=1, drops of the cat unlocked, equip menu unlocked
* remove       -> unlocked=0; with RESET_CAT_DATA also forms/upgrade/talents/guide reset,
                  drops + "new" flag cleared
* true form    -> `Cats.true_form_cats` (picture-book total_forms decides unless forced)
* fourth form  -> `Cats.fourth_form_cats`
* upgrade      -> base level is stored 0-indexed (`Upgrade.base`), plus level as-is
* talents      -> per-talent level 0..skill.max_lv (max_lv 0 is treated as 1)
* cat guide    -> catguide_collected flag

Every edit is expressed as per-field `SetValue` commands so the existing ChangeTracker gives
undo/redo, net-change detection and the unsaved-changes list for free.

Simplification (documented in FEATURE_MATRIX): upstream's upgrade loop (`PowerUpHelper.
upgrade_by`) also bumps `catseyes_used`/`max_upgrade_level` when passing the no-catseye limit.
We set base/plus directly and leave those two fields untouched (their exact in-game
validation is unconfirmed).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.changes import Command, Composite, SetValue
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)

RARITY_KEYS = ("normal", "ex", "rare", "super_rare", "uber", "legend")
FORM_COUNT_MAX = 4
FIELDS = ("unlocked", "current_form", "unlocked_forms", "fourth_form", "gatya_seen",
          "catguide", "base", "plus", "talent", "drop", "menu", "new_flag")


# --- game data -----------------------------------------------------------------------
@dataclass(frozen=True)
class TalentMeta:
    id: int
    name: str
    max_level: int


@dataclass(frozen=True)
class CatMeta:
    id: int
    names: tuple[str, ...] = ()
    rarity: int = -1
    total_forms: int | None = None
    max_base: int | None = None      # max base level (1-based, catseye max)
    max_plus: int | None = None
    obtainable: bool | None = None
    talents: tuple[TalentMeta, ...] = ()
    drop_save_ids: tuple[int, ...] = ()

    def display_name(self, form: int = 0) -> str:
        if not self.names:
            return ""
        return self.names[form] if form < len(self.names) and self.names[form] else self.names[0]


@dataclass
class CatCatalog:
    """Static game data for the cats of one save. Empty catalog = offline/ID-only mode."""

    meta: dict[int, CatMeta] = field(default_factory=dict)
    has_names: bool = False
    has_stats: bool = False   # rarity / forms / limits available (unitbuy etc.)
    has_talents: bool = False

    def get(self, cat_id: int) -> CatMeta:
        return self.meta.get(cat_id) or CatMeta(cat_id)


@dataclass(frozen=True)
class EditOptions:
    unlock_on_edit: bool = True      # upstream UNLOCK_CAT_ON_EDIT
    reset_on_remove: bool = False    # upstream RESET_CAT_DATA
    set_current_forms: bool = True   # upstream SET_CAT_CURRENT_FORMS

    @staticmethod
    def from_core() -> EditOptions:
        from bcsfe import core

        cfg = core.core_data.config
        return EditOptions(
            unlock_on_edit=cfg.get_bool(core.ConfigKey.UNLOCK_CAT_ON_EDIT),
            reset_on_remove=cfg.get_bool(core.ConfigKey.RESET_CAT_DATA),
            set_current_forms=cfg.get_bool(core.ConfigKey.SET_CAT_CURRENT_FORMS),
        )


GITLAB_MIRROR = "https://gitlab.com/fieryhenry/bcdata/-/raw/main/metadata.json"


def ensure_game_data_repo() -> None:
    """Upstream asks (interactively) whether to use the GitLab mirror when the default game
    data repo is unreachable. We never prompt: switch to the mirror silently instead."""
    from bcsfe import core

    cfg = core.core_data.config
    repo = core.GameDataGetter.repo_url()
    try:
        if core.RequestHandler(repo).get() is not None:
            return
    except Exception:
        log.exception("game data repo check failed")
    if repo == cfg.get_default(core.ConfigKey.GAME_DATA_REPO) and core.RequestHandler(
            GITLAB_MIRROR).get() is not None:
        log.warning("default game data repo unreachable; using GitLab mirror")
        cfg.set(core.ConfigKey.GAME_DATA_REPO, GITLAB_MIRROR)


def load_core_catalog(save: Any, progress: Callable[[int, int], None] | None = None,
                      cancelled: Callable[[], bool] | None = None) -> CatCatalog:
    """Read names/rarity/forms/limits/talents through upstream's data classes.

    Blocking (may download the game data pack) -> run in a worker thread. Every part
    degrades independently: a failure leaves that part empty instead of raising.
    """
    cats = save.cats
    total = len(cats.cats)
    cat = CatCatalog()
    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    unit_buy = None
    pic_book = None
    talent_data = None
    try:
        unit_buy = cats.read_unitbuy(save)
        if unit_buy.unit_buy is None:
            unit_buy = None
    except Exception:
        log.exception("unitbuy unavailable")
    try:
        pb = cats.read_nyanko_picture_book(save)
        pic_book = pb if pb.cats is not None else None
    except Exception:
        log.exception("picture book unavailable")
    try:
        talent_data = cats.read_talent_data(save)
    except Exception:
        log.exception("talent data unavailable")
    try:
        from bcsfe import core

        chara_drop = core.core_data.get_chara_drop(save)
    except Exception:
        log.exception("drop data unavailable")
        chara_drop = None

    from bcsfe.core.game.catbase.cat import Cat as CoreCat

    for i, c in enumerate(cats.cats):
        if cancelled and cancelled():
            break
        if progress and i % 50 == 0:
            progress(i, total)
        names: tuple[str, ...] = ()
        try:
            got = CoreCat.get_names(c.id, save)
            if got:
                names = tuple(got)
        except Exception:
            names = ()
        rarity, max_base, max_plus = -1, None, None
        if unit_buy is not None:
            ub = unit_buy.get_unit_buy(c.id)
            if ub is not None:
                rarity = ub.rarity
                max_base, max_plus = ub.max_upgrade_level_catseye, ub.max_plus_upgrade_level
        total_forms = obtainable = None
        if pic_book is not None:
            pbc = pic_book.get_cat(c.id)
            if pbc is not None:
                total_forms, obtainable = pbc.total_forms, pbc.is_displayed_in_catguide
        talents: tuple[TalentMeta, ...] = ()
        if talent_data is not None and c.talents is not None:
            try:
                d = talent_data.get_cat_talents(c)
            except Exception:
                d = None
            if d is not None:
                tnames, maxes, _cur, ids = d
                talents = tuple(TalentMeta(ids[k], tnames[k], maxes[k]) for k in range(len(ids)))
        drops: tuple[int, ...] = ()
        if chara_drop is not None:
            try:
                ds = chara_drop.get_drops_from_chara_id(c.id)
                drops = tuple(d.save_id for d in ds or [])
            except Exception:
                drops = ()
        cat.meta[c.id] = CatMeta(c.id, names, rarity, total_forms, max_base, max_plus,
                                 obtainable, talents, drops)
    cat.has_names = any(m.names for m in cat.meta.values())
    cat.has_stats = unit_buy is not None
    cat.has_talents = talent_data is not None
    if progress:
        progress(total, total)
    return cat


# --- edit planning -----------------------------------------------------------------
class _Plan:
    """Collect desired field values (last write wins per key), then emit SetValue commands
    only for fields that actually change."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[Callable[[], Any], Callable[[Any], None], Any]] = {}

    def set(self, key: str, get: Callable[[], Any], set_: Callable[[Any], None], new: Any) -> None:
        self._items[key] = (get, set_, new)

    def commands(self) -> list[Command]:
        out: list[Command] = []
        for key, (get, set_, new) in self._items.items():
            if get() != new:
                out.append(SetValue(key, key, get, set_, new))
        return out


def _attr(obj: Any, name: str) -> tuple[Callable[[], Any], Callable[[Any], None]]:
    return (lambda: getattr(obj, name)), (lambda v: setattr(obj, name, v))


def _item(seq: list[Any], idx: int) -> tuple[Callable[[], Any], Callable[[Any], None]]:
    def _set(v: Any) -> None:
        seq[idx] = v

    return (lambda: seq[idx]), _set


class CatService:
    def __init__(self, session: SessionContext, catalog: CatCatalog | None = None,
                 options: EditOptions | None = None) -> None:
        self.session = session
        self.catalog = catalog or CatCatalog()
        self.options = options or EditOptions()

    # --- reading ----------------------------------------------------------------------
    @property
    def cats(self) -> list[Any]:
        return self.session.save.cats.cats

    def by_id(self, cat_id: int) -> Any | None:
        cats = self.cats
        if 0 <= cat_id < len(cats) and cats[cat_id].id == cat_id:
            return cats[cat_id]
        return self.session.save.cats.get_cat_by_id(cat_id)

    # --- plan building (pure w.r.t. the save: nothing is modified here) --------------
    def _unlock(self, plan: _Plan, cat: Any) -> None:
        save = self.session.save
        plan.set(f"cat.{cat.id}.unlocked", *_attr(cat, "unlocked"), 1)
        plan.set(f"cat.{cat.id}.gatya_seen", *_attr(cat, "gatya_seen"), 1)
        for sid in self.catalog.get(cat.id).drop_save_ids:
            if 0 <= sid < len(save.unit_drops):
                plan.set(f"cat.{cat.id}.drop.{sid}", *_item(save.unit_drops, sid), 1)
        if len(save.menu_unlocks) > 2:
            plan.set("cat.menu_equip", *_item(save.menu_unlocks, 2),
                     max(save.menu_unlocks[2], 1))

    def _maybe_unlock(self, plan: _Plan, cat: Any) -> None:
        if self.options.unlock_on_edit:
            self._unlock(plan, cat)

    def _remove(self, plan: _Plan, cat: Any) -> None:
        save = self.session.save
        plan.set(f"cat.{cat.id}.unlocked", *_attr(cat, "unlocked"), 0)
        if not self.options.reset_on_remove:
            return
        for name, val in (("current_form", 0), ("unlocked_forms", 0), ("gatya_seen", 0),
                          ("fourth_form", 0), ("catseyes_used", 0)):
            plan.set(f"cat.{cat.id}.{name}", *_attr(cat, name), val)
        plan.set(f"cat.{cat.id}.catguide", *_attr(cat, "catguide_collected"), False)
        plan.set(f"cat.{cat.id}.base", *_attr(cat.upgrade, "base"), 0)
        plan.set(f"cat.{cat.id}.plus", *_attr(cat.upgrade, "plus"), 0)
        for t in cat.talents or []:
            plan.set(f"cat.{cat.id}.talent.{t.id}", *_attr(t, "level"), 0)
        flags = getattr(save.cats, "chara_new_flags", None)
        if isinstance(flags, dict):  # upstream: chara_new_flags[id] = 0 (a dict id -> flag)
            plan.set(f"cat.{cat.id}.new_flag", lambda: flags.get(cat.id, 0),
                     lambda v: flags.__setitem__(cat.id, v), 0)
        for sid in self.catalog.get(cat.id).drop_save_ids:
            if 0 <= sid < len(save.unit_drops):
                plan.set(f"cat.{cat.id}.drop.{sid}", *_item(save.unit_drops, sid), 0)

    def _set_form(self, plan: _Plan, cat: Any, form: int) -> None:
        self._maybe_unlock(plan, cat)
        plan.set(f"cat.{cat.id}.unlocked_forms", *_attr(cat, "unlocked_forms"), form + 1)
        if self.options.set_current_forms:
            plan.set(f"cat.{cat.id}.current_form", *_attr(cat, "current_form"), form)

    def _fourth(self, plan: _Plan, cat: Any) -> None:
        if self.options.set_current_forms:
            plan.set(f"cat.{cat.id}.current_form", *_attr(cat, "current_form"), 3)
        plan.set(f"cat.{cat.id}.unlocked_forms", *_attr(cat, "unlocked_forms"), 3)
        self._maybe_unlock(plan, cat)
        plan.set(f"cat.{cat.id}.fourth_form", *_attr(cat, "fourth_form"), 2)

    def _form_by_total(self, plan: _Plan, cat: Any, total: int, fourth: bool) -> None:
        # upstream Cat.set_form_true
        if total == 4 and fourth:
            self._fourth(plan, cat)
        elif total >= 3:
            self._set_form(plan, cat, 2)
        elif total == 2:
            plan.set(f"cat.{cat.id}.unlocked_forms", *_attr(cat, "unlocked_forms"), 0)
            plan.set(f"cat.{cat.id}.current_form", *_attr(cat, "current_form"), 1)
        else:
            plan.set(f"cat.{cat.id}.unlocked_forms", *_attr(cat, "unlocked_forms"), 0)
            plan.set(f"cat.{cat.id}.current_form", *_attr(cat, "current_form"), 0)

    # --- public operations -----------------------------------------------------------------
    def _run(self, label: str, ids: Sequence[int], build: Callable[[_Plan, Any], None]) -> int:
        plan = _Plan()
        for cid in ids:
            cat = self.by_id(cid)
            if cat is not None:
                build(plan, cat)
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite(tr(f"cats.op.{label}", n=len(ids)), cmds))
        return len(cmds)

    def unlock(self, ids: Sequence[int]) -> int:
        return self._run("unlock", ids, self._unlock)

    def remove(self, ids: Sequence[int]) -> int:
        return self._run("remove", ids, self._remove)

    def true_form(self, ids: Sequence[int], force: bool = False) -> int:
        def build(plan: _Plan, cat: Any) -> None:
            total = self.catalog.get(cat.id).total_forms
            if force:
                self._set_form(plan, cat, 2)
            elif total is not None:
                self._form_by_total(plan, cat, total, fourth=False)

        return self._run("true_form", ids, build)

    def fourth_form(self, ids: Sequence[int], force: bool = False) -> int:
        def build(plan: _Plan, cat: Any) -> None:
            total = self.catalog.get(cat.id).total_forms
            if force:
                self._fourth(plan, cat)
            elif total is not None:
                self._form_by_total(plan, cat, total, fourth=True)

        return self._run("fourth_form", ids, build)

    def remove_true_form(self, ids: Sequence[int]) -> int:
        def build(plan: _Plan, cat: Any) -> None:
            plan.set(f"cat.{cat.id}.unlocked_forms", *_attr(cat, "unlocked_forms"), 0)
            plan.set(f"cat.{cat.id}.current_form", *_attr(cat, "current_form"),
                     min(cat.current_form, 1))
            plan.set(f"cat.{cat.id}.fourth_form", *_attr(cat, "fourth_form"), 0)

        return self._run("remove_true_form", ids, build)

    def remove_fourth_form(self, ids: Sequence[int]) -> int:
        def build(plan: _Plan, cat: Any) -> None:
            plan.set(f"cat.{cat.id}.current_form", *_attr(cat, "current_form"),
                     min(cat.current_form, 2))
            plan.set(f"cat.{cat.id}.fourth_form", *_attr(cat, "fourth_form"), 0)

        return self._run("remove_fourth_form", ids, build)

    def limits(self, cat_id: int) -> tuple[int, int] | None:
        """(max base level 1-based, max plus) or None when game data is unavailable."""
        m = self.catalog.get(cat_id)
        if m.max_base is None or m.max_plus is None:
            return None
        from bcsfe import core

        if core.core_data.config.get_bool(core.ConfigKey.DISABLE_MAXES):
            return 50000, 50000
        return max(m.max_base, 1), max(m.max_plus, 0)

    def set_upgrade(self, ids: Sequence[int], base: int | None, plus: int | None) -> int:
        """base is the 1-based level shown in game; None leaves it unchanged."""

        def build(plan: _Plan, cat: Any) -> None:
            lim = self.limits(cat.id)
            if lim is None:
                return
            self._maybe_unlock(plan, cat)
            if base is not None:
                plan.set(f"cat.{cat.id}.base", *_attr(cat.upgrade, "base"),
                         min(max(base, 1), lim[0]) - 1)
            if plus is not None:
                plan.set(f"cat.{cat.id}.plus", *_attr(cat.upgrade, "plus"),
                         min(max(plus, 0), lim[1]))

        return self._run("upgrade", ids, build)

    def max_upgrade(self, ids: Sequence[int]) -> int:
        def build(plan: _Plan, cat: Any) -> None:
            lim = self.limits(cat.id)
            if lim is None:
                return
            self._maybe_unlock(plan, cat)
            plan.set(f"cat.{cat.id}.base", *_attr(cat.upgrade, "base"), lim[0] - 1)
            plan.set(f"cat.{cat.id}.plus", *_attr(cat.upgrade, "plus"), lim[1])

        return self._run("max_upgrade", ids, build)

    def set_talents(self, ids: Sequence[int], levels: dict[int, int] | None = None,
                    maximum: bool = False) -> int:
        """`levels`: talent id -> level (single cat editing); `maximum`: all talents to max."""

        def build(plan: _Plan, cat: Any) -> None:
            if cat.talents is None:
                return
            meta = {t.id: t for t in self.catalog.get(cat.id).talents}
            if not meta:
                return
            self._maybe_unlock(plan, cat)
            for t in cat.talents:
                tm = meta.get(t.id)
                if tm is None:
                    continue
                cap = max(tm.max_level, 1)
                if maximum:
                    new = cap
                elif levels is not None and t.id in levels:
                    new = min(max(levels[t.id], 0), cap)
                else:
                    continue
                plan.set(f"cat.{cat.id}.talent.{t.id}", *_attr(t, "level"), new)

        return self._run("talents", ids, build)

    def remove_talents(self, ids: Sequence[int]) -> int:
        def build(plan: _Plan, cat: Any) -> None:
            for t in cat.talents or []:
                plan.set(f"cat.{cat.id}.talent.{t.id}", *_attr(t, "level"), 0)

        return self._run("remove_talents", ids, build)

    def set_cat_guide(self, ids: Sequence[int], collected: bool) -> int:
        def build(plan: _Plan, cat: Any) -> None:
            if collected:
                self._maybe_unlock(plan, cat)
            plan.set(f"cat.{cat.id}.catguide", *_attr(cat, "catguide_collected"), collected)

        return self._run("guide", ids, build)
