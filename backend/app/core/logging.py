"""Structured logging with request ID context and secret redaction."""

from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import datetime, timezone

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z_\-]{20,})"),
    re.compile(r"(?i)(api[_-]?key|password|token|secret|authorization|cookie)\s*[:=]\s*['\"]?([^\s,'\";}]+)"),
]


def redact_secrets(text: str) -> str:
    result = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 1:
            result = pattern.sub("[REDACTED]", result)
        else:
            result = pattern.sub(lambda m: f"{m.group(1)}=[REDACTED]", result)
    return result


class JsonRedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get("-"),
            "msg": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not any(isinstance(getattr(h, "formatter", None), JsonRedactingFormatter) for h in root.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(JsonRedactingFormatter())
        root.handlers.clear()
        root.addHandler(handler)
