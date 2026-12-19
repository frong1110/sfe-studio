# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.convert import ConvertService, parse_version, regions
from bcsfe_studio.service.errors import StudioError


@pytest.fixture
def svc(core, session, tmp_path):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    session.open(p)
    return ConvertService(session)


@pytest.mark.parametrize("text,value", [("16.0.0", 160000), ("12.1.2", 120102), ("9.5", 90500)])
def test_parse_version(core, text, value):
    assert parse_version(text) == value


@pytest.mark.parametrize("bad", ["", "x", "1", "1.2.3.4", "1..2", "100.0.0", "0.0.0", "-1.0"])
def test_parse_version_rejects(core, bad):
    with pytest.raises(StudioError):
        parse_version(bad)


def test_convert_version_backup_undo(svc, session):
    assert svc.current() == ("en", "15.0.0")
    before = len(session.backups.list())
    assert svc.convert_version("16.0.0") is True
    assert svc.current()[1] == "16.0.0" and session.modified
    assert len(session.backups.list()) >= before
    assert svc.convert_version("16.0.0") is False
    session.tracker.undo()
    assert svc.current()[1] == "15.0.0" and not session.modified
    session.tracker.redo()
    session.save_to_disk()
    session.open(session.path)
    assert ConvertService(session).current()[1] == "16.0.0"


def test_convert_region_applies_and_undoes(svc, session):
    assert "kr" in regions()
    assert svc.convert_region("kr") is True
    assert svc.current()[0] == "kr" and session.save.package_name is None
    assert svc.convert_region("kr") is False
    session.tracker.undo()
    assert svc.current()[0] == "en"
    with pytest.raises(StudioError):
        svc.convert_region("xx")


def test_failed_trial_changes_nothing(svc, session, monkeypatch):
    import bcsfe_studio.service.convert as c

    def boom(*_a, **_k):
        raise StudioError("convert.error.trial", "forced")
    monkeypatch.setattr(c, "_trial", boom)
    with pytest.raises(StudioError):
        svc.convert_version("16.0.0")
    with pytest.raises(StudioError):
        svc.convert_region("kr")
    assert svc.current() == ("en", "15.0.0") and not session.modified
