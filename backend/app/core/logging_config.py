"""Backend log output (the API process; Celery configures its own logging).

Without this, uvicorn configures only its own loggers: every ``app.*``
``logger.info`` was dropped and WARNING+ came out bare, without time or source
(seen on the first demakkab deploy, 2026-12-21). One root handler on stdout →
``docker compose logs backend``.

Never log secrets or patient identity (NIK, names, credentials, tokens, raw
SIMPUS/ASIK payloads); log ids (UUIDs, SIMPUS ids) instead.
"""

import logging
import re
import sys

from app.config import settings

_FORMAT = "%(asctime)s %(levelname)s [%(process)d] %(name)s: %(message)s"
_DATEFMT = "%Y-%m-%dT%H:%M:%S%z"

# SSE endpoints take the session JWT as ?token= (EventSource cannot send
# headers); uvicorn's access log would otherwise write it out in full.
_TOKEN_QS = re.compile(r"((?:^|[?&])token=)[^&\s]*")


def redact_token(path: str) -> str:
    return _TOKEN_QS.sub(r"\1[redacted]", path)


class _RedactTokenFilter(logging.Filter):
    """uvicorn.access args: (client_addr, method, full_path, http_version, status)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], redact_token(args[2]), *args[3:])
        return True


def configure_logging() -> None:
    """Idempotent: a second call (reload, tests) adds no second handler."""
    root = logging.getLogger()
    if not any(getattr(h, "_ckg", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(_FORMAT, _DATEFMT))
        handler._ckg = True  # type: ignore[attr-defined]
        root.addHandler(handler)
    root.setLevel(settings.LOG_LEVEL.upper())
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _RedactTokenFilter) for f in access.filters):
        access.addFilter(_RedactTokenFilter())
