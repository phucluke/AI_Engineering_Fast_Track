"""Logging helpers that keep API keys, bearer tokens and passwords out of logs."""
from __future__ import annotations
import logging, re

_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9_\-\.=]+", re.I),
    re.compile(r"(OPENAI_API_KEY|AUTH_SECRET|AUTH_USERS|password)\s*[=:]\s*\S+", re.I),
]

def redact(text: str) -> str:
    out = str(text)
    for pat in _PATTERNS:
        out = pat.sub("[redacted]", out)
    return out

class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        return True

def install(logger: logging.Logger | None = None) -> None:
    target = logger or logging.getLogger()
    if not any(isinstance(f, RedactFilter) for f in target.filters):
        target.addFilter(RedactFilter())
    for handler in target.handlers:
        if not any(isinstance(f, RedactFilter) for f in handler.filters):
            handler.addFilter(RedactFilter())
