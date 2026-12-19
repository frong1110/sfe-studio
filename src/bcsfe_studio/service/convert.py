# SPDX-License-Identifier: GPL-3.0-or-later
"""Region / game-version conversion of the open save (Phase 4, slice 20). HIGH RISK.

Upstream (`cli/save_management.py: convert_save_cc / convert_save_gv`):
* version: `save_file.set_gv(GameVersion)` - only the version number changes;
* region: `save_file.set_cc(cc)` (also clears `package_name`) and then
  `ServerHandler(save_file).create_new_account()`.

Studio differences:
* the server step is **not performed** (server features wait for ROADMAP D1). A converted save
  therefore still carries the old account data and may be rejected by the game;
* before anything is applied, the change is tried on a deep copy: serialise, parse back with the
  target region/version, and compare. If that fails nothing is changed;
* the change is a tracked edit (undo/redo) and Studio first stores a backup of the file on disk;
* upstream core caches game data per save, so the caches are cleared on apply *and* undo.
"""

from __future__ import annotations

import copy
import logging
from typing import Any

from bcsfe_studio.service.changes import Composite, SetValue
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.session import SessionContext, reset_core_caches

log = logging.getLogger(__name__)

MIN_VERSION = 10000        # 1.0.0
MAX_VERSION = 999999       # 99.99.99


def regions() -> list[str]:
    from bcsfe import core

    return core.CountryCode.get_all_str()


def parse_version(text: str) -> int:
    """`12.1.2` / `12.1` -> int (120102 / 120100). Raises StudioError when malformed."""
    from bcsfe import core

    t = text.strip()
    parts = t.split(".")
    if not 2 <= len(parts) <= 3 or not all(p.isdigit() and len(p) <= 2 for p in parts):
        raise StudioError("convert.error.version_format", t)
    value = core.GameVersion.from_string(t).game_version
    if not MIN_VERSION <= value <= MAX_VERSION:
        raise StudioError("convert.error.version_range", t)
    return int(value)


def _trial(save: Any, *, gv: int | None = None, cc: str | None = None) -> None:
    """Apply the conversion to a copy and prove it still round-trips."""
    from bcsfe import core
    from bcsfe_studio.service.save_service import parse_bytes

    test = copy.deepcopy(save)
    if gv is not None:
        test.set_gv(core.GameVersion(gv))
    if cc is not None:
        test.set_cc(core.CountryCode(cc))
    try:
        raw = test.to_data().data
    except Exception as e:
        raise StudioError("convert.error.trial", repr(e)) from e
    try:
        again = parse_bytes(raw, test.cc)
    except StudioError as e:
        raise StudioError("convert.error.trial", e.detail or e.message_key) from e
    if again.game_version.game_version != test.game_version.game_version:
        raise StudioError("convert.error.trial", "version mismatch after reload")
    if str(again.cc) != str(test.cc):
        raise StudioError("convert.error.trial", "region mismatch after reload")


class ConvertService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    def current(self) -> tuple[str, str]:
        s = self.session.save
        return str(s.cc), s.game_version.to_string()

    def _backup(self) -> None:
        """Keep the bytes currently on disk before a risky change."""
        self.session.manual_backup()

    def convert_version(self, text: str) -> bool:
        save = self.session.save
        gv = parse_version(text)
        if gv == save.game_version.game_version:
            return False
        _trial(save, gv=gv)
        self._backup()
        from bcsfe import core

        cmd = SetValue("convert.gv", "convert.gv_label", lambda: save.game_version,
                       lambda v: setattr(save, "game_version", v), core.GameVersion(gv),
                       extra_apply=lambda *_: reset_core_caches(),
                       extra_revert=reset_core_caches)
        self.session.tracker.execute(Composite("convert.version", [cmd]))
        reset_core_caches()
        log.warning("game version converted to %s", text.strip())
        return True

    def convert_region(self, cc: str) -> bool:
        from bcsfe import core

        save = self.session.save
        if cc not in regions():
            raise StudioError("convert.error.region", cc)
        if cc == str(save.cc):
            return False
        _trial(save, cc=cc)
        self._backup()
        new_cc = core.CountryCode(cc)

        def get() -> tuple[Any, Any]:
            return save.cc, save.package_name

        def set_(v: tuple[Any, Any]) -> None:
            save.cc, save.package_name = v

        cmd = SetValue("convert.cc", "convert.cc_label", get, set_, (new_cc, None),
                       extra_apply=lambda *_: reset_core_caches(),
                       extra_revert=reset_core_caches)
        self.session.tracker.execute(Composite("convert.region", [cmd]))
        reset_core_caches()
        log.warning("region converted to %s (server account step not performed)", cc)
        return True
