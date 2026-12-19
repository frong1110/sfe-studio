# SPDX-License-Identifier: GPL-3.0-or-later
"""Currency editing. Rules mirror upstream cli/edits/basic_items.py (read from source):

* values are clamped to [0, max]; max comes from core's MaxValueHelper through
  upstream's own MaxValue helper (honours the DISABLE_MAXES config);
* catfood / rare / platinum / legend ticket changes are also recorded as "managed items"
  (BackupMetaData) exactly like upstream does, and reverted together on undo;
* platinum shards max depends on the current platinum tickets.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from bcsfe_studio.service.changes import SetValue
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.session import SessionContext


@dataclass(frozen=True)
class CurrencySpec:
    key: str                  # also i18n `currency.<key>`
    attr: str                 # SaveFile attribute
    max_name: str | None      # attribute on core_data.max_value_manager
    bits: int = 31            # upstream: i32 -> 31, i16 -> 15
    managed: str | None = None  # ManagedItemType member name
    warning: str | None = None  # i18n key shown before editing (risk notice)


SPECS: tuple[CurrencySpec, ...] = (
    CurrencySpec("catfood", "catfood", "catfood", managed="CATFOOD", warning="warn.ban"),
    CurrencySpec("xp", "xp", "xp"),
    CurrencySpec("normal_tickets", "normal_tickets", "normal_tickets"),
    CurrencySpec("rare_tickets", "rare_tickets", "rare_tickets", managed="RARE_TICKET",
                 warning="warn.ban"),
    CurrencySpec("platinum_tickets", "platinum_tickets", "platinum_tickets",
                 managed="PLATINUM_TICKET", warning="warn.ban"),
    CurrencySpec("legend_tickets", "legend_tickets", "legend_tickets",
                 managed="LEGEND_TICKET", warning="warn.ban"),
    CurrencySpec("platinum_shards", "platinum_shards", None),
    CurrencySpec("np", "np", "np"),
    CurrencySpec("leadership", "leadership", "leadership", bits=15),
    CurrencySpec("hundred_million_tickets", "hundred_million_ticket",
                 "hundred_million_tickets", warning="warn.hundred_million"),
)
BY_KEY = {s.key: s for s in SPECS}


class CurrencyService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    # --- reading ------------------------------------------------------------
    def specs(self) -> tuple[CurrencySpec, ...]:
        return SPECS

    def get(self, key: str) -> int:
        return int(getattr(self.session.save, BY_KEY[key].attr))

    def original(self, key: str) -> int | None:
        return self.session.tracker.original_of(f"currency.{key}")

    def max_for(self, key: str) -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        spec = BY_KEY[key]
        mvm = core.core_data.max_value_manager
        if spec.key == "platinum_shards":
            # upstream: (max platinum tickets - current tickets) * 10 + 9, never below 0
            base = max(0, (mvm.platinum_tickets - self.session.save.platinum_tickets) * 10 + 9)
            return MaxValue.i32(base).max
        value = getattr(mvm, spec.max_name)  # type: ignore[arg-type]
        mv = MaxValue.i16(value) if spec.bits == 15 else MaxValue.i32(value)
        return mv.max

    # --- validation ---------------------------------------------------------
    def validate(self, key: str, value: Any) -> int:
        """Return the accepted int or raise StudioError (never silently clamps here)."""
        if isinstance(value, bool) or not isinstance(value, int):
            try:
                value = int(str(value).strip())
            except ValueError as e:
                raise StudioError("error.value.not_int", str(value)) from e
        mx = self.max_for(key)
        if value < 0 or value > mx:
            raise StudioError("error.value.range", f"{value}", min=0, max=mx)
        return value

    def clamp(self, key: str, value: int) -> int:
        return min(max(0, value), self.max_for(key))

    # --- writing --------------------------------------------------------------
    def set(self, key: str, value: Any, clamp: bool = False) -> int | None:
        """Set a currency. Returns the new value, or None if nothing changed."""
        spec = BY_KEY[key]
        new = self.clamp(key, int(value)) if clamp else self.validate(key, value)
        save = self.session.save
        if getattr(save, spec.attr) == new:
            return None
        cmd = self._command(spec, new)
        self.session.tracker.execute(cmd)
        return new

    def command_for(self, key: str, value: int) -> SetValue:
        """Build (not execute) a validated command, for composing bulk edits."""
        return self._command(BY_KEY[key], self.validate(key, value))

    def reset(self, key: str) -> None:
        """Restore one field to its value before the first edit (undoable)."""
        original = self.original(key)
        if original is not None and self.get(key) != original:
            self.set(key, original)

    def _command(self, spec: CurrencySpec, new: int) -> SetValue:
        save = self.session.save
        extra_apply: Callable[[Any, Any], None] | None = None
        extra_revert: Callable[[], None] | None = None
        if spec.managed:
            from bcsfe import core

            meta = core.BackupMetaData(save)
            before = meta.get_managed_items()
            mtype = getattr(core.ManagedItemType, spec.managed)

            def extra_apply(old: int, new_: int) -> None:
                meta.add_managed_item(core.ManagedItem.from_change(new_ - old, mtype))

            def extra_revert() -> None:
                meta.set_managed_items(before)

        return SetValue(
            key=f"currency.{spec.key}",
            label=spec.key,
            get=lambda: getattr(save, spec.attr),
            set_=lambda v: setattr(save, spec.attr, v),
            new=new,
            extra_apply=extra_apply,
            extra_revert=extra_revert,
        )
