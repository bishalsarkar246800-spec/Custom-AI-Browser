"""Local user accounts (Sign Up / Sign In / Profile Isolation) with PBKDF2 hashing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from pathlib import Path
from typing import Any

from src.security import enforce_private_permissions

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PBKDF2_ITERS = 310_000


class AccountManager:
    """Manages local browser user accounts and per-user data directories."""

    def __init__(self, data_root: str | Path) -> None:
        self.data_root = Path(data_root)
        self.data_root.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(self.data_root, is_dir=True)

        self.accounts_file = self.data_root / "accounts.json"
        self.profiles_root = self.data_root / "profiles"
        self.profiles_root.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(self.profiles_root, is_dir=True)

        self._store = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.accounts_file.exists():
            return {"users": {}, "active_user_id": None}
        try:
            enforce_private_permissions(self.accounts_file, is_dir=False)
            data = json.loads(self.accounts_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("users"), dict):
                return data
        except Exception:
            pass
        return {"users": {}, "active_user_id": None}

    def _save(self) -> None:
        self.accounts_file.write_text(json.dumps(self._store, indent=2), encoding="utf-8")
        enforce_private_permissions(self.accounts_file, is_dir=False)

    @staticmethod
    def _hash_password(password: str, salt: bytes) -> str:
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, _PBKDF2_ITERS, dklen=32
        )
        return base64.b64encode(digest).decode("ascii")

    def get_active_user(self) -> dict[str, Any] | None:
        uid = self._store.get("active_user_id")
        if not uid:
            return None
        user = self._store.get("users", {}).get(uid)
        if not user:
            return None
        return {
            "id": uid,
            "name": user["name"],
            "email": user["email"],
            "initials": self._initials(user["name"]),
        }

    @staticmethod
    def _initials(name: str) -> str:
        parts = [p[0].upper() for p in (name or "U").split() if p]
        return "".join(parts[:2]) or "U"

    def get_active_data_dir(self) -> Path:
        """Return isolated data directory for the signed-in user, or default root."""
        user = self.get_active_user()
        if user is None:
            return self.data_root
        user_dir = self.profiles_root / user["id"]
        user_dir.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(user_dir, is_dir=True)
        return user_dir

    def sign_up(self, name: str, email: str, password: str) -> dict[str, Any]:
        """Create a new isolated local browser account and sign in."""
        clean_name = (name or "").strip()
        clean_email = (email or "").strip().lower()
        if len(clean_name) < 2:
            raise ValueError("Name must be at least 2 characters.")
        if not _EMAIL_RE.match(clean_email):
            raise ValueError("Please enter a valid email address.")
        if len(password or "") < 6:
            raise ValueError("Password must be at least 6 characters.")

        for existing in self._store["users"].values():
            if existing.get("email", "").lower() == clean_email:
                raise ValueError("An account with this email already exists.")
