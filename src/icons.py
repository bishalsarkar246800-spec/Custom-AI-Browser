"""Crisp HiDPI SVG vector icons for a minimalist retro browser toolbar."""

from __future__ import annotations

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer


def svg_icon(svg_markup: str, size: int = 18) -> QIcon:
    """Render an inline SVG string into a 2x Retina-sharp QIcon."""
    scale = 2
    px = size * scale
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg_markup.encode("utf-8")))
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return QIcon(pixmap)


def icon_back(color: str = "#2B2825") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M15 18l-6-6 6-6"/></svg>'
    )


def icon_forward(color: str = "#2B2825") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M9 18l6-6-6-6"/></svg>'
    )


def icon_reload(color: str = "#2B2825") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>'
    )


def icon_stop(color: str = "#C9533B") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M18 6L6 18M6 6l12 12"/></svg>'
    )


def icon_home(color: str = "#2B2825") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M3 10.5L12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/>'
        f'<path d="M9.5 20v-6h5v6"/></svg>'
    )


def icon_search(color: str = "#6B655B") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>',
        size=15,
    )


def icon_lock(color: str = "#4E7F79") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="5" y="11" width="14" height="10" rx="2"/>'
        f'<path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>',
        size=15,
    )


def icon_star(filled: bool = False) -> QIcon:
    if filled:
        return svg_icon(
            '<svg viewBox="0 0 24 24" fill="#C9533B" stroke="#C9533B" stroke-width="1.8" '
            'stroke-linejoin="round">'
            '<polygon points="12 2 15.1 8.3 22 9.3 17 14.1 18.2 21 12 17.7 5.8 21 7 14.1 2 9.3 8.9 8.3 12 2"/></svg>',
            size=16,
        )
    return svg_icon(
        '<svg viewBox="0 0 24 24" fill="none" stroke="#6B655B" stroke-width="1.8" '
        'stroke-linejoin="round">'
        '<polygon points="12 2 15.1 8.3 22 9.3 17 14.1 18.2 21 12 17.7 5.8 21 7 14.1 2 9.3 8.9 8.3 12 2"/></svg>',
        size=16,
    )


def icon_shield() -> QIcon:
    """Minimalist retro terracotta shield icon."""
    return svg_icon(
        '<svg viewBox="0 0 24 24" fill="none">'
        '<path d="M12 2.5L4.5 5.6v5.9c0 5 3.2 9.4 7.5 10.7 4.3-1.3 7.5-5.7 7.5-10.7V5.6L12 2.5z" '
        'fill="rgba(201,83,59,0.12)" stroke="#C9533B" stroke-width="1.9" stroke-linejoin="round"/>'
        '<path d="M9.5 12.2l1.8 1.8 3.7-3.8" stroke="#C9533B" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )


def icon_leo_ai(active: bool = False, color: str = "#2B2825") -> QIcon:
    """Minimalist assistant icon in charcoal/ivory/terracotta."""
    stroke = "#C9533B" if active else color
    fill = "rgba(201,83,59,0.16)" if active else "none"
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="{fill}" stroke="{stroke}" stroke-width="1.8" '
        f'stroke-linejoin="round">'
        f'<rect x="4" y="5" width="16" height="12" rx="3"/>'
        f'<path d="M8 17l-2 3.5L11 17" stroke-linecap="round"/>'
        f'<path d="M9 11h6" stroke-linecap="round"/></svg>'
    )


def icon_private(color: str = "#5E8F89") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M3 11h18"/><path d="M6 11l1.5-5h9L18 11"/>'
        f'<circle cx="8.5" cy="16" r="2.5"/><circle cx="15.5" cy="16" r="2.5"/>'
        f'<path d="M11 16h2"/></svg>'
    )


def icon_menu(color: str = "#2B2825") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round">'
        f'<path d="M4 7h16M4 12h16M4 17h16"/></svg>'
    )


def icon_plus(color: str = "#4E4942") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round">'
        f'<path d="M12 5v14M5 12h14"/></svg>',
        size=15,
    )


def icon_user(color: str = "#2B2825") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<circle cx="12" cy="8" r="4"/>'
        f'<path d="M4 20c0-4 3.6-6 8-6s8 2 8 6"/></svg>'
    )


def icon_download(color: str = "#2B2825") -> QIcon:
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M12 3v12"/><path d="M7 11l5 5 5-5"/><path d="M5 20h14"/></svg>'
    )


def icon_reader(color: str = "#6B655B") -> QIcon:
    """Open-book icon for clutter-free Reading Mode."""
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M2 5.5A2.5 2.5 0 0 1 4.5 3H11v17H4.5A2.5 2.5 0 0 0 2 22V5.5z"/>'
        f'<path d="M22 5.5A2.5 2.5 0 0 0 19.5 3H13v17h6.5a2.5 2.5 0 0 1 2.5 2V5.5z"/></svg>',
        size=16,
    )


def icon_split(color: str = "#2B2825") -> QIcon:
    """Side-by-side Split View icon (Arc / Zen style)."""
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="3" y="4" width="18" height="16" rx="2.5"/>'
        f'<path d="M12 4v16"/></svg>'
    )


def icon_vertical_tabs(color: str = "#2B2825") -> QIcon:
    """Collapsible left sidebar / vertical tabs toggle icon."""
    return svg_icon(
        f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="3" y="4" width="18" height="16" rx="2.5"/>'
        f'<path d="M9 4v16"/></svg>'
    )
