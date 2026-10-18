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
