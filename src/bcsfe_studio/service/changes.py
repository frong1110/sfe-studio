# SPDX-License-Identifier: GPL-3.0-or-later
"""Change tracking with undo/redo. Qt-free so it is unit-testable and reusable.

Every edit is a Command with apply()/revert(). `key` identifies the edited field so the
tracker can show "original -> current" and reset a single field to its original value.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class Command:
    key: str = ""
    label: str = ""

    def apply(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def revert(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class SetValue(Command):
    """Set one value through getter/setter callables; remembers the old value."""

    def __init__(self, key: str, label: str, get: Callable[[], Any],
                 set_: Callable[[Any], None], new: Any,
                 extra_apply: Callable[[Any, Any], None] | None = None,
                 extra_revert: Callable[[], None] | None = None) -> None:
        self.key, self.label = key, label
        self._get, self._set, self.new = get, set_, new
        self.old = get()
        self._extra_apply, self._extra_revert = extra_apply, extra_revert

    def apply(self) -> None:
        self._set(self.new)
        if self._extra_apply:
            self._extra_apply(self.old, self.new)

    def revert(self) -> None:
        self._set(self.old)
        if self._extra_revert:
            self._extra_revert()


class Composite(Command):
    def __init__(self, label: str, commands: list[Command]) -> None:
        self.key, self.label, self.commands = "", label, commands

    def apply(self) -> None:
        for c in self.commands:
            c.apply()

    def revert(self) -> None:
        for c in reversed(self.commands):
            c.revert()


@dataclass(frozen=True)
class FieldChange:
    key: str
    label: str
    original: Any
    current: Any


class ChangeTracker:
    def __init__(self) -> None:
        self._undo: list[Command] = []
        self._redo: list[Command] = []
        self._baseline: dict[str, tuple[str, Any, Callable[[], Any]]] = {}
        self._listeners: list[Callable[[], None]] = []
        self.log: list[str] = []  # human-readable history of the session

    # --- observers -----------------------------------------------------
    def subscribe(self, fn: Callable[[], None]) -> None:
        self._listeners.append(fn)

    def _notify(self) -> None:
        for fn in list(self._listeners):
            fn()

    # --- core ------------------------------------------------------------
    def _leaves(self, cmd: Command) -> list[Command]:
        return cmd.commands if isinstance(cmd, Composite) else [cmd]

    def execute(self, cmd: Command) -> None:
        for leaf in self._leaves(cmd):
            if leaf.key and leaf.key not in self._baseline and isinstance(leaf, SetValue):
                self._baseline[leaf.key] = (leaf.label, leaf.old, leaf._get)
        cmd.apply()
        self._undo.append(cmd)
        self._redo.clear()
        self.log.append(cmd.label)
        self._notify()

    def undo(self) -> bool:
        if not self._undo:
            return False
        cmd = self._undo.pop()
        cmd.revert()
        self._redo.append(cmd)
        self.log.append(f"undo: {cmd.label}")
        self._notify()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        cmd = self._redo.pop()
        cmd.apply()
        self._undo.append(cmd)
        self.log.append(f"redo: {cmd.label}")
        self._notify()
        return True

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    # --- inspection --------------------------------------------------------
    def changes(self) -> list[FieldChange]:
        """Fields whose current value differs from their value when first edited."""
        out = []
        for key, (label, original, get) in self._baseline.items():
            cur = get()
            if cur != original:
                out.append(FieldChange(key, label, original, cur))
        return out

    def original_of(self, key: str) -> Any:
        return self._baseline[key][1] if key in self._baseline else None

    @property
    def modified(self) -> bool:
        return bool(self.changes())

    def clear(self) -> None:
        """Called after a successful save: current state becomes the new baseline."""
        self._undo.clear()
        self._redo.clear()
        self._baseline.clear()
        self._notify()
