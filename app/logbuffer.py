"""控制台实时日志：内存环形缓冲 + logging.Handler（不落盘、不额外占空间）。"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque


class LogBuffer:
    """最多保留 maxlen 行，超过自动挤掉最旧的。"""

    def __init__(self, maxlen: int = 500) -> None:
        self._lines: deque[str] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def add(self, record: logging.LogRecord) -> None:
        stamp = time.strftime("%H:%M:%S", time.localtime(record.created))
        message = record.getMessage()
        if record.exc_info:
            text = self._format_exception(record)
            if text:
                message += "\n" + text
        line = f"{stamp} {record.levelname:<7} {record.name} {message}"
        with self._lock:
            self._lines.append(line)

    @staticmethod
    def _format_exception(record: logging.LogRecord) -> str:
        formatter = logging.Formatter()
        return formatter.formatException(record.exc_info) if record.exc_info else ""

    def lines(self, limit: int = 200) -> list[str]:
        with self._lock:
            data = list(self._lines)
        if limit <= 0:
            return []
        return data[-limit:]


BUFFER = LogBuffer()
_HANDLER: logging.Handler | None = None


class _BufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            BUFFER.add(record)
        except Exception:  # noqa: BLE001 - 日志缓冲绝不能影响主流程
            return


def attach_logging() -> None:
    """把缓冲 handler 挂到 bridge 日志树上（幂等；测试里多次 create_app 不会重复挂）。"""
    global _HANDLER
    if _HANDLER is not None:
        return
    handler = _BufferHandler()
    # 跟随 logger 级别：LOG_LEVEL=DEBUG 时日志页也能看到 DEBUG
    handler.setLevel(logging.DEBUG)
    logger = logging.getLogger("bridge")
    logger.addHandler(handler)
    _HANDLER = handler
