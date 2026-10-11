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


