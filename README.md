<div align="center">

<img src="assets/logo.png" width="96" height="96" alt="Custom AI Browser Logo" />

# Custom AI Browser

**Minimalist retro desktop Chromium browser with Local AI (Ollama), MCP tools, encrypted history, and a native macOS `.app` bundle.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/UI-PyQt6%20%2B%20WebEngine-41CD52?style=flat&logo=qt&logoColor=white)](https://pypi.org/project/PyQt6/)
[![Ollama](https://img.shields.io/badge/Local%20AI-Ollama-000000?style=flat)](#tech-stack--architecture)
[![MCP](https://img.shields.io/badge/Protocol-MCP%202.3-8B5CF6?style=flat)](#tech-stack--architecture)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey?style=flat)](#getting-started--local-setup)

</div>

---

## Overview & Key Features

**Custom AI Browser** (`Retro Browser`) is a fast, privacy-first desktop web browser built on Python, **PyQt6**, and **PyQt6-WebEngine**, integrating a collapsible **Local AI Sidebar (Ollama)**, **Model Context Protocol (MCP)** browser tools, and encrypted local SQLite persistence.

- **Chromium Tabbed Engine (`PyQt6-WebEngine`):** Multi-tab browsing with favicons, persistent profiles, a lightweight 100 MB disk cache cap, download progress tracking, and QUIC/HTTP3 firewall safeguards (`--disable-quic`).
- **Modern Productivity UX:**
  - **Command Palette (`Cmd/Ctrl+K`):** Keyboard spotlight for tabs, bookmarks, and browser actions.
  - **Paper Reading Mode (`Cmd/Ctrl+Alt+R`):** Converts cluttered web pages into distraction-free Georgia-serif retro parchment.
  - **Split View (`Cmd/Ctrl+\`) & Vertical Tabs Rail (`Cmd/Ctrl+Shift+S`):** Side-by-side browsing and collapsible tab sidebar.
  - **Smart Omnibox & Bangs:** Inline math/unit previews, `!ai` / `!yt` search bangs, tracker-stripping clean link copy, and per-profile **Scratchpad** notes.
- **Local AI Sidebar (Ollama) & MCP Server:** Chat with local LLMs (`http://localhost:11434`) with page-context awareness and exposed MCP browser tools (`mcp_servers/browser_mcp_server.py`).
- **Encrypted History & Profiles:** Password-protected history unlock (`cryptography`) backed by SQLite, plus one-step macOS `.app` bundle packaging (`Retro Browser.app`).

---

## Tech Stack & Architecture

| Component | Technology |
| :--- | :--- |
| **Desktop & Web Engine** | Python, `PyQt6`, `PyQt6-WebEngine`, custom QSS (`assets/style.qss`) |
| **Local AI & Tools** | Ollama REST API (`httpx`, `requests`), `mcp==2.3.0`, `beautifulsoup4`, `uvicorn` |
| **Security & Storage** | `cryptography`, `PyJWT`, SQLite3 (`src/database.py`, `src/security.py`) |
| **Packaging & Testing** | macOS `.app` shell builder (`packaging/build_app.sh`), unit/GUI test suite (`tests/test_browser.py`) |

---

## Project Structure

```text
Custom-AI-Browser/
├── assets/
│   ├── app_icon.icns            # macOS application icon
│   ├── logo.png / logo.svg      # Browser branding assets
│   └── style.qss                # Retro desktop QSS theme
├── mcp_servers/
│   └── browser_mcp_server.py    # Model Context Protocol (MCP) browser tool server
├── packaging/
│   ├── Info.plist               # macOS bundle metadata
│   ├── build_app.sh             # Builds standalone Retro Browser.app
│   └── generate_icons.py        # Icon asset generator
├── src/
│   ├── main.py                  # Application entry point
│   ├── browser.py               # Main BrowserWindow, tabs, split view, context menus
│   ├── ai_sidebar.py            # Local Ollama AI chat sidebar
│   ├── mcp_client.py            # MCP client integration
│   ├── productivity.py          # Smart bangs, calculator, URL tracker stripper
│   ├── panels.py                # Command palette, Scratchpad, history unlock dialogs
│   ├── database.py              # SQLite persistence layer
│   ├── security.py              # Encryption & auth helpers
│   ├── accounts.py              # Profile management
│   └── icons.py                 # UI icon loader
├── tests/
│   └── test_browser.py          # Unit and GUI verification tests
├── HOW_IT_WORKS.md              # Architecture deep-dive
├── requirements.txt             # Pinned Python dependencies
└── setup_and_launch.sh          # One-command venv setup & browser launcher
```

---

## Getting Started / Local Setup

### Quick Launch (Recommended)

```bash
git clone https://github.com/bishalsarkar246800-spec/Custom-AI-Browser.git
cd Custom-AI-Browser
chmod +x setup_and_launch.sh
./setup_and_launch.sh
```

`setup_and_launch.sh` automatically creates `./venv`, installs `requirements.txt`, checks for a running local Ollama instance (`http://localhost:11434`), and launches `src/main.py`.

### Manual Setup & Local AI (Optional)

```bash
# Start Ollama and pull a local model for the AI sidebar
ollama serve
ollama pull llama3.2

# Or launch manually inside a virtual environment
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python src/main.py
```

### Build macOS App Bundle

```bash
bash packaging/build_app.sh
```

---

## Author

**Bishal Sarkar**  
GitHub: [@bishalsarkar246800-spec](https://github.com/bishalsarkar246800-spec)
