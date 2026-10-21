"""Local MCP (Model Context Protocol) server for Custom AI Browser.

Exposes safe browser tools over stdio using the official `mcp` Python SDK:
- get_current_page_text
- open_new_tab
- search_bookmarks
- search_history
- summarize_tab
- fetch_url_text (SSRF-protected)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from mcp.server import MCPServer

# Ensure project root is importable when launched as a standalone stdio script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.database import BrowserDatabase  # noqa: E402
from src.security import (  # noqa: E402
    enforce_private_permissions,
    is_safe_http_url,
    sanitize_url,
    validate_public_fetch_url,
)

DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "browser.db"
ACTIVE_TAB_STATE_PATH = DATA_DIR / ".active_tab_context.json"
ACTION_QUEUE_PATH = DATA_DIR / ".mcp_action_queue.json"
MAX_FETCH_BYTES = 2 * 1024 * 1024  # 2 MB cap

mcp = MCPServer(
    name="custom-ai-browser",
    instructions=(
        "Local browser assistant MCP server providing read-only page context, "
        "SQLite bookmark/history search, and safe new-tab navigation."
    ),
)


def _get_db() -> BrowserDatabase:
    return BrowserDatabase(DB_PATH)


def _read_active_tab_state() -> dict[str, Any]:
    if not ACTIVE_TAB_STATE_PATH.exists():
        return {"title": "", "url": "", "text": ""}
    try:
        return json.loads(ACTIVE_TAB_STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"title": "", "url": "", "text": ""}


@mcp.tool(
    description="Read the title, URL, and visible plain text of the currently active browser tab."
)
def get_current_page_text() -> dict[str, Any]:
    """Return the active tab's title, sanitized URL, and extracted visible text."""
    state = _read_active_tab_state()
    if not state.get("url") and not state.get("text"):
        return {
            "status": "empty",
            "title": "",
            "url": "",
            "text": "No active webpage text is loaded yet.",
        }
    return {
        "status": "ok",
        "title": state.get("title", ""),
        "url": sanitize_url(state.get("url", "")),
        "text": state.get("text", ""),
    }


@mcp.tool(
    description="Open a public HTTP/HTTPS URL in a new browser tab."
)
def open_new_tab(url: str) -> dict[str, str]:
    """Queue a safe new-tab request for the browser UI (HTTP/HTTPS only)."""
    clean_url = (url or "").strip()
    if not is_safe_http_url(clean_url):
        return {
            "status": "blocked",
            "message": "Only http:// or https:// URLs are permitted via MCP.",
        }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    enforce_private_permissions(DATA_DIR, is_dir=True)
    queue: list[dict[str, str]] = []
    if ACTION_QUEUE_PATH.exists():
        try:
            queue = json.loads(ACTION_QUEUE_PATH.read_text(encoding="utf-8"))
        except Exception:
            queue = []
    queue.append({"action": "open_new_tab", "url": clean_url})
    ACTION_QUEUE_PATH.write_text(json.dumps(queue, indent=2), encoding="utf-8")
    enforce_private_permissions(ACTION_QUEUE_PATH, is_dir=False)
    return {"status": "queued", "url": clean_url}


@mcp.tool(
    description="Search saved browser bookmarks by keyword in title or URL."
)
def search_bookmarks(query: str = "", limit: int = 20) -> list[dict[str, Any]]:
    """Search local SQLite bookmarks."""
    return _get_db().get_bookmarks(query=query, limit=max(1, min(limit, 50)))


@mcp.tool(
    description="Search recent browsing history by keyword in title or URL (blocked when privacy lock is enabled)."
)
def search_history(query: str = "", limit: int = 20) -> list[dict[str, Any]]:
    """Search local SQLite browsing history if not protected by privacy passcode."""
    db = _get_db()
    if db.privacy.is_enabled:
        return [
            {
                "status": "locked",
                "message": "History is encrypted and protected by the user's privacy passcode.",
            }
        ]
    return db.get_history(query=query, limit=max(1, min(limit, 50)))


@mcp.tool(
    description="Retrieve the active tab's content formatted for summarization."
)
def summarize_tab() -> dict[str, Any]:
    """Return active tab text along with summary metadata."""
    state = _read_active_tab_state()
    text = (state.get("text") or "").strip()
    return {
        "title": state.get("title", ""),
        "url": sanitize_url(state.get("url", "")),
        "char_count": len(text),
        "content": text[:10000] if text else "No content available in the active tab.",
    }


@mcp.tool(
    description="Fetch a public HTTP/HTTPS webpage and extract clean readable text (SSRF-protected)."
)
def fetch_url_text(url: str) -> dict[str, str]:
    """Fetch and clean text from a validated public HTTP/HTTPS URL."""
    current_url = (url or "").strip()
    ok, msg = validate_public_fetch_url(current_url)
    if not ok:
        return {"status": "blocked", "message": msg}

    try:
        # Disable auto-redirects so every redirect hop is re-checked against SSRF rules
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            resp = None
            for _hop in range(4):
                ok, reason = validate_public_fetch_url(current_url)
                if not ok:
                    return {"status": "blocked", "message": reason}
                resp = client.get(
                    current_url,
                    headers={"User-Agent": "CustomAIBrowser-MCP/1.0"},
                )
                if resp.is_redirect and "location" in resp.headers:
                    current_url = urljoin(current_url, resp.headers["location"])
                    continue
                break
            if resp is None:
                return {"status": "error", "message": "No response received."}
            if resp.is_redirect:
                return {"status": "blocked", "message": "Too many redirects."}
            resp.raise_for_status()

        raw_html = resp.text[:MAX_FETCH_BYTES]
        soup = BeautifulSoup(raw_html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        title = soup.title.string.strip() if soup.title and soup.title.string else current_url
        text = "\n".join(line.strip() for line in soup.get_text("\n").splitlines() if line.strip())
        return {
            "status": "ok",
            "title": title,
            "url": sanitize_url(str(resp.url)),
            "text": text[:10000],
        }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
