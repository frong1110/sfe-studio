# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.recovery import RecoveryService


@pytest.fixture
def valid_bytes(core):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    return sf.to_data().data


def test_write_pending_discard(tmp_path):
    r = RecoveryService(tmp_path / "rec")
    assert r.pending() is None
    r.write(b"abc", "SAVE_DATA")
    d = r.pending()
    assert d and d.original == "SAVE_DATA" and d.size == 3 and d.saved_at > 0
    r.discard()
    assert r.pending() is None
    r.discard()                                   # idempotent


def test_corrupt_meta_is_ignored(tmp_path):
    r = RecoveryService(tmp_path)
    r.write(b"abc")
    r.meta_file.write_text("{not json")
    assert r.pending() is None


def test_export_verifies_and_writes(tmp_path, valid_bytes):
    r = RecoveryService(tmp_path / "rec")
    r.write(valid_bytes, "S")
    out = r.export(tmp_path / "x" / "out")
    assert out.read_bytes() == valid_bytes
    r.write(b"garbage", "S")
    target = tmp_path / "bad"
    with pytest.raises(StudioError):
        r.export(target)
    assert not target.exists()
