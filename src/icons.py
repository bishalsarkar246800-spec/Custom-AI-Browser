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
