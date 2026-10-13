# Custom Local-AI Web Browser (PyQt6 + Ollama + MCP)

A fast, privacy-first, Chromium-based desktop web browser written in Python with **PyQt6** and **PyQt6-WebEngine**, paired with a collapsible **Local AI Sidebar (Ollama)**, **MCP (Model Context Protocol)** browser tools, and local **SQLite** persistence.

---

## Features

- **Chromium Tabbed Engine (`PyQt6-WebEngine`):**
  - Multi-tabbed browsing with `+` New Tab button, closable/movable tabs, favicons, and dynamic truncated titles.
  - Persistent Chromium profile (`data/browser_profile/`) keeping cookies, logins, and `localStorage` across restarts, with a 100 MB disk cache cap to stay lightweight alongside local LLMs.
  - Proper handling of `target="_blank"` links & popups (`createWindow`), native file download dialogs with status-bar progress, clean tab memory teardown, and a built-in dark error page on network/DNS failures.
  - Smart URL bar distinguishing domains/IPs/`localhost` from search queries (DuckDuckGo).
- **Modern Browser UX (Arc / Zen / Vivaldi / Chrome Inspired):**
  - **Command Palette (`Cmd/Ctrl+K`):** Keyboard spotlight to search tabs, bookmarks, and execute any browser command.
  - **Paper Reading Mode (`Cmd/Ctrl+Alt+R`):** Converts cluttered articles into clean Georgia-serif retro parchment.
  - **Split View (`Cmd/Ctrl+\`) & Vertical Tabs Rail (`Cmd/Ctrl+Shift+S`):** View two pages side-by-side or switch to a collapsible left tab sidebar.
  - **One-Step Productivity Shortcuts:** Address bar bangs (`!yt`, `!gh`, `!wiki`, `!py`, `!maps`, `!ai` / `@ai`), instant Omnibox calculator & unit converter (`245 * 18`, `10 km to mi`), right-click **Ask AI** & **Open in Split View**, tracker-free link copy (`Cmd/Ctrl+Shift+C`), tab mute (`Cmd/Ctrl+M`), 1-click session restore (`Cmd/Ctrl+Shift+R`), and persistent profile Scratchpad notes (`Cmd/Ctrl+Shift+E`).
  - **Local Profiles (`Sign In / Sign Up`):** PBKDF2-hashed user profiles isolating cookies, history, and bookmarks per user.
  - **macOS App Bundle (`Retro Browser.app`):** Double-clickable native bundle with custom retro compass-globe icon (`assets/app_icon.icns`).
- **Local AI Sidebar (`Ollama` + `QThread`):**
  - Non-blocking streaming chat powered by local Ollama models (`http://localhost:11434`).
  - Graceful offline status indicator when Ollama isn't running—never crashes.
  - **Read Current Page** & **Summarize Tab** buttons extracting active page text for instant Q&A.
- **MCP Integration (`mcp` Python SDK):**
  - Standalone stdio MCP server (`mcp_servers/browser_mcp_server.py`) + bridge (`src/mcp_client.py`) exposing `get_current_page_text`, `open_new_tab`, `search_bookmarks`, `search_history`, `summarize_tab`, and `fetch_url_text`.
  - Supports Ollama tool-calling as well as quick slash commands (`/open`, `/bookmarks`, `/history`, `/read`, `/summarize`).

---

## Project Structure

```text
Custom-AI-Browser/
├── assets/
│   ├── app_icon.icns              # Multi-resolution macOS application icon
│   ├── logo.png                   # 1024x1024 rendered retro logo
│   ├── logo.svg                   # Vector retro compass-globe badge
│   ├── style.qss                  # Minimalist retro paper & private mode stylesheet
│   ├── tab_close.svg              # Tab close icon
│   └── tab_close_hover.svg        # Tab close hover icon
├── packaging/
│   ├── Info.plist                 # macOS .app bundle metadata
│   ├── build_app.sh               # Builds Retro Browser.app
│   └── generate_icons.py          # Renders SVG logo to PNG & ICNS
├── Retro Browser.app/             # Double-clickable macOS app bundle
├── data/                          # Git-ignored local user data
│   ├── browser.db                 # SQLite history & bookmarks
│   └── browser_profile/           # Persistent Chromium cookies, storage, cache
├── mcp_servers/
│   └── browser_mcp_server.py      # Local stdio MCP server (mcp SDK)
├── src/
│   ├── __init__.py
│   ├── main.py                    # Application entry point
│   ├── browser.py                 # Core multi-tab Chromium engine & main window
│   ├── ai_sidebar.py              # Collapsible Ollama + MCP sidebar & QThread workers
│   ├── mcp_client.py              # MCP stdio client & GUI action bridge
│   ├── database.py                # SQLite persistence layer (with AES history encryption)
│   ├── panels.py                  # History, Bookmarks, Scratchpad & Security Center dialogs
│   ├── productivity.py            # Omnibox !bangs, safe calculator, URL cleaner, session & notes
│   └── security.py                # PrivacyManager, SSRF guard, URL redaction & permissions
├── requirements.txt               # Pinned dependencies from ./venv
├── setup_and_launch.sh            # One-click setup and launcher script
├── README.md
└── HOW_IT_WORKS.md                # Beginner-friendly walkthrough of every file
```

---

## Quick Start

### Option 1: One-Click Launcher (macOS / Linux)
```bash
chmod +x setup_and_launch.sh
./setup_and_launch.sh
```

### Option 2: Manual Setup inside `./venv`
```bash
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt
./venv/bin/python src/main.py
```

### Optional: Enable Local AI Chat with Ollama
1. Install Ollama from [https://ollama.com](https://ollama.com) (or `brew install ollama`).
2. Start Ollama and pull a model:
   ```bash
   ollama serve
   ollama pull llama3.2
   ```
3. Click the **↻** refresh button at the top of the browser's AI Sidebar.

---

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Cmd/Ctrl + T` | Open new tab |
| `Cmd/Ctrl + Shift + N` | Open Private / Incognito tab |
| `Cmd/Ctrl + W` | Close current tab |
| `Cmd/Ctrl + R` | Reload or stop page |
| `Cmd/Ctrl + L` | Focus address bar |
| `Cmd/Ctrl + D` | Bookmark / unbookmark current page |
| `Cmd/Ctrl + H` | Open History panel |
| `Cmd/Ctrl + Shift + B` | Open Bookmarks panel |
| `Cmd/Ctrl + I` | Toggle Local AI Sidebar |
| `Cmd/Ctrl + K` | Open Command Palette |
| `Cmd/Ctrl + Shift + C` | Copy Clean URL (strip tracking parameters) |
| `Cmd/Ctrl + Shift + M` | Copy active page as Markdown link |
| `Cmd/Ctrl + Opt + D` | Duplicate active tab |
| `Cmd/Ctrl + M` | Mute / Unmute active tab audio |
| `Cmd/Ctrl + Shift + R` | Restore last session tabs |
| `Cmd/Ctrl + Shift + E` | Open profile Scratchpad notes |
| `!yt / !gh / !wiki / !ai` | Direct address bar search & AI shortcuts |
