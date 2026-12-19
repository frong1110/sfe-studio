# SPDX-License-Identifier: GPL-3.0-or-later
"""Save flags. Upstream: `save_file.show_ban_message = False` (cli/feature_handler.py:296,
applied on load when REMOVE_BAN_MESSAGE_ON_LOAD, default True). Here it is a normal tracked
edit: visible in the change list, undoable, and not applied silently."""

from __future__ import annotations

from bcsfe_studio.service.changes import SetValue
from bcsfe_studio.service.session import SessionContext

KEY = "flag.ban_message"


class FlagService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    def ban_message_shown(self) -> bool:
        return bool(self.session.save.show_ban_message)

    def remove_ban_message(self) -> bool:
        """Returns True if the flag was set and has been cleared."""
        if not self.ban_message_shown():
            return False
        save = self.session.save
        self.session.tracker.execute(SetValue(
            KEY, KEY, lambda: save.show_ban_message,
            lambda v: setattr(save, "show_ban_message", v), False))
        return True
