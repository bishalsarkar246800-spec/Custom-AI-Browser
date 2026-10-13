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
from src.panels import ScratchpadDialog  # noqa: E402
from src.productivity import (  # noqa: E402
    NotesStore,
    SessionStore,
    evaluate_instant_query,
    format_markdown_link,
    resolve_bang_shortcut,
    strip_tracking_params,
)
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


class TestAccountsAndIsolation(unittest.TestCase):
    def test_signup_signin_signout_and_profile_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = AccountManager(Path(tmp) / "data")
            self.assertIsNone(mgr.get_active_user())

            user = mgr.sign_up("Bishal Sarkar", "bishal@example.com", "StrongPass99")
            self.assertEqual(user["initials"], "BS")
            user_dir = mgr.get_active_data_dir()
            self.assertIn("profiles", str(user_dir))
            self.assertEqual(stat.S_IMODE(mgr.accounts_file.stat().st_mode), 0o600)
            self.assertNotIn("StrongPass99", mgr.accounts_file.read_text(encoding="utf-8"))

            with self.assertRaises(ValueError):
                mgr.sign_up("Dup", "bishal@example.com", "OtherPass99")

            mgr.sign_out()
            self.assertIsNone(mgr.get_active_user())

            with self.assertRaises(ValueError):
                mgr.sign_in("bishal@example.com", "WrongPass")

            logged_in = mgr.sign_in("bishal@example.com", "StrongPass99")
            self.assertEqual(logged_in["email"], "bishal@example.com")


class TestBrowserWindowGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_browser_engine_private_tabs_and_hardening(self) -> None:
        window = BrowserWindow(base_dir=PROJECT_ROOT)
        try:
            self.assertEqual(
                window.profile.httpCacheType(),
                QWebEngineProfile.HttpCacheType.DiskHttpCache,
            )
            self.assertEqual(window.profile.httpCacheMaximumSize(), 100 * 1024 * 1024)
            self.assertEqual(
                window.private_profile.persistentCookiesPolicy(),
                QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies,
            )

            loop = QEventLoop()
            QTimer.singleShot(1000, loop.quit)
            loop.exec()

            # Test private tab creation & navigation scheme blocking
            priv_view = window.add_new_tab(QUrl(HOME_URL), switch_to=True, is_private=True)
            self.assertTrue(priv_view.is_private)
            page = priv_view.page()
            self.assertFalse(
                page.acceptNavigationRequest(
                    QUrl("javascript:alert(1)"),
                    QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
                    True,
                )
            )
            self.assertFalse(
                page.acceptNavigationRequest(
                    QUrl("file:///etc/passwd"),
                    QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
                    True,
                )
            )

            # Test createWindow from Private tab stays Private
            priv_popup = priv_view.createWindow(QWebEnginePage.WebWindowType.WebBrowserTab)
            self.assertTrue(priv_popup.is_private)

            # Test HTML load & toPlainText extraction
            priv_popup.setHtml("<html><head><title>SecTest</title></head><body><h1>Secure View</h1></body></html>")
            QTimer.singleShot(400, loop.quit)
            loop.exec()

            extracted: list[dict] = []
            window.extract_current_page_context(lambda ctx: (extracted.append(ctx), loop.quit()))
            QTimer.singleShot(2000, loop.quit)
            loop.exec()
            self.assertTrue(extracted)
            self.assertIn("Secure View", extracted[0]["text"])

            # Test error page fallback
            err_view = window.tabs.widget(0)
            err_view.navigate_to(QUrl("http://127.0.0.1:59999"))
            QTimer.singleShot(1500, loop.quit)
            loop.exec()
            self.assertEqual(err_view.intended_url, "http://127.0.0.1:59999")
            self.assertTrue(err_view.is_showing_error)

            # Verify switching to Private Tab clears URL bar & updates window title cleanly
            window.tabs.setCurrentIndex(0)
            QTimer.singleShot(100, loop.quit)
            loop.exec()
            self.assertEqual(window.url_bar.text(), "http://127.0.0.1:59999")

            clean_priv = window.add_new_tab(QUrl(HOME_URL), switch_to=True, is_private=True)
            QTimer.singleShot(200, loop.quit)
            loop.exec()
            self.assertIs(window.current_view(), clean_priv)
            self.assertEqual(window.url_bar.text(), "")
            self.assertIn("Private", window.windowTitle())

            # Test Find bar, Zoom, Bookmarks bar, and Reopen Closed Tab
            window._open_find_bar()
            self.assertFalse(window.find_bar.isHidden())
            window._close_find_bar()
            self.assertTrue(window.find_bar.isHidden())

            window._adjust_zoom(0.2)
            self.assertAlmostEqual(clean_priv.zoomFactor(), 1.2, places=2)
            self.assertFalse(window.omnibox_zoom_btn.isHidden())
            self.assertEqual(window.omnibox_zoom_btn.text(), "120%")
            window._set_zoom(1.0)
            self.assertAlmostEqual(clean_priv.zoomFactor(), 1.0, places=2)
            self.assertTrue(window.omnibox_zoom_btn.isHidden())

            # Test Private pill, Split View, and Vertical Tabs rail
            self.assertFalse(window.omnibox_private_pill.isHidden())
            window._toggle_split_view()
            c = window.tabs.container_at(window.tabs.currentIndex())
            self.assertIsNotNone(c)
            self.assertIsNotNone(c.secondary_view)
            window._toggle_split_view()
            self.assertIsNone(c.secondary_view)

            window.vertical_tabs_btn.setChecked(True)
            self.assertFalse(window.vertical_rail.isHidden())
            self.assertTrue(window.tab_strip.isHidden())
            window.vertical_tabs_btn.setChecked(False)
            self.assertTrue(window.vertical_rail.isHidden())
            self.assertFalse(window.tab_strip.isHidden())

            window._toggle_bookmarks_bar(True)
            self.assertFalse(window.bookmarks_bar.isHidden())
            window._toggle_bookmarks_bar(False)
            self.assertTrue(window.bookmarks_bar.isHidden())

            # Test Cmd+Shift+T Reopen Closed Tab shortcut via ApplicationShortcut
            window._closed_tabs_stack.append("https://example.org")
            reopen_acts = [a for a in window.actions() if a.shortcut() == QKeySequence("Ctrl+Shift+T")]
            self.assertEqual(len(reopen_acts), 1)
            reopen_acts[0].trigger()
            QTimer.singleShot(150, loop.quit)
            loop.exec()
            self.assertTrue(window.current_view().intended_url.startswith("https://example.org"))

            # Test Omnibox instant math suggestion, tab mute, clean URL copy, and session store
            window._refresh_omnibox_suggestions("245 * 18")
            self.assertEqual(window._completer_model.stringList()[0], "245 * 18 = 4410")

            window._copy_clean_page_url("https://example.com/watch?v=abc123&utm_source=x&fbclid=y")
            self.assertEqual(QApplication.clipboard().text(), "https://example.com/watch?v=abc123")

            cur_idx = window.tabs.currentIndex()
            cur_view = window.current_view()
            self.assertFalse(cur_view.page().isAudioMuted())
            window._toggle_mute_tab(cur_idx)
            self.assertTrue(cur_view.page().isAudioMuted())
            self.assertIn("[Muted]", window.tab_bar.tabText(cur_idx))
            window._toggle_mute_tab(cur_idx)
            self.assertFalse(cur_view.page().isAudioMuted())

            window.session_store.save_urls(["https://example.com", "https://github.com"])
            before_count = window.tabs.count()
            window._restore_last_session()
            self.assertEqual(window.tabs.count(), before_count + 2)
        finally:
            window.close()


