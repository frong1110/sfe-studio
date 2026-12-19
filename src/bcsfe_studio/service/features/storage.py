# SPDX-License-Identifier: GPL-3.0-or-later
"""Cat storage (Phase 4, slice 15). Rules from upstream `cli/edits/storage.py` (read from source):

* `save.cats.storage_items` is a fixed list of slots; `item_type == 0` means empty,
  1 = cat (`item_id` = cat id), 2 = special skill (`item_id` = index into the valid-skill list),
  3 = game item (`item_id` = gatya item id), anything else is "unrecognised";
* adding puts items into the first empty slots; it fails (no partial add) when there are not
  enough empty slots. (Upstream's skill check compares the number of *selected* skills, not the
  quantity, with the free space; Studio checks the real number of items to add.)
* removing / clearing sets `item_type = item_id = 0`.
"""

from __future__ import annotations

from typing import Any

from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _attr, _Plan
from bcsfe_studio.service.session import SessionContext

CAT, SKILL, ITEM = 1, 2, 3


class StorageService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    @property
    def slots(self) -> list[Any]:
        return self.session.save.cats.storage_items

    def used(self) -> list[tuple[int, int, int]]:
        """(slot index, item type, item id) for every non-empty slot."""
        return [(i, s.item_type, s.item_id) for i, s in enumerate(self.slots) if s.item_type]

    def capacity(self) -> int:
        return len(self.slots)

    def free(self) -> int:
        return sum(1 for s in self.slots if s.item_type == 0)

    def _write(self, label: str, new: dict[int, tuple[int, int]]) -> int:
        plan = _Plan()
        for i, (t, ident) in new.items():
            plan.set(f"storage.{i}.type", *_attr(self.slots[i], "item_type"), t)
            plan.set(f"storage.{i}.id", *_attr(self.slots[i], "item_id"), ident)
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite(label, cmds))
        return len(new)

    def add(self, item_type: int, item_id: int, quantity: int = 1) -> int:
        return self.add_many([(item_type, item_id, quantity)])

    def add_many(self, entries: list[tuple[int, int, int]]) -> int:
        flat: list[tuple[int, int]] = []
        for t, ident, q in entries:
            if t not in (CAT, SKILL) or ident < 0 or q < 1:
                raise StudioError("error.value.range", f"{t}/{ident}/{q}", min=0, max=0)
            flat += [(t, ident)] * q
        if not flat:
            return 0
        free = [i for i, s in enumerate(self.slots) if s.item_type == 0]
        if len(flat) > len(free):
            raise StudioError("storage.error.space", need=len(flat) - len(free))
        return self._write("storage.add", {slot: it for slot, it in zip(free, flat, strict=False)})

    def remove(self, slot_indexes: list[int]) -> int:
        for i in slot_indexes:
            if not 0 <= i < len(self.slots):
                raise StudioError("error.value.range", str(i), min=0, max=len(self.slots) - 1)
        return self._write("storage.remove", {i: (0, 0) for i in slot_indexes})

    def clear(self) -> int:
        return self._write("storage.clear", {i: (0, 0) for i, s in enumerate(self.slots)
                                             if s.item_type})
