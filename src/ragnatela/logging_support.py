"""Minimal structured logging with recursive sensitive-field redaction."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from typing import Any

from ragnatela.security import redact


UTC = timezone.utc


class JsonFormatter(logging.Formatter):
    """Serialize a stable log envelope without interpolating arbitrary secrets."""

    def format(self, record: logging.LogRecord) -> str:
        fields = redact(getattr(record, "structured_fields", {}))
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": str(record.msg),
            "fields": fields,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def configure_logging() -> logging.Logger:
    """Return the isolated service logger with one JSON stderr handler."""

    logger = logging.getLogger("ragnatela.service")
    logger.handlers.clear()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger
