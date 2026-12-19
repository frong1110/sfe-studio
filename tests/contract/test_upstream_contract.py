# SPDX-License-Identifier: GPL-3.0-or-later
"""Fail loudly when an upstream sync changes something Studio relies on (docs/UPSTREAM.md)."""

import pytest

from bcsfe_studio.service import bootstrap


def test_guarded_color_functions_exist():
    from bcsfe.cli import color

    for name in bootstrap.GUARDED_COLOR_FUNCS:
        assert callable(getattr(color, name)), name


def test_bootstrap_never_imports_upstream_main():
    import sys

    assert "bcsfe.__main__" not in sys.modules  # it runs the CLI at import time


def test_core_entry_points(core):
    for name in ("SaveFile", "CountryCode", "GameVersion", "Data", "Path", "core_data",
                 "set_data_dir_path", "set_config_path", "set_log_path", "ConfigKey"):
        assert hasattr(core, name), name
    assert len(list(core.ConfigKey)) >= 21


def test_cache_attributes_we_reset_still_exist(core):
    for name in ("game_data_getter", "gatya_item_names", "chara_drop", "localizable"):
        assert hasattr(core.core_data, name), name


@pytest.mark.parametrize("cc", ["en", "jp", "kr", "tw"])
def test_synthetic_save_roundtrip(core, cc):
    sf = core.SaveFile(cc=core.CountryCode(cc), gv=core.GameVersion(150000))
    d = sf.to_data()
    again = core.SaveFile(d)
    assert again.cc == core.CountryCode(cc)
    assert again.to_data().data == d.data
    from bcsfe_studio.service.save_service import save_to_dict

    j = save_to_dict(again)
    assert save_to_dict(core.SaveFile.from_dict(j)) == j
