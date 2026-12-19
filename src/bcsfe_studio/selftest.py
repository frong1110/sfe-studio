# SPDX-License-Identifier: GPL-3.0-or-later
"""`python -m bcsfe_studio --selftest`: headless check used by CI on the built EXE.

Initialises core in a temporary data dir and round-trips a synthetic save.
Returns 0 on success. Never touches real user data or the network.
"""

from __future__ import annotations

import os
import tempfile


def run() -> int:
    with tempfile.TemporaryDirectory(prefix="sfe-selftest-") as tmp:
        os.environ["SFE_STUDIO_HOME"] = tmp
        from bcsfe_studio.service import bootstrap

        bootstrap.init_core()
        from bcsfe import core

        sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
        data = sf.to_data()
        again = core.SaveFile(data)
        ok = again.to_data().data == data.data
        print(f"selftest core={'ok' if ok else 'FAIL'} bytes={len(data.data)}")
        return 0 if ok else 1
