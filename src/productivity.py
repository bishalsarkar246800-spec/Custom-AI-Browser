"""Zero-friction productivity helpers: Omnibox bangs, safe calculator, URL cleaner, session & notes."""

from __future__ import annotations

import ast
import json
import operator
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit

from src.security import enforce_private_permissions

# ---------------------------------------------------------------------------
# 1. Address Bar Bangs / Quick Site Shortcuts (!yt, !gh, !wiki, etc.)
# ---------------------------------------------------------------------------
BANG_TARGETS: dict[str, str] = {
    "g": "https://www.google.com/search?q={q}",
    "google": "https://www.google.com/search?q={q}",
    "ddg": "https://duckduckgo.com/?q={q}",
    "yt": "https://www.youtube.com/results?search_query={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "gh": "https://github.com/search?q={q}",
    "github": "https://github.com/search?q={q}",
    "wiki": "https://en.wikipedia.org/w/index.php?search={q}",
    "w": "https://en.wikipedia.org/w/index.php?search={q}",
    "py": "https://docs.python.org/3/search.html?q={q}",
    "pypi": "https://pypi.org/search/?q={q}",
    "npm": "https://www.npmjs.com/search?q={q}",
    "maps": "https://www.google.com/maps/search/{q}",
    "img": "https://www.google.com/search?tbm=isch&q={q}",
    "reddit": "https://www.reddit.com/search/?q={q}",
    "so": "https://stackoverflow.com/search?q={q}",
    "scholar": "https://scholar.google.com/scholar?q={q}",
    "mdn": "https://developer.mozilla.org/en-US/search?q={q}",
    "arxiv": "https://arxiv.org/search/?query={q}&searchtype=all",
    "tr": "https://translate.google.com/?sl=auto&tl=en&text={q}",
    "translate": "https://translate.google.com/?sl=auto&tl=en&text={q}",
    "def": "https://duckduckgo.com/?q=define+{q}",
    "define": "https://duckduckgo.com/?q=define+{q}",
}

_BANG_HOME: dict[str, str] = {
    "yt": "https://www.youtube.com",
    "youtube": "https://www.youtube.com",
    "gh": "https://github.com",
    "github": "https://github.com",
    "wiki": "https://en.wikipedia.org",
    "w": "https://en.wikipedia.org",
    "py": "https://docs.python.org/3/",
    "pypi": "https://pypi.org",
    "npm": "https://www.npmjs.com",
    "maps": "https://maps.google.com",
    "g": "https://www.google.com",
    "google": "https://www.google.com",
    "ddg": "https://duckduckgo.com",
    "gmail": "https://mail.google.com",
    "drive": "https://drive.google.com",
    "docs": "https://docs.google.com",
}


def resolve_bang_shortcut(raw_text: str) -> tuple[str, str] | None:
    """Resolve `!bang query` or `@bang query` into ('ai', prompt) or ('url', target_url)."""
    text = (raw_text or "").strip()
    if not text or text[0] not in ("!", "@"):
        return None

    parts = text[1:].split(maxsplit=1)
    if not parts:
        return None
    key = parts[0].lower()
    query = parts[1].strip() if len(parts) > 1 else ""

    if key in ("ai", "ask", "leo"):
        return ("ai", query)

    if not query and key in _BANG_HOME:
        return ("url", _BANG_HOME[key])

    if key in BANG_TARGETS and query:
        return ("url", BANG_TARGETS[key].format(q=quote_plus(query)))

    return None


