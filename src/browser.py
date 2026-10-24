"""Core Chromium-based multi-tab browser engine with retro UI & Chrome features."""

from __future__ import annotations

import ctypes
import html
import ipaddress
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote_plus

from PyQt6.QtCore import (
    QCoreApplication,
    QCryptographicHash,
    QEvent,
    QObject,
    QPoint,
    QSize,
    QStandardPaths,
    QStringListModel,
    Qt,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import QAction, QCloseEvent, QColor, QIcon, QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import (
    QWebEngineCertificateError,
    QWebEngineDownloadRequest,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QCompleter,
    QDockWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.accounts import AccountManager
from src.ai_sidebar import AISidebar
from src.database import BrowserDatabase
from src.icons import (
    icon_back,
    icon_download,
    icon_forward,
    icon_home,
    icon_leo_ai,
    icon_lock,
    icon_menu,
    icon_plus,
    icon_private,
    icon_reader,
    icon_reload,
    icon_search,
    icon_shield,
    icon_split,
    icon_star,
    icon_stop,
    icon_user,
    icon_vertical_tabs,
)
from src.panels import (
    AccountDialog,
    BookmarksDialog,
    CommandPalette,
    DownloadsDialog,
    HistoryDialog,
    SecurityDialog,
    ensure_history_unlocked,
)
from src.security import (
    enforce_private_permissions,
    is_safe_http_url,
    sanitize_url,
)

HOME_URL = "custom://home"

_DOMAIN_RE = re.compile(
    r"^(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?::\d{1,5})?(?:/.*)?$"
)
_LOCALHOST_RE = re.compile(r"^localhost(?::\d{1,5})?(?:/.*)?$", re.IGNORECASE)
_BLOCKED_SCHEMES = ("javascript:", "vbscript:", "data:", "file:")


def parse_smart_input(raw_text: str, search_engine: str = "duckduckgo") -> QUrl:
    """Convert user address bar input into a safe navigable QUrl (URL or search query)."""
    text = (raw_text or "").strip()
    if not text or text == HOME_URL:
        return QUrl(HOME_URL)

    lower = text.lower()
    if lower.startswith(_BLOCKED_SCHEMES):
        encoded = quote_plus(text)
        if search_engine == "google":
            return QUrl(f"https://www.google.com/search?q={encoded}")
        return QUrl(f"https://duckduckgo.com/?q={encoded}")

    if "://" in text and " " not in text:
        parsed = QUrl.fromUserInput(text)
        if parsed.scheme().lower() in ("http", "https", "custom", "view-source"):
            return parsed
        return QUrl(HOME_URL)

    if text.startswith("about:") and " " not in text:
        return QUrl("about:blank")

    if " " not in text:
        if _LOCALHOST_RE.match(text):
            return QUrl(f"http://{text}")

        host_part = text.split("/", 1)[0].split(":", 1)[0]
        try:
            ipaddress.ip_address(host_part)
            return QUrl(f"http://{text}")
        except ValueError:
            pass

        if _DOMAIN_RE.match(text):
            return QUrl(f"https://{text}")

    encoded = quote_plus(text)
    if search_engine == "google":
        return QUrl(f"https://www.google.com/search?q={encoded}")
    return QUrl(f"https://duckduckgo.com/?q={encoded}")


def build_home_html(is_private: bool = False, search_engine: str = "google") -> str:
    """Generate a minimalist retro New Tab or Private Tab page."""
    search_base = (
        "https://www.google.com/search?q="
        if search_engine == "google"
        else "https://duckduckgo.com/?q="
    )
    engine_label = "Google" if search_engine == "google" else "DuckDuckGo"

    if is_private:
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Private Tab</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background-color: #1A1B22;
    background-image: radial-gradient(#2A2C38 1px, transparent 1px);
    background-size: 22px 22px;
    color: #EAE7F2;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    min-height: 100vh;
    padding: 20px 32px 28px 32px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .top-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11px;
    color: #8F8CA3;
    letter-spacing: 0.08em;
  }}
  .center-area {{
    display: flex;
    flex-direction: column;
    align-items: center;
    margin: auto 0;
    padding: 16px 0;
    width: 100%;
  }}
  .emblem {{
    width: 60px;
    height: 60px;
    border-radius: 50%;
    background: #23252F;
    border: 2px solid #9A8FD0;
    box-shadow: 3px 3px 0 #101116;
    display: flex;
    align-items: center;
    justify-content: center;
    margin-bottom: 16px;
  }}
  h1 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 26px;
    font-weight: 600;
    color: #F4F2FA;
    margin-bottom: 6px;
  }}
  .lead {{
    color: #9F9DB3;
    font-size: 13px;
    margin-bottom: 24px;
    text-align: center;
  }}
  .search-box {{
    width: 100%;
    max-width: 560px;
    display: flex;
    background: #15161C;
    border: 1.5px solid #9A8FD0;
    box-shadow: 4px 4px 0 #101116;
    border-radius: 7px;
    overflow: hidden;
    margin-bottom: 30px;
  }}
  .search-box input {{
    flex: 1;
    border: none;
    background: transparent;
    color: #F4F2FA;
    font-size: 14px;
    padding: 12px 16px;
    outline: none;
  }}
  .search-box input::placeholder {{ color: #6E6C80; }}
  .search-box button {{
    border: none;
    border-left: 1.5px solid #9A8FD0;
    background: #9A8FD0;
    color: #15161C;
    padding: 0 22px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.1em;
    cursor: pointer;
  }}
  .search-box button:hover {{ background: #B0A6E3; }}
  .info-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    width: 100%;
    max-width: 560px;
  }}
  .info-card {{
    background: #21232C;
    border: 1px solid #323544;
    border-radius: 7px;
    padding: 16px 18px;
  }}
  .info-card h3 {{
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #BEB5E8;
    margin-bottom: 10px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
  .info-card ul {{
    list-style: none;
    font-size: 12px;
    color: #A7A5B8;
    line-height: 1.65;
  }}
  .info-card li::before {{
    content: "• ";
    color: #9A8FD0;
    font-weight: 700;
  }}
</style>
</head>
<body>
  <div class="top-row">
    <span>INCOGNITO • IN-MEMORY SESSION</span>
    <span id="priv-clock">--:--</span>
  </div>

  <div class="center-area">
    <div class="emblem">
      <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#BEB5E8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M3 11h18"/><path d="M6 11l1.5-5h9L18 11"/>
        <circle cx="8.5" cy="16" r="2.5"/><circle cx="15.5" cy="16" r="2.5"/><path d="M11 16h2"/>
      </svg>
    </div>
    <h1>You've gone Private</h1>
    <p class="lead">This tab stays isolated from your profile and leaves zero local trace.</p>

    <form class="search-box" id="priv-search">
      <input id="q" type="text" placeholder="Search {engine_label} privately..." autofocus />
      <button type="submit">SEARCH</button>
    </form>

    <div class="info-grid">
      <div class="info-card">
        <h3>Not Saved Locally</h3>
        <ul>
          <li>Browsing history &amp; URLs</li>
          <li>Cookies &amp; site storage</li>
          <li>Form inputs &amp; cache on disk</li>
        </ul>
      </div>
      <div class="info-card">
        <h3>Still Visible To</h3>
        <ul>
          <li>Websites you sign into</li>
          <li>Your campus or work firewall</li>
          <li>Your internet service provider</li>
        </ul>
      </div>
    </div>
  </div>

  <div></div>

  <script>
    function updatePrivClock() {{
      var now = new Date();
      var h = String(now.getHours()).padStart(2, "0");
      var m = String(now.getMinutes()).padStart(2, "0");
      document.getElementById("priv-clock").textContent = h + ":" + m;
    }}
    updatePrivClock();
    setInterval(updatePrivClock, 10000);

    document.getElementById("priv-search").addEventListener("submit", function(e) {{
      e.preventDefault();
      var q = document.getElementById("q").value.trim();
      if (q) window.location.href = {json.dumps(search_base)} + encodeURIComponent(q);
    }});
  </script>
</body>
</html>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>New Tab</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background-color: #EFE8D8;
    background-image: radial-gradient(#D4CCB7 1px, transparent 1px);
    background-size: 22px 22px;
    color: #2B2825;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    min-height: 100vh;
    padding: 18px 28px 24px 28px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .top-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    position: relative;
  }}
  .meta-left {{
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    color: #6B655B;
    letter-spacing: 0.06em;
    display: flex;
    gap: 14px;
    align-items: center;
  }}
  .top-actions {{
    display: flex;
    align-items: center;
    gap: 14px;
    font-size: 13px;
  }}
  .top-link {{
    color: #2B2825;
    text-decoration: none;
    font-weight: 500;
  }}
  .top-link:hover {{
    text-decoration: underline;
    color: #C9533B;
  }}
  .apps-btn {{
    width: 34px;
    height: 34px;
    border-radius: 50%;
    border: 1.5px solid transparent;
    background: transparent;
    display: flex;
    align-items: center;
    justify-content: center;
