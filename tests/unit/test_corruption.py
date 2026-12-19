# SPDX-License-Identifier: GPL-3.0-or-later
"""Data-corruption prevention: fuzzed input and simulated interruption (Phase 5).

Synthetic saves only; the RNG is seeded so any failure reproduces.
"""

from __future__ import annotations

import json
import os
import random

import pytest

from bcsfe_studio.service import backup_service
from bcsfe_studio.service.backup_service import BackupService, atomic_write
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.save_service import parse_bytes

SEED = 20261219


def _only_studio_errors(data: bytes) -> bool:
    """True if parse succeeded; False if it was rejected cleanly. Anything else fails the test."""
    try:
        parse_bytes(data)
    except StudioError:
        return False
    return True


def test_truncated_saves_are_rejected_or_parse_cleanly(core, save_bytes):
    raw = save_bytes()
    rng = random.Random(SEED)
    cuts = sorted({0, 1, 3, 4, 10, len(raw) - 1, *(rng.randrange(len(raw)) for _ in range(40))})
    for n in cuts:
        # must never raise a raw exception; a truncated file must not be silently accepted as the
        # original (the trailing hash/length check makes that impossible for real truncation)
        assert not _only_studio_errors(raw[:n]), f"truncation at {n} was accepted"


def test_bit_flips_never_crash_and_never_hide_corruption(core, save_bytes):
    raw = save_bytes()
    rng = random.Random(SEED + 1)
    accepted = 0
    for _ in range(60):
        b = bytearray(raw)
        for _ in range(rng.choice((1, 1, 2, 8))):
            b[rng.randrange(len(b))] ^= 1 << rng.randrange(8)
        if _only_studio_errors(bytes(b)):
            accepted += 1
    # the save carries a checksum: flips must (almost) always be detected
    assert accepted == 0


def test_random_garbage_is_rejected(core):
    rng = random.Random(SEED + 2)
    for size in (1, 7, 64, 4096, 100_000):
        assert not _only_studio_errors(rng.randbytes(size))


@pytest.mark.parametrize("stage", ["write", "fsync", "replace"])
def test_interrupted_atomic_write_keeps_old_file_and_leaves_no_temp(tmp_path, monkeypatch, stage):
    dest = tmp_path / "SAVE_DATA"
    dest.write_bytes(b"OLD-CONTENT")
    real_fsync, real_replace = os.fsync, os.replace

    def boom(*_a, **_k):
        raise OSError(f"simulated failure at {stage}")

    if stage == "write":
        monkeypatch.setattr(backup_service.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("x")))
        # fail while the temp file is being written
        orig_open = open

        class Failing:
            def __init__(self, f):
                self.f = f

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.f.close()

            def write(self, _d):
                raise OSError("disk full")

        monkeypatch.setattr("builtins.open", lambda p, m="r", *a, **k: Failing(orig_open(p, m, *a, **k))
                            if str(p).endswith(".tmp") else orig_open(p, m, *a, **k))
    elif stage == "fsync":
        monkeypatch.setattr(backup_service.os, "fsync", boom)
    else:
        monkeypatch.setattr(backup_service.os, "fsync", real_fsync)
        monkeypatch.setattr(backup_service.os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(dest, b"NEW-CONTENT")
    monkeypatch.undo()
    assert dest.read_bytes() == b"OLD-CONTENT"
    assert [p.name for p in tmp_path.iterdir()] == ["SAVE_DATA"]       # temp file cleaned up
    assert real_replace is os.replace


def test_leftover_temp_from_a_crash_does_not_block_or_corrupt(tmp_path):
    dest = tmp_path / "SAVE_DATA"
    dest.write_bytes(b"OLD")
    (tmp_path / f".SAVE_DATA.{os.getpid()}.tmp").write_bytes(b"HALF-WRITT")   # crash remnant
    atomic_write(dest, b"NEW")
    assert dest.read_bytes() == b"NEW"


def test_save_never_replaces_file_with_unverified_data(opened, monkeypatch):
    """If the serialized bytes do not parse back to the same content, disk is untouched."""
    path = opened.path
    before = path.read_bytes()
    from bcsfe_studio.service import save_service

    real = save_service.parse_bytes

    def tampered(data, cc=None):
        sf = real(data, cc)
        sf.catfood = (sf.catfood or 0) + 1
        return sf

    monkeypatch.setattr(save_service, "parse_bytes", tampered)
    with pytest.raises(StudioError):
        opened.save_to_disk()
    assert path.read_bytes() == before


def test_every_save_path_failure_is_a_studio_error_and_keeps_original(opened, monkeypatch, tmp_path):
    path = opened.path
    before = path.read_bytes()

    def boom(*_a, **_k):
        raise OSError("simulated")

    monkeypatch.setattr("bcsfe_studio.service.save_service.atomic_write", boom)
    with pytest.raises(StudioError):
        opened.save_to_disk()
    assert path.read_bytes() == before
    assert not list(tmp_path.glob(".*.tmp"))


def test_backup_survives_interrupted_listing_and_corrupt_files(tmp_path):
    bk = BackupService(tmp_path / "bk")
    info = bk.create(b"payload-1", "manual", "SAVE_DATA")
    # remnants of a crash inside the backup folder must not break listing/creating
    (tmp_path / "bk" / "garbage.tmp").write_bytes(b"x")
    (tmp_path / "bk" / "garbage.json").write_text("{not json", encoding="utf-8")
    assert any(i.sha == info.sha for i in bk.list())
    bk.create(b"payload-2", "manual", "SAVE_DATA")


def test_json_import_fuzz_never_writes_a_bad_save(core, save_bytes, tmp_path):
    from bcsfe_studio.service.json_io import export_json, import_json

    bk = BackupService(tmp_path / "bk")
    sf = parse_bytes(save_bytes())
    good = tmp_path / "good.json"
    export_json(sf, good)
    doc = json.loads(good.read_text(encoding="utf-8"))
    rng = random.Random(SEED + 3)
    keys = list(doc)
    target = tmp_path / "IMPORTED"
    for i in range(30):
        bad = json.loads(json.dumps(doc))
        k = rng.choice(keys)
        mode = rng.choice(("delete", "null", "string", "list"))
        if mode == "delete":
            bad.pop(k, None)
        elif mode == "null":
            bad[k] = None
        elif mode == "string":
            bad[k] = "garbage"
        else:
            bad[k] = [1, "x", None]
        p = tmp_path / f"bad{i}.json"
        p.write_text(json.dumps(bad), encoding="utf-8")
        target.unlink(missing_ok=True)
        try:
            import_json(p, bk, target)
        except StudioError:
            assert not target.exists()                          # rejected: nothing written
        else:
            parse_bytes(target.read_bytes())                    # accepted: must be a valid save
    for text in ("", "[]", "{", "null", "\x00\x00"):
        p = tmp_path / "x.json"
        p.write_text(text, encoding="utf-8")
        with pytest.raises(StudioError):
            import_json(p, bk, tmp_path / "NOPE")
        assert not (tmp_path / "NOPE").exists()
