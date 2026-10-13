# How Custom AI Browser Works (Beginner-Friendly Guide)

This guide explains every folder, every file, and how the browser engine, local database, persistent logins, and local AI + MCP assistant fit together.

---

## 1. Folder-by-Folder Overview

- **`venv/`**: Your completely isolated Python environment. Every package (`PyQt6`, `PyQt6-WebEngine`, `httpx`, `mcp`, `beautifulsoup4`) lives here so your computer's global Python stays clean.
- **`src/`**: All application Python source code.
- **`assets/`**: Visual styling files (dark theme QSS).
- **`mcp_servers/`**: Local **Model Context Protocol (MCP)** server scripts that let an AI safely interact with browser data and tabs.
- **`data/`**: Created automatically when you use the browser. Stores your personal SQLite database (`browser.db`) and Chromium cookies/cache (`browser_profile/`). It is listed in `.gitignore` so personal data is never pushed to Git.

---

## 2. File-by-File Breakdown

### `src/main.py`
The starting point of the app:
1. Creates the Qt desktop application (`QApplication`).
2. Loads the dark theme from `assets/style.qss`.
3. Opens `BrowserWindow` and starts the GUI event loop (`app.exec()`).

### `src/browser.py`
The heart of the web browser:
- **`QWebEngineProfile` (Persistent Cookies & Logins):** Configured to save cookies, `localStorage`, and disk cache (capped at 100 MB) inside `data/browser_profile/`. Because it uses a named persistent profile instead of an incognito/off-the-record profile, your GitHub, YouTube, or email logins survive restarts.
- **`BrowserWebView` & `createWindow()`:** Wraps Chromium's `QWebEngineView`. Overriding `createWindow()` ensures links with `target="_blank"` or JavaScript popups open cleanly in a new tab instead of disappearing.
- **Smart URL Bar (`parse_smart_input`):** Checks whether what you typed looks like a domain (`github.com`), IP (`127.0.0.1:8000`), or `localhost`, prepending `https://` or `http://` automatically—or searching DuckDuckGo if you typed regular words.
- **Tab Cleanup (`close_tab`):** When you close a tab, it calls `stop()`, removes the widget, and schedules `page.deleteLater()` and `widget.deleteLater()` so Chromium doesn't leak memory.
- **Error Recovery & Downloads:** Connects `downloadRequested` to a native Save File dialog with live progress in the bottom status bar, and renders a dark error card if a site fails to load instead of showing a blank screen.

### `src/database.py`
Manages `data/browser.db` using Python's built-in `sqlite3`:
- Automatically creates two tables on first launch:
  - `history(id, title, url, visited_at)`
  - `bookmarks(id, title, url, created_at)`
- Every time a webpage finishes loading in `src/browser.py`, `db.add_history(...)` records it (skipping internal `custom://home` pages and collapsing duplicate consecutive refreshes).
- Provides fast `LIKE` search queries for both the UI dialogs and the MCP server.

### `src/security.py` & `src/panels.py`
Handles privacy, encryption, and attack prevention:
- **Owner-only permissions (`0700`/`0600`):** Locks down `data/`, `browser.db`, and `browser_profile/` so other users on the machine cannot read your browsing data or session cookies.
- **Passcode & AES History Encryption (`PrivacyManager`):** When you set a privacy passcode in **🔒 Security**, PBKDF2-HMAC-SHA256 (310,000 iterations) derives a Fernet AES key kept only in RAM while unlocked. History rows in `browser.db` are encrypted at rest, and nobody can open History (or read it via MCP) without unlocking.
- **Credential & Token Redaction:** Strips `user:pass@` and sensitive query tokens (`password=`, `token=`, `api_key=`, `email=`) before saving URLs to history or passing them to the AI.
- **SSRF & XSS Guards:** Blocks private/loopback/metadata IPs (`127.0.0.1`, `169.254.169.254`) in MCP fetches, blocks `javascript:`/`file://` navigations, disables website clipboard access, and asks your permission before an autonomous AI tool call opens or fetches a URL.

### `src/panels.py`
Contains `HistoryDialog`, `BookmarksDialog`, `SecurityDialog`, `AccountDialog`, `CommandPalette`, and `ScratchpadDialog`—clean dialogs for managing history, bookmarks, local user profiles, command search, quick notes, and passcode encryption.

### `src/productivity.py`
Powers 1-step workflows without altering toolbar chrome:
- **Address Bar Bangs (`resolve_bang_shortcut`):** `!yt`, `!gh`, `!wiki`, `!py`, `!maps`, `!reddit`, `!so` jump directly to site searches, while `!ai` / `@ai` sends questions straight to the Local AI Sidebar.
- **Omnibox Calculator & Units (`evaluate_instant_query`):** Uses Python AST parsing (zero `eval()`) so expressions like `245 * 18` or `10 km to mi` evaluate inline and copy to clipboard on Enter.
- **Tracker Stripper (`strip_tracking_params`):** Removes `utm_*`, `fbclid`, `gclid`, `si`, `igshid`, and similar parameters before copying URLs (`Cmd/Ctrl+Shift+C`).
- **`SessionStore` & `NotesStore`:** Saves open non-private session URLs (`last_session.json`) and quick scratchpad notes (`scratchpad.txt`) per user profile with strict `0600` file permissions.

### `src/ai_sidebar.py`
The collapsible right-hand **Local AI & MCP Assistant** (`QDockWidget`):
- **Non-Blocking Background Threads (`QThread`):** Network calls to Ollama (`http://localhost:11434`) NEVER run on the main GUI thread.
  - `OllamaModelsWorker` checks `/api/tags` in the background to update the status badge (`Connected` vs `Offline`) and populate the model dropdown.
  - `OllamaChatWorker` streams tokens from `/api/chat` in real time, updating the chat box token-by-token while keeping scrolling and browsing silky smooth.
- **Read Current Page:** Calls `view.page().toPlainText()` on the active Chromium tab to grab the visible webpage text and attach it as context for summarization or Q&A.
- **Graceful Fallback:** If Ollama isn't installed or running, the browser still works normally and displays a clear offline indicator instead of crashing.

### `mcp_servers/browser_mcp_server.py` & `src/mcp_client.py`
Implements **MCP (Model Context Protocol)** using the official `mcp` Python SDK:
- `browser_mcp_server.py` is a real stdio MCP server exposing tools (`get_current_page_text`, `open_new_tab`, `search_bookmarks`, `search_history`, `summarize_tab`, `fetch_url_text`).
- `mcp_client.py` connects to this server via `StdioServerParameters` + `ClientSession` to discover tool schemas for Ollama and execute tools safely—dispatching UI actions like `open_new_tab` back to the main Qt thread via signals.
- Even if your Ollama model doesn't support native tool-calling (or Ollama is offline), you can invoke tools directly from the sidebar chat using `/bookmarks`, `/history`, `/open <url>`, `/read`, and `/summarize`.

### `assets/style.qss`
Qt Style Sheet (CSS-like rules for desktop Qt widgets) that gives the toolbar, rounded URL bar, tabs, dark scrollbars, buttons, and AI sidebar a cohesive, modern dark appearance.
