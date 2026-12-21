"""Backend log setup (app/core/logging_config.py): app loggers reach stdout,
the setup is idempotent, and session tokens never reach the access log."""

import logging

from app.core import logging_config
from app.core.logging_config import configure_logging, redact_token


def _ckg_handlers() -> list[logging.Handler]:
    return [h for h in logging.getLogger().handlers if getattr(h, "_ckg", False)]


def test_configure_logging_is_idempotent_and_enables_app_info():
    configure_logging()
    configure_logging()
    assert len(_ckg_handlers()) == 1
    assert logging.getLogger("app.api.routes.auth").isEnabledFor(logging.INFO)
    access = logging.getLogger("uvicorn.access")
    assert sum(isinstance(f, logging_config._RedactTokenFilter) for f in access.filters) == 1


def test_redact_token_query_param():
    assert redact_token("/sync/jobs/1/stream?token=eyJ.abc.def") == "/sync/jobs/1/stream?token=[redacted]"
    assert (
        redact_token("/x/stream?foo=1&token=eyJ.a.b&bar=2")
        == "/x/stream?foo=1&token=[redacted]&bar=2"
    )
    assert redact_token("/patients?page=1") == "/patients?page=1"
    # Not a different parameter that merely ends in "token".
    assert redact_token("/x?csrf_token=keep") == "/x?csrf_token=keep"


def test_access_log_record_is_redacted():
    configure_logging()
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1,
        '%s - "%s %s HTTP/%s" %d',
        ("10.0.0.1:1", "GET", "/merge/jobs/1/stream?token=secret.jwt.value", "1.1", 200),
        None,
    )
    for f in logging.getLogger("uvicorn.access").filters:
        f.filter(record)
    msg = record.getMessage()
    assert "secret.jwt.value" not in msg
    assert "token=[redacted]" in msg
