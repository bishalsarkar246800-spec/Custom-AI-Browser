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
    """Return True only for http:// or https:// URLs."""
    try:
        parts = urlsplit((url or "").strip())
        return parts.scheme.lower() in ("http", "https") and bool(parts.netloc)
    except ValueError:
        return False


def validate_public_fetch_url(url: str) -> tuple[bool, str]:
    """Validate that a URL is public HTTP/HTTPS and does not resolve to private/local IPs (SSRF guard)."""
    target = (url or "").strip()
    if not is_safe_http_url(target):
        return False, "Only public http:// or https:// URLs with a valid host are allowed."

    parts = urlsplit(target)
    hostname = parts.hostname
    if not hostname:
        return False, "Missing hostname."

    if hostname.lower() in ("localhost", "localhost.localdomain") or hostname.lower().endswith(".local"):
        return False, "Blocked local/internal hostname."

    try:
        addr_infos = socket.getaddrinfo(hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror as exc:
        return False, f"DNS resolution failed: {exc}"

    for info in addr_infos:
        ip_str = info[4][0].split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            return False, f"Invalid resolved IP: {ip_str}"

        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False, f"Blocked non-public IP address ({ip_str})."

    return True, target


def is_local_ollama_url(url: str) -> bool:
    """Verify Ollama endpoint is strictly local loopback so AI data never leaves the machine."""
