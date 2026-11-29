"""Run heavy geometry work off the GUI thread."""
from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(float, str)


class Task(QRunnable):
    """``Task(fn, *args)`` calls ``fn(task, *args)`` in a pool thread.

    ``fn`` may call ``task.report(fraction, message)`` and should poll
    ``task.cancelled``.  Results arrive through ``task.signals.done``.
    """

    def __init__(self, fn, *args, **kwargs) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = _Signals()
        self.cancelled = False
        self.setAutoDelete(False)

    def report(self, fraction: float, message: str = "") -> None:
        if not self.cancelled:
            self.signals.progress.emit(float(fraction), message)

    def cancel(self) -> None:
        self.cancelled = True

    def is_cancelled(self) -> bool:
        return self.cancelled

    def run(self) -> None:  # noqa: D401 - Qt API
        try:
            result = self.fn(self, *self.args, **self.kwargs)
        except Exception as exc:  # pragma: no cover - reported to the user
            if not self.cancelled:
                self.signals.failed.emit(f"{exc}\n\n{traceback.format_exc()}")
            return
        if not self.cancelled:
            self.signals.done.emit(result)


_POOL = None


def pool() -> QThreadPool:
    global _POOL
    if _POOL is None:
        _POOL = QThreadPool()
        _POOL.setMaxThreadCount(4)
    return _POOL


def start(task: Task) -> Task:
    pool().start(task)
    return task
