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
    try:
        parts = urlsplit((url or "").strip())
        return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")
    except ValueError:
        return False


class PrivacyManager:
    """Manages optional privacy passcode, history encryption (Fernet AES), and lock state."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(self.data_dir, is_dir=True)
        self.config_path = self.data_dir / "security.json"
        self._fernet: Fernet | None = None
        self._config = self._load_config()

    def _load_config(self) -> dict[str, Any]:
        if not self.config_path.exists():
            return {"enabled": False, "lock_on_startup": False, "salt": "", "verifier": ""}
        try:
            enforce_private_permissions(self.config_path, is_dir=False)
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {"enabled": False}
        except Exception:
            return {"enabled": False, "lock_on_startup": False, "salt": "", "verifier": ""}

    def _save_config(self) -> None:
        self.config_path.write_text(json.dumps(self._config, indent=2), encoding="utf-8")
        enforce_private_permissions(self.config_path, is_dir=False)

    @property
    def is_enabled(self) -> bool:
        return bool(self._config.get("enabled", False))

    @property
    def lock_on_startup(self) -> bool:
        return self.is_enabled and bool(self._config.get("lock_on_startup", False))

    @property
    def is_unlocked(self) -> bool:
        return (not self.is_enabled) or (self._fernet is not None)

    @staticmethod
    def _derive_keys(passcode: str, salt: bytes) -> tuple[bytes, bytes]:
        raw = hashlib.pbkdf2_hmac(
            "sha256",
            passcode.encode("utf-8"),
            salt,
            _PBKDF2_ITERATIONS,
            dklen=64,
        )
        verifier = raw[:32]
        enc_key = base64.urlsafe_b64encode(raw[32:])
        return verifier, enc_key

    def set_passcode(self, passcode: str, lock_on_startup: bool = False) -> None:
        """Enable or update the privacy passcode and keep cipher unlocked in RAM."""
        if len(passcode) < 4:
            raise ValueError("Passcode must be at least 4 characters.")
        salt = secrets.token_bytes(16)
        verifier, enc_key = self._derive_keys(passcode, salt)
        self._config = {
            "enabled": True,
            "lock_on_startup": bool(lock_on_startup),
            "salt": base64.b64encode(salt).decode("ascii"),
            "verifier": base64.b64encode(verifier).decode("ascii"),
        }
        self._save_config()
        self._fernet = Fernet(enc_key)

    def set_lock_on_startup(self, enabled: bool) -> None:
        if self.is_enabled:
            self._config["lock_on_startup"] = bool(enabled)
            self._save_config()

    def disable_passcode(self) -> None:
        """Disable passcode protection."""
        self._config = {
            "enabled": False,
            "lock_on_startup": False,
            "salt": "",
            "verifier": "",
        }
        self._save_config()
        self._fernet = None

    def verify_and_unlock(self, passcode: str) -> bool:
        """Verify passcode using constant-time comparison and derive RAM cipher."""
        if not self.is_enabled:
            return True
        try:
            salt = base64.b64decode(self._config["salt"])
            expected = base64.b64decode(self._config["verifier"])
        except Exception:
            return False

        verifier, enc_key = self._derive_keys(passcode, salt)
        if hmac.compare_digest(verifier, expected):
            self._fernet = Fernet(enc_key)
            return True
        return False

    def lock(self) -> None:
        """Clear in-memory decryption key so history cannot be viewed without passcode."""
        self._fernet = None

    def encrypt_text(self, plaintext: str) -> str:
        """Encrypt a string with Fernet when passcode mode is enabled and unlocked."""
        if not self.is_enabled:
            return plaintext
        if self._fernet is None:
            raise PermissionError("Privacy lock is active; cannot encrypt without unlocking.")
        if plaintext.startswith(_ENC_PREFIX):
            return plaintext
        token = self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")
        return f"{_ENC_PREFIX}{token}"

    def decrypt_text(self, value: str) -> str:
        """Decrypt a stored string; returns masked placeholder if locked or invalid."""
        if not value.startswith(_ENC_PREFIX):
            return value
        if self._fernet is None:
            return "[Locked]"
        token = value[len(_ENC_PREFIX) :]
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken:
            return "[Encrypted / Wrong Key]"
