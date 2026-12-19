# SPDX-License-Identifier: GPL-3.0-or-later
"""Where Studio keeps its data. Windows: %APPDATA%\\sfeStudio (ROADMAP D4)."""

from __future__ import annotations

import os
from pathlib import Path

DIR_NAME = "sfeStudio"
ENV_OVERRIDE = "SFE_STUDIO_HOME"


def data_dir() -> Path:
    override = os.environ.get(ENV_OVERRIDE)
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / DIR_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / DIR_NAME
    return base


def _sub(name: str) -> Path:
    p = data_dir() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def core_dir() -> Path:
    """Directory handed to bcsfe.core as its data dir (locales, themes, game data...)."""
    return _sub("core")


def backups_dir() -> Path:
    return _sub("backups")


def recovery_dir() -> Path:
    return _sub("recovery")


def logs_dir() -> Path:
    return _sub("logs")


def images_dir() -> Path:
    return _sub("images")


def settings_file() -> Path:
    data_dir().mkdir(parents=True, exist_ok=True)
    return data_dir() / "settings.json"
