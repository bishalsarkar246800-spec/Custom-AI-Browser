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
    QApplication,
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
    ScratchpadDialog,
    SecurityDialog,
    ensure_history_unlocked,
)
from src.productivity import (
    NotesStore,
    SessionStore,
    evaluate_instant_query,
    format_markdown_link,
    resolve_bang_shortcut,
    strip_tracking_params,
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
    """Convert user address bar input into a safe navigable QUrl (URL, !bang, or search query)."""
    text = (raw_text or "").strip()
    if not text or text == HOME_URL:
        return QUrl(HOME_URL)

    bang = resolve_bang_shortcut(text)
    if bang is not None and bang[0] == "url":
        return QUrl(bang[1])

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
    cursor: pointer;
  }}
  .apps-btn:hover {{
    background: #E2DAC6;
    border-color: #C6BCA6;
  }}
  .signin-pill {{
    text-decoration: none;
    background: #7AA7A1;
    color: #FCF9F2;
    border: 1.5px solid #2B2825;
    box-shadow: 2px 2px 0 #2B2825;
    border-radius: 16px;
    padding: 6px 15px;
    font-size: 12px;
    font-weight: 700;
  }}
  .signin-pill:hover {{
    background: #6A9892;
  }}
  .apps-menu {{
    position: absolute;
    top: 44px;
    right: 0;
    width: 284px;
    background: #FAF6EC;
    border: 2px solid #2B2825;
    box-shadow: 5px 5px 0 #2B2825;
    border-radius: 8px;
    padding: 14px;
    display: none;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
    z-index: 50;
  }}
  .apps-menu.open {{
    display: grid;
  }}
  .app-item {{
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 6px;
    padding: 10px 4px;
    border-radius: 6px;
    border: 1px solid transparent;
    text-decoration: none;
    color: #2B2825;
    font-size: 11px;
    font-weight: 600;
  }}
  .app-item:hover {{
    background: #EFE8D8;
    border-color: #2B2825;
  }}
  .app-badge {{
    width: 34px;
    height: 34px;
    border-radius: 8px;
    border: 1.5px solid #2B2825;
    display: flex;
    align-items: center;
    justify-content: center;
    font-family: Georgia, serif;
    font-weight: 700;
    font-size: 14px;
    color: #FCF9F2;
  }}
  .center-area {{
    display: flex;
    flex-direction: column;
    align-items: center;
    margin: auto 0;
    padding: 24px 0;
  }}
  .emblem {{
    width: 62px;
    height: 62px;
    border-radius: 50%;
    background: #7AA7A1;
    border: 2px solid #2B2825;
    box-shadow: 3px 3px 0 #2B2825;
    display: flex;
    align-items: center;
    justify-content: center;
    font-family: Georgia, "Times New Roman", serif;
    font-size: 22px;
    font-weight: 700;
    color: #FCF9F2;
    letter-spacing: 0.04em;
    margin-bottom: 18px;
  }}
  .ribbon {{
    display: inline-block;
    background: #FAF6EC;
    border: 1.5px solid #2B2825;
    padding: 3px 16px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11px;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: #2B2825;
    margin-bottom: 28px;
  }}
  .search-box {{
    width: 100%;
    max-width: 540px;
    display: flex;
    background: #FCF9F2;
    border: 2px solid #2B2825;
    box-shadow: 4px 4px 0 #2B2825;
    border-radius: 6px;
    overflow: hidden;
    margin-bottom: 30px;
  }}
  .search-box input {{
    flex: 1;
    border: none;
    background: transparent;
    color: #2B2825;
    font-size: 14px;
    padding: 12px 16px;
    outline: none;
  }}
  .search-box input::placeholder {{ color: #8E877A; }}
  .search-box button {{
    border: none;
    border-left: 2px solid #2B2825;
    background: #C9533B;
    color: #FCF9F2;
    padding: 0 22px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.1em;
    cursor: pointer;
  }}
  .search-box button:hover {{ background: #D66048; }}
  .links {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    justify-content: center;
    max-width: 660px;
  }}
  .tile {{
    display: flex;
    align-items: center;
    gap: 8px;
    text-decoration: none;
    color: #2B2825;
    background: #FAF6EC;
    border: 1.5px solid #2B2825;
    box-shadow: 2px 2px 0 #C5BBA4;
    border-radius: 5px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
    transition: transform 0.12s ease, box-shadow 0.12s ease;
  }}
  .tile:hover {{
    transform: translate(-1px, -1px);
    box-shadow: 3px 3px 0 #2B2825;
    background: #FFFFFF;
  }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
</style>
</head>
<body>
  <div class="top-row">
    <div class="meta-left">
      <span id="date-label">LOCAL EDITION</span>
      <span>•</span>
      <span id="clock">--:--</span>
    </div>

    <div class="top-actions">
      <a class="top-link" href="https://mail.google.com">Gmail</a>
      <a class="top-link" href="https://www.google.com/imghp">Images</a>
      <button class="apps-btn" id="apps-toggle" type="button" title="Google Apps">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="#2B2825">
          <circle cx="5" cy="5" r="2"/><circle cx="12" cy="5" r="2"/><circle cx="19" cy="5" r="2"/>
          <circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/>
          <circle cx="5" cy="19" r="2"/><circle cx="12" cy="19" r="2"/><circle cx="19" cy="19" r="2"/>
        </svg>
      </button>
      <a class="signin-pill" href="https://accounts.google.com">Sign in</a>
    </div>

    <div class="apps-menu" id="apps-menu">
      <a class="app-item" href="https://www.google.com"><span class="app-badge" style="background:#C9533B;">G</span>Search</a>
      <a class="app-item" href="https://mail.google.com"><span class="app-badge" style="background:#B5412A;">M</span>Gmail</a>
      <a class="app-item" href="https://drive.google.com"><span class="app-badge" style="background:#5E8F89;">D</span>Drive</a>
      <a class="app-item" href="https://docs.google.com"><span class="app-badge" style="background:#4A749F;">Doc</span>Docs</a>
      <a class="app-item" href="https://sheets.google.com"><span class="app-badge" style="background:#4E7F65;">S</span>Sheets</a>
      <a class="app-item" href="https://www.youtube.com"><span class="app-badge" style="background:#C9423B;">▶</span>YouTube</a>
      <a class="app-item" href="https://maps.google.com"><span class="app-badge" style="background:#7AA7A1;">Mp</span>Maps</a>
      <a class="app-item" href="https://calendar.google.com"><span class="app-badge" style="background:#C9933B;">31</span>Calendar</a>
      <a class="app-item" href="https://github.com"><span class="app-badge" style="background:#2B2825;">GH</span>GitHub</a>
    </div>
  </div>

  <div class="center-area">
    <div class="emblem" style="background:transparent;border:none;box-shadow:none;width:72px;height:72px;margin-bottom:14px;">
      <svg width="72" height="72" viewBox="0 0 512 512">
        <defs><clipPath id="ntpGlobe"><circle cx="250" cy="250" r="130"/></clipPath></defs>
        <rect x="44" y="44" width="436" height="436" rx="104" fill="#2B2825"/>
        <rect x="32" y="32" width="436" height="436" rx="104" fill="#EFE8D8" stroke="#2B2825" stroke-width="16"/>
        <rect x="64" y="64" width="372" height="372" rx="76" fill="#FAF6EC" stroke="#C6BCA6" stroke-width="6"/>
        <circle cx="250" cy="250" r="132" fill="#7AA7A1"/>
        <g clip-path="url(#ntpGlobe)">
          <ellipse cx="250" cy="250" rx="64" ry="132" fill="none" stroke="#EFE8D8" stroke-width="9"/>
          <line x1="116" y1="250" x2="384" y2="250" stroke="#EFE8D8" stroke-width="9"/>
          <path d="M126 184 Q250 212 374 184" fill="none" stroke="#EFE8D8" stroke-width="8"/>
          <path d="M126 316 Q250 288 374 316" fill="none" stroke="#EFE8D8" stroke-width="8"/>
        </g>
        <circle cx="250" cy="250" r="132" fill="none" stroke="#2B2825" stroke-width="14"/>
        <g transform="rotate(25 250 250)">
          <polygon points="250,126 282,250 250,236 218,250" fill="#C9533B" stroke="#2B2825" stroke-width="10" stroke-linejoin="round"/>
          <polygon points="250,374 282,250 250,264 218,250" fill="#FAF6EC" stroke="#2B2825" stroke-width="10" stroke-linejoin="round"/>
        </g>
        <circle cx="250" cy="250" r="20" fill="#EFE8D8" stroke="#2B2825" stroke-width="10"/>
        <circle cx="250" cy="250" r="7" fill="#C9533B"/>
      </svg>
    </div>
    <div class="ribbon">Minimalist Web</div>

    <form class="search-box" id="home-search">
      <input id="q" type="text" placeholder="Search {engine_label} or enter URL..." autofocus />
      <button type="submit">SEARCH</button>
    </form>

    <div class="links">
      <a class="tile" href="https://www.google.com"><span class="dot" style="background:#C9533B;"></span>Google</a>
      <a class="tile" href="https://github.com"><span class="dot" style="background:#2B2825;"></span>GitHub</a>
      <a class="tile" href="https://www.wikipedia.org"><span class="dot" style="background:#7AA7A1;"></span>Wikipedia</a>
      <a class="tile" href="https://docs.python.org/3/"><span class="dot" style="background:#C9933B;"></span>Python Docs</a>
      <a class="tile" href="https://news.ycombinator.com"><span class="dot" style="background:#D96B27;"></span>Hacker News</a>
    </div>
  </div>

  <div></div>

  <script>
    function updateClock() {{
      var now = new Date();
      var days = ["SUN","MON","TUE","WED","THU","FRI","SAT"];
      var months = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"];
      var h = String(now.getHours()).padStart(2, "0");
      var m = String(now.getMinutes()).padStart(2, "0");
      document.getElementById("clock").textContent = h + ":" + m;
      document.getElementById("date-label").textContent =
        days[now.getDay()] + " " + months[now.getMonth()] + " " + now.getDate();
    }}
    updateClock();
    setInterval(updateClock, 10000);

    var appsToggle = document.getElementById("apps-toggle");
    var appsMenu = document.getElementById("apps-menu");
    appsToggle.addEventListener("click", function (e) {{
      e.stopPropagation();
      appsMenu.classList.toggle("open");
    }});
    document.addEventListener("click", function (e) {{
      if (!appsMenu.contains(e.target) && e.target !== appsToggle) {{
        appsMenu.classList.remove("open");
      }}
    }});

    document.getElementById("home-search").addEventListener("submit", function (e) {{
      e.preventDefault();
      var q = document.getElementById("q").value.trim();
      if (q) {{
        window.location.href = {json.dumps(search_base)} + encodeURIComponent(q);
      }}
    }});
  </script>
</body>
</html>"""


def build_error_html(failed_url: str, reason: str = "") -> str:
    """Generate a minimalist retro error page safely without HTML/JS injection."""
    display_url = html.escape(sanitize_url(failed_url or "Unknown URL"))
    display_reason = html.escape(
        reason or "Could not load the requested address. Check your connection or verify the URL."
    )
    retry_target = failed_url if is_safe_http_url(failed_url) else ""
    safe_js_url = json.dumps(retry_target).replace("<", "\\u003c")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Unable to Load Page</title>
<style>
  body {{
    background-color: #EFE8D8;
    color: #2B2825;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 100vh;
    margin: 0;
  }}
  .box {{
    max-width: 500px;
    background: #FAF6EC;
    border: 2px solid #2B2825;
    box-shadow: 4px 4px 0 #2B2825;
    border-radius: 6px;
    padding: 28px;
  }}
  .tag {{
    color: #C9533B;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin-bottom: 10px;
  }}
  h2 {{ font-family: Georgia, serif; margin: 0 0 10px 0; font-size: 22px; }}
  p {{ color: #5D574E; line-height: 1.5; font-size: 13px; word-break: break-word; }}
  .url {{
    background: #EFE8D8;
    border: 1px solid #C6BCA6;
    border-radius: 4px;
    padding: 10px 12px;
    font-family: ui-monospace, monospace;
    font-size: 12px;
    color: #2B2825;
    margin: 14px 0 20px 0;
  }}
  button {{
    background: #C9533B;
    color: #FCF9F2;
    border: 1.5px solid #2B2825;
    border-radius: 5px;
    padding: 9px 18px;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.06em;
    cursor: pointer;
  }}
  button:hover {{ background: #D66048; }}
</style>
</head>
<body>
  <div class="box">
    <div class="tag">Connection Error</div>
    <h2>Page Unreachable</h2>
    <p>{display_reason}</p>
    <div class="url">{display_url}</div>
    <button id="retry-btn" type="button">RETRY</button>
  </div>
  <script>
    (function () {{
      var target = {safe_js_url};
      var btn = document.getElementById("retry-btn");
      btn.addEventListener("click", function () {{
        if (target) {{
          window.location.href = target;
        }}
      }});
    }})();
  </script>
</body>
</html>"""


class BrowserPage(QWebEnginePage):
    """Hardened QWebEnginePage blocking dangerous link/redirect schemes."""

    def __init__(self, profile: QWebEngineProfile, is_private: bool = False, parent=None) -> None:
        super().__init__(profile, parent)
        self.setBackgroundColor(QColor("#1A1B22" if is_private else "#EFE8D8"))

    def acceptNavigationRequest(  # noqa: N802
        self,
        url: QUrl,
        nav_type: QWebEnginePage.NavigationType,
        is_main_frame: bool,
    ) -> bool:
        scheme = url.scheme().lower()
        if scheme in ("javascript", "vbscript"):
            return False
        if is_main_frame and scheme == "file":
            return False
        if (
            is_main_frame
            and scheme == "data"
            and nav_type
            in (
                QWebEnginePage.NavigationType.NavigationTypeLinkClicked,
                QWebEnginePage.NavigationType.NavigationTypeFormSubmitted,
                QWebEnginePage.NavigationType.NavigationTypeRedirect,
            )
        ):
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)


class BrowserWebView(QWebEngineView):
    """Custom QWebEngineView supporting new-tab popups, smart context actions, private mode, and error recovery."""

    def __init__(
        self,
        profile: QWebEngineProfile,
        create_tab_callback: Callable[[bool], "BrowserWebView"],
        search_engine_getter: Callable[[], str],
        is_private: bool = False,
        ask_ai_callback: Callable[[str], None] | None = None,
        split_view_url_callback: Callable[[QUrl], None] | None = None,
        toggle_reading_mode_callback: Callable[[], None] | None = None,
        copy_clean_url_callback: Callable[[str], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._create_tab_callback = create_tab_callback
        self._search_engine_getter = search_engine_getter
        self._ask_ai_callback = ask_ai_callback
        self._split_view_url_callback = split_view_url_callback
        self._toggle_reading_mode_callback = toggle_reading_mode_callback
        self._copy_clean_url_callback = copy_clean_url_callback
        self.is_private = is_private
        self.intended_url: str = HOME_URL
        self._pending_url: str = ""
        self.is_showing_error: bool = False
        self.is_loading: bool = False
        self._suppress_next_error: bool = False
        self._last_cert_error: str = ""

        page = BrowserPage(profile, is_private=is_private, parent=self)
        self.setPage(page)

    def navigate_to(self, url: QUrl) -> None:
        """Navigate cleanly, handling custom://home internally."""
        url_str = url.toString()
        self.is_showing_error = False
        self._last_cert_error = ""
        if url_str == HOME_URL or not url_str:
            self.intended_url = HOME_URL
            self._pending_url = ""
            self._suppress_next_error = True
            self.setHtml(
                build_home_html(
                    is_private=self.is_private,
                    search_engine=self._search_engine_getter(),
                ),
                QUrl(HOME_URL),
            )
            return

        self.intended_url = url_str
        self._pending_url = url_str
        self._suppress_next_error = False
        self.setUrl(url)

    def reload_current(self) -> None:
        """Reload the actual intended URL (even if currently showing an error page)."""
        if self.intended_url == HOME_URL:
            self.navigate_to(QUrl(HOME_URL))
        elif self.is_showing_error and self.intended_url:
            self.navigate_to(QUrl(self.intended_url))
        else:
            self.reload()

    def createWindow(self, window_type: QWebEnginePage.WebWindowType):  # noqa: N802
        """Open target=_blank links and JS popups in a new tab (preserving Private mode)."""
        return self._create_tab_callback(self.is_private)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        """Show a streamlined 1-click webpage context menu (Search, Ask AI, Split View, Clean Link)."""
        req = self.lastContextMenuRequest()
        selected = (req.selectedText() if req is not None else self.selectedText() or "").strip()
        link_url = req.linkUrl() if req is not None else QUrl()
        has_link = link_url.isValid() and link_url.scheme().lower() in ("http", "https")

        menu = QMenu(self)

        if selected:
            preview = selected if len(selected) <= 28 else selected[:27] + "…"
            engine = self._search_engine_getter()
            engine_name = "Google" if engine == "google" else "DuckDuckGo"
            search_act = QAction(f'Search {engine_name} for "{preview}"', self)
            search_base = (
                "https://www.google.com/search?q="
                if engine == "google"
                else "https://duckduckgo.com/?q="
            )
            search_act.triggered.connect(
                lambda _c=False, q=selected, base=search_base: self._open_url_in_new_tab(
                    QUrl(f"{base}{quote_plus(q)}"), self.is_private
                )
            )
            menu.addAction(search_act)

            if self._ask_ai_callback is not None:
                explain_act = QAction("Ask AI: Explain Selection", self)
                explain_act.triggered.connect(
                    lambda _c=False, q=selected: self._ask_ai_callback(
                        f"Explain this clearly and concisely:\n\n{q[:3000]}"
                    )
                )
                summarize_act = QAction("Ask AI: Summarize Selection", self)
                summarize_act.triggered.connect(
                    lambda _c=False, q=selected: self._ask_ai_callback(
                        f"Summarize the key points in bullets:\n\n{q[:3000]}"
                    )
                )
                translate_act = QAction("Ask AI: Translate to English", self)
                translate_act.triggered.connect(
                    lambda _c=False, q=selected: self._ask_ai_callback(
                        f"Translate this naturally into English:\n\n{q[:3000]}"
                    )
                )
                menu.addAction(explain_act)
                menu.addAction(summarize_act)
                menu.addAction(translate_act)

            copy_sel_act = QAction("Copy Selected Text", self)
            copy_sel_act.triggered.connect(
                lambda: self.page().triggerAction(QWebEnginePage.WebAction.Copy)
            )
            menu.addAction(copy_sel_act)
            menu.addSeparator()

        if has_link:
            open_tab_act = QAction("Open Link in New Tab", self)
            open_tab_act.triggered.connect(
                lambda _c=False, u=link_url: self._open_url_in_new_tab(u, self.is_private)
            )
            menu.addAction(open_tab_act)

            if self._split_view_url_callback is not None:
                split_act = QAction("Open Link in Split View", self)
                split_act.triggered.connect(
                    lambda _c=False, u=link_url: self._split_view_url_callback(u)
                )
                menu.addAction(split_act)

            priv_act = QAction("Open Link in Private Tab", self)
            priv_act.triggered.connect(
                lambda _c=False, u=link_url: self._open_url_in_new_tab(u, True)
            )
            menu.addAction(priv_act)

            copy_link_act = QAction("Copy Clean Link (Strip Trackers)", self)
            copy_link_act.triggered.connect(
                lambda _c=False, u=link_url.toString(): (
                    self._copy_clean_url_callback(u)
                    if self._copy_clean_url_callback is not None
                    else QApplication.clipboard().setText(strip_tracking_params(u))
                )
            )
            menu.addAction(copy_link_act)
            menu.addSeparator()

        back_act = QAction("Back", self)
        back_act.setEnabled(self.history().canGoBack())
        back_act.triggered.connect(self.back)
        fwd_act = QAction("Forward", self)
        fwd_act.setEnabled(self.history().canGoForward())
        fwd_act.triggered.connect(self.forward)
        rel_act = QAction("Reload Page", self)
        rel_act.triggered.connect(self.reload_current)
        menu.addAction(back_act)
        menu.addAction(fwd_act)
        menu.addAction(rel_act)

        if self._toggle_reading_mode_callback is not None or self._copy_clean_url_callback is not None:
            menu.addSeparator()
        if self._copy_clean_url_callback is not None and self.intended_url not in ("", HOME_URL):
            copy_page_act = QAction("Copy Clean Page URL", self)
            copy_page_act.triggered.connect(
                lambda _c=False, u=self.intended_url: self._copy_clean_url_callback(u)
            )
            copy_md_act = QAction("Copy Page as Markdown Link", self)
            copy_md_act.triggered.connect(
                lambda _c=False, t=self.title(), u=self.intended_url: QApplication.clipboard().setText(
                    format_markdown_link(t, u)
                )
            )
            menu.addAction(copy_page_act)
            menu.addAction(copy_md_act)
        if self._toggle_reading_mode_callback is not None and self.intended_url not in ("", HOME_URL):
            reader_act = QAction("Toggle Paper Reading Mode", self)
            reader_act.triggered.connect(self._toggle_reading_mode_callback)
            menu.addAction(reader_act)

        inspect_act = QAction("Inspect Element", self)
        inspect_act.triggered.connect(
            lambda: self.page().triggerAction(QWebEnginePage.WebAction.InspectElement)
        )
        menu.addSeparator()
        menu.addAction(inspect_act)
        menu.exec(event.globalPos())

    def _open_url_in_new_tab(self, url: QUrl, is_private: bool) -> None:
        tab = self._create_tab_callback(is_private)
        tab.navigate_to(url)


class SplitTabContainer(QSplitter):
    """Holds one primary BrowserWebView and an optional side-by-side split BrowserWebView."""

    def __init__(self, primary_view: BrowserWebView, parent=None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.primary_view = primary_view
        self.secondary_view: BrowserWebView | None = None
        self.active_pane: BrowserWebView = primary_view
        self.setHandleWidth(3)
        self.addWidget(primary_view)

    def set_secondary(self, view: BrowserWebView) -> None:
        if self.secondary_view is not None:
            return
        self.secondary_view = view
        self.addWidget(view)
        self.setSizes([max(200, self.width() // 2), max(200, self.width() // 2)])
        self.active_pane = view

    def remove_secondary(self) -> BrowserWebView | None:
        if self.secondary_view is None:
            return None
        sec = self.secondary_view
        self.secondary_view = None
        self.active_pane = self.primary_view
        sec.setParent(None)
        return sec

    def views(self) -> list[BrowserWebView]:
        out = [self.primary_view]
        if self.secondary_view is not None:
            out.append(self.secondary_view)
        return out


class BrowserTabsController(QStackedWidget):
    """Couples top QTabBar & optional vertical rail with SplitTabContainer stack."""

    tab_switched = pyqtSignal(int)
    close_tab_requested = pyqtSignal(int)
    tabs_list_changed = pyqtSignal()

    def __init__(self, tab_bar: QTabBar, parent=None) -> None:
        super().__init__(parent)
        self.tab_bar = tab_bar
        self.tab_bar.currentChanged.connect(self._sync_stack_to_tab)
        self.tab_bar.tabMoved.connect(self._on_tab_moved)

    def _sync_stack_to_tab(self, index: int) -> None:
        if 0 <= index < self.count():
            super().setCurrentIndex(index)
            self.tab_switched.emit(index)

    def _on_tab_moved(self, from_idx: int, to_idx: int) -> None:
        container = super().widget(from_idx)
        if container is None:
            return
        was_current = super().currentWidget() is container
        self.removeWidget(container)
        self.insertWidget(to_idx, container)
        if was_current:
            super().setCurrentIndex(to_idx)
            self.tab_switched.emit(to_idx)
        self.tabs_list_changed.emit()

    def container_at(self, index: int) -> SplitTabContainer | None:
        w = super().widget(index)
        return w if isinstance(w, SplitTabContainer) else None

    def widget(self, index: int) -> QWidget | None:  # noqa: N802
        w = super().widget(index)
        if isinstance(w, SplitTabContainer):
            return w.active_pane
        return w

    def currentWidget(self) -> QWidget | None:  # noqa: N802
        w = super().currentWidget()
        if isinstance(w, SplitTabContainer):
            return w.active_pane
        return w

    def indexOf(self, target: QWidget | None) -> int:  # noqa: N802
        if target is None:
            return -1
        for i in range(self.count()):
            w = super().widget(i)
            if w is target:
                return i
            if isinstance(w, SplitTabContainer) and target in w.views():
                return i
        return -1

    def addTab(self, view: BrowserWebView, label: str) -> int:  # noqa: N802
        container = SplitTabContainer(view, self)
        idx = self.addWidget(container)
        self.tab_bar.addTab(label)
        close_btn = QToolButton(self.tab_bar)
        close_btn.setObjectName("TabCloseBtn")
        close_btn.setIcon(icon_stop("#6B655B"))
        close_btn.setIconSize(QSize(11, 11))
        close_btn.setFixedSize(18, 18)
        close_btn.setToolTip("Close Tab")
        close_btn.clicked.connect(
            lambda _c=False, c=container: self.close_tab_requested.emit(self.indexOf(c))
        )
        self.tab_bar.setTabButton(idx, QTabBar.ButtonPosition.RightSide, close_btn)
        self.tabs_list_changed.emit()
        return idx

    def removeTab(self, index: int) -> None:  # noqa: N802
        container = super().widget(index)
        self.tab_bar.removeTab(index)
        if container is not None:
            self.removeWidget(container)
        self.tabs_list_changed.emit()

    def setCurrentIndex(self, index: int) -> None:  # noqa: N802
        self.tab_bar.setCurrentIndex(index)
        super().setCurrentIndex(index)
        self.tab_switched.emit(index)

    def setTabText(self, index: int, text: str) -> None:  # noqa: N802
        self.tab_bar.setTabText(index, text)
        self.tabs_list_changed.emit()

    def setTabToolTip(self, index: int, tip: str) -> None:  # noqa: N802
        self.tab_bar.setTabToolTip(index, tip)

    def setTabIcon(self, index: int, icon: QIcon) -> None:  # noqa: N802
        self.tab_bar.setTabIcon(index, icon)
        self.tabs_list_changed.emit()


class _OmniboxFocusFilter(QObject):
    """Updates QFrame#OmniboxContainer border highlight when UrlBar gains/loses focus."""

    def __init__(self, container: QFrame, parent=None) -> None:
        super().__init__(parent)
        self.container = container

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.FocusIn:
            self.container.setProperty("focused", "true")
            self.container.style().unpolish(self.container)
            self.container.style().polish(self.container)
        elif event.type() == QEvent.Type.FocusOut:
            self.container.setProperty("focused", "false")
            self.container.style().unpolish(self.container)
            self.container.style().polish(self.container)
        return super().eventFilter(obj, event)


class _DraggableTabStrip(QWidget):
    """Top tab strip widget allowing native-feeling window drag on empty space."""

    def __init__(self, window: QMainWindow, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._win = window
        self._drag_pos: QPoint | None = None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self._win.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self._win.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if self._win.isMaximized():
                self._win.showNormal()
            else:
                self._win.showMaximized()
        super().mouseDoubleClickEvent(event)


class BrowserWindow(QMainWindow):
    """Main browser window with local accounts, Chrome tools, and retro minimalist UI."""

    tab_changed_signal = pyqtSignal(str, str)

    def __init__(self, base_dir: Path) -> None:
        super().__init__()
        self.base_dir = Path(base_dir)
        self.account_manager = AccountManager(self.base_dir / "data")
        self.data_dir = self.account_manager.get_active_data_dir()
        self.db = BrowserDatabase(self.data_dir / "browser.db")
        self.session_store = SessionStore(self.data_dir)
        self.notes_store = NotesStore(self.data_dir)

        self.search_engine = "google"
        self._active_downloads: dict[int, QWebEngineDownloadRequest] = {}
        self._download_history: list[dict[str, Any]] = []
        self._closed_tabs_stack: list[str] = []
        self._trusted_cert_fps: set[str] = set()
        self._declined_cert_fps: set[str] = set()

        self.setWindowTitle("New Tab")
        self.resize(1380, 860)
        self._mac_titlebar_styled = False

        self._setup_profiles()
        self._setup_ui()
        self._setup_menubar_and_shortcuts()
        self._setup_ai_sidebar()
        self._setup_devtools_dock()
        self._refresh_profile_button()
        self._refresh_bookmarks_bar()

        self.add_new_tab(QUrl(HOME_URL), switch_to=True)

    # ------------------------------------------------------------------
    # Profiles & Security Settings
    # ------------------------------------------------------------------
    @classmethod
    def _apply_hardened_settings(cls, profile: QWebEngineProfile) -> None:
        settings = profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadImages, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadIconsForPage, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.DnsPrefetchEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ErrorPageEnabled, False)

        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AllowRunningInsecureContent, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AllowGeolocationOnInsecureOrigins, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AllowWindowActivationFromJavaScript, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.HyperlinkAuditingEnabled, False)
        cls._install_google_retro_blend_script(profile)

    @staticmethod
    def _install_google_retro_blend_script(profile: QWebEngineProfile) -> None:
        """Harmonize Google Search pages with the warm retro light theme."""
        script_name = "retro_google_blend"
        scripts = profile.scripts()
        for existing in scripts.find(script_name):
            scripts.remove(existing)

        js = """
        (function() {
          try {
            var host = window.location.hostname || "";
            if (!host.endsWith("google.com") || host.startsWith("accounts.")) return;
            var meta = document.querySelector('meta[name="color-scheme"]');
            if (!meta) {
              meta = document.createElement("meta");
              meta.name = "color-scheme";
              document.head && document.head.appendChild(meta);
            }
            meta.content = "light";
            var style = document.getElementById("retro-blend-css");
            if (!style) {
              style = document.createElement("style");
              style.id = "retro-blend-css";
              style.textContent = `
                html, body {
                  background-color: #EFE8D8 !important;
                  color: #2B2825 !important;
                  color-scheme: light !important;
                }
                body > div, #main, #cnt, #rcnt, #center_col, #top_nav, #searchform, .sfbg {
                  background-color: #EFE8D8 !important;
                }
                .f6F9Be, footer, #footcnt, .c93Gbe {
                  background-color: #E4DCC8 !important;
                  border-color: #C6BCA6 !important;
                }
                .RNNXgb, form[role="search"] .RNNXgb {
                  background-color: #FCF9F2 !important;
                  border: 1.5px solid #2B2825 !important;
                  box-shadow: 2px 2px 0 #C5BBA4 !important;
                }
                .RNNXgb input, .RNNXgb textarea, .gLFyf {
                  color: #2B2825 !important;
                }
                a, .gb_X, .gb_W { color: #2B2825 !important; }
                .LC20lb, h3 { color: #255852 !important; }
                .gNO89b, .RNmpXc {
                  background-color: #FAF6EC !important;
                  border: 1px solid #C6BCA6 !important;
                  color: #2B2825 !important;
                }
              `;
              (document.head || document.documentElement).appendChild(style);
            }
          } catch (e) {}
        })();
        """
        script = QWebEngineScript()
        script.setName(script_name)
        script.setSourceCode(js)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        script.setRunsOnSubFrames(False)
        scripts.insert(script)

    def _setup_profiles(self) -> None:
        user_agent = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        )
        self._init_persistent_profile(user_agent)

        self.private_profile = QWebEngineProfile(self)
        self.private_profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        self.private_profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
        )
        self.private_profile.setHttpUserAgent(user_agent)
        self._apply_hardened_settings(self.private_profile)
        self.private_profile.downloadRequested.connect(self._on_download_requested)

    def _init_persistent_profile(self, user_agent: str | None = None) -> None:
        profile_root = self.data_dir / "browser_profile"
        cache_dir = profile_root / "cache"
        storage_dir = profile_root / "storage"
        cache_dir.mkdir(parents=True, exist_ok=True)
        storage_dir.mkdir(parents=True, exist_ok=True)

        enforce_private_permissions(profile_root, is_dir=True)
        enforce_private_permissions(cache_dir, is_dir=True)
        enforce_private_permissions(storage_dir, is_dir=True)

        ua = user_agent or (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        )
        active = self.account_manager.get_active_user()
        prof_name = f"profile_{active['id']}" if active else "custom_ai_browser"

        self.profile = QWebEngineProfile(prof_name, self)
        self.profile.setPersistentStoragePath(str(storage_dir))
        self.profile.setCachePath(str(cache_dir))
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        self.profile.setHttpCacheMaximumSize(100 * 1024 * 1024)
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        self.profile.setHttpUserAgent(ua)
        self._apply_hardened_settings(self.profile)
        self.profile.downloadRequested.connect(self._on_download_requested)

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _setup_ui(self) -> None:
        central = QWidget(self)
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)

        # 1. Top Tab Strip (with macOS inline traffic-light spacing)
        self.tab_strip = _DraggableTabStrip(self)
        self.tab_strip.setObjectName("TabStripContainer")
        self.tab_strip.setFixedHeight(42)
        tab_strip_layout = QHBoxLayout(self.tab_strip)
        left_pad = 78 if sys.platform == "darwin" else 8
        tab_strip_layout.setContentsMargins(left_pad, 0, 10, 0)
        tab_strip_layout.setSpacing(2)

        self.tab_bar = QTabBar()
        self.tab_bar.setObjectName("BrowserTabBar")
        self.tab_bar.setDocumentMode(True)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.setTabsClosable(False)
        self.tab_bar.setMovable(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        self.tab_bar.setIconSize(QSize(15, 15))
        self.tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tab_bar.customContextMenuRequested.connect(self._on_tab_context_menu)
        tab_strip_layout.addWidget(self.tab_bar)

        self.new_tab_btn = QToolButton()
        self.new_tab_btn.setObjectName("NewTabBtn")
        self.new_tab_btn.setIcon(icon_plus())
        self.new_tab_btn.setIconSize(QSize(15, 15))
        self.new_tab_btn.setToolTip("New Tab (Cmd/Ctrl+T)")
        self.new_tab_btn.clicked.connect(
            lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True)
        )
        tab_strip_layout.addWidget(self.new_tab_btn)
        tab_strip_layout.addStretch()

        central_layout.addWidget(self.tab_strip)

        # 2. Navigation Bar + Pill Omnibox + Profile Button
        self.nav_bar = QWidget()
        self.nav_bar.setObjectName("NavBarContainer")
        self.nav_bar.setFixedHeight(44)
        nav_layout = QHBoxLayout(self.nav_bar)
        nav_layout.setContentsMargins(8, 4, 10, 4)
        nav_layout.setSpacing(4)

        self.back_btn = QToolButton()
        self.back_btn.setObjectName("NavIconBtn")
        self.back_btn.setIcon(icon_back())
        self.back_btn.setIconSize(QSize(18, 18))
        self.back_btn.setToolTip("Back")
        self.back_btn.clicked.connect(self._go_back)
        nav_layout.addWidget(self.back_btn)

        self.forward_btn = QToolButton()
        self.forward_btn.setObjectName("NavIconBtn")
        self.forward_btn.setIcon(icon_forward())
        self.forward_btn.setIconSize(QSize(18, 18))
        self.forward_btn.setToolTip("Forward")
        self.forward_btn.clicked.connect(self._go_forward)
        nav_layout.addWidget(self.forward_btn)

        self.reload_btn = QToolButton()
        self.reload_btn.setObjectName("NavIconBtn")
        self.reload_btn.setIcon(icon_reload())
        self.reload_btn.setIconSize(QSize(17, 17))
        self.reload_btn.setToolTip("Reload / Stop (Cmd/Ctrl+R)")
        self.reload_btn.clicked.connect(self._reload_or_stop)
        nav_layout.addWidget(self.reload_btn)

        self.home_btn = QToolButton()
        self.home_btn.setObjectName("NavIconBtn")
        self.home_btn.setIcon(icon_home())
        self.home_btn.setIconSize(QSize(17, 17))
        self.home_btn.setToolTip("Home")
        self.home_btn.clicked.connect(self._go_home)
        nav_layout.addWidget(self.home_btn)

        # Omnibox
        nav_layout.addSpacing(4)
        self.omnibox_frame = QFrame()
        self.omnibox_frame.setObjectName("OmniboxContainer")
        omnibox_layout = QHBoxLayout(self.omnibox_frame)
        omnibox_layout.setContentsMargins(8, 0, 4, 0)
        omnibox_layout.setSpacing(6)

        self.omnibox_lead_icon = QLabel()
        self.omnibox_lead_icon.setObjectName("OmniboxLeadIcon")
        self.omnibox_lead_icon.setPixmap(icon_search().pixmap(15, 15))
        omnibox_layout.addWidget(self.omnibox_lead_icon)

        self.url_bar = QLineEdit()
        self.url_bar.setObjectName("UrlBar")
        self.url_bar.setPlaceholderText("Search Google or type a URL  (Cmd+K for commands)")
        self.url_bar.returnPressed.connect(self._navigate_from_url_bar)
        self._omnibox_filter = _OmniboxFocusFilter(self.omnibox_frame, self.url_bar)
        self.url_bar.installEventFilter(self._omnibox_filter)

        self._completer_model = QStringListModel(self)
        self._url_completer = QCompleter(self._completer_model, self)
        self._url_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._url_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.url_bar.setCompleter(self._url_completer)
        self.url_bar.textEdited.connect(self._refresh_omnibox_suggestions)
        omnibox_layout.addWidget(self.url_bar, 1)

        self.omnibox_private_pill = QLabel("Private")
        self.omnibox_private_pill.setObjectName("OmniboxPrivatePill")
        self.omnibox_private_pill.hide()
        omnibox_layout.addWidget(self.omnibox_private_pill)

        self.omnibox_zoom_btn = QToolButton()
        self.omnibox_zoom_btn.setObjectName("OmniboxZoomBtn")
        self.omnibox_zoom_btn.setToolTip("Click to reset zoom to 100%")
        self.omnibox_zoom_btn.clicked.connect(lambda: self._set_zoom(1.0))
        self.omnibox_zoom_btn.hide()
        omnibox_layout.addWidget(self.omnibox_zoom_btn)

        self.reader_btn = QToolButton()
        self.reader_btn.setObjectName("OmniboxReaderBtn")
        self.reader_btn.setIcon(icon_reader())
        self.reader_btn.setIconSize(QSize(16, 16))
        self.reader_btn.setToolTip("Toggle Paper Reading Mode (Cmd/Ctrl+Alt+R)")
        self.reader_btn.clicked.connect(self._toggle_reading_mode)
        omnibox_layout.addWidget(self.reader_btn)

        self.bookmark_star_btn = QToolButton()
        self.bookmark_star_btn.setObjectName("OmniboxStarBtn")
        self.bookmark_star_btn.setIcon(icon_star(False))
        self.bookmark_star_btn.setIconSize(QSize(16, 16))
        self.bookmark_star_btn.setToolTip("Bookmark this tab (Cmd/Ctrl+D)")
        self.bookmark_star_btn.clicked.connect(self._toggle_current_bookmark)
        omnibox_layout.addWidget(self.bookmark_star_btn)

        nav_layout.addWidget(self.omnibox_frame, 1)
        nav_layout.addSpacing(4)

        # Right-side Controls: Vertical Tabs, Split View, Downloads, Shield, Assistant, Profile, Menu
        self.vertical_tabs_btn = QToolButton()
        self.vertical_tabs_btn.setObjectName("NavIconBtn")
        self.vertical_tabs_btn.setIcon(icon_vertical_tabs())
        self.vertical_tabs_btn.setIconSize(QSize(17, 17))
        self.vertical_tabs_btn.setCheckable(True)
        self.vertical_tabs_btn.setToolTip("Toggle Vertical Tabs Sidebar (Cmd/Ctrl+Shift+S)")
        self.vertical_tabs_btn.toggled.connect(self._toggle_vertical_tabs)
        nav_layout.addWidget(self.vertical_tabs_btn)

        self.split_btn = QToolButton()
        self.split_btn.setObjectName("NavIconBtn")
        self.split_btn.setIcon(icon_split())
        self.split_btn.setIconSize(QSize(17, 17))
        self.split_btn.setToolTip("Toggle Split View (Cmd/Ctrl+\\)")
        self.split_btn.clicked.connect(self._toggle_split_view)
        nav_layout.addWidget(self.split_btn)

        self.downloads_btn = QToolButton()
        self.downloads_btn.setObjectName("NavIconBtn")
        self.downloads_btn.setIcon(icon_download())
        self.downloads_btn.setIconSize(QSize(17, 17))
        self.downloads_btn.setToolTip("Downloads (Cmd/Ctrl+J)")
        self.downloads_btn.clicked.connect(self._open_downloads_dialog)
        nav_layout.addWidget(self.downloads_btn)

        self.security_btn = QToolButton()
        self.security_btn.setObjectName("ShieldBtn")
        self.security_btn.setIcon(icon_shield())
        self.security_btn.setIconSize(QSize(18, 18))
        self.security_btn.setToolTip("Privacy & Security Shields")
        self.security_btn.clicked.connect(self._open_security_dialog)
        nav_layout.addWidget(self.security_btn)

        self.ai_toggle_btn = QToolButton()
        self.ai_toggle_btn.setObjectName("LeoToggleBtn")
        self.ai_toggle_btn.setIcon(icon_leo_ai(False))
        self.ai_toggle_btn.setIconSize(QSize(18, 18))
        self.ai_toggle_btn.setCheckable(True)
        self.ai_toggle_btn.setChecked(False)
        self.ai_toggle_btn.setToolTip("Toggle Local AI Assistant (Cmd/Ctrl+I)")
        self.ai_toggle_btn.toggled.connect(self._toggle_ai_sidebar)
        nav_layout.addWidget(self.ai_toggle_btn)

        self.profile_btn = QToolButton()
        self.profile_btn.setObjectName("ProfileBtn")
        self.profile_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.profile_btn.setIcon(icon_user())
        self.profile_btn.setIconSize(QSize(15, 15))
        self.profile_btn.setToolTip("Browser Profile (Local Account / Switch User)")
        self.profile_btn.clicked.connect(self._open_account_dialog)
        nav_layout.addWidget(self.profile_btn)

        self.menu_btn = QToolButton()
        self.menu_btn.setObjectName("MenuBtn")
        self.menu_btn.setIcon(icon_menu())
        self.menu_btn.setIconSize(QSize(18, 18))
        self.menu_btn.setToolTip("Browser Menu")
        self.menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_btn.setMenu(self._build_browser_menu())
        nav_layout.addWidget(self.menu_btn)

        central_layout.addWidget(self.nav_bar)

        # 3. Optional Chrome-style Bookmarks Bar
        self.bookmarks_bar = QWidget()
        self.bookmarks_bar.setObjectName("BookmarksBar")
        self.bookmarks_bar.setFixedHeight(28)
        self.bookmarks_bar_layout = QHBoxLayout(self.bookmarks_bar)
        self.bookmarks_bar_layout.setContentsMargins(10, 2, 10, 2)
        self.bookmarks_bar_layout.setSpacing(6)
        self.bookmarks_bar.hide()
        central_layout.addWidget(self.bookmarks_bar)

        # 4. Find-in-Page Bar (Cmd/Ctrl+F)
        self.find_bar = QWidget()
        self.find_bar.setObjectName("FindBarContainer")
        self.find_bar.setFixedHeight(36)
        find_layout = QHBoxLayout(self.find_bar)
        find_layout.setContentsMargins(12, 4, 12, 4)
        find_layout.setSpacing(6)
        find_layout.addWidget(QLabel("Find:"))
        self.find_input = QLineEdit()
        self.find_input.setObjectName("FindInput")
        self.find_input.setPlaceholderText("Find in page...")
        self.find_input.textChanged.connect(lambda: self._find_in_page(forward=True))
        self.find_input.returnPressed.connect(lambda: self._find_in_page(forward=True))
        find_layout.addWidget(self.find_input)

        prev_btn = QPushButton("Prev")
        prev_btn.clicked.connect(lambda: self._find_in_page(forward=False))
        next_btn = QPushButton("Next")
        next_btn.clicked.connect(lambda: self._find_in_page(forward=True))
        close_find_btn = QPushButton("×")
        close_find_btn.setFixedWidth(28)
        close_find_btn.clicked.connect(self._close_find_bar)
        find_layout.addWidget(prev_btn)
        find_layout.addWidget(next_btn)
        find_layout.addStretch()
        find_layout.addWidget(close_find_btn)
        self.find_bar.hide()
        central_layout.addWidget(self.find_bar)

        # 5. Thin 2px Loading Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("PageLoadProgress")
        self.progress_bar.setMaximum(100)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        central_layout.addWidget(self.progress_bar)

        # 6. Main Body: Optional Vertical Tabs Rail + Tab Content Stack
        body_row = QWidget()
        body_layout = QHBoxLayout(body_row)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.vertical_rail = QWidget()
        self.vertical_rail.setObjectName("VerticalTabRail")
        self.vertical_rail.setFixedWidth(214)
        rail_layout = QVBoxLayout(self.vertical_rail)
        rail_layout.setContentsMargins(8, 8, 8, 8)
        rail_layout.setSpacing(6)

        rail_btn_row = QHBoxLayout()
        rail_new_btn = QPushButton("+ New Tab")
        rail_new_btn.clicked.connect(lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True))
        rail_priv_btn = QPushButton("+ Private")
        rail_priv_btn.clicked.connect(
            lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True, is_private=True)
        )
        rail_btn_row.addWidget(rail_new_btn)
        rail_btn_row.addWidget(rail_priv_btn)
        rail_layout.addLayout(rail_btn_row)

        self.vertical_tabs_list = QListWidget()
        self.vertical_tabs_list.setObjectName("VerticalTabsList")
        self.vertical_tabs_list.currentRowChanged.connect(self._on_vertical_tab_selected)
        rail_layout.addWidget(self.vertical_tabs_list, 1)
        self.vertical_rail.hide()
        body_layout.addWidget(self.vertical_rail)

        self.tabs = BrowserTabsController(self.tab_bar, body_row)
        self.tabs.tab_switched.connect(self._on_current_tab_changed)
        self.tabs.close_tab_requested.connect(self.close_tab)
        self.tabs.tabs_list_changed.connect(self._sync_vertical_tabs_list)
        body_layout.addWidget(self.tabs, 1)

        central_layout.addWidget(body_row, 1)

        self.setCentralWidget(central)

        # Slim Status Bar — auto-hidden unless active download or message
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.download_status_label = QLabel("")
        self.status_bar.addPermanentWidget(self.download_status_label)
        self.status_bar.hide()

    def _build_browser_menu(self) -> QMenu:
        menu = QMenu(self)

        new_tab_act = QAction("New Tab\tCmd+T", self)
        new_tab_act.triggered.connect(
            lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True)
        )
        menu.addAction(new_tab_act)

        priv_act = QAction(icon_private(), "New Private Tab\tCmd+Shift+N", self)
        priv_act.triggered.connect(
            lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True, is_private=True)
        )
        menu.addAction(priv_act)

        reopen_act = QAction("Reopen Closed Tab\tCmd+Shift+T", self)
        reopen_act.triggered.connect(self._reopen_closed_tab)
        menu.addAction(reopen_act)

        menu.addSeparator()

        bm_act = QAction("Bookmarks Manager\tCmd+Shift+B", self)
        bm_act.triggered.connect(self._open_bookmarks_dialog)
        menu.addAction(bm_act)

        self.bookmarks_bar_act = QAction("Show Bookmarks Bar\tCmd+Shift+O", self)
        self.bookmarks_bar_act.setCheckable(True)
        self.bookmarks_bar_act.toggled.connect(self._toggle_bookmarks_bar)
        menu.addAction(self.bookmarks_bar_act)

        hist_act = QAction("History\tCmd+H", self)
        hist_act.triggered.connect(self._open_history_dialog)
        menu.addAction(hist_act)

        dl_act = QAction("Downloads\tCmd+J", self)
        dl_act.triggered.connect(self._open_downloads_dialog)
        menu.addAction(dl_act)

        menu.addSeparator()

        find_act = QAction("Find in Page...\tCmd+F", self)
        find_act.triggered.connect(self._open_find_bar)
        menu.addAction(find_act)

        zoom_menu = menu.addMenu("Zoom")
        zoom_in = QAction("Zoom In\tCmd++", self)
        zoom_in.triggered.connect(lambda: self._adjust_zoom(0.1))
        zoom_out = QAction("Zoom Out\tCmd+-", self)
        zoom_out.triggered.connect(lambda: self._adjust_zoom(-0.1))
        zoom_reset = QAction("Actual Size (100%)\tCmd+0", self)
        zoom_reset.triggered.connect(lambda: self._set_zoom(1.0))
        zoom_menu.addAction(zoom_in)
        zoom_menu.addAction(zoom_out)
        zoom_menu.addAction(zoom_reset)

        pdf_act = QAction("Save Page as PDF...\tCmd+P", self)
        pdf_act.triggered.connect(self._save_page_as_pdf)
        menu.addAction(pdf_act)

        tools_menu = menu.addMenu("More Tools")
        dev_act = QAction("Developer Tools\tF12", self)
        dev_act.triggered.connect(self._toggle_devtools)
        src_act = QAction("View Page Source\tCmd+U", self)
        src_act.triggered.connect(self._view_page_source)
        fs_act = QAction("Toggle Full Screen\tF11", self)
        fs_act.triggered.connect(self._toggle_fullscreen)
        tools_menu.addAction(dev_act)
        tools_menu.addAction(src_act)
        tools_menu.addAction(fs_act)

        menu.addSeparator()

        ai_act = QAction("Local AI Assistant\tCmd+I", self)
        ai_act.triggered.connect(lambda: self.ai_toggle_btn.toggle())
        menu.addAction(ai_act)

        sec_act = QAction("Privacy & Security Shields...", self)
        sec_act.triggered.connect(self._open_security_dialog)
        menu.addAction(sec_act)

        acct_act = QAction("Profile / Sign In...", self)
        acct_act.triggered.connect(self._open_account_dialog)
        menu.addAction(acct_act)

        self.search_engine_act = QAction("Search Engine: Google (switch to DuckDuckGo)", self)
        self.search_engine_act.triggered.connect(self._toggle_search_engine)
        menu.addAction(self.search_engine_act)

        return menu

    def _setup_menubar_and_shortcuts(self) -> None:
        """Register native macOS MenuBar actions & ApplicationShortcuts so WebEngine never swallows keys."""
        menubar = self.menuBar()

        def _bind(
            menu_obj: QMenu | None,
            label: str,
            keys: list[str] | str,
            slot: Callable[[], None],
            checkable: bool = False,
        ) -> QAction:
            act = QAction(label, self)
            act.setCheckable(checkable)
            seq_list = [keys] if isinstance(keys, str) else keys
            act.setShortcuts([QKeySequence(k) for k in seq_list])
            act.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
            if checkable:
                act.toggled.connect(slot)  # type: ignore[arg-type]
            else:
                act.triggered.connect(slot)
            self.addAction(act)
            if menu_obj is not None:
                menu_obj.addAction(act)
            return act

        file_menu = menubar.addMenu("File")
        _bind(file_menu, "New Tab", "Ctrl+T", lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True))
        _bind(file_menu, "New Private Tab", "Ctrl+Shift+N", lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True, is_private=True))
        reopen_act = _bind(file_menu, "Reopen Closed Tab", "Ctrl+Shift+T", self._reopen_closed_tab)
        _bind(file_menu, "Duplicate Tab", "Ctrl+Alt+D", lambda: self._duplicate_tab(self.tabs.currentIndex()))
        file_menu.addSeparator()
        _bind(file_menu, "Close Tab", "Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex()))
        _bind(file_menu, "Open Location", "Ctrl+L", self._focus_url_bar)
        file_menu.addSeparator()
        _bind(file_menu, "Save Page as PDF...", "Ctrl+P", self._save_page_as_pdf)

        edit_menu = menubar.addMenu("Edit")
        _bind(edit_menu, "Command Palette...", ["Ctrl+K", "Ctrl+Shift+P"], self._open_command_palette)
        _bind(edit_menu, "Copy Clean Page URL", "Ctrl+Shift+C", self._copy_clean_page_url)
        _bind(edit_menu, "Copy Page as Markdown Link", "Ctrl+Shift+M", self._copy_markdown_link)
        _bind(edit_menu, "Find in Page...", "Ctrl+F", self._open_find_bar)
        _bind(edit_menu, "Close Find Bar", "Escape", self._close_find_bar)

        view_menu = menubar.addMenu("View")
        _bind(view_menu, "Reload Page", ["Ctrl+R", "F5"], self._reload_or_stop)
        view_menu.addSeparator()
        _bind(view_menu, "Toggle Reading Mode", "Ctrl+Alt+R", self._toggle_reading_mode)
        _bind(view_menu, "Toggle Split View", "Ctrl+\\", self._toggle_split_view)
        _bind(view_menu, "Toggle Vertical Tabs", "Ctrl+Shift+S", lambda: self.vertical_tabs_btn.toggle())
        _bind(view_menu, "Mute / Unmute Tab", "Ctrl+M", self._toggle_mute_tab)
        view_menu.addSeparator()
        _bind(view_menu, "Zoom In", ["Ctrl+=", "Ctrl++"], lambda: self._adjust_zoom(0.1))
        _bind(view_menu, "Zoom Out", "Ctrl+-", lambda: self._adjust_zoom(-0.1))
        _bind(view_menu, "Actual Size", "Ctrl+0", lambda: self._set_zoom(1.0))
        view_menu.addSeparator()
        _bind(view_menu, "Toggle Bookmarks Bar", "Ctrl+Shift+O", lambda: self.bookmarks_bar_act.toggle())
        _bind(view_menu, "View Page Source", "Ctrl+U", self._view_page_source)
        _bind(view_menu, "Developer Tools", ["F12", "Ctrl+Alt+I"], self._toggle_devtools)
        _bind(view_menu, "Toggle Full Screen", "F11", self._toggle_fullscreen)

        history_menu = menubar.addMenu("History")
        _bind(history_menu, "Back", ["Ctrl+[", "Alt+Left"], self._go_back)
        _bind(history_menu, "Forward", ["Ctrl+]", "Alt+Right"], self._go_forward)
        history_menu.addSeparator()
        _bind(history_menu, "Show Full History", ["Ctrl+Y", "Ctrl+Shift+H"], self._open_history_dialog)
        _bind(history_menu, "Restore Last Session", "Ctrl+Shift+R", self._restore_last_session)
        history_menu.addAction(reopen_act)

        bm_menu = menubar.addMenu("Bookmarks")
        _bind(bm_menu, "Bookmark This Tab", "Ctrl+D", self._toggle_current_bookmark)
        _bind(bm_menu, "Bookmarks Manager", "Ctrl+Shift+B", self._open_bookmarks_dialog)

        win_menu = menubar.addMenu("Window")
        _bind(win_menu, "Downloads", "Ctrl+J", self._open_downloads_dialog)
        _bind(win_menu, "Local AI Assistant", "Ctrl+I", lambda: self.ai_toggle_btn.toggle())
        _bind(win_menu, "Quick Scratchpad Notes...", "Ctrl+Shift+E", self._open_scratchpad)
        _bind(win_menu, "Privacy & Security Shields...", "Ctrl+,", self._open_security_dialog)

        # Tab switching Cmd+1..9
        for i in range(1, 9):
            _bind(None, f"Tab {i}", f"Ctrl+{i}", lambda idx=i - 1: self._switch_to_tab_index(idx))
        _bind(None, "Last Tab", "Ctrl+9", lambda: self._switch_to_tab_index(self.tabs.count() - 1))

    def _switch_to_tab_index(self, idx: int) -> None:
        if 0 <= idx < self.tabs.count():
            self.tabs.setCurrentIndex(idx)

    def _setup_ai_sidebar(self) -> None:
        self.ai_dock = QDockWidget("Assistant", self)
        self.ai_dock.setAllowedAreas(
            Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.LeftDockWidgetArea
        )
        self.ai_dock.setMinimumWidth(320)

        self.ai_sidebar = AISidebar(
            base_dir=self.base_dir,
            db=self.db,
            get_active_page_callback=self.extract_current_page_context,
            open_tab_callback=lambda url_str: self.add_new_tab(
                parse_smart_input(url_str, self.search_engine), switch_to=True
            ),
            parent=self.ai_dock,
        )
        self.ai_dock.setWidget(self.ai_sidebar)
        self.ai_dock.visibilityChanged.connect(self._sync_ai_toggle_button)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.ai_dock)
        self.ai_dock.hide()

    def _setup_devtools_dock(self) -> None:
        self.devtools_dock = QDockWidget("Developer Tools", self)
        self.devtools_dock.setAllowedAreas(
            Qt.DockWidgetArea.BottomDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.devtools_view = QWebEngineView(self.devtools_dock)
        self.devtools_dock.setWidget(self.devtools_view)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.devtools_dock)
        self.devtools_dock.hide()

    # ------------------------------------------------------------------
    # Profile & Account Switching (Sign Up / Sign In / Sign Out)
    # ------------------------------------------------------------------
    def _refresh_profile_button(self) -> None:
        user = self.account_manager.get_active_user()
        if user is None:
            self.profile_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            self.profile_btn.setText("")
            self.profile_btn.setIcon(icon_user())
            self.profile_btn.setProperty("signedIn", "false")
            self.profile_btn.setToolTip("Browser Profile (Local Profile / Switch User)")
        else:
            self.profile_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            self.profile_btn.setText(user["initials"])
            self.profile_btn.setProperty("signedIn", "true")
            self.profile_btn.setToolTip(f"Profile: {user['name']} ({user['email']})")
        self.profile_btn.style().unpolish(self.profile_btn)
        self.profile_btn.style().polish(self.profile_btn)

    def _open_account_dialog(self) -> None:
        dlg = AccountDialog(self.account_manager, self)
        dlg.account_switched.connect(self._on_account_switched)
        dlg.exec()

    def _on_account_switched(self) -> None:
        """Reload isolated database, Chromium profile, and tabs when switching accounts."""
        self._save_current_session()
        self.data_dir = self.account_manager.get_active_data_dir()
        self.db = BrowserDatabase(self.data_dir / "browser.db")
        self.session_store = SessionStore(self.data_dir)
        self.notes_store = NotesStore(self.data_dir)
        self.ai_sidebar.db = self.db
        self.ai_sidebar.mcp_client.db = self.db
        self.ai_sidebar._clear_attached_page()

        # Close existing tabs cleanly and reinitialize persistent profile for active user
        while self.tabs.count() > 0:
            self._destroy_tab_at(0)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        self._init_persistent_profile()
        self._refresh_profile_button()
        self._refresh_bookmarks_bar()
        self.add_new_tab(QUrl(HOME_URL), switch_to=True)

        user = self.account_manager.get_active_user()
        msg = f"Switched to {user['name']} ({user['email']})" if user else "Signed out (Guest profile)"
        self._flash_status(msg, 3500)

    # ------------------------------------------------------------------
    # Bookmarks Bar & Chrome Tools
    # ------------------------------------------------------------------
    def _toggle_bookmarks_bar(self, checked: bool) -> None:
        if checked:
            self._refresh_bookmarks_bar()
        self.bookmarks_bar.setVisible(checked)

    def _refresh_bookmarks_bar(self) -> None:
        while self.bookmarks_bar_layout.count():
            item = self.bookmarks_bar_layout.takeAt(0)
            if w := item.widget():
                w.deleteLater()

        bookmarks = self.db.get_bookmarks(limit=12)
        if not bookmarks:
            hint = QLabel("No bookmarks yet — press Cmd/Ctrl+D to save a page here.")
            hint.setStyleSheet("color: #6B655B; font-size: 11px;")
            self.bookmarks_bar_layout.addWidget(hint)
            self.bookmarks_bar_layout.addStretch()
            return

        for bm in bookmarks:
            title = (bm["title"] or bm["url"]).strip()
            if len(title) > 20:
                title = title[:19] + "…"
            chip = QToolButton()
            chip.setObjectName("BookmarkChipBtn")
            chip.setText(title)
            chip.setToolTip(bm["url"])
            chip.clicked.connect(
                lambda _c=False, u=bm["url"]: self.current_view().navigate_to(QUrl(u))
                if self.current_view()
                else None
            )
            self.bookmarks_bar_layout.addWidget(chip)
        self.bookmarks_bar_layout.addStretch()

    def _open_find_bar(self) -> None:
        self.find_bar.show()
        self.find_input.setFocus()
        self.find_input.selectAll()

    def _close_find_bar(self) -> None:
        if not self.find_bar.isHidden():
            self.find_bar.hide()
            if view := self.current_view():
                view.findText("")

    def _find_in_page(self, forward: bool = True) -> None:
        view = self.current_view()
        if not view:
            return
        query = self.find_input.text()
        flags = QWebEnginePage.FindFlag(0)
        if not forward:
            flags |= QWebEnginePage.FindFlag.FindBackward
        view.findText(query, flags)

    def _adjust_zoom(self, delta: float) -> None:
        if view := self.current_view():
            new_zoom = max(0.25, min(3.0, view.zoomFactor() + delta))
            view.setZoomFactor(new_zoom)
            self._update_zoom_pill(new_zoom)
            self._flash_status(f"Zoom: {int(round(new_zoom * 100))}%", 2000)

    def _set_zoom(self, zoom: float) -> None:
        if view := self.current_view():
            view.setZoomFactor(zoom)
            self._update_zoom_pill(zoom)
            self._flash_status(f"Zoom: {int(round(zoom * 100))}%", 2000)

    def _update_zoom_pill(self, zoom: float) -> None:
        pct = int(round(zoom * 100))
        if pct == 100:
            self.omnibox_zoom_btn.hide()
        else:
            self.omnibox_zoom_btn.setText(f"{pct}%")
            self.omnibox_zoom_btn.show()

    def _refresh_omnibox_suggestions(self, text: str) -> None:
        items: list[str] = []
        seen: set[str] = set()
        calc = evaluate_instant_query(text)
        if calc:
            suggestion = f"{text.strip()} {calc}"
            items.append(suggestion)
            seen.add(suggestion)
        for bm in self.db.get_bookmarks(limit=50):
            u = bm["url"]
            if u not in seen:
                seen.add(u)
                items.append(u)
        if self.db.privacy.is_unlocked:
            try:
                for h in self.db.get_history(limit=60):
                    u = h["url"]
                    if u not in seen:
                        seen.add(u)
                        items.append(u)
            except PermissionError:
                pass
        self._completer_model.setStringList(items)

    def _toggle_reading_mode(self) -> None:
        """Arc/Safari-style Paper Reader Mode converting clutter into warm parchment serif."""
        view = self.current_view()
        if not view or view.intended_url == HOME_URL:
            return
        js = """
        (function() {
          if (window.__retroReaderActive) {
            window.location.reload();
            return;
          }
          window.__retroReaderActive = true;
          var root = document.querySelector('article, main, [role="main"]') || document.body;
          var nodes = root.querySelectorAll('h1, h2, h3, p, blockquote, pre, ul, ol');
          var title = document.title || '';
          var wrap = document.createElement('div');
          wrap.style.cssText = 'max-width:680px;margin:48px auto;padding:36px 42px;background:#FAF6EC;border:1.5px solid #2B2825;box-shadow:4px 4px 0 #C5BBA4;border-radius:6px;font-family:Georgia,serif;color:#2B2825;';
          var h = document.createElement('h1');
          h.textContent = title;
          h.style.cssText = 'font-size:28px;line-height:1.25;margin-bottom:18px;border-bottom:1px solid #C6BCA6;padding-bottom:12px;';
          wrap.appendChild(h);
          nodes.forEach(function(el) {
            if (el.innerText && el.innerText.trim().length > 0) {
              var clone = el.cloneNode(true);
              clone.style.cssText = 'margin:14px 0;font-size:17px;line-height:1.75;color:#2B2825;';
              wrap.appendChild(clone);
            }
          });
          document.body.innerHTML = '';
          document.body.style.cssText = 'background:#EFE8D8;margin:0;padding:16px;';
          document.body.appendChild(wrap);
        })();
        """
        view.page().runJavaScript(js)
        self._flash_status("Toggled Paper Reading Mode", 2000)

    def _toggle_split_view(self) -> None:
        """Split current tab side-by-side (Arc / Zen style) or close secondary split pane."""
        idx = self.tabs.currentIndex()
        container = self.tabs.container_at(idx)
        if container is None:
            return
        if container.secondary_view is not None:
            sec = container.remove_secondary()
            if sec is not None:
                sec.stop()
                p = sec.page()
                if p is not None:
                    p.deleteLater()
                sec.deleteLater()
            self._flash_status("Closed Split View", 2000)
            return

        is_priv = container.primary_view.is_private
        prof = self.private_profile if is_priv else self.profile
        sec_view = self._create_configured_view(prof, is_private=is_priv, parent=container)
        container.set_secondary(sec_view)
        sec_view.navigate_to(QUrl(HOME_URL))
        self._flash_status("Opened Split View (click Split again to close)", 2500)

    def _open_url_in_split_view(self, url: QUrl) -> None:
        """Open a URL directly in the side-by-side Split View pane of the active tab."""
        idx = self.tabs.currentIndex()
        container = self.tabs.container_at(idx)
        if container is None:
            return
        if container.secondary_view is None:
            is_priv = container.primary_view.is_private
            prof = self.private_profile if is_priv else self.profile
            sec_view = self._create_configured_view(prof, is_private=is_priv, parent=container)
            container.set_secondary(sec_view)
        container.secondary_view.navigate_to(url)
        self._flash_status(f"Opened in Split View: {sanitize_url(url.toString())}", 2500)

    def _ask_ai_prompt(self, prompt: str) -> None:
        """Open Local AI sidebar and submit a query directly in one step."""
        clean_prompt = (prompt or "").strip()
        if not clean_prompt:
            return
        self.ai_dock.setVisible(True)
        self._sync_ai_toggle_button(True)
        self.ai_sidebar.prompt_input.setPlainText(clean_prompt)
        self.ai_sidebar.send_prompt()

    def _copy_clean_page_url(self, raw_url: str | None = None) -> None:
        """Copy current page URL (or passed URL) with UTM/tracking query params stripped."""
        if not raw_url:
            view = self.current_view()
            if not view:
                return
            raw_url = view.url().toString() or view.intended_url
        if not raw_url or raw_url == HOME_URL or raw_url.startswith("data:"):
            self._flash_status("No web URL to copy on Start Page.", 2000)
            return
        cleaned = strip_tracking_params(raw_url)
        if clip := QApplication.clipboard():
            clip.setText(cleaned)
        if cleaned != raw_url:
            self._flash_status("Copied clean link (tracking parameters removed).", 3000)
        else:
            self._flash_status(f"Copied URL: {sanitize_url(cleaned)}", 2500)

    def _copy_markdown_link(self) -> None:
        """Copy active page title and tracker-free URL formatted as `[Title](url)`."""
        view = self.current_view()
        if not view:
            return
        raw_url = view.url().toString() or view.intended_url
        if not raw_url or raw_url == HOME_URL or raw_url.startswith("data:"):
            self._flash_status("No web URL to copy on Start Page.", 2000)
            return
        md = format_markdown_link(view.title() or raw_url, raw_url)
        if clip := QApplication.clipboard():
            clip.setText(md)
        self._flash_status(f"Copied Markdown link: {md}", 3000)

    def _toggle_mute_tab(self, idx: int | None = None) -> None:
        """Toggle audio mute on active or right-clicked tab."""
        target_idx = self.tabs.currentIndex() if idx is None else idx
        view = self.tabs.widget(target_idx)
        if not isinstance(view, BrowserWebView):
            return
        muted = not view.page().isAudioMuted()
        view.page().setAudioMuted(muted)
        base_title = self._truncate_title(
            ("Private • " if view.is_private and not (view.title() or "").startswith("Private") else "")
            + (view.title() or ("Private Tab" if view.is_private else "New Tab"))
        )
        self.tabs.setTabText(target_idx, f"[Muted] {base_title}" if muted else base_title)
        self._flash_status("Muted tab audio" if muted else "Unmuted tab audio", 2000)

    def _open_scratchpad(self) -> None:
        """Open profile-scoped persistent Scratchpad notes dialog."""
        dlg = ScratchpadDialog(self.notes_store, self)
        dlg.exec()

    def _save_current_session(self) -> None:
        """Persist open non-private HTTP(S) tab URLs for 1-click session restore."""
        urls: list[str] = []
        for i in range(self.tabs.count()):
            container = self.tabs.container_at(i)
            if container is None:
                continue
            v = container.primary_view
            if v.is_private:
                continue
            u = v.intended_url or v.url().toString()
            if u.startswith(("http://", "https://")):
                urls.append(u)
        self.session_store.save_urls(urls)

    def _restore_last_session(self) -> None:
        """Reopen tabs saved from the previous browser session in one click."""
        urls = self.session_store.load_urls()
        if not urls:
            self._flash_status("No saved session tabs found for this profile.", 2500)
            return
        for url in urls:
            self.add_new_tab(QUrl(url), switch_to=True)
        self._flash_status(f"Restored {len(urls)} tab(s) from last session.", 3000)

    def _toggle_vertical_tabs(self, checked: bool) -> None:
        self.tab_strip.setVisible(not checked)
        self.vertical_rail.setVisible(checked)
        if checked:
            self._sync_vertical_tabs_list()

    def _sync_vertical_tabs_list(self) -> None:
        if not hasattr(self, "vertical_tabs_list"):
            return
        self.vertical_tabs_list.blockSignals(True)
        self.vertical_tabs_list.clear()
        for i in range(self.tab_bar.count()):
            tip = self.tab_bar.tabToolTip(i) or self.tab_bar.tabText(i) or "New Tab"
            item = QListWidgetItem(tip)
            icon = self.tab_bar.tabIcon(i)
            if not icon.isNull():
                item.setIcon(icon)
            self.vertical_tabs_list.addItem(item)
        cur = self.tab_bar.currentIndex()
        if 0 <= cur < self.vertical_tabs_list.count():
            self.vertical_tabs_list.setCurrentRow(cur)
        self.vertical_tabs_list.blockSignals(False)

    def _on_vertical_tab_selected(self, row: int) -> None:
        if 0 <= row < self.tabs.count() and row != self.tabs.currentIndex():
            self.tabs.setCurrentIndex(row)

    def _close_all_private_tabs(self) -> None:
        for i in range(self.tabs.count() - 1, -1, -1):
            c = self.tabs.container_at(i)
            if c and c.primary_view.is_private:
                self.close_tab(i)
        self._flash_status("Closed all Private tabs", 2500)

    def _open_command_palette(self) -> None:
        commands: list[tuple[str, Callable[[], None]]] = [
            ("Tab: New Tab (Cmd+T)", lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True)),
            ("Tab: New Private Tab (Cmd+Shift+N)", lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True, is_private=True)),
            ("Tab: Reopen Closed Tab (Cmd+Shift+T)", self._reopen_closed_tab),
            ("Tab: Duplicate Active Tab (Cmd+Opt+D)", lambda: self._duplicate_tab(self.tabs.currentIndex())),
            ("Tab: Mute / Unmute Audio (Cmd+M)", self._toggle_mute_tab),
            ("Tab: Close All Private Tabs", self._close_all_private_tabs),
            ("Session: Restore Last Open Tabs (Cmd+Shift+R)", self._restore_last_session),
            ("View: Toggle Paper Reading Mode", self._toggle_reading_mode),
            ("View: Toggle Split View (Cmd+\\)", self._toggle_split_view),
            ("View: Toggle Vertical Tabs Rail (Cmd+Shift+S)", lambda: self.vertical_tabs_btn.toggle()),
            ("View: Toggle Bookmarks Bar (Cmd+Shift+O)", lambda: self.bookmarks_bar_act.toggle()),
            ("View: Developer Tools (F12)", self._toggle_devtools),
            ("AI: Toggle Local AI Assistant (Cmd+I)", lambda: self.ai_toggle_btn.toggle()),
            ("AI: Summarize Active Page in 1 Click", lambda: self._ask_ai_prompt("/summarize")),
            ("Page: Copy Clean URL Without Trackers (Cmd+Shift+C)", self._copy_clean_page_url),
            ("Page: Copy Markdown Link [Title](url) (Cmd+Shift+M)", self._copy_markdown_link),
            ("Page: Find in Page (Cmd+F)", self._open_find_bar),
            ("Page: Save as PDF (Cmd+P)", self._save_page_as_pdf),
            ("Page: Reset Zoom 100% (Cmd+0)", lambda: self._set_zoom(1.0)),
            ("Tools: Quick Scratchpad Notes (Cmd+Shift+E)", self._open_scratchpad),
            ("Tools: History (Cmd+Y)", self._open_history_dialog),
            ("Tools: Bookmarks (Cmd+Shift+B)", self._open_bookmarks_dialog),
            ("Tools: Downloads (Cmd+J)", self._open_downloads_dialog),
            ("Tools: Privacy & Security Shields", self._open_security_dialog),
            ("Profile: Switch / Sign In / Sign Up", self._open_account_dialog),
        ]
        for i in range(self.tab_bar.count()):
            title = self.tab_bar.tabToolTip(i) or self.tab_bar.tabText(i)
            commands.append((f"Switch Tab: {title}", lambda idx=i: self.tabs.setCurrentIndex(idx)))
        for bm in self.db.get_bookmarks(limit=25):
            commands.append((f"Bookmark: {bm['title']} — {bm['url']}", lambda u=bm["url"]: self.add_new_tab(QUrl(u), switch_to=True)))

        palette = CommandPalette(commands, self)
        geo = self.geometry()
        palette.move(geo.x() + (geo.width() - palette.width()) // 2, geo.y() + 88)
        palette.exec()

    def _save_page_as_pdf(self) -> None:
        view = self.current_view()
        if not view:
            return
        docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        default_name = str(Path(docs) / "page.pdf") if docs else "page.pdf"
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Page as PDF", default_name, "PDF (*.pdf)")
        if out_path:
            view.page().printToPdf(out_path)
            self._flash_status(f"Saved PDF: {Path(out_path).name}", 3000)

    def _toggle_devtools(self) -> None:
        view = self.current_view()
        if not view:
            return
        if self.devtools_dock.isVisible():
            self.devtools_dock.hide()
            view.page().setDevToolsPage(None)
        else:
            view.page().setDevToolsPage(self.devtools_view.page())
            self.devtools_dock.show()

    def _view_page_source(self) -> None:
        view = self.current_view()
        if not view:
            return
        url_str = view.url().toString()
        if url_str.startswith(("http://", "https://")):
            self.add_new_tab(QUrl(f"view-source:{url_str}"), switch_to=True, is_private=view.is_private)

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _reopen_closed_tab(self) -> None:
        if not self._closed_tabs_stack:
            return
        url_str = self._closed_tabs_stack.pop()
        self.add_new_tab(QUrl(url_str), switch_to=True)

    def _on_tab_context_menu(self, pos: QPoint) -> None:
        idx = self.tab_bar.tabAt(pos)
        if idx == -1:
            return
        menu = QMenu(self)
        new_act = QAction("New Tab", self)
        new_act.triggered.connect(lambda: self.add_new_tab(QUrl(HOME_URL), switch_to=True))
        dup_act = QAction("Duplicate Tab", self)
        dup_act.triggered.connect(lambda: self._duplicate_tab(idx))
        rel_act = QAction("Reload Tab", self)
        rel_act.triggered.connect(lambda: self.tabs.widget(idx).reload_current() if isinstance(self.tabs.widget(idx), BrowserWebView) else None)
        v = self.tabs.widget(idx)
        mute_label = "Unmute Tab" if (isinstance(v, BrowserWebView) and v.page().isAudioMuted()) else "Mute Tab"
        mute_act = QAction(mute_label, self)
        mute_act.triggered.connect(lambda: self._toggle_mute_tab(idx))
        clean_act = QAction("Copy Clean Tab URL", self)
        clean_act.triggered.connect(lambda: self._copy_clean_page_url(v.intended_url if isinstance(v, BrowserWebView) else None))
        cls_act = QAction("Close Tab", self)
        cls_act.triggered.connect(lambda: self.close_tab(idx))
        cls_other_act = QAction("Close Other Tabs", self)
        cls_other_act.triggered.connect(lambda: self._close_other_tabs(idx))
        menu.addAction(new_act)
        menu.addAction(dup_act)
        menu.addAction(rel_act)
        menu.addAction(mute_act)
        menu.addAction(clean_act)
        menu.addSeparator()
        menu.addAction(cls_act)
        menu.addAction(cls_other_act)
        menu.exec(self.tab_bar.mapToGlobal(pos))

    def _duplicate_tab(self, index: int) -> None:
        w = self.tabs.widget(index)
        if isinstance(w, BrowserWebView):
            target = QUrl(w.intended_url or HOME_URL)
            self.add_new_tab(target, switch_to=True, is_private=w.is_private)

    def _close_other_tabs(self, keep_index: int) -> None:
        keep_widget = self.tabs.widget(keep_index)
        for i in range(self.tabs.count() - 1, -1, -1):
            if self.tabs.widget(i) is not keep_widget:
                self.close_tab(i)

    def _flash_status(self, message: str, timeout_ms: int = 3000) -> None:
        self.status_bar.show()
        self.status_bar.showMessage(message, timeout_ms)
        QTimer.singleShot(
            timeout_ms + 100,
            lambda: self.status_bar.hide()
            if not self._active_downloads and not self.status_bar.currentMessage()
            else None,
        )

    # ------------------------------------------------------------------
    # Sidebar & Search Engine Toggles
    # ------------------------------------------------------------------
    def _toggle_search_engine(self) -> None:
        if self.search_engine == "google":
            self.search_engine = "duckduckgo"
            self.url_bar.setPlaceholderText("Search DuckDuckGo or type a URL")
            self.search_engine_act.setText("Search Engine: DuckDuckGo (switch to Google)")
        else:
            self.search_engine = "google"
            self.url_bar.setPlaceholderText("Search Google or type a URL")
            self.search_engine_act.setText("Search Engine: Google (switch to DuckDuckGo)")

    def _sync_ai_toggle_button(self, visible: bool) -> None:
        self.ai_toggle_btn.blockSignals(True)
        self.ai_toggle_btn.setChecked(visible)
        view = self.current_view()
        fg = "#E7ECEB" if (view and view.is_private) else "#2B2825"
        self.ai_toggle_btn.setIcon(icon_leo_ai(visible, fg))
        self.ai_toggle_btn.blockSignals(False)

    def _toggle_ai_sidebar(self, checked: bool) -> None:
        self.ai_dock.setVisible(checked)
        view = self.current_view()
        fg = "#E7ECEB" if (view and view.is_private) else "#2B2825"
        self.ai_toggle_btn.setIcon(icon_leo_ai(checked, fg))

    # ------------------------------------------------------------------
    # Tab Management
    # ------------------------------------------------------------------
    def _create_configured_view(
        self,
        profile: QWebEngineProfile,
        is_private: bool = False,
        parent=None,
    ) -> BrowserWebView:
        view = BrowserWebView(
            profile=profile,
            create_tab_callback=lambda priv: self.add_new_tab(None, switch_to=True, is_private=priv),
            search_engine_getter=lambda: self.search_engine,
            is_private=is_private,
            ask_ai_callback=self._ask_ai_prompt,
            split_view_url_callback=self._open_url_in_split_view,
            toggle_reading_mode_callback=self._toggle_reading_mode,
            copy_clean_url_callback=self._copy_clean_page_url,
            parent=parent or self.tabs,
        )
        view.page().certificateError.connect(
            lambda err, v=view: self._on_certificate_error(v, err)
        )
        view.titleChanged.connect(lambda title, v=view: self._on_title_changed(v, title))
        view.iconChanged.connect(lambda icon, v=view: self._on_icon_changed(v, icon))
        view.urlChanged.connect(lambda url, v=view: self._on_url_changed(v, url))
        view.loadStarted.connect(lambda v=view: self._on_load_started(v))
        view.loadProgress.connect(lambda p, v=view: self._on_load_progress(v, p))
        view.loadFinished.connect(lambda ok, v=view: self._on_load_finished(v, ok))
        return view

    def add_new_tab(
        self,
        qurl: QUrl | None = None,
        switch_to: bool = True,
        is_private: bool = False,
    ) -> BrowserWebView:
        """Create and register a new browser tab (standard or private off-the-record)."""
        active_profile = self.private_profile if is_private else self.profile
        view = self._create_configured_view(active_profile, is_private=is_private)

        initial_label = "Private Tab" if is_private else "New Tab"
        idx = self.tabs.addTab(view, initial_label)
        if is_private:
            self.tabs.setTabIcon(idx, icon_private("#9A8FD0"))

        if qurl is not None:
            view.navigate_to(qurl)

        if switch_to:
            self.tabs.setCurrentIndex(idx)

        return view

    def _destroy_tab_at(self, index: int) -> None:
        container = self.tabs.container_at(index)
        self.tabs.removeTab(index)
        if container is not None:
            for view in container.views():
                view.stop()
                page = view.page()
                view.setParent(None)
                if page is not None:
                    page.deleteLater()
                view.deleteLater()
            container.deleteLater()

    def close_tab(self, index: int) -> None:
        """Close tab cleanly and release Chromium WebEngine resources."""
        if index < 0 or index >= self.tabs.count():
            return

        if self.tabs.count() == 1:
            view = self.current_view()
            if view:
                view.navigate_to(QUrl(HOME_URL))
            return

        widget = self.tabs.widget(index)
        if isinstance(widget, BrowserWebView):
            if not widget.is_private and widget.intended_url not in ("", HOME_URL):
                self._closed_tabs_stack.append(widget.intended_url)

        self._destroy_tab_at(index)

    def current_view(self) -> BrowserWebView | None:
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, BrowserWebView) else None

    @staticmethod
    def _truncate_title(title: str, max_len: int = 24) -> str:
        clean = (title or "New Tab").strip()
        if len(clean) > max_len:
            return clean[: max_len - 1] + "…"
        return clean

    # ------------------------------------------------------------------
    # WebView Signal Handlers
    # ------------------------------------------------------------------
    def _on_title_changed(self, view: BrowserWebView, title: str) -> None:
        idx = self.tabs.indexOf(view)
        if idx == -1:
            return
        prefix = "Private • " if view.is_private and not (title or "").startswith("Private") else ""
        display_title = f"{prefix}{title or 'New Tab'}"
        self.tabs.setTabText(idx, self._truncate_title(display_title))
        self.tabs.setTabToolTip(idx, display_title)
        if view == self.current_view():
            self.setWindowTitle(display_title)

    def _on_icon_changed(self, view: BrowserWebView, icon: QIcon) -> None:
        idx = self.tabs.indexOf(view)
        if idx != -1:
            if view.is_private and icon.isNull():
                self.tabs.setTabIcon(idx, icon_private("#9A8FD0"))
            else:
                self.tabs.setTabIcon(idx, icon)

    def _on_url_changed(self, view: BrowserWebView, qurl: QUrl) -> None:
        url_str = qurl.toString()
        if (
            url_str
            and not url_str.startswith("data:")
            and not view.is_showing_error
            and (not view._pending_url or url_str == view._pending_url)
        ):
            view.intended_url = url_str

        if view == self.current_view():
            self._update_url_bar_and_controls(view)

    def _on_load_started(self, view: BrowserWebView) -> None:
        view.is_loading = True
        if view == self.current_view():
            self.reload_btn.setIcon(icon_stop())
            self.progress_bar.setValue(8)
            self.progress_bar.show()

    def _on_load_progress(self, view: BrowserWebView, progress: int) -> None:
        if view == self.current_view():
            self.progress_bar.setValue(max(5, progress))

    def _on_load_finished(self, view: BrowserWebView, ok: bool) -> None:
        view.is_loading = False
        if view == self.current_view():
            fg = "#E7ECEB" if view.is_private else "#2B2825"
            self.reload_btn.setIcon(icon_reload(fg))
            self.progress_bar.hide()
            self._update_url_bar_and_controls(view)

        current_url = view.url().toString()
        if view._suppress_next_error:
            view._suppress_next_error = False
            return

        if not ok:
            failed_url = view._pending_url or view.intended_url or current_url
            view._pending_url = ""
            if failed_url and not failed_url.startswith((HOME_URL, "data:", "about:")):
                def _maybe_show_error(
                    body_text: str,
                    v=view,
                    furl=failed_url,
                    cur=current_url,
                ) -> None:
                    stripped = (body_text or "").strip()
                    is_chromium_stub = (
                        not stripped
                        or "This site can’t be reached" in stripped
                        or "This site can't be reached" in stripped
                    )
                    nav_did_not_commit = cur.rstrip("/") != furl.rstrip("/")
                    if not nav_did_not_commit and not is_chromium_stub:
                        return
                    v.intended_url = furl
                    v.is_showing_error = True
                    v._suppress_next_error = True
                    reason = v._last_cert_error or (
                        "Could not load the requested address. Check your connection or verify the URL."
                    )
                    v.setHtml(build_error_html(furl, reason=reason), QUrl(furl))
                    if v == self.current_view():
                        self._update_url_bar_and_controls(v)

                view.page().toPlainText(_maybe_show_error)
            return

        view._pending_url = ""
        if current_url and not current_url.startswith("data:"):
            view.intended_url = current_url

        if (
            not view.is_private
            and current_url
            and not current_url.startswith((HOME_URL, "about:", "data:", "view-source:"))
        ):
            title = view.title() or sanitize_url(current_url)
            self.db.add_history(title=title, url=current_url)

        if view == self.current_view():
            self._update_bookmark_star(view)

    def _on_certificate_error(
        self, view: BrowserWebView, err: QWebEngineCertificateError
    ) -> None:
        """Handle untrusted TLS certificates safely with explicit per-session user consent."""
        chain = err.certificateChain()
        fps = [
            bytes(cert.digest(QCryptographicHash.Algorithm.Sha256)).hex()
            for cert in chain
        ]

        if any(fp in self._trusted_cert_fps for fp in fps):
            err.acceptCertificate()
            return

        if not err.isOverridable() or not err.isMainFrame():
            err.rejectCertificate()
            return

        if any(fp in self._declined_cert_fps for fp in fps):
            view._last_cert_error = f"TLS certificate rejected: {err.description()}"
            err.rejectCertificate()
            return

        leaf = chain[0] if chain else None
        issuer = chain[-1] if chain else None
        subj_name = leaf.subjectDisplayName() if leaf else err.url().host()
        issuer_name = issuer.issuerDisplayName() if issuer else "Unknown Authority"
        short_fp = fps[-1][:24] + "..." if fps else "unknown"

        reply = QMessageBox.warning(
            self,
            "Untrusted Security Certificate",
            f"The TLS certificate for {err.url().host()} is not in the default system trust store.\n\n"
            f"Reason: {err.description()}\n"
            f"Subject: {subj_name}\n"
            f"Issuer: {issuer_name}\n"
            f"CA SHA-256: {short_fp}\n\n"
            "If you are on a trusted campus/corporate firewall (e.g. Sophos) or local dev server, "
            "click Yes to trust this CA for the current session.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._trusted_cert_fps.update(fps)
            err.acceptCertificate()
        else:
            self._declined_cert_fps.update(fps)
            view._last_cert_error = (
                f"Blocked untrusted TLS certificate ({issuer_name}): {err.description()}"
            )
            err.rejectCertificate()

    def _on_current_tab_changed(self, _index: int) -> None:
        view = self.current_view()
        if not view:
            return
        self._apply_tab_theme(view.is_private)
        self._update_url_bar_and_controls(view)
        self._update_zoom_pill(view.zoomFactor())
        self._sync_vertical_tabs_list()
        prefix = "Private • " if view.is_private and not (view.title() or "").startswith("Private") else ""
        default_title = "Private Tab" if view.is_private else "New Tab"
        self.setWindowTitle(f"{prefix}{view.title() or default_title}")
        if view.is_loading:
            self.reload_btn.setIcon(icon_stop())
            self.progress_bar.show()
        else:
            fg = "#E7ECEB" if view.is_private else "#2B2825"
            self.reload_btn.setIcon(icon_reload(fg))
            self.progress_bar.hide()

    def _apply_tab_theme(self, is_private: bool) -> None:
        """Switch browser chrome seamlessly between retro paper and dark obsidian-lavender private mode."""
        flag = "true" if is_private else "false"
        targets = (
            self,
            self.tab_strip,
            self.tab_bar,
            self.new_tab_btn,
            self.nav_bar,
            self.omnibox_frame,
            self.url_bar,
            self.vertical_rail,
            self.vertical_tabs_list,
            self.vertical_tabs_btn,
            self.split_btn,
            self.reader_btn,
            self.back_btn,
            self.forward_btn,
            self.reload_btn,
            self.home_btn,
            self.bookmark_star_btn,
            self.downloads_btn,
            self.security_btn,
            self.ai_toggle_btn,
            self.profile_btn,
            self.menu_btn,
        )
        for widget in targets:
            if widget.property("privateMode") != flag:
                widget.setProperty("privateMode", flag)
                widget.style().unpolish(widget)
                widget.style().polish(widget)

        self.omnibox_private_pill.setVisible(is_private)

        fg = "#EAE7F2" if is_private else "#2B2825"
        muted = "#9A98AC" if is_private else "#4E4942"
        self.back_btn.setIcon(icon_back(fg))
        self.forward_btn.setIcon(icon_forward(fg))
        self.home_btn.setIcon(icon_home(fg))
        self.downloads_btn.setIcon(icon_download(fg))
        self.vertical_tabs_btn.setIcon(icon_vertical_tabs(fg))
        self.split_btn.setIcon(icon_split(fg))
        self.reader_btn.setIcon(icon_reader("#BEB5E8" if is_private else "#6B655B"))
        self.menu_btn.setIcon(icon_menu(fg))
        self.ai_toggle_btn.setIcon(icon_leo_ai(self.ai_toggle_btn.isChecked(), fg))
        self.new_tab_btn.setIcon(icon_plus(muted))
        if self.account_manager.get_active_user() is None:
            self.profile_btn.setIcon(icon_user(fg))

        close_color = "#9A98AC" if is_private else "#6B655B"
        for i in range(self.tab_bar.count()):
            btn = self.tab_bar.tabButton(i, QTabBar.ButtonPosition.RightSide)
            if isinstance(btn, QToolButton):
                btn.setIcon(icon_stop(close_color))

        if sys.platform == "darwin" and self._mac_titlebar_styled:
            rgb = (26, 27, 34) if is_private else (222, 213, 194)
            self._set_macos_titlebar_rgb(*rgb)

    def _update_url_bar_and_controls(self, view: BrowserWebView) -> None:
        display_url = view.intended_url if view.is_showing_error else view.url().toString()
        if not display_url or display_url == HOME_URL or display_url.startswith("data:"):
            self.url_bar.setText("")
            self.omnibox_lead_icon.setPixmap(icon_search().pixmap(15, 15))
        else:
            self.url_bar.setText(display_url)
            self.url_bar.setCursorPosition(0)
            is_https = display_url.startswith("https://")
            lock_color = "#3E756E" if is_https else "#C9533B"
            self.omnibox_lead_icon.setPixmap(icon_lock(lock_color).pixmap(15, 15))

        self.back_btn.setEnabled(view.history().canGoBack())
        self.forward_btn.setEnabled(view.history().canGoForward())
        self._update_bookmark_star(view)

    def _update_bookmark_star(self, view: BrowserWebView) -> None:
        url_str = view.url().toString()
        bookmarked = self.db.is_bookmarked(url_str)
        self.bookmark_star_btn.setIcon(icon_star(bookmarked))

    # ------------------------------------------------------------------
    # Navigation & Toolbar Actions
    # ------------------------------------------------------------------
    def _navigate_from_url_bar(self) -> None:
        raw = self.url_bar.text().strip()
        if not raw:
            return

        # 1. Handle instant calculator/unit expression or completer pick ("245 * 18 = 4410")
        calc_match = evaluate_instant_query(raw)
        if calc_match:
            result_val = calc_match[2:].strip()
            if clip := QApplication.clipboard():
                clip.setText(result_val)
            self._flash_status(f"{raw} {calc_match}  (copied to clipboard)", 4500)
            return
        if " = " in raw:
            lhs, rhs = raw.rsplit(" = ", 1)
            if evaluate_instant_query(lhs) == f"= {rhs.strip()}":
                if clip := QApplication.clipboard():
                    clip.setText(rhs.strip())
                self._flash_status(f"{raw}  (copied to clipboard)", 4500)
                return

        # 2. Handle direct AI assistant bangs (!ai / @ai / !ask / !leo)
        bang = resolve_bang_shortcut(raw)
        if bang is not None and bang[0] == "ai":
            self._ask_ai_prompt(bang[1])
            self._update_url_bar_and_controls(self.current_view()) if self.current_view() else None
            return

        # 3. Standard URL / site bang / web search
        view = self.current_view()
        if not view:
            return
        target = parse_smart_input(raw, self.search_engine)
        view.navigate_to(target)

    def _go_back(self) -> None:
        view = self.current_view()
        if view and view.history().canGoBack():
            view.back()

    def _go_forward(self) -> None:
        view = self.current_view()
        if view and view.history().canGoForward():
            view.forward()

    def _reload_or_stop(self) -> None:
        view = self.current_view()
        if not view:
            return
        if view.is_loading:
            view.stop()
        else:
            view.reload_current()

    def _go_home(self) -> None:
        view = self.current_view()
        if view:
            view.navigate_to(QUrl(HOME_URL))

    def _focus_url_bar(self) -> None:
        self.url_bar.setFocus()
        self.url_bar.selectAll()

    def _toggle_current_bookmark(self) -> None:
        view = self.current_view()
        if not view:
            return
        if view.is_private:
            self._flash_status("Bookmarks are disabled in Private tabs.", 2500)
            return
        url_str = view.url().toString()
        if not url_str or url_str.startswith((HOME_URL, "about:", "data:")):
            self._flash_status("Built-in start page cannot be bookmarked.", 2500)
            return
        title = view.title() or sanitize_url(url_str)
        added = self.db.toggle_bookmark(title=title, url=url_str)
        self._update_bookmark_star(view)
        if self.bookmarks_bar.isVisible():
            self._refresh_bookmarks_bar()
        self._flash_status(
            f"Bookmarked: {title}" if added else f"Removed bookmark: {title}", 2500
        )

    def _open_history_dialog(self) -> None:
        if not ensure_history_unlocked(self.db, self):
            return
        dialog = HistoryDialog(self.db, self)
        dialog.open_url_requested.connect(
            lambda url: self.add_new_tab(QUrl(url), switch_to=True)
        )
        dialog.exec()

    def _open_bookmarks_dialog(self) -> None:
        dialog = BookmarksDialog(self.db, self)
        dialog.open_url_requested.connect(
            lambda url: self.add_new_tab(QUrl(url), switch_to=True)
        )
        dialog.bookmarks_changed.connect(self._on_bookmarks_updated)
        dialog.exec()

    def _on_bookmarks_updated(self) -> None:
        if view := self.current_view():
            self._update_bookmark_star(view)
        if self.bookmarks_bar.isVisible():
            self._refresh_bookmarks_bar()

    def _open_security_dialog(self) -> None:
        dialog = SecurityDialog(
            db=self.db,
            clear_all_data_callback=self.clear_all_browsing_data,
            parent=self,
        )
        dialog.exec()

    def _open_downloads_dialog(self) -> None:
        dialog = DownloadsDialog(self._download_history, self)
        dialog.exec()

    def clear_all_browsing_data(self) -> None:
        """Wipe history, persistent & private cookies, HTTP cache, and AI tab context."""
        self.db.clear_history()
        self.profile.clearHttpCache()
        self.profile.cookieStore().deleteAllCookies()
        self.private_profile.cookieStore().deleteAllCookies()
        self.ai_sidebar.mcp_client.cleanup_sensitive_files()
        self.ai_sidebar._clear_attached_page()
        self._flash_status("All browsing history, cookies, and cache cleared.", 4000)

    # ------------------------------------------------------------------
    # Download Handling
    # ------------------------------------------------------------------
    def _on_download_requested(self, download: QWebEngineDownloadRequest) -> None:
        downloads_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        raw_name = Path(download.suggestedFileName() or "download").name
        default_path = str(Path(downloads_dir) / raw_name) if downloads_dir else raw_name

        save_path, _ = QFileDialog.getSaveFileName(self, "Save File", default_path)
        if not save_path:
            download.cancel()
            return

        target = Path(save_path)
        download.setDownloadDirectory(str(target.parent))
        download.setDownloadFileName(target.name)

        dl_id = download.id()
        self._active_downloads[dl_id] = download
        record = {"id": dl_id, "filename": target.name, "path": str(target), "status": "Downloading..."}
        self._download_history.append(record)

        download.receivedBytesChanged.connect(
            lambda d=download: self._update_download_status(d)
        )
        download.stateChanged.connect(
            lambda _state, d=download, r=record: self._on_download_state_changed(d, r)
        )

        download.accept()
        self.status_bar.show()
        self.download_status_label.setText(f"Downloading {target.name}...")

    def _update_download_status(self, download: QWebEngineDownloadRequest) -> None:
        total = download.totalBytes()
        received = download.receivedBytes()
        name = download.downloadFileName()
        if total > 0:
            pct = int((received / total) * 100)
            self.download_status_label.setText(f"Downloading {name}: {pct}%")
        else:
            kb = received // 1024
            self.download_status_label.setText(f"Downloading {name}: {kb} KB")

    def _on_download_state_changed(
        self, download: QWebEngineDownloadRequest, record: dict[str, Any]
    ) -> None:
        state = download.state()
        name = download.downloadFileName()
        if state == QWebEngineDownloadRequest.DownloadState.DownloadCompleted:
            record["status"] = "Completed"
            self.download_status_label.setText(f"Downloaded: {name}")
            self._flash_status(f"Saved {name}", 4000)
            self._active_downloads.pop(download.id(), None)
        elif state in (
            QWebEngineDownloadRequest.DownloadState.DownloadCancelled,
            QWebEngineDownloadRequest.DownloadState.DownloadInterrupted,
        ):
            record["status"] = "Cancelled / Failed"
            self.download_status_label.setText(f"Download failed/cancelled: {name}")
            self._active_downloads.pop(download.id(), None)

    # ------------------------------------------------------------------
    # AI & MCP Context Extraction (Safe GUI-thread callback)
    # ------------------------------------------------------------------
    def extract_current_page_context(self, callback: Callable[[dict], None]) -> None:
        """Asynchronously extract title, sanitized URL, and plain text from the active tab."""
        view = self.current_view()
        if not view:
            callback({"title": "", "url": "", "text": "No active tab."})
            return

        url_str = sanitize_url(view.url().toString())
        title = view.title() or url_str

        def _on_text_ready(plain_text: str) -> None:
            cleaned = (plain_text or "").strip()
            if len(cleaned) > 12000:
                cleaned = cleaned[:12000] + "\n\n[Truncated for local context window]"
            callback({"title": title, "url": url_str, "text": cleaned})

        view.page().toPlainText(_on_text_ready)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if sys.platform == "darwin" and not self._mac_titlebar_styled:
            self._mac_titlebar_styled = True
            self._apply_macos_unified_titlebar()

    def _apply_macos_unified_titlebar(self) -> None:
        """Integrate macOS traffic lights seamlessly into the top tab strip."""
        try:
            objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.A.dylib")
            objc.objc_getClass.restype = ctypes.c_void_p
            objc.objc_getClass.argtypes = [ctypes.c_char_p]
            objc.sel_registerName.restype = ctypes.c_void_p
            objc.sel_registerName.argtypes = [ctypes.c_char_p]

            def _send(obj, sel_name, restype=ctypes.c_void_p, argtypes=(), *args):
                sel = objc.sel_registerName(sel_name.encode())
                fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(
                    ("objc_msgSend", objc)
                )
                return fn(obj, sel, *args)

            ns_view = int(self.winId())
            ns_win = _send(ns_view, "window")
            if not ns_win:
                return
            mask = _send(ns_win, "styleMask", ctypes.c_ulong)
            _send(ns_win, "setStyleMask:", ctypes.c_void_p, (ctypes.c_ulong,), mask | (1 << 15))
            _send(ns_win, "setTitlebarAppearsTransparent:", ctypes.c_void_p, (ctypes.c_bool,), True)
            _send(ns_win, "setTitleVisibility:", ctypes.c_void_p, (ctypes.c_long,), 1)
            self._set_macos_titlebar_rgb(222, 213, 194)
        except Exception:
            pass

    def _set_macos_titlebar_rgb(self, r: int, g: int, b: int) -> None:
        try:
            objc = ctypes.cdll.LoadLibrary("/usr/lib/libobjc.A.dylib")
            objc.objc_getClass.restype = ctypes.c_void_p
            objc.objc_getClass.argtypes = [ctypes.c_char_p]
            objc.sel_registerName.restype = ctypes.c_void_p
            objc.sel_registerName.argtypes = [ctypes.c_char_p]

            def _send(obj, sel_name, restype=ctypes.c_void_p, argtypes=(), *args):
                sel = objc.sel_registerName(sel_name.encode())
                fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(
                    ("objc_msgSend", objc)
                )
                return fn(obj, sel, *args)

            ns_win = _send(int(self.winId()), "window")
            if not ns_win:
                return
            ns_color_cls = objc.objc_getClass(b"NSColor")
            color = _send(
                ns_color_cls,
                "colorWithRed:green:blue:alpha:",
                ctypes.c_void_p,
                (ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double),
                r / 255.0,
                g / 255.0,
                b / 255.0,
                1.0,
            )
            _send(ns_win, "setBackgroundColor:", ctypes.c_void_p, (ctypes.c_void_p,), color)
        except Exception:
            pass

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        """Persist session URLs, shut down AI threads, clear temporary context, and destroy tabs."""
        self._save_current_session()
        self.ai_sidebar.shutdown()
        while self.tabs.count() > 0:
            self._destroy_tab_at(0)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        super().closeEvent(event)
