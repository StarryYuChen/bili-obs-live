from __future__ import annotations

import logging
import re
import sys
import traceback
from types import TracebackType


class Redactor:
    """Best-effort redaction for logs, exception text and UI details.

    Both key-based patterns and known secret values are handled. Known values
    are replaced verbatim, which also covers payloads whose field name is not
    recognizable.
    """

    _COOKIE_PAIR = re.compile(
        r"(?i)\b(SESSDATA|bili_jct|buvid3|buvid4|bili_ticket|refresh_token|"
        r"access_key|qrcode_key|DedeUserID__ckMd5)=([^;\s&]+)"
    )
    _QUERY_SECRET = re.compile(
        r"(?i)([?&](?:key|streamname|token|password|access_key|refresh_token|"
        r"bili_ticket|qrcode_key|csrf|csrf_token)=)([^&\s]+)"
    )
    _COOKIE_HEADER = re.compile(r"(?i)(Cookie\s*:\s*)([^\r\n]+)")
    _PASSWORD_FIELD = re.compile(
        r"(?i)((?:password|passwd|secret|app_secret|obs_password)\s*[=:]\s*)([^\s,;]+)"
    )

    def __init__(self) -> None:
        self._known: set[str] = set()

    def add_secret(self, value: str | None) -> None:
        if not value:
            return
        value = str(value)
        if len(value) < 6:
            return
        if value.lower() in {"true", "false", "none", "null", "password"}:
            return
        self._known.add(value)

    def add_many(self, values: object) -> None:
        if isinstance(values, dict):
            for value in values.values():
                self.add_secret(str(value))
        elif isinstance(values, (list, tuple, set)):
            for value in values:
                self.add_secret(str(value))

    def clear_known(self) -> None:
        self._known.clear()

    def redact(self, text: object) -> str:
        if text is None:
            return ""
        result = str(text)
        if not result:
            return result

        for secret in sorted(self._known, key=len, reverse=True):
            result = result.replace(secret, "***")

        result = self._COOKIE_HEADER.sub(r"\1***", result)
        result = self._COOKIE_PAIR.sub(lambda m: f"{m.group(1)}=***", result)
        result = self._QUERY_SECRET.sub(lambda m: f"{m.group(1)}***", result)
        result = self._PASSWORD_FIELD.sub(lambda m: f"{m.group(1)}***", result)
        return result


redactor = Redactor()


class RedactingTextStream:
    """Wrap stderr so even framework tracebacks are redacted before printing."""

    def __init__(self, stream: object, redact: Redactor | None = None) -> None:
        self._stream = stream
        self._redactor = redact or redactor

    def write(self, text: str) -> int:
        written = self._redactor.redact(text)
        return self._stream.write(written)  # type: ignore[attr-defined,no-any-return]

    def flush(self) -> None:
        flush = getattr(self._stream, "flush", None)
        if callable(flush):
            flush()

    def __getattr__(self, name: str) -> object:
        return getattr(self._stream, name)


class RedactingFormatter(logging.Formatter):
    def __init__(self, *args: object, redact: Redactor | None = None, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._redactor = redact or redactor

    def formatException(
        self, ei: tuple[type[BaseException], BaseException, TracebackType | None]
    ) -> str:
        return self._redactor.redact(super().formatException(ei))

    def format(self, record: logging.LogRecord) -> str:
        try:
            message = self._redactor.redact(record.getMessage())
            record.msg = message
            record.args = ()
        except Exception:
            record.msg = "日志格式化失败"
            record.args = ()
        return super().format(record)


def install_exception_hook(logger: logging.Logger, redact: Redactor | None = None) -> None:
    active = redact or redactor

    def _hook(
        exc_type: type[BaseException],
        exc: BaseException,
        tb: TracebackType | None,
    ) -> None:
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        logger.critical("未捕获异常：%s", active.redact(text))

    sys.excepthook = _hook
