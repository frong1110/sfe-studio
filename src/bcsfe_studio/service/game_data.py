# SPDX-License-Identifier: GPL-3.0-or-later
"""Game data management (upstream `manage_game_data`): list / download / delete data packs.

Data packs live in `<core data>/game_data/<cc>/<version>/` (marker file `downloaded`). Upstream's
`GameDataGetter` picks the pack for a save by version (exact, else the next higher downloaded
one, else it downloads the best match from the metadata). Studio adds explicit management:

* `downloaded()` lists packs with their size on disk (local only, no network);
* `available()` / `download()` are BLOCKING (run them in the TaskRunner);
* download streams the archive, extracts it into `<version>.partial` with tarfile's "data"
  filter (no path traversal / links outside the folder) and renames atomically, so an aborted
  download never leaves a half-extracted pack that looks complete;
* `used_for(save)` tells which local pack a save would use and whether it matches exactly
  (the editor shows a warning when it does not).
"""

from __future__ import annotations

import io
import logging
import shutil
import tarfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bcsfe_studio.service.errors import StudioError

log = logging.getLogger(__name__)

Progress = Callable[[int, int], None]        # (bytes done, total or 0)


@dataclass(frozen=True)
class Pack:
    cc: str
    version: str
    size: int


@dataclass(frozen=True)
class Available:
    cc: str
    versions: list[str]          # ascending

    @property
    def latest(self) -> str | None:
        return self.versions[-1] if self.versions else None


def _vkey(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.split("."))
    except ValueError:
        return (0,)


def root() -> Path:
    from bcsfe.core.server.game_data_getter import GameDataGetter

    return Path(str(GameDataGetter.get_game_data_dir().path))


def _size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


# A pack is extracted once and never modified (it is renamed into place), so its size can be
# cached by path + marker mtime. Walking ~80k files on every UI refresh took ~0.8 s.
_SIZE_CACHE: dict[tuple[str, int], int] = {}


def _cached_size(v: Path) -> int:
    try:
        key = (str(v), (v / "downloaded").stat().st_mtime_ns)
    except OSError:
        return _size(v)
    if key not in _SIZE_CACHE:
        _SIZE_CACHE[key] = _size(v)
    return _SIZE_CACHE[key]


def downloaded(sizes: bool = True) -> list[Pack]:
    base = root()
    out: list[Pack] = []
    if not base.exists():
        return out
    for cc_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        for v in cc_dir.iterdir():
            if v.is_dir() and not v.name.endswith(".partial") and (v / "downloaded").exists():
                out.append(Pack(cc_dir.name, v.name, _cached_size(v) if sizes else 0))
    return sorted(out, key=lambda p: (p.cc, _vkey(p.version)))


def delete(cc: str, version: str) -> None:
    p = root() / cc / version
    if p.parent.parent != root() or not p.is_dir():
        raise StudioError("gamedata.error.not_found", f"{cc}/{version}")
    shutil.rmtree(p)


def delete_old(keep: int) -> int:
    """Keep the newest `keep` packs per region; returns how many were deleted."""
    if keep < 1:
        raise StudioError("error.value.range", str(keep), min=1, max=99)
    n = 0
    by_cc: dict[str, list[Pack]] = {}
    for p in downloaded():
        by_cc.setdefault(p.cc, []).append(p)
    for cc, packs in by_cc.items():
        for p in packs[:-keep]:                     # ascending -> oldest first
            delete(cc, p.version)
            n += 1
    return n


def fetch_metadata() -> dict[str, Any]:
    """BLOCKING. Version list of the configured game data repo (falls back to the mirror)."""
    return _metadata()


def _metadata() -> dict[str, Any]:
    from bcsfe import core
    from bcsfe_studio.service.features.cats import ensure_game_data_repo

    try:
        ensure_game_data_repo()
    except Exception:
        log.exception("could not select a game data repo")
    resp = core.RequestHandler(core.GameDataGetter.repo_url()).get()
    if resp is None:
        raise StudioError("gamedata.error.offline")
    try:
        data = resp.json()
    except ValueError as e:
        raise StudioError("gamedata.error.metadata", str(e)) from e
    if not isinstance(data, dict) or "versions" not in data:
        raise StudioError("gamedata.error.metadata")
    return data


def available(meta: dict[str, Any] | None = None) -> list[Available]:
    meta = meta or _metadata()
    return [Available(cc, sorted(v, key=_vkey)) for cc, v in sorted(meta["versions"].items())]


def download(cc: str, version: str, progress: Progress | None = None,
             meta: dict[str, Any] | None = None, fetch: Callable[..., Any] | None = None) -> Pack:
    """Blocking. Re-downloading an existing pack replaces it."""
    import requests

    meta = meta or _metadata()
    name = meta["versions"].get(cc, {}).get(version)
    if not name or "/" in name or ".." in name:
        raise StudioError("gamedata.error.unknown_version", f"{cc}/{version}")
    url = str(meta["base_url"]) + name
    get = fetch or (lambda u: requests.get(u, stream=True, timeout=(15, 120)))
    try:
        resp = get(url)
    except requests.RequestException as e:
        raise StudioError("gamedata.error.offline", str(e)) from e
    if resp.status_code != 200:
        raise StudioError("gamedata.error.http", f"{resp.status_code} {url}",
                          code=resp.status_code)
    total = int(resp.headers.get("Content-Length") or 0)
    buf = io.BytesIO()
    done = 0
    try:
        for chunk in resp.iter_content(chunk_size=1 << 20):
            buf.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    except requests.RequestException as e:
        raise StudioError("gamedata.error.offline", str(e)) from e
    if total and done != total:
        raise StudioError("gamedata.error.incomplete", f"{done}/{total}")
    buf.seek(0)
    cc_dir = root() / cc
    tmp, final = cc_dir / f"{version}.partial", cc_dir / version
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        with tarfile.open(fileobj=buf, mode="r:xz") as tf:
            tf.extractall(tmp, filter="data")
        (tmp / "downloaded").write_bytes(b"")
        shutil.rmtree(final, ignore_errors=True)
        tmp.rename(final)
    except (tarfile.TarError, OSError, EOFError) as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise StudioError("gamedata.error.extract", str(e)) from e
    _SIZE_CACHE.clear()
    return Pack(cc, version, _size(final))


def used_for(cc: str, game_version: int) -> tuple[str | None, bool]:
    """Local pack upstream would use for a save: (version, exact). None if nothing suitable."""
    best: tuple[str, int] | None = None
    for p in downloaded(sizes=False):
        if p.cc != cc:
            continue
        parts = _vkey(p.version)
        v = parts[0] * 10000 + (parts[1] if len(parts) > 1 else 0) * 100 + (
            parts[2] if len(parts) > 2 else 0)
        if v >= game_version and (best is None or v < best[1]):
            best = (p.version, v)
    if best is None:
        return None, False
    return best[0], best[1] == game_version
