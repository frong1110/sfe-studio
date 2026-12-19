# SPDX-License-Identifier: GPL-3.0-or-later
import pytest


@pytest.fixture
def save_bytes(core):
    """Synthetic (empty) save of a given region; never real user data."""
    def make(cc="en", gv=150000) -> bytes:
        sf = core.SaveFile(cc=core.CountryCode(cc), gv=core.GameVersion(gv))
        return sf.to_data().data
    return make


@pytest.fixture
def session(core, tmp_path):
    from bcsfe_studio.service.backup_service import BackupService
    from bcsfe_studio.service.session import SessionContext

    return SessionContext(BackupService(tmp_path / "bk", max_backups=50))


@pytest.fixture
def opened(session, save_bytes, tmp_path):
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(save_bytes())
    session.open(p)
    return session
