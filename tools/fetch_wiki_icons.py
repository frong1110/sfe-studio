#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Download cat form icons (NNN_F.png) from the Battle Cats Fandom wiki.

Images are copyrighted game assets: they are saved ONLY to a local cache dir
(never commit them). Polite by design: identifies itself, sleeps between
requests, resumable (skips existing files), uses the public MediaWiki API.
Usage: python tools/fetch_wiki_icons.py OUT_DIR [--delay 0.3] [--limit N]
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://battle-cats.fandom.com/api.php"
UA = "sfe-studio-icon-fetcher/0.1 (personal local cache; contact via GitHub frong1110/sfe-studio)"
NAME = re.compile(r"^(\d{3})_([1-4])\.png$")  # unit id, form number (1=normal, 2=evolved, 3=true, 4=fourth; wiki naming)


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def list_icons(delay: float):
    cont = {}
    while True:
        q = {"action": "query", "list": "allimages", "aifrom": "000_", "ailimit": "500",
             "aiprop": "url", "format": "json", **cont}
        data = json.loads(get(API + "?" + urllib.parse.urlencode(q)))
        for img in data["query"]["allimages"]:
            if NAME.match(img["name"]):
                yield img["name"], img["url"]
        if "continue" not in data:
            return
        cont = {"aicontinue": data["continue"]["aicontinue"]}
        time.sleep(delay)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--delay", type=float, default=0.3)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    got = skipped = failed = 0
    for name, url in list_icons(a.delay):
        dest = out / name
        if dest.exists() and dest.stat().st_size > 0:
            skipped += 1
            continue
        try:
            dest.write_bytes(get(url.split("/revision/")[0]))
            got += 1
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"fail {name}: {e}", file=sys.stderr)
        time.sleep(a.delay)
        if a.limit and got >= a.limit:
            break
    print(f"downloaded={got} skipped={skipped} failed={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
