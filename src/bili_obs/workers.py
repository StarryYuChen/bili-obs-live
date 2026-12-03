from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from .errors import BiliError, ObsError

logger = logging.getLogger(__name__)


class TaskSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class FunctionTask(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = TaskSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = self.fn()
        except (BiliError, ObsError) as exc:
            logger.warning("后台任务失败：%s", exc)
            self.signals.failed.emit(str(exc))
        except Exception:
            logger.exception("后台任务出现未预期错误")
            self.signals.failed.emit("操作失败，请查看日志后重试。")
        else:
            self.signals.finished.emit(result)
