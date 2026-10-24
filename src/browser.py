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
