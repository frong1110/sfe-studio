# SPDX-License-Identifier: GPL-3.0-or-later
"""Cat icon cache at `%APPDATA%\\sfeStudio\\images\\cats` (D2).

Icons are PONOS-copyrighted game assets: never bundled or committed. They are fetched on
demand from the Battle Cats Fandom wiki (public MediaWiki API, polite delay, identifies
itself, resumable) or imported from a local folder the user already has. Files are named
`NNN_F.png` (NNN = 3-digit cat id, F = form 1..4). Ids >= 1000 have no wiki icon.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from bcsfe_studio import paths

log = logging.getLogger(__name__)

API = "https://battle-cats.fandom.com/api.php"
UA = "sfe-studio-icon-fetcher/0.1 (personal local cache; github.com/frong1110/sfe-studio)"
NAME = re.compile(r"^(\d{3})_([1-4])\.png$")


def icon_name(cat_id: int, form: int) -> str | None:
    """form is 0-based (0 normal .. 3 fourth). None when the wiki has no such naming."""
    if not 0 <= cat_id < 1000 or not 0 <= form <= 3:
        return None
    return f"{cat_id:03d}_{form + 1}.png"


class CatImageStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or (paths.images_dir() / "cats")

    def find(self, cat_id: int, form: int = 0) -> Path | None:
        """Best available icon for the form (falls back to lower forms)."""
        for f in range(min(form, 3), -1, -1):
            name = icon_name(cat_id, f)
            if name is None:
                return None
            p = self.root / name
            if p.is_file() and p.stat().st_size > 0:
                return p
        return None

    def count(self) -> int:
        return sum(1 for p in self.root.glob("*.png") if NAME.match(p.name)) if self.root.exists() else 0

    def import_folder(self, src: Path) -> int:
        """Copy NNN_F.png files from a local folder (e.g. a zip the user extracted)."""
        self.root.mkdir(parents=True, exist_ok=True)
        n = 0
        for p in Path(src).iterdir():
            if NAME.match(p.name) and p.is_file():
                shutil.copyfile(p, self.root / p.name)
                n += 1
        return n

    # --- network (blocking: run in a worker) ------------------------------------------
    @staticmethod
    def _get(url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - https only
            return r.read()

    def download_all(self, progress: Callable[[int, int], None] | None = None,
                     cancelled: Callable[[], bool] | None = None, delay: float = 0.2) -> tuple[int, int]:
        """Download every wiki icon not yet cached. Returns (downloaded, failed)."""
        self.root.mkdir(parents=True, exist_ok=True)
        todo: list[tuple[str, str]] = []
        cont: dict[str, str] = {}
        while True:
            q = {"action": "query", "list": "allimages", "aifrom": "000_", "ailimit": "500",
                 "aiprop": "url", "format": "json", **cont}
            data = json.loads(self._get(API + "?" + urllib.parse.urlencode(q)))
            for img in data["query"]["allimages"]:
                if NAME.match(img["name"]) and not (self.root / img["name"]).is_file():
                    todo.append((img["name"], img["url"].split("/revision/")[0]))
            if "continue" not in data:
                break
            cont = {"aicontinue": data["continue"]["aicontinue"]}
            time.sleep(delay)
        got = failed = 0
        for i, (name, url) in enumerate(todo):
            if cancelled and cancelled():
                break
            try:
                tmp = self.root / (name + ".part")
                tmp.write_bytes(self._get(url))
                tmp.replace(self.root / name)
                got += 1
            except Exception:  # noqa: BLE001
                failed += 1
                log.warning("icon download failed: %s", name)
            if progress:
                progress(i + 1, len(todo))
            time.sleep(delay)
        return got, failed
