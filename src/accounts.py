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
