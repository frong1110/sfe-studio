# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.backup_service import BackupService, atomic_write
from bcsfe_studio.service.errors import StudioError


def test_create_list_read_and_dedupe(tmp_path):
    svc = BackupService(tmp_path)
    a = svc.create(b"hello", "open", "SAVE_DATA")
    again = svc.create(b"hello", "open", "SAVE_DATA")
    assert a.path == again.path and len(svc.list()) == 1  # identical content not duplicated
    assert svc.read(a) == b"hello"
    b = svc.create(b"world", "manual", "SAVE_DATA")
    assert {i.label for i in svc.list()} == {"open", "manual"} and b.size == 5


def test_non_ascii_names(tmp_path):
    svc = BackupService(tmp_path / "백업")
    info = svc.create(b"x", "open", "세이브 데이터")
    assert svc.list()[0].original_name == "세이브 데이터" and svc.read(info) == b"x"


def test_corrupt_backup_detected(tmp_path):
    svc = BackupService(tmp_path)
    info = svc.create(b"hello", "open")
    info.path.write_bytes(b"tampered")
    with pytest.raises(StudioError) as e:
        svc.read(info)
    assert e.value.message_key == "error.backup.corrupt"


def test_prune_keeps_newest(tmp_path):
    svc = BackupService(tmp_path, max_backups=3)
    for i in range(6):
        svc.create(bytes([i]) * 4, "manual", "S")
    assert len(svc.list()) == 3


def test_restore_backs_up_current_target_first(tmp_path):
    svc = BackupService(tmp_path / "bk")
    target = tmp_path / "SAVE_DATA"
    target.write_bytes(b"current")
    old = svc.create(b"old", "manual", "SAVE_DATA")
    svc.restore(old, target)
    assert target.read_bytes() == b"old"
    assert any(i.label == "pre-restore" and svc.read(i) == b"current" for i in svc.list())


def test_atomic_write_failure_keeps_old_file(tmp_path, monkeypatch):
    f = tmp_path / "f"
    f.write_bytes(b"old")

    def boom(*_a):
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(OSError):
        atomic_write(f, b"new")
    assert f.read_bytes() == b"old"
    assert not list(tmp_path.glob(".*.tmp"))  # temp file cleaned up
