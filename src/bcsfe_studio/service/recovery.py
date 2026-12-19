# SPDX-License-Identifier: GPL-3.0-or-later
"""Crash recovery draft (Phase 4, slice 19).

Upstream keeps a `save.temp` file while editing and offers it on the next start
(`cli/main.py: exit_editor`). Studio does the same with two safeguards:

* the draft is written atomically and only for a *modified* open save; it never replaces the
  user's save file, it only exists so unsaved edits survive a crash / power loss;
* it is deleted after a successful save, when changes are discarded, and on a clean exit;
* on the next start the user decides: export it to a file (verified by parsing it back),
  keep it in the backup list ("recovery") or delete it. Nothing is applied automatically.

The draft contains the full save (including credentials stored in it), like the backups; it
lives in the app data folder and is never uploaded or logged.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from bcsfe_studio.service.backup_service import atomic_write
from bcsfe_studio.service.errors import StudioError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Draft:
    original: str       # file name of the save it was made from ("" if unknown)
    saved_at: float
    size: int


class RecoveryService:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.data_file = root / "draft.sav"
        self.meta_file = root / "draft.json"

    def write(self, data: bytes, original_name: str = "") -> None:
        meta = {"original": original_name, "saved_at": time.time(), "size": len(data)}
        try:
            atomic_write(self.data_file, data)
            atomic_write(self.meta_file, json.dumps(meta).encode("utf-8"))
        except OSError:
            log.exception("could not write recovery draft")

    def pending(self) -> Draft | None:
        try:
            meta = json.loads(self.meta_file.read_text(encoding="utf-8"))
            size = self.data_file.stat().st_size
            if size == 0:
                return None
            return Draft(str(meta.get("original", "")), float(meta.get("saved_at", 0.0)), size)
        except (OSError, ValueError, TypeError):
            return None

    def read(self) -> bytes:
        try:
            return self.data_file.read_bytes()
        except OSError as e:
            raise StudioError("error.file.read", str(e), path=str(self.data_file)) from e

    def discard(self) -> None:
        for f in (self.data_file, self.meta_file):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                log.exception("could not delete recovery file")

    def export(self, target: Path) -> Path:
        """Write the draft to `target` after proving it still parses as a save."""
        from bcsfe_studio.service.save_service import parse_bytes

        data = self.read()
        parse_bytes(data)                       # raises StudioError when damaged
        try:
            atomic_write(target, data)
        except OSError as e:
            raise StudioError("error.save.write_failed", str(e), path=str(target)) from e
        return target
