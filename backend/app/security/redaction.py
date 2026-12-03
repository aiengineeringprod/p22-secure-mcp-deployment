"""Redaction for logs, spans and audit detail. Tokens, bearer headers and secret-named fields never leave the process."""

import re
from typing import Any

REDACTED = "[REDACTED]"
SECRET_KEYS = {"authorization", "token", "access_token", "password", "secret", "api_key", "x-api-key"}
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")


def redact_text(text: str) -> str:
    return _BEARER.sub(f"Bearer {REDACTED}", _JWT.sub(REDACTED, text))


def redact_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: (REDACTED if str(k).lower() in SECRET_KEYS else redact_fields(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_fields(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
