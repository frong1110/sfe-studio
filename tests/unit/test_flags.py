# SPDX-License-Identifier: GPL-3.0-or-later
from bcsfe_studio.service.features.flags import FlagService


def test_remove_ban_message_is_tracked_undoable_and_saved(opened):
    flags = FlagService(opened)
    opened.save.show_ban_message = True  # simulate a flagged save
    assert flags.remove_ban_message() is True
    assert opened.save.show_ban_message is False and opened.modified
    opened.tracker.undo()
    assert opened.save.show_ban_message is True and not opened.modified
    opened.tracker.redo()
    opened.save_to_disk()
    opened.open(opened.path)
    assert opened.save.show_ban_message is False


def test_noop_when_not_flagged(opened):
    flags = FlagService(opened)
    opened.save.show_ban_message = False
    assert flags.remove_ban_message() is False and not opened.modified
