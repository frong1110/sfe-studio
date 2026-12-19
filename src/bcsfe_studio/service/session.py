# SPDX-License-Identifier: GPL-3.0-or-later
"""Currently opened save + core cache hygiene (ANALYSIS §5-3, R2)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from bcsfe_studio.service.backup_service import BackupService
from bcsfe_studio.service.changes import ChangeTracker
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.save_service import OpenedSave, SaveService

# Attributes of core.core_data that are NOT region/save dependent caches.
_KEEP = {"config", "logger", "local_manager", "theme_manager", "max_value_manager"}


def reset_core_caches() -> list[str]:
    """Clear every per-save cache on core.core_data (names, game data getter...).

    upstream's getters cache the first save's data forever; switching to a save of
    another region/version would otherwise show stale data. Returns cleared names.
    """
    from bcsfe import core

    cleared: list[str] = []
    for name, value in list(vars(core.core_data).items()):
        if name in _KEEP or value is None:
            continue
        setattr(core.core_data, name, None)
        cleared.append(name)
    return cleared


class SessionContext:
    """Owns the open save, its ChangeTracker and the save/backup services."""

    def __init__(self, backups: BackupService | None = None) -> None:
        self.backups = backups or BackupService()
        self.saves = SaveService(self.backups)
        self.opened: OpenedSave | None = None
        self.tracker = ChangeTracker()
        self._listeners: list[Callable[[], None]] = []
        self.tracker.subscribe(self._changed)

    # --- state ------------------------------------------------------------
    @property
    def save(self) -> Any:
        if self.opened is None:
            raise StudioError("error.no_save_open")
        return self.opened.save

    @property
    def has_save(self) -> bool:
        return self.opened is not None

    @property
    def path(self) -> Path | None:
        return self.opened.path if self.opened else None

    @property
    def modified(self) -> bool:
        return self.tracker.modified

    def refresh_views(self) -> None:
        """Ask pages to re-read the save (e.g. after a setting changed value limits)."""
        self._changed()

    def subscribe(self, fn: Callable[[], None]) -> None:
        self._listeners.append(fn)

    def _changed(self) -> None:
        for fn in list(self._listeners):
            fn()

    # --- operations ---------------------------------------------------------
    def open(self, path: Path, cc: Any = None) -> OpenedSave:
        """Synchronous open (tests / CLI). The GUI runs `saves.open` in a worker thread and
        then calls `adopt` on the UI thread, because adopt notifies widgets."""
        opened = self.saves.open(path, cc)  # raises before touching current state
        self.adopt(opened)
        return opened

    def adopt(self, opened: OpenedSave) -> None:
        reset_core_caches()
        self.opened = opened
        self.tracker.clear()  # also notifies listeners

    def save_to_disk(self, target: Path | None = None) -> Path:
        if self.opened is None:
            raise StudioError("error.no_save_open")
        written = self.saves.write(self.opened, target)
        self.after_saved()
        return written

    def after_saved(self) -> None:
        """Current state becomes the new baseline (UI thread)."""
        self.tracker.clear()

    def manual_backup(self) -> Any:
        """Back up the bytes currently on disk (the last saved/opened state)."""
        if self.opened is None:
            raise StudioError("error.no_save_open")
        name = self.opened.path.name if self.opened.path else "SAVE_DATA"
        return self.backups.create(self.opened.original, "manual", name)

    def close(self) -> None:
        self.opened = None
        self.tracker.clear()
        reset_core_caches()
