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
    """Custom QWebEngineView supporting new-tab popups, private mode, and error recovery."""

    def __init__(
        self,
        profile: QWebEngineProfile,
        create_tab_callback: Callable[[bool], "BrowserWebView"],
        search_engine_getter: Callable[[], str],
        is_private: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._create_tab_callback = create_tab_callback
        self._search_engine_getter = search_engine_getter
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
