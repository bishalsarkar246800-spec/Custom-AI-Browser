"""SQLite persistence layer for browsing history and bookmarks with encryption support."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from src.security import (
    PrivacyManager,
    enforce_private_permissions,
    sanitize_url,
)


class BrowserDatabase:
    """Manages local SQLite storage for history and bookmarks."""

    def __init__(
        self,
        db_path: str | Path,
        privacy: PrivacyManager | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(self.db_path.parent, is_dir=True)
        self.privacy = privacy or PrivacyManager(self.db_path.parent)
        self._init_db()
        enforce_private_permissions(self.db_path, is_dir=False)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        """Create required tables and indexes on first launch."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    visited_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bookmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_visited_at ON history(visited_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_url ON history(url)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_bookmarks_url ON bookmarks(url)"
            )

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")

    # ------------------------------------------------------------------
    # History Operations (Privacy-Aware & Optionally Encrypted)
