# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.errors import InteractiveCallError
from bcsfe_studio.service.session import SessionContext, reset_core_caches


def test_guard_blocks_terminal_input(core):
    from bcsfe.cli import color, dialog_creator

    with pytest.raises(InteractiveCallError):
        color.color_input("x")
    with pytest.raises(InteractiveCallError):
        color.color_input_key("welcome")
    # upstream dialogs read input through color.color_input -> also blocked
    with pytest.raises(InteractiveCallError):
        dialog_creator.yes_no_raw("continue?")


def test_guard_output_does_not_print(core, capsys):
    from bcsfe.cli import color

    color.color_print_key("welcome")
    color.color_print("hello")
    assert capsys.readouterr().out == ""


def test_core_uses_studio_dir(core, studio_home):
    assert str(core.Path.get_data_folder().to_str()).startswith(str(studio_home))


def test_reset_core_caches_clears_save_dependent_state(core):
    core.core_data.game_data_getter = object()
    core.core_data.chara_drop = object()
    cleared = reset_core_caches()
    assert "game_data_getter" in cleared and "chara_drop" in cleared
    assert core.core_data.game_data_getter is None and core.core_data.chara_drop is None
    assert core.core_data.config is not None  # settings are kept
    assert core.core_data.local_manager is not None


def test_session_close_resets(core):
    s = SessionContext()
    s.modified = True
    core.core_data.chara_drop = object()
    s.close()
    assert not s.modified and core.core_data.chara_drop is None
