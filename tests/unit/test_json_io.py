# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.json_io import export_dict, export_json, import_json, read_json


@pytest.fixture
def opened(core, session, tmp_path):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.catfood, sf.xp = 1234, 99
    sf.inquiry_code, sf.password_refresh_token = "SECRETCODE", "SECRETTOKEN"
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    session.open(p)
    session.save.inquiry_code, session.save.password_refresh_token = "SECRETCODE", "SECRETTOKEN"
    return session


def test_export_excludes_credentials_by_default(opened, tmp_path):
    out = export_json(opened.save, tmp_path / "a.json")
    text = out.read_text(encoding="utf-8")
    assert "SECRETCODE" not in text and "SECRETTOKEN" not in text
    assert json.loads(text)["catfood"] == 1234
    full = export_json(opened.save, tmp_path / "b.json", include_credentials=True)
    assert "SECRETCODE" in full.read_text(encoding="utf-8")
    assert opened.save.inquiry_code == "SECRETCODE"     # the live save is not modified
    assert export_dict(opened.save)["inquiry_code"] == ""


def test_roundtrip_import(opened, tmp_path):
    j = export_json(opened.save, tmp_path / "a.json", include_credentials=True)
    target = tmp_path / "out" / "SAVE_DATA"
    path, warnings = import_json(j, opened.backups, target)
    assert warnings == [] and path == target and target.stat().st_size > 0
    opened.open(target)
    assert opened.save.catfood == 1234 and opened.save.xp == 99
    assert opened.save.inquiry_code == "SECRETCODE"


def test_import_backs_up_existing_target_and_warns_on_version(opened, tmp_path):
    j = export_json(opened.save, tmp_path / "a.json")
    d = json.loads(j.read_text(encoding="utf-8"))
    d["editor_version"] = "0.0.1"
    j.write_text(json.dumps(d), encoding="utf-8")
    target = tmp_path / "exists"
    target.write_bytes(b"old content")
    _p, warnings = import_json(j, opened.backups, target)
    assert warnings == ["json.warning.version"]
    assert any(b.label == "pre-save" and b.size == len(b"old content")
               for b in opened.backups.list())
    assert target.read_bytes() != b"old content"


@pytest.mark.parametrize("content", ["not json", "[1,2]", '{"catfood": 1}', ""])
def test_bad_json_is_rejected_and_target_untouched(opened, tmp_path, content):
    j = tmp_path / "bad.json"
    j.write_text(content, encoding="utf-8")
    target = tmp_path / "t"
    target.write_bytes(b"keep")
    with pytest.raises(StudioError):
        import_json(j, opened.backups, target)
    assert target.read_bytes() == b"keep"


def test_corrupt_fields_do_not_overwrite(opened, tmp_path):
    j = export_json(opened.save, tmp_path / "a.json")
    d = json.loads(j.read_text(encoding="utf-8"))
    d["cats"] = "garbage"
    j.write_text(json.dumps(d), encoding="utf-8")
    target = tmp_path / "t"
    target.write_bytes(b"keep")
    with pytest.raises(StudioError):
        import_json(j, opened.backups, target)
    assert target.read_bytes() == b"keep"
    assert read_json(j)["cc"]
