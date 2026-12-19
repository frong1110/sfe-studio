# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import StudioError


def test_open_backs_up_original_and_parses(session, save_bytes, tmp_path):
    p = tmp_path / "SAVE_DATA"
    raw = save_bytes("kr")
    p.write_bytes(raw)
    opened = session.open(p)
    assert str(opened.save.cc) == "kr" and session.has_save and not session.modified
    assert session.backups.read(opened.open_backup) == raw
    assert opened.save.save_path is None  # upstream must never write by itself


def test_open_garbage_fails_cleanly_but_is_backed_up(session, tmp_path):
    p = tmp_path / "bad"
    p.write_bytes(b"not a save file at all" * 10)
    with pytest.raises(StudioError) as e:
        session.open(p)
    assert e.value.message_key in ("error.save.cant_detect_region", "error.save.parse_failed")
    assert not session.has_save
    assert len(session.backups.list()) == 1  # original protected even though unreadable


def test_open_missing_and_empty(session, tmp_path):
    with pytest.raises(StudioError) as e:
        session.open(tmp_path / "nope")
    assert e.value.message_key == "error.file.read"
    (tmp_path / "empty").write_bytes(b"")
    with pytest.raises(StudioError) as e:
        session.open(tmp_path / "empty")
    assert e.value.message_key == "error.save.empty"


def test_failed_open_keeps_previous_save(opened, tmp_path):
    before = opened.save
    (tmp_path / "bad").write_bytes(b"x" * 50)
    with pytest.raises(StudioError):
        opened.open(tmp_path / "bad")
    assert opened.save is before


def test_ignore_parse_error_config_is_forced_off_and_restored(core, session, tmp_path):
    from bcsfe_studio.service import save_service

    key = core.ConfigKey.IGNORE_PARSE_ERROR
    core.core_data.config.config[key] = True
    try:
        with save_service._strict_parse():
            assert core.core_data.config.config[key] is False
        assert core.core_data.config.config[key] is True
    finally:
        core.core_data.config.config[key] = False


def test_save_roundtrip_edit_and_reopen(opened, tmp_path):
    from bcsfe_studio.service.features.currency import CurrencyService

    CurrencyService(opened).set("xp", 12345)
    assert opened.modified
    target = opened.save_to_disk()
    assert not opened.modified
    assert target == tmp_path / "SAVE_DATA"
    opened.open(target)
    assert opened.save.xp == 12345
    assert any(i.label == "pre-save" for i in opened.backups.list())


def test_save_failure_preserves_original_file(opened, monkeypatch):
    from bcsfe_studio.service.features.currency import CurrencyService

    CurrencyService(opened).set("xp", 777)
    original_on_disk = opened.path.read_bytes()

    real = __import__("os").replace

    def boom(src, dst):
        if str(dst).endswith("SAVE_DATA"):  # let the pre-save backup succeed, fail the save
            raise OSError("no space left on device")
        real(src, dst)

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(StudioError) as e:
        opened.save_to_disk()
    assert e.value.message_key == "error.save.write_failed"
    assert opened.path.read_bytes() == original_on_disk
    assert opened.modified  # still unsaved -> user is not told "saved"


def test_serialize_failure_never_touches_disk(opened, monkeypatch):
    original_on_disk = opened.path.read_bytes()
    monkeypatch.setattr(type(opened.save), "to_data",
                        lambda self: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(StudioError) as e:
        opened.save_to_disk()
    assert e.value.message_key == "error.save.serialize_failed"
    assert opened.path.read_bytes() == original_on_disk


def test_save_as_new_path_and_manual_backup(opened, tmp_path):
    out = tmp_path / "sub" / "copy"
    assert opened.save_to_disk(out) == out and out.exists()
    assert opened.path == out
    info = opened.manual_backup()
    assert info.label == "manual"


def test_close_clears_everything(opened):
    opened.close()
    assert not opened.has_save
    with pytest.raises(StudioError):
        _ = opened.save


def test_backup_failure_blocks_save(opened, monkeypatch):
    from bcsfe_studio.service.features.currency import CurrencyService

    CurrencyService(opened).set("xp", 5)
    on_disk = opened.path.read_bytes()
    monkeypatch.setattr("os.replace", lambda *_a: (_ for _ in ()).throw(OSError("x")))
    with pytest.raises(StudioError) as e:
        opened.save_to_disk()
    assert e.value.message_key == "error.backup.failed"  # no backup -> no overwrite
    assert opened.path.read_bytes() == on_disk


def test_verification_survives_os_that_cannot_timestamp_epoch_dates(core, save_bytes, monkeypatch):
    """Windows raises OSError [Errno 22] from naive `datetime.timestamp()` at/before the epoch
    (empty synthetic saves have that date). Simulate it on any OS."""
    import datetime

    from bcsfe_studio.service.save_service import SaveService, parse_bytes, save_to_dict

    class WindowsDate(datetime.datetime):
        def timestamp(self):  # noqa: D102
            raise OSError(22, "Invalid argument")

    save = parse_bytes(save_bytes())
    for name in ("date", "date_2", "date_3", "date_4"):          # every date upstream timestamps
        d = getattr(save, name)
        setattr(save, name, WindowsDate(d.year, d.month, d.day, d.hour, d.minute, d.second))
    with pytest.raises(OSError):
        save.to_dict()                                       # the upstream behaviour we work around
    plain = save_to_dict(save)                               # no exception, and the dates are restored
    assert all(isinstance(getattr(save, n), WindowsDate) for n in ("date", "date_2", "date_3", "date_4"))
    assert plain["date"] == 0.0 and plain["date_4"] == 0.0
    import pathlib
    import tempfile

    from bcsfe_studio.service.backup_service import BackupService

    svc = SaveService(BackupService(pathlib.Path(tempfile.mkdtemp())))
    assert svc.serialize_verified(save)                      # verification no longer fails
