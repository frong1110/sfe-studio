# SPDX-License-Identifier: GPL-3.0-or-later
import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def studio_home(tmp_path_factory):
    """Never touch real user data: all Studio/core data goes to a temp dir."""
    home = tmp_path_factory.mktemp("sfe_home")
    os.environ["SFE_STUDIO_HOME"] = str(home)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return home


@pytest.fixture(scope="session")
def core(studio_home):
    from bcsfe_studio.service import bootstrap

    bootstrap.init_core()
    from bcsfe import core as c

    return c
