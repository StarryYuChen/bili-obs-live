from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from .paths import log_path
from .security.redaction import (
    RedactingFormatter,
    RedactingTextStream,
    install_exception_hook,
    redactor,
)


def setup_logging() -> logging.Logger:
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)

    formatter = RedactingFormatter(
        "%(asctime)s - %(name)-18s - %(levelname)-8s - %(message)s",
        redact=redactor,
    )
    file_handler = RotatingFileHandler(
        log_path(),
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if sys.stderr is not None:
        if not isinstance(sys.stderr, RedactingTextStream):
            sys.stderr = RedactingTextStream(sys.stderr, redactor)  # type: ignore[assignment]
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(formatter)
        logger.addHandler(console)

    for noisy in (
        "httpx",
        "httpcore",
        "obsws_python",
        "websocket",
        "websockets",
        "urllib3",
    ):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    install_exception_hook(logging.getLogger("Unhandled"), redactor)
    logging.getLogger(__name__).info("日志系统已启动")
    return logging.getLogger("BiliOBSLive")
