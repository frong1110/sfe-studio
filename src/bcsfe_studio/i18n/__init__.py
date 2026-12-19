# SPDX-License-Identifier: GPL-3.0-or-later
"""UI string catalogs (.properties: key=value, {var} placeholders).

Fallback chain: selected language -> en -> the key itself. Never raises.
Adding a language = adding locales/<code>.properties.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)
LOCALES = Path(__file__).parent / "locales"
FALLBACK = "en"

_catalogs: dict[str, dict[str, str]] = {}
_current = "ko"
_warned: set[str] = set()


def parse(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.replace("\\n", "\n")
    return out


def load(code: str) -> dict[str, str]:
    if code not in _catalogs:
        f = LOCALES / f"{code}.properties"
        try:
            _catalogs[code] = parse(f.read_text(encoding="utf-8"))
        except OSError:
            _catalogs[code] = {}
    return _catalogs[code]


def available() -> list[str]:
    return sorted(p.stem for p in LOCALES.glob("*.properties"))


def set_language(code: str) -> None:
    global _current
    _current = code if code in available() else FALLBACK


def current_language() -> str:
    return _current


def tr(key: str, **kwargs: Any) -> str:
    text = load(_current).get(key)
    if text is None:
        text = load(FALLBACK).get(key)
        if text is None:
            if key not in _warned:
                _warned.add(key)
                log.warning("missing translation key: %s", key)
            return key
    try:
        return text.format(**kwargs) if kwargs else text
    except (KeyError, IndexError, ValueError):
        return text
