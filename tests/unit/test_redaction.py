from __future__ import annotations

import logging
from io import StringIO

from bili_obs.security.redaction import RedactingFormatter, RedactingTextStream, Redactor
from bili_obs.security.secret_value import SecretValue


def test_redactor_masks_known_values_and_patterns() -> None:
    redact = Redactor()
    redact.add_secret("SESSDATA_VALUE_123456")
    redact.add_secret("csrf_value_abcdef")
    text = (
        "Cookie: SESSDATA=SESSDATA_VALUE_123456; bili_jct=csrf_value_abcdef\n"
        "rtmp://live.example/live?streamname=live_1_2&key=super-secret-key\n"
        "password=hunter2 access_key=ak_123456 qrcode_key=qr-secret"
    )
    result = redact.redact(text)
    for raw in (
        "SESSDATA_VALUE_123456",
        "csrf_value_abcdef",
        "super-secret-key",
        "hunter2",
        "ak_123456",
        "qr-secret",
    ):
        assert raw not in result
    assert "***" in result


def test_logging_formatter_redacts_message_and_exception() -> None:
    redact = Redactor()
    redact.add_secret("SESSDATA_SECRET_STRING")
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(RedactingFormatter("%(message)s", redact=redact))
    logger = logging.getLogger("bili_obs.test.redaction")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logger.info("Cookie: SESSDATA=SESSDATA_SECRET_STRING; bili_jct=abc")
    try:
        raise RuntimeError("SESSDATA=SESSDATA_SECRET_STRING")
    except RuntimeError:
        logger.exception("request failed")
    output = stream.getvalue()
    assert "SESSDATA_SECRET_STRING" not in output
    assert "***" in output


def test_stderr_wrapper_redacts_framework_output() -> None:
    redact = Redactor()
    redact.add_secret("SESSDATA_STREAM_SECRET")
    raw_stream = StringIO()
    stream = RedactingTextStream(raw_stream, redact)
    stream.write("SESSDATA=SESSDATA_STREAM_SECRET")
    assert "SESSDATA_STREAM_SECRET" not in raw_stream.getvalue()
    assert "***" in raw_stream.getvalue()


def test_secret_value_never_reveals_in_repr() -> None:
    secret = SecretValue("top-secret")
    assert "top-secret" not in repr(secret)
    assert "top-secret" not in str(secret)
    assert secret.reveal() == "top-secret"
