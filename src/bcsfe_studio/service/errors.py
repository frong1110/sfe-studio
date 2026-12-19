# SPDX-License-Identifier: GPL-3.0-or-later
"""Errors the service layer raises. GUI shows `message_key` (translated) and logs the detail."""

from __future__ import annotations


class StudioError(Exception):
    def __init__(self, message_key: str, detail: str = "", **params: object) -> None:
        super().__init__(detail or message_key)
        self.message_key = message_key
        self.params = params
        self.detail = detail


class InteractiveCallError(StudioError):
    """Upstream code tried to read terminal input; the GUI must never reach that."""

    def __init__(self, name: str) -> None:
        super().__init__("error.interactive_call", name, name=name)
