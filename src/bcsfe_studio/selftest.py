# SPDX-License-Identifier: GPL-3.0-or-later
"""`python -m bcsfe_studio --selftest`: headless check used by CI on the built EXE.

Initialises core in a temporary data dir (non-ASCII path on purpose), then runs the real
service flow on a synthetic save: write -> open (auto backup) -> edit -> save -> reopen.
Returns 0 on success. Never touches real user data or the network.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def run() -> int:
    with tempfile.TemporaryDirectory(prefix="sfe-자체검사-") as tmp:
        os.environ["SFE_STUDIO_HOME"] = tmp
        from bcsfe_studio.service import bootstrap

        bootstrap.init_core()
        from bcsfe import core
        from bcsfe_studio.service.backup_service import BackupService
        from bcsfe_studio.service.features.currency import CurrencyService
        from bcsfe_studio.service.session import SessionContext

        sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
        data = sf.to_data()
        ok = core.SaveFile(data).to_data().data == data.data
        print(f"selftest core-roundtrip={'ok' if ok else 'FAIL'} bytes={len(data.data)}")

        path = Path(tmp) / "세이브 폴더" / "SAVE_DATA"
        path.parent.mkdir()
        path.write_bytes(data.data)
        session = SessionContext(BackupService(Path(tmp) / "백업"))
        session.open(path)
        CurrencyService(session).set("xp", 4242)
        session.save_to_disk()
        session.open(path)
        flow = (CurrencyService(session).get("xp") == 4242
                and any(i.label == "pre-save" for i in session.backups.list()))
        print(f"selftest edit-save-reopen={'ok' if flow else 'FAIL'}")

        # bundled legal/UI assets (the GPL text must ship with the EXE; the icon must load)
        from bcsfe_studio import i18n
        from bcsfe_studio.gui.pages.about_card import license_text

        assets = "GNU GENERAL PUBLIC LICENSE" in license_text()
        assets = assets and (Path(__file__).resolve().parent / "assets" / "icon.svg").is_file()
        assets = assets and i18n.load("ko").get("nav.dashboard") == "대시보드"
        print(f"selftest assets={'ok' if assets else 'FAIL'}")
        return 0 if ok and flow and assets else 1
