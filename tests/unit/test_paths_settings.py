# SPDX-License-Identifier: GPL-3.0-or-later
from bcsfe_studio import paths
from bcsfe_studio.settings import Settings


def test_data_dir_is_overridable_and_named_sfeStudio(monkeypatch, tmp_path):
    monkeypatch.delenv("SFE_STUDIO_HOME", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert paths.data_dir().name == "sfeStudio"


def test_settings_roundtrip_and_corruption(monkeypatch, tmp_path):
    monkeypatch.setenv("SFE_STUDIO_HOME", str(tmp_path / "ko_사용자"))  # non-ASCII path
    s = Settings()
    assert s.get("theme") == "dark"
    s.set("theme", "light")
    assert Settings().get("theme") == "light"
    paths.settings_file().write_text("{broken", encoding="utf-8")
    assert Settings().get("theme") == "dark"  # corrupted -> defaults, no crash
