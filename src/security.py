"""Security, privacy, encryption, and SSRF/URL sanitization utilities."""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from cryptography.fernet import Fernet, InvalidToken

_SENSITIVE_QUERY_KEYS = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "pass",
        "token",
        "access_token",
        "id_token",
        "refresh_token",
        "api_key",
        "apikey",
        "secret",
        "client_secret",
        "auth",
        "session",
        "sessionid",
        "sid",
        "code",
        "otp",
        "email",
    }
)

_PBKDF2_ITERATIONS = 310_000
_ENC_PREFIX = "enc:v1:"


def enforce_private_permissions(path: str | Path, is_dir: bool = False) -> None:
    """Restrict filesystem permissions to the current user only (0700 dirs, 0600 files)."""
    target = Path(path)
    if not target.exists():
        return
    try:
        os.chmod(target, 0o700 if is_dir else 0o600)
    except OSError:
        pass


def sanitize_url(url: str) -> str:
    """Strip embedded user:pass credentials and redact sensitive query parameters."""
    raw = (url or "").strip()
    if not raw or raw.startswith(("custom://", "about:", "data:")):
        return raw

    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw

    netloc = parts.netloc
    if "@" in netloc:
        # Remove userinfo (username:password@) before host
        netloc = netloc.split("@", 1)[1]

    query = parts.query
    if query:
        pairs = parse_qsl(query, keep_blank_values=True)
        redacted_pairs = []
        changed = False
        for k, v in pairs:
            if k.lower() in _SENSITIVE_QUERY_KEYS and v:
                redacted_pairs.append((k, "[REDACTED]"))
                changed = True
            else:
                redacted_pairs.append((k, v))
        if changed:
            query = urlencode(redacted_pairs)

    return urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))


def is_safe_http_url(url: str) -> bool:
