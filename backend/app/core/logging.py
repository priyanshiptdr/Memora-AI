"""Safe application logging that redacts secrets, tokens, and passwords."""

import logging
import re
from typing import Any

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|passwd|pwd|secret|token|authorization|cookie|api_key|gemini_api_key|database_url)",
    re.IGNORECASE,
)
_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_KV_SECRET_PATTERN = re.compile(
    r"((?:password|password_hash|token|access_token|refresh_token|secret|jwt_secret_key|gemini_api_key)\s*[=:]\s*)([^\s,;'\"]+)",
    re.IGNORECASE,
)


def _redact_text(text: str) -> str:
    text = _BEARER_PATTERN.sub(r"\1[REDACTED]", text)
    text = _KV_SECRET_PATTERN.sub(r"\1[REDACTED]", text)
    return text


def _sanitize_value(key: str | None, value: Any) -> Any:
    if key and _SENSITIVE_KEY_PATTERN.search(key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {k: _sanitize_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_sanitize_value(key, item) for item in value)
    if isinstance(value, str):
        return _redact_text(value)
    return value


class SensitiveDataFilter(logging.Filter):
    """Filter that scrubs sensitive values from log records before emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _redact_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: _sanitize_value(str(k), v) for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(_sanitize_value(None, arg) for arg in record.args)
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure root and app loggers with sensitive data redaction."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    handler.addFilter(SensitiveDataFilter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(numeric_level)
    root_logger.addHandler(handler)

    # Prevent uvicorn access logs from leaking query strings with tokens if any
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "memora"):
        logger = logging.getLogger(logger_name)
        logger.setLevel(numeric_level)
        for existing_filter in list(logger.filters):
            logger.removeFilter(existing_filter)
        logger.addFilter(SensitiveDataFilter())


def get_logger(name: str) -> logging.Logger:
    """Return a logger scoped under memora."""
    return logging.getLogger(f"memora.{name}")
