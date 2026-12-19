# SPDX-License-Identifier: GPL-3.0-or-later
"""JSON export / import of a save (Phase 4, slice 17).

Upstream (`cli/save_management.py:export_save`, `cli/main.py:load_save_data_json`): the save is
exported as `SaveFile.to_dict()` and imported through `SaveFile.from_dict()`, whose result is
written with `SaveFile.to_file()`. Studio differs in three safety points:

* the credentials in the save (`inquiry_code`, `password_refresh_token`) are **excluded from the
  export by default** (the file is meant to be shared/inspected); `include_credentials=True` is
  an explicit opt-in. Importing such a file leaves them empty;
* import never touches the open save; the converted bytes are verified (serialise -> parse ->
  compare `to_dict`) and written atomically to a new target, backing up an existing target first;
* the editor version recorded in the file is compared with the bundled core version and a
  mismatch is reported as a warning (`json.warning.version`), not printed to a terminal.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from bcsfe_studio.service.backup_service import BackupService, atomic_write
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.save_service import save_to_dict

log = logging.getLogger(__name__)

SENSITIVE_KEYS = ("inquiry_code", "password_refresh_token")
MAX_JSON_BYTES = 256 * 1024 * 1024


def _norm(v: Any) -> Any:
    """JSON has no tuples: compare tuples and lists as equal."""
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_norm(x) for x in v]
    return v


def _verified_bytes(save: Any) -> bytes:
    """Like `SaveService.serialize_verified`, but tolerant of tuple/list differences that
    only come from the JSON round trip."""
    from bcsfe_studio.service.save_service import parse_bytes

    try:
        raw = save.to_data().data
    except Exception as e:
        raise StudioError("error.save.serialize_failed", repr(e)) from e
    again = parse_bytes(raw, save.cc)
    if _norm(save_to_dict(again)) != _norm(save_to_dict(save)):
        raise StudioError("error.save.verify_failed")
    return raw


def export_dict(save: Any, include_credentials: bool = False) -> dict[str, Any]:
    from bcsfe_studio.service.server import is_secret_order_id

    data: dict[str, Any] = save_to_dict(save)
    if not include_credentials:
        for k in SENSITIVE_KEYS:
            if k in data:
                data[k] = ""
        # upstream keeps its server password / auth token / save key inside the save's order_ids
        if isinstance(data.get("order_ids"), list):
            data["order_ids"] = [x for x in data["order_ids"]
                                 if not (isinstance(x, str) and is_secret_order_id(x))]
    return data


def export_json(save: Any, target: Path, include_credentials: bool = False) -> Path:
    from bcsfe import core

    try:
        raw = core.JsonFile.from_object(export_dict(save, include_credentials)).to_data().data
    except Exception as e:
        raise StudioError("json.error.export", repr(e)) from e
    try:
        atomic_write(target, raw)
    except OSError as e:
        raise StudioError("error.save.write_failed", str(e), path=str(target)) from e
    log.info("exported json (%d bytes, credentials=%s)", len(raw), include_credentials)
    return target


def read_json(path: Path) -> dict[str, Any]:
    try:
        size = path.stat().st_size
        if size > MAX_JSON_BYTES:
            raise StudioError("json.error.too_big", path=str(path))
        raw = path.read_bytes()
    except OSError as e:
        raise StudioError("error.file.read", str(e), path=str(path)) from e
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise StudioError("json.error.parse", str(e)) from e
    if not isinstance(data, dict) or not data.get("cc"):
        raise StudioError("json.error.not_save")
    return data


def import_json(path: Path, backups: BackupService,
                target: Path) -> tuple[Path, list[str]]:
    """Convert the JSON file into a binary save at `target`. Returns (target, warning keys)."""
    from bcsfe import __version__ as core_version
    from bcsfe import core

    data = read_json(path)
    warnings: list[str] = []
    if data.get("editor_version", "0.0.0") != core_version:
        warnings.append("json.warning.version")
    try:
        save = core.SaveFile.from_dict(data, warn=False)
    except Exception as e:
        raise StudioError("json.error.convert", repr(e)) from e
    save.save_path = None
    raw = _verified_bytes(save)               # round-trip check, raises StudioError
    if target.exists():
        try:
            backups.create(target.read_bytes(), "pre-save", target.name)
        except OSError as e:
            raise StudioError("error.file.read", str(e), path=str(target)) from e
    try:
        atomic_write(target, raw)
    except OSError as e:
        raise StudioError("error.save.write_failed", str(e), path=str(target)) from e
    log.info("imported json -> %s (%d bytes)", target.name, len(raw))
    return target, warnings
