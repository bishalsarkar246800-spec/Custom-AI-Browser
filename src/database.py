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
    # ------------------------------------------------------------------
    def add_history(self, title: str, url: str) -> int | None:
        """Log a visited page into history. Sanitizes credentials and encrypts if passcode is active."""
        raw_url = (url or "").strip()
        if not raw_url or raw_url.startswith(
            ("about:", "data:", "chrome:", "devtools:", "custom://")
        ):
            return None

        # Never log plaintext history while privacy lock is engaged
        if self.privacy.is_enabled and not self.privacy.is_unlocked:
            return None

        clean_url = sanitize_url(raw_url)
        clean_title = (title or clean_url).strip()
        now = self._now_iso()

        stored_title = (
            self.privacy.encrypt_text(clean_title)
            if self.privacy.is_enabled
            else clean_title
        )
        stored_url = (
            self.privacy.encrypt_text(clean_url)
            if self.privacy.is_enabled
            else clean_url
        )

        with self._connect() as conn:
            last = conn.execute(
                "SELECT id, url FROM history ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if last:
                last_url = (
                    self.privacy.decrypt_text(last["url"])
                    if self.privacy.is_enabled
                    else last["url"]
                )
                if last_url == clean_url:
                    conn.execute(
                        "UPDATE history SET title = ?, visited_at = ? WHERE id = ?",
                        (stored_title, now, last["id"]),
                    )
                    return int(last["id"])

            cursor = conn.execute(
                "INSERT INTO history (title, url, visited_at) VALUES (?, ?, ?)",
                (stored_title, stored_url, now),
            )
            return int(cursor.lastrowid)

    def get_history(self, query: str = "", limit: int = 200) -> list[dict[str, Any]]:
        """Retrieve history entries ordered from most recent. Requires unlock if passcode is set."""
        if self.privacy.is_enabled and not self.privacy.is_unlocked:
            raise PermissionError("History is locked. Unlock with your privacy passcode first.")

        q = (query or "").strip().lower()

        if not self.privacy.is_enabled:
            with self._connect() as conn:
                if q:
                    like = f"%{q}%"
                    rows = conn.execute(
                        """
                        SELECT id, title, url, visited_at
                        FROM history
                        WHERE LOWER(title) LIKE ? OR LOWER(url) LIKE ?
                        ORDER BY id DESC
                        LIMIT ?
                        """,
                        (like, like, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT id, title, url, visited_at
                        FROM history
                        ORDER BY id DESC
                        LIMIT ?
                        """,
                        (limit,),
                    ).fetchall()
            return [dict(row) for row in rows]

        # Encrypted mode: fetch rows, decrypt in memory, filter safely
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, url, visited_at
                FROM history
                ORDER BY id DESC
                LIMIT ?
                """,
                (max(limit, 1000) if q else limit,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            dec_title = self.privacy.decrypt_text(row["title"])
            dec_url = self.privacy.decrypt_text(row["url"])
            if q and (q not in dec_title.lower() and q not in dec_url.lower()):
                continue
            results.append(
                {
                    "id": row["id"],
                    "title": dec_title,
                    "url": dec_url,
                    "visited_at": row["visited_at"],
                }
            )
            if len(results) >= limit:
                break
        return results

    def migrate_history_encryption(self) -> None:
        """Encrypt any plaintext history rows after enabling/changing a passcode."""
        if not self.privacy.is_enabled or not self.privacy.is_unlocked:
            return
        with self._connect() as conn:
            rows = conn.execute("SELECT id, title, url FROM history").fetchall()
            for row in rows:
                enc_title = self.privacy.encrypt_text(row["title"])
                enc_url = self.privacy.encrypt_text(row["url"])
                if enc_title != row["title"] or enc_url != row["url"]:
                    conn.execute(
                        "UPDATE history SET title = ?, url = ? WHERE id = ?",
                        (enc_title, enc_url, row["id"]),
                    )

    def reencrypt_history(self, old_privacy: PrivacyManager) -> None:
        """Decrypt with old key and re-encrypt with current key during passcode change."""
        if not self.privacy.is_enabled or not self.privacy.is_unlocked:
            return
        with self._connect() as conn:
            rows = conn.execute("SELECT id, title, url FROM history").fetchall()
            for row in rows:
                plain_title = old_privacy.decrypt_text(row["title"])
                plain_url = old_privacy.decrypt_text(row["url"])
                enc_title = self.privacy.encrypt_text(plain_title)
                enc_url = self.privacy.encrypt_text(plain_url)
                conn.execute(
                    "UPDATE history SET title = ?, url = ? WHERE id = ?",
                    (enc_title, enc_url, row["id"]),
                )

    def decrypt_all_history_in_place(self, active_privacy: PrivacyManager) -> None:
        """Decrypt all history rows when passcode protection is intentionally disabled."""
        with self._connect() as conn:
            rows = conn.execute("SELECT id, title, url FROM history").fetchall()
            for row in rows:
                plain_title = active_privacy.decrypt_text(row["title"])
                plain_url = active_privacy.decrypt_text(row["url"])
                conn.execute(
                    "UPDATE history SET title = ?, url = ? WHERE id = ?",
                    (plain_title, plain_url, row["id"]),
                )

    def delete_history_item(self, entry_id: int) -> bool:
        """Delete a single history entry by ID."""
        if self.privacy.is_enabled and not self.privacy.is_unlocked:
            raise PermissionError("History is locked.")
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM history WHERE id = ?", (entry_id,))
            return cursor.rowcount > 0

    def clear_history(self) -> int:
        """Delete all browsing history entries."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM history")
            return cursor.rowcount

    # ------------------------------------------------------------------
    # Bookmark Operations
    # ------------------------------------------------------------------
    def add_bookmark(self, title: str, url: str) -> bool:
        """Add or update a sanitized bookmark for the given URL."""
        raw_url = (url or "").strip()
        if not raw_url or raw_url.startswith(("about:", "data:", "custom://", "javascript:")):
            return False

        clean_url = sanitize_url(raw_url)
        clean_title = (title or clean_url).strip()
        now = self._now_iso()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO bookmarks (title, url, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET title = excluded.title
                """,
                (clean_title, clean_url, now),
            )
        return True

    def remove_bookmark(self, url: str) -> bool:
        """Remove a bookmark by URL."""
        clean_url = sanitize_url((url or "").strip())
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM bookmarks WHERE url = ?", (clean_url,))
            return cursor.rowcount > 0

    def delete_bookmark_by_id(self, bookmark_id: int) -> bool:
        """Remove a bookmark by row ID."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
            return cursor.rowcount > 0

    def is_bookmarked(self, url: str) -> bool:
        """Check whether a URL is currently bookmarked."""
        clean_url = sanitize_url((url or "").strip())
        if not clean_url:
            return False
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM bookmarks WHERE url = ? LIMIT 1", (clean_url,)
            ).fetchone()
            return row is not None

    def toggle_bookmark(self, title: str, url: str) -> bool:
        """Toggle bookmark state for URL. Returns True if now bookmarked, False if removed."""
        if self.is_bookmarked(url):
            self.remove_bookmark(url)
            return False
        self.add_bookmark(title, url)
        return True

    def get_bookmarks(self, query: str = "", limit: int = 200) -> list[dict[str, Any]]:
        """Retrieve bookmarks ordered from newest, optionally filtered by title or URL."""
        q = (query or "").strip()
        with self._connect() as conn:
            if q:
                like = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT id, title, url, created_at
                    FROM bookmarks
                    WHERE title LIKE ? OR url LIKE ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (like, like, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, title, url, created_at
                    FROM bookmarks
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [dict(row) for row in rows]
