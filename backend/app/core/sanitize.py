from __future__ import annotations

import re
from typing import Iterable, Optional

_SECRET_PATTERNS = [
    # Bearer / API keys in headers or query strings
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
    re.compile(r"(x-goog-api-key[\"'\s:=]+)[A-Za-z0-9._\-]{6,}", re.IGNORECASE),
    re.compile(r"([?&](?:key|token|api_key|verification_token)=)[^&\s\"']+", re.IGNORECASE),
    # Google / Gemini / OpenAI / Resend style keys
    re.compile(r"\bAIza[0-9A-Za-z\-_]{16,}\b"),
    re.compile(r"\bAQ\.[0-9A-Za-z\-_]{12,}\b"),
    re.compile(r"\bsk-[0-9A-Za-z\-_]{12,}\b"),
    re.compile(r"\bre_[0-9A-Za-z\-_]{12,}\b"),
]


def redact_secrets(text: str, explicit_secrets: Optional[Iterable[Optional[str]]] = None) -> str:
    """Scrub API keys, tokens, and credentials from log or error strings."""
    if not text:
        return ""
    sanitized = str(text)
    if explicit_secrets:
        for secret in explicit_secrets:
            if secret and len(secret.strip()) >= 4:
                sanitized = sanitized.replace(secret.strip(), "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        if pattern.groups:
            sanitized = pattern.sub(r"\1[REDACTED]", sanitized)
        else:
            sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized
