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


# ---------------------------------------------------------------------------
# 2. Safe AST Arithmetic Calculator & Unit Converter
# ---------------------------------------------------------------------------
_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_UNIT_FACTORS: dict[tuple[str, str], float] = {
    ("km", "mi"): 0.621371,
    ("km", "miles"): 0.621371,
    ("mi", "km"): 1.60934,
    ("miles", "km"): 1.60934,
    ("m", "ft"): 3.28084,
    ("ft", "m"): 0.3048,
    ("cm", "in"): 0.393701,
    ("in", "cm"): 2.54,
    ("kg", "lbs"): 2.20462,
    ("kg", "lb"): 2.20462,
    ("lbs", "kg"): 0.453592,
    ("lb", "kg"): 0.453592,
    ("mb", "kb"): 1024.0,
    ("kb", "mb"): 1.0 / 1024.0,
    ("gb", "mb"): 1024.0,
    ("mb", "gb"): 1.0 / 1024.0,
    ("tb", "gb"): 1024.0,
    ("gb", "tb"): 1.0 / 1024.0,
    ("oz", "g"): 28.3495,
    ("g", "oz"): 0.035274,
    ("hr", "min"): 60.0,
    ("hrs", "min"): 60.0,
    ("hours", "minutes"): 60.0,
    ("min", "sec"): 60.0,
}

_UNIT_RE = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*([a-zA-Z]+)\s+(?:to|in)\s+([a-zA-Z]+)\s*$",
    re.IGNORECASE,
)


def _safe_eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return float(_UNARY_OPS[type(node.op)](_safe_eval_node(node.operand)))
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left = _safe_eval_node(node.left)
        right = _safe_eval_node(node.right)
        if isinstance(node.op, ast.Pow) and (abs(left) > 10_000 or abs(right) > 100):
            raise ValueError("Exponent too large")
        return float(_OPS[type(node.op)](left, right))
    raise ValueError("Unsupported expression")


def evaluate_instant_query(raw_text: str) -> str | None:
    """Evaluate simple arithmetic or unit conversions safely for Omnibox instant preview."""
    text = (raw_text or "").strip()
    if not text:
        return None

    m = _UNIT_RE.match(text)
    if m:
        val = float(m.group(1))
        src_u = m.group(2).lower()
        dst_u = m.group(3).lower()
        if src_u in ("c", "celsius") and dst_u in ("f", "fahrenheit"):
            out = (val * 9.0 / 5.0) + 32.0
            return f"= {out:.2f} °F"
        if src_u in ("f", "fahrenheit") and dst_u in ("c", "celsius"):
            out = (val - 32.0) * 5.0 / 9.0
            return f"= {out:.2f} °C"
        factor = _UNIT_FACTORS.get((src_u, dst_u))
        if factor is not None:
            out = val * factor
            formatted = f"{out:.4f}".rstrip("0").rstrip(".")
            return f"= {formatted} {dst_u}"
        return None

    # Only evaluate if expression actually contains an operator (avoid bare numbers like '404')
    if not any(op in text for op in ("+", "-", "*", "/", "%")):
        return None
    if not re.fullmatch(r"[0-9\s\.\+\-\*/%\(\)]+", text):
        return None

    try:
        tree = ast.parse(text, mode="eval")
        result = _safe_eval_node(tree)
    except Exception:
        return None

    if result.is_integer():
        return f"= {int(result)}"
    return f"= {result:.6f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# 3. Clean URL Tracker Stripper
# ---------------------------------------------------------------------------
_TRACKING_PARAMS = frozenset(
    {
        "fbclid",
        "gclid",
        "dclid",
        "yclid",
        "mc_cid",
        "mc_eid",
        "igshid",
        "si",
        "spm",
        "ref_src",
        "ref_url",
        "mkt_tok",
        "_hsenc",
        "_hsmi",
        "vero_id",
        "oly_anon_id",
        "oly_enc_id",
    }
)


def strip_tracking_params(url: str) -> str:
    """Remove marketing/tracking query parameters while keeping functional parameters intact."""
    raw = (url or "").strip()
    if not raw or "://" not in raw:
        return raw
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw
    if not parts.query:
        return raw

    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))


def format_markdown_link(title: str, url: str) -> str:
    """Format a page title and tracker-free URL as a Markdown link `[Title](clean_url)`."""
    clean_url = strip_tracking_params(url)
    clean_title = (title or clean_url or "Link").replace("[", "\\[").replace("]", "\\]").strip()
    return f"[{clean_title}]({clean_url})"


# ---------------------------------------------------------------------------
# 4. Per-Profile Session Restore & Scratchpad Notes (0600 isolated)
# ---------------------------------------------------------------------------
class SessionStore:
    """Persists open non-private tab URLs for 1-click session restoration."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(self.data_dir, is_dir=True)
        self.session_file = self.data_dir / "last_session.json"

    def save_urls(self, urls: list[str]) -> None:
        clean = [u for u in urls if u and u.startswith(("http://", "https://"))]
        self.session_file.write_text(json.dumps({"urls": clean}, indent=2), encoding="utf-8")
        enforce_private_permissions(self.session_file, is_dir=False)

    def load_urls(self) -> list[str]:
        if not self.session_file.exists():
            return []
        try:
            enforce_private_permissions(self.session_file, is_dir=False)
            data = json.loads(self.session_file.read_text(encoding="utf-8"))
            urls = data.get("urls", [])
            return [u for u in urls if isinstance(u, str) and u.startswith(("http://", "https://"))]
        except Exception:
            return []


class NotesStore:
    """Local per-profile browser scratchpad persisted with 0600 permissions."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(self.data_dir, is_dir=True)
        self.notes_file = self.data_dir / "scratchpad.txt"

    def load(self) -> str:
        if not self.notes_file.exists():
            return ""
        try:
            enforce_private_permissions(self.notes_file, is_dir=False)
            return self.notes_file.read_text(encoding="utf-8")
        except Exception:
            return ""

    def save(self, text: str) -> None:
        self.notes_file.write_text(text, encoding="utf-8")
        enforce_private_permissions(self.notes_file, is_dir=False)