class TestProductivityShortcuts(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_bangs_calculator_and_clean_urls(self) -> None:
        self.assertEqual(
            resolve_bang_shortcut("!yt python gui"),
            ("url", "https://www.youtube.com/results?search_query=python+gui"),
        )
        self.assertEqual(resolve_bang_shortcut("!gh"), ("url", "https://github.com"))
        self.assertEqual(resolve_bang_shortcut("@ai explain closures"), ("ai", "explain closures"))
        self.assertEqual(
            parse_smart_input("!wiki Alan Turing").toString(),
            "https://en.wikipedia.org/w/index.php?search=Alan+Turing",
        )
        self.assertEqual(
            resolve_bang_shortcut("!mdn flex"),
            ("url", "https://developer.mozilla.org/en-US/search?q=flex"),
        )
        self.assertEqual(
            resolve_bang_shortcut("!tr bonjour"),
            ("url", "https://translate.google.com/?sl=auto&tl=en&text=bonjour"),
        )

        self.assertEqual(evaluate_instant_query("245 * 18"), "= 4410")
        self.assertEqual(evaluate_instant_query("10 km to mi"), "= 6.2137 mi")
        self.assertEqual(evaluate_instant_query("100 oz to g"), "= 2834.95 g")
        self.assertEqual(evaluate_instant_query("0 c to f"), "= 32.00 °F")
        self.assertIsNone(evaluate_instant_query("404"))
        self.assertIsNone(evaluate_instant_query("__import__('os').system('id')"))
        self.assertIsNone(evaluate_instant_query("99999 ** 999"))

        dirty = "https://youtu.be/xyz?si=track123&t=42&utm_medium=social&gclid=99"
        self.assertEqual(strip_tracking_params(dirty), "https://youtu.be/xyz?t=42")
        self.assertEqual(
            format_markdown_link("Demo [Video]", dirty),
            r"[Demo \[Video\]](https://youtu.be/xyz?t=42)",
        )

    def test_session_store_notes_store_and_scratchpad_dialog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sess = SessionStore(Path(tmp) / "profile")
            sess.save_urls(["https://example.com", "javascript:alert(1)", "https://github.com"])
            self.assertEqual(stat.S_IMODE(sess.session_file.stat().st_mode), 0o600)
            self.assertEqual(sess.load_urls(), ["https://example.com", "https://github.com"])

            notes = NotesStore(Path(tmp) / "profile")
            dlg = ScratchpadDialog(notes)
            dlg.editor.setPlainText("Remember Cmd+K for Command Palette!")
            dlg._save_and_close()
            self.assertEqual(stat.S_IMODE(notes.notes_file.stat().st_mode), 0o600)
            self.assertEqual(notes.load(), "Remember Cmd+K for Command Palette!")


if __name__ == "__main__":
    unittest.main(verbosity=2)
