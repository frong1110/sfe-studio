# SPDX-License-Identifier: GPL-3.0-or-later
"""Backups of raw save bytes. Independent of parsing, so even unreadable files are protected.

File name: <YYYY-mm-dd_HH-MM-SS>__<label>__<sha12>__<original name>.bak under backups_dir().
"""

from __future__ import annotations

import datetime
import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

from bcsfe_studio import paths
from bcsfe_studio.service.errors import StudioError

_NAME = re.compile(r"^(\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d)__([a-z\-]+)__([0-9a-f]{12})__(.*)\.bak$")
LABELS = ("open", "pre-save", "manual", "pre-restore", "recovery", "transfer")


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    time: datetime.datetime
    label: str
    sha: str
    original_name: str
    size: int


def atomic_write(dest: Path, data: bytes) -> None:
    """Write `data` to `dest` so that `dest` is either fully old or fully new, never partial."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


class BackupService:
    def __init__(self, root: Path | None = None, max_backups: int = 50) -> None:
        self.root = root or paths.backups_dir()
        self.max_backups = max_backups
        self.root.mkdir(parents=True, exist_ok=True)

    def create(self, data: bytes, label: str, original_name: str = "SAVE_DATA") -> BackupInfo:
        if label not in LABELS:
            raise ValueError(label)
        sha = hashlib.sha256(data).hexdigest()[:12]
        # identical content already backed up (same label) -> reuse, do not spam
        for info in self.list():
            if info.sha == sha and info.label == label and info.original_name == original_name:
                return info
        now = datetime.datetime.now()
        stamp = now.strftime("%Y-%m-%d_%H-%M-%S")
        safe = re.sub(r'[\\/:*?"<>|]', "_", original_name)
        dest = self.root / f"{stamp}__{label}__{sha}__{safe}.bak"
        n = 1
        while dest.exists():  # two backups within one second
            dest = self.root / f"{stamp}__{label}__{sha}__{safe}.{n}.bak"
            n += 1
        try:
            atomic_write(dest, data)
        except OSError as e:
            raise StudioError("error.backup.failed", str(e)) from e
        self.prune()
        return self._info(dest)  # type: ignore[return-value]

    def _info(self, path: Path) -> BackupInfo | None:
        m = _NAME.match(path.name)
        if not m:
            return None
        try:
            t = datetime.datetime.strptime(m.group(1), "%Y-%m-%d_%H-%M-%S")
            size = path.stat().st_size
        except (ValueError, OSError):
            return None
        return BackupInfo(path, t, m.group(2), m.group(3), m.group(4), size)

    def list(self) -> list[BackupInfo]:
        infos = [i for p in self.root.glob("*.bak") if (i := self._info(p))]
        return sorted(infos, key=lambda i: (i.time, i.path.name), reverse=True)

    def read(self, info: BackupInfo) -> bytes:
        try:
            data = info.path.read_bytes()
        except OSError as e:
            raise StudioError("error.backup.read", str(e)) from e
        if hashlib.sha256(data).hexdigest()[:12] != info.sha:
            raise StudioError("error.backup.corrupt", info.path.name, name=info.path.name)
        return data

    def restore(self, info: BackupInfo, target: Path) -> None:
        """Write the backup over `target`. Current target content is backed up first."""
        data = self.read(info)
        if target.exists():
            self.create(target.read_bytes(), "pre-restore", target.name)
        try:
            atomic_write(target, data)
        except OSError as e:
            raise StudioError("error.save.write_failed", str(e)) from e

    def delete(self, info: BackupInfo) -> None:
        info.path.unlink(missing_ok=True)

    def prune(self) -> None:
        if self.max_backups <= 0:
            return
        for info in self.list()[self.max_backups:]:
            try:
                info.path.unlink()
            except OSError:
                pass
