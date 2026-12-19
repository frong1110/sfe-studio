# SPDX-License-Identifier: GPL-3.0-or-later
"""Open / validate / atomically write save files. Never uses SaveFile.to_file()
(it swallows write errors, see docs/ANALYSIS.md R3)."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bcsfe_studio.service.backup_service import BackupInfo, BackupService, atomic_write
from bcsfe_studio.service.errors import StudioError

log = logging.getLogger(__name__)


@dataclass
class OpenedSave:
    path: Path | None
    save: Any  # bcsfe.core.SaveFile
    original: bytes
    open_backup: BackupInfo | None = None
    warnings: list[str] = field(default_factory=list)  # i18n keys


class _EpochSafeDate:
    """Stand-in for `SaveFile.date` whose `timestamp()` never calls the OS.

    Upstream `to_dict()` does `self.date.timestamp()`. On Windows that raises
    `OSError: [Errno 22]` for naive local dates at/before the epoch (found by the first real
    Windows CI run: an empty synthetic save has date 1970-01-01), which would make every
    verification of such a save fail. The value is only used for comparison / JSON, and is the
    same number the OS would return on a UTC machine.
    """

    def __init__(self, date: Any) -> None:
        self._date = date

    def timestamp(self) -> float:
        import datetime

        return (self._date - datetime.datetime(1970, 1, 1)).total_seconds()


_DATE_FIELDS = ("date", "date_2", "date_3", "date_4")      # every `.timestamp()` in SaveFile.to_dict


def save_to_dict(save: Any) -> dict[str, Any]:
    """`SaveFile.to_dict()` that also works for epoch-era dates on Windows."""
    try:
        return save.to_dict()
    except OSError:
        originals = {n: getattr(save, n) for n in _DATE_FIELDS if hasattr(save, n)}
        for name, value in originals.items():
            setattr(save, name, _EpochSafeDate(value))
        try:
            return save.to_dict()
        finally:
            for name, value in originals.items():
                setattr(save, name, value)


@contextlib.contextmanager
def _strict_parse() -> Iterator[None]:
    """Force IGNORE_PARSE_ERROR off in memory only (partial loads can corrupt on save)."""
    from bcsfe import core

    cfg = core.core_data.config
    key = core.ConfigKey.IGNORE_PARSE_ERROR
    previous = cfg.config.get(key)
    cfg.config[key] = False
    try:
        yield
    finally:
        if previous is None:
            cfg.config.pop(key, None)
        else:
            cfg.config[key] = previous


def parse_bytes(data: bytes, cc: Any = None) -> Any:
    from bcsfe import core

    with _strict_parse():
        try:
            return core.SaveFile(core.Data(data), cc)
        except core.CantDetectSaveCCError as e:
            raise StudioError("error.save.cant_detect_region", str(e)) from e
        except core.SaveError as e:
            raise StudioError("error.save.parse_failed", f"{e}: {e.__cause__!r}") from e
        except Exception as e:  # upstream may raise anything on malformed data
            raise StudioError("error.save.parse_failed", repr(e)) from e


def serialize_verified(save: Any) -> bytes:
    """Serialize and prove the result parses back to the same content."""
    try:
        data = save.to_data().data
    except Exception as e:
        raise StudioError("error.save.serialize_failed", repr(e)) from e
    again = parse_bytes(data, save.cc)
    if save_to_dict(again) != save_to_dict(save):
        raise StudioError("error.save.verify_failed")
    return data


class SaveService:
    def __init__(self, backups: BackupService) -> None:
        self.backups = backups

    def open(self, path: Path, cc: Any = None) -> OpenedSave:
        try:
            raw = path.read_bytes()
        except OSError as e:
            raise StudioError("error.file.read", str(e), path=str(path)) from e
        if not raw:
            raise StudioError("error.save.empty", path=str(path))
        # protect the original BEFORE trying to parse it
        backup = self.backups.create(raw, "open", path.name)
        save = parse_bytes(raw, cc)
        save.save_path = None  # never let upstream write by itself
        opened = OpenedSave(path, save, raw, backup)
        log.info("opened save region=%s version=%s size=%d", save.cc, save.game_version, len(raw))
        return opened

    def serialize_verified(self, save: Any) -> bytes:
        return serialize_verified(save)

    def write(self, opened: OpenedSave, target: Path | None = None) -> Path:
        """Validate, back up the existing target, then replace it atomically.

        On ANY failure the existing file is left untouched.
        """
        target = target or opened.path
        if target is None:
            raise StudioError("error.save.no_target")
        data = self.serialize_verified(opened.save)
        if target.exists():
            try:
                self.backups.create(target.read_bytes(), "pre-save", target.name)
            except OSError as e:
                raise StudioError("error.file.read", str(e), path=str(target)) from e
        try:
            atomic_write(target, data)
        except OSError as e:
            raise StudioError("error.save.write_failed", str(e), path=str(target)) from e
        opened.path = target
        opened.original = data
        log.info("saved %d bytes to %s", len(data), target.name)
        return target
