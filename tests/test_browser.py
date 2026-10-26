"""Automated unit, GUI, and security verification suite for Custom AI Browser."""

from __future__ import annotations

import json
import sqlite3
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from PyQt6.QtCore import QEventLoop, QTimer, QUrl, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.accounts import AccountManager  # noqa: E402
from src.browser import (  # noqa: E402
    BrowserWindow,
    HOME_URL,
    build_error_html,
    parse_smart_input,
)
from src.database import BrowserDatabase  # noqa: E402
from src.mcp_client import BrowserMCPClient  # noqa: E402
from src.security import (  # noqa: E402
    PrivacyManager,
    sanitize_url,
    validate_public_fetch_url,
)


class TestSecurityAndSanitization(unittest.TestCase):
    def test_url_credential_and_token_redaction(self) -> None:
        raw = "https://alice:SuperSecretPass@example.com/callback?code=abc123&token=xyz&q=hello&email=me@test.com"
        sanitized = sanitize_url(raw)
        self.assertNotIn("alice", sanitized)
        self.assertNotIn("SuperSecretPass", sanitized)
        self.assertNotIn("abc123", sanitized)
        self.assertNotIn("xyz", sanitized)
        self.assertNotIn("me@test.com", sanitized)
        self.assertIn("q=hello", sanitized)
        self.assertIn("REDACTED", sanitized)

    def test_ssrf_guard_blocks_private_and_local_targets(self) -> None:
        for bad in (
            "http://127.0.0.1:8080/admin",
            "http://localhost:11434/api/tags",
            "http://169.254.169.254/latest/meta-data/",
            "http://192.168.1.1/",
            "http://10.0.0.1/",
            "file:///etc/passwd",
            "javascript:alert(1)",
        ):
            ok, _ = validate_public_fetch_url(bad)
            self.assertFalse(ok, f"Expected SSRF guard to block: {bad}")

    def test_error_page_xss_prevention(self) -> None:
        payload = "https://example.com/'-alert(1)-'</script><img src=x onerror=alert(1)>"
        rendered = build_error_html(payload)
        self.assertNotIn("onclick=", rendered)
        self.assertNotIn("</script><img", rendered)
        self.assertIn("\\u003c/script>", rendered)

    def test_smart_input_blocks_dangerous_schemes(self) -> None:
        self.assertNotEqual(parse_smart_input("javascript:alert(1)").scheme(), "javascript")
        self.assertNotEqual(parse_smart_input("file:///etc/passwd").scheme(), "file")
        self.assertEqual(parse_smart_input("github.com").toString(), "https://github.com")
        self.assertEqual(parse_smart_input("localhost:8000").toString(), "http://localhost:8000")
        self.assertEqual(parse_smart_input("").toString(), HOME_URL)


class TestEncryptedDatabaseAndPermissions(unittest.TestCase):
    def test_encrypted_history_lock_and_file_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            db_path = data_dir / "browser.db"
            db = BrowserDatabase(db_path)

            # Check owner-only permissions (0700 dir, 0600 db)
            self.assertEqual(stat.S_IMODE(data_dir.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(db_path.stat().st_mode), 0o600)

            db.add_history("Secret Bank", "https://bank.example.com/?token=secret999")
            # Enable passcode & encrypt history at rest
            db.privacy.set_passcode("MyStrongPass123")
            db.migrate_history_encryption()

            # Verify raw SQLite rows contain ciphertext, NOT plaintext
            conn = sqlite3.connect(db_path)
            raw_row = conn.execute("SELECT title, url FROM history").fetchone()
            conn.close()
            self.assertTrue(raw_row[0].startswith("enc:v1:"))
            self.assertTrue(raw_row[1].startswith("enc:v1:"))
            self.assertNotIn("Secret Bank", raw_row[0])
            self.assertNotIn("bank.example.com", raw_row[1])

            # Lock history and ensure access is blocked
            db.privacy.lock()
            with self.assertRaises(PermissionError):
                db.get_history()

            # Wrong passcode rejected
            self.assertFalse(db.privacy.verify_and_unlock("wrong"))
            # Correct passcode unlocks & decrypts
            self.assertTrue(db.privacy.verify_and_unlock("MyStrongPass123"))
            rows = db.get_history()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "Secret Bank")
            self.assertNotIn("secret999", rows[0]["url"])


class TestMCPBridgeSecurity(unittest.TestCase):
    def test_stdio_mcp_tools_and_locked_history_protection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db = BrowserDatabase(tmp_dir / "browser.db")
            db.add_history("Private Page", "https://private.example.com")
            db.privacy.set_passcode("pass1234")
            db.migrate_history_encryption()
            db.privacy.lock()

            opened_urls: list[str] = []
            client = BrowserMCPClient(
                base_dir=PROJECT_ROOT,
                db=db,
                open_tab_callback=lambda url: opened_urls.append(url),
            )

            schemas = client.get_ollama_tool_schemas()
            tool_names = {t["function"]["name"] for t in schemas}
            self.assertIn("get_current_page_text", tool_names)
            self.assertIn("open_new_tab", tool_names)

            # History locked -> MCP search_history refuses
            hist_res = json.loads(client.execute_tool("search_history", {"query": ""}))
            self.assertEqual(hist_res["status"], "locked")

            # Dangerous schemes blocked in open_new_tab
            js_res = json.loads(client.execute_tool("open_new_tab", {"url": "javascript:alert(1)"}))
            self.assertEqual(js_res["status"], "blocked")
            file_res = json.loads(client.execute_tool("open_new_tab", {"url": "file:///etc/passwd"}))
            self.assertEqual(file_res["status"], "blocked")

            # Valid HTTPS URL allowed
            ok_res = json.loads(client.execute_tool("open_new_tab", {"url": "https://example.com"}))
            self.assertEqual(ok_res["status"], "opened")
            self.assertEqual(opened_urls, ["https://example.com"])
