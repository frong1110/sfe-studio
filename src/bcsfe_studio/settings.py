# SPDX-License-Identifier: GPL-3.0-or-later
"""GUI settings (JSON). bcsfe.core's own ConfigKey settings stay in core's config.yaml."""

from __future__ import annotations

import json
from typing import Any

from bcsfe_studio import paths

DEFAULTS: dict[str, Any] = {"theme": "dark", "language": "ko", "max_backups": 50,
                            "last_dir": "",
                            "remove_ban_message_on_open": True,
                            # server features (ROADMAP D1): off until the user consents
                            "server_enabled": False, "server_consent": 0}


class Settings:
    def __init__(self) -> None:
        self.values: dict[str, Any] = dict(DEFAULTS)
        try:
            loaded = json.loads(paths.settings_file().read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.values.update({k: v for k, v in loaded.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass  # first run or corrupted file -> defaults

    def get(self, key: str) -> Any:
        return self.values.get(key, DEFAULTS[key])

    def set(self, key: str, value: Any) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        self.values[key] = value
        tmp = paths.settings_file().with_suffix(".tmp")
        tmp.write_text(json.dumps(self.values, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(paths.settings_file())
