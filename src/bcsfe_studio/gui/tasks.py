# SPDX-License-Identifier: GPL-3.0-or-later
"""Run blocking work off the UI thread. One task at a time: bcsfe.core keeps global state
and is not thread-safe, so tasks are serialized and duplicates are rejected."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Job(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:
        try:
            result = self.fn()
        except BaseException as e:  # noqa: BLE001 - forwarded to the UI thread
            self.signals.failed.emit(e)
        else:
            self.signals.done.emit(result)


class TaskRunner(QObject):
    busy_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self._current: str | None = None
        self._jobs: set[_Job] = set()

    @property
    def busy(self) -> bool:
        return self._current is not None

    def run(self, key: str, fn: Callable[[], Any], on_done: Callable[[Any], None],
            on_error: Callable[[BaseException], None]) -> bool:
        """Start `fn` in a worker. Returns False (and does nothing) if a task is running."""
        if self._current is not None:
            return False
        self._current = key
        job = _Job(fn)
        self._jobs.add(job)

        def finish(cb: Callable[[Any], None], value: Any) -> None:
            self._current = None
            self._jobs.discard(job)
            self.busy_changed.emit(False)
            cb(value)

        job.signals.done.connect(lambda r: finish(on_done, r))
        job.signals.failed.connect(lambda e: finish(on_error, e))
        self.busy_changed.emit(True)
        self.pool.start(job)
        return True
