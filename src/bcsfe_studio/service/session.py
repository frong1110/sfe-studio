# SPDX-License-Identifier: GPL-3.0-or-later
"""Currently opened save + core cache hygiene (ANALYSIS §5-3, R2)."""

from __future__ import annotations

from typing import Any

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
    """Holds the open save. Phase 1: structure only; load/save arrive in Phase 2."""

    def __init__(self) -> None:
        self.save: Any = None
        self.path: str | None = None
        self.modified = False

    def close(self) -> None:
        self.save = None
        self.path = None
        self.modified = False
        reset_core_caches()
