# SPDX-License-Identifier: GPL-3.0-or-later
"""Upstream `ConfigKey` settings that Studio exposes (Phase 4, slice 18).

Upstream has 21 keys (`core/io/config.py`). Studio maps each one explicitly (see FEATURE_MATRIX):

exposed here (they change what Studio itself does):
  DISABLE_MAXES, RESET_CAT_DATA, SET_CAT_CURRENT_FORMS, UNLOCK_CAT_ON_EDIT   (editing rules)
  MAX_REQUEST_TIMEOUT, GAME_DATA_REPO, FORCE_LANG_GAME_DATA                  (game data/network)
handled by Studio's own settings instead (`settings.py`):
  LOCALE (language), THEME, MAX_BACKUPS, REMOVE_BAN_MESSAGE_ON_LOAD
not applicable to the GUI / not used by ported code:
  SHOW_MISSING_LOCALE_KEYS, USE_FILE_DIALOG, ADB_PATH, USE_PKEXEC_WAYDROID (CLI / ADB / root),
  UPDATE_TO_BETA (upstream self-updater), SEPARATE_CAT_EDIT_OPTIONS (CLI menu layout),
  STRICT_UPGRADE (only read by upstream's `PowerUpHelper`, which Studio does not use),
  CLEAR_TUTORIAL_ON_LOAD (Studio never edits on open; there is an explicit button instead)
deliberately NOT exposed:
  IGNORE_PARSE_ERROR (Studio forces it off in memory when opening: partial loads can corrupt
  saves), (STRICT_BAN_PREVENTION is exposed since D1: server feature, used by the Account page).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bcsfe_studio.service.errors import StudioError


@dataclass(frozen=True)
class CoreSetting:
    name: str                 # ConfigKey member name
    kind: str                 # "bool" | "int" | "str"
    danger: bool = False      # needs an explicit warning when enabled/changed
    lo: int = 0
    hi: int = 0


SETTINGS: tuple[CoreSetting, ...] = (
    CoreSetting("DISABLE_MAXES", "bool", danger=True),
    CoreSetting("RESET_CAT_DATA", "bool"),
    CoreSetting("SET_CAT_CURRENT_FORMS", "bool"),
    CoreSetting("UNLOCK_CAT_ON_EDIT", "bool"),
    CoreSetting("FORCE_LANG_GAME_DATA", "bool"),
    CoreSetting("MAX_REQUEST_TIMEOUT", "int", lo=1, hi=600),
    CoreSetting("GAME_DATA_REPO", "str", danger=True),
    CoreSetting("STRICT_BAN_PREVENTION", "bool", danger=True),
)
BY_NAME = {s.name: s for s in SETTINGS}


class CoreConfigService:
    def __init__(self, config: Any = None) -> None:
        self._config = config

    @property
    def config(self) -> Any:
        if self._config is not None:
            return self._config
        from bcsfe import core

        return core.core_data.config

    def _key(self, name: str) -> Any:
        from bcsfe import core

        if name not in BY_NAME:
            raise StudioError("error.value.range", name, min=0, max=0)
        return core.ConfigKey[name]

    def get(self, name: str) -> Any:
        spec, key = BY_NAME[name], self._key(name)
        c = self.config
        return {"bool": c.get_bool, "int": c.get_int, "str": c.get_str}[spec.kind](key)

    def default(self, name: str) -> Any:
        return self.config.get_default(self._key(name))

    def set(self, name: str, value: Any) -> bool:
        """Validate and persist; returns True if the value changed."""
        spec, key = BY_NAME[name], self._key(name)
        if spec.kind == "bool":
            if not isinstance(value, bool):
                raise StudioError("error.value.not_int", str(value))
        elif spec.kind == "int":
            try:
                value = int(value)
            except (TypeError, ValueError) as e:
                raise StudioError("error.value.not_int", str(value)) from e
            if not spec.lo <= value <= spec.hi:
                raise StudioError("error.value.range", str(value), min=spec.lo, max=spec.hi)
        else:
            value = str(value).strip()
            if name == "GAME_DATA_REPO" and not value.lower().startswith("https://"):
                raise StudioError("settings.core.error.https")
        if self.get(name) == value:
            return False
        self.config.set(key, value)
        return True

    def reset(self, name: str) -> bool:
        return self.set(name, self.default(name))
