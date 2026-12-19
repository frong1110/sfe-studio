# SPDX-License-Identifier: GPL-3.0-or-later
"""Event tickets (Phase 4, slice 21). Rules from upstream `cli/edits/event_tickets.py`:

* the list of currently offered gacha events comes from the official event server
  (`gatya.tsv`, downloaded anonymously with a throw-away save: SERVER FEATURE, see
  `service/server.py`), joined with the game data files `GatyaData_Option_Set{N,R,E}.tsv`
  (set number -> ticket item id) and `Gatyaitembuy.csv` (item id -> category/index);
* only items of category EVENT_TICKETS / LUCKY_TICKETS_1 / LUCKY_TICKETS_2 are listed; the amount
  lives in `save.event_capsules[index]` / `save.lucky_tickets[index]` / `save.event_capsules_2[index]`;
* max per ticket: `max_value_manager.event_tickets` (i32).

Differences from upstream: one row per ticket item (upstream lists an item once per event and
the last edit wins); rows are plain data so the GUI never touches the save; edits are tracked.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _item, _Plan
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)


@dataclass
class TicketRow:
    item_id: int
    name: str
    events: list[str] = field(default_factory=list)   # "2026-12-01 11:00 -> ... - message"


def _storage_list(save: Any, category: int, GIC: Any) -> list[int] | None:
    if category == GIC.EVENT_TICKETS.value:
        return save.event_capsules  # type: ignore[no-any-return]
    if category == GIC.LUCKY_TICKETS_1.value:
        return save.lucky_tickets  # type: ignore[no-any-return]
    if category == GIC.LUCKY_TICKETS_2.value:
        return save.event_capsules_2  # type: ignore[no-any-return]
    return None


def build_rows(save: Any, event_data: Any, options: dict[str, Any], buy: Any,
               names: Any) -> list[TicketRow]:
    """Pure function (no network). `options` maps 'n'/'r'/'e' to GatyaDataOption (or None)."""
    from bcsfe import core
    from bcsfe.core.server.event_data import split_hhmm, split_yyyymmdd

    GIC = core.GatyaItemCategory
    rows: dict[int, TicketRow] = {}
    for item in event_data.items:
        opt = (options.get("n") if item.get_normal_flag()
               else options.get("r") if item.get_rare_flag()
               else options.get("e") if item.get_collab_flag() else None)
        if opt is None:
            continue
        for gset in item.sets:
            if gset.number == -1:
                continue
            gs = opt.get(gset.number)
            if gs is None:
                continue
            gi = buy.get(gs.ticket_item_id)
            if gi is None or _storage_list(save, gi.category, GIC) is None:
                continue
            lst = _storage_list(save, gi.category, GIC)
            if lst is None or gi.index >= len(lst):
                continue
            f = item.filter
            y1, m1, d1 = split_yyyymmdd(f.start_yyyymmdd)
            h1, n1 = split_hhmm(f.start_hhmm)
            y2, m2, d2 = split_yyyymmdd(f.end_yyyymmdd)
            h2, n2 = split_hhmm(f.end_hhmm)
            label = (f"{y1}-{m1:02}-{d1:02} {h1:02}:{n1:02} -> "
                     f"{y2}-{m2:02}-{d2:02} {h2:02}:{n2:02}")
            msg = gset.message.replace("<br>", " ").strip()
            if msg:
                label += f" - {msg}"
            row = rows.setdefault(gi.id, TicketRow(gi.id, names.get_name(gi.id) or f"#{gi.id}"))
            row.events.append(label)
    return list(rows.values())


def load_event_tickets(save: Any, raw_gatya: bytes | None) -> list[TicketRow]:
    """Blocking (game data download). `raw_gatya` = bytes of the server's gatya.tsv."""
    from bcsfe import core
    from bcsfe.core.game.catbase.gatya import GatyaEventType
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    if raw_gatya is None:
        raise StudioError("tickets.error.download")
    data = core.ServerGatyaData.from_data(core.Data(raw_gatya))
    if data is None:
        raise StudioError("tickets.error.parse")
    try:
        ensure_game_data_repo()
        options = {"n": core.GatyaDataOption.read(save, GatyaEventType.NORMAL),
                   "r": core.GatyaDataOption.read(save, GatyaEventType.RARE),
                   "e": core.GatyaDataOption.read(save, GatyaEventType.EVENT)}
        buy = core.core_data.get_gatya_item_buy(save)
        names = core.core_data.get_gatya_item_names(save)
    except Exception as e:
        log.exception("event ticket game data unavailable")
        raise StudioError("tickets.error.gamedata", repr(e)) from e
    return build_rows(save, data, options, buy, names)


class EventTicketService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    def _slot(self, item_id: int) -> tuple[list[int], int] | None:
        from bcsfe import core

        save = self.session.save
        gi = core.core_data.get_gatya_item_buy(save).get(item_id)
        if gi is None:
            return None
        lst = _storage_list(save, gi.category, core.GatyaItemCategory)
        if lst is None or gi.index >= len(lst):
            return None
        return lst, gi.index

    def amount(self, item_id: int) -> int | None:
        slot = self._slot(item_id)
        return None if slot is None else int(slot[0][slot[1]])

    def max_amount(self) -> int:
        from bcsfe import core
        from bcsfe.cli.dialog_creator import MaxValue

        return int(MaxValue.i32(core.core_data.max_value_manager.event_tickets).max)

    def set_amounts(self, values: dict[int, int]) -> int:
        mx = self.max_amount()
        plan = _Plan()
        for item_id, v in values.items():
            if not 0 <= v <= mx:
                raise StudioError("error.value.range", str(v), min=0, max=mx)
            slot = self._slot(item_id)
            if slot is None:
                raise StudioError("tickets.error.unknown_item", str(item_id))
            plan.set(f"tickets.{item_id}", *_item(slot[0], slot[1]), v)
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite("tickets.edit", cmds))
        return len(cmds)
