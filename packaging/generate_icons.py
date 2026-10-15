"""Render assets/logo.svg to PNG and macOS .icns app icon."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
SVG_PATH = ASSETS_DIR / "logo.svg"
PNG_PATH = ASSETS_DIR / "logo.png"
ICNS_PATH = ASSETS_DIR / "app_icon.icns"


def render_png(size: int = 1024) -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    renderer = QSvgRenderer(str(SVG_PATH))
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    img.save(str(PNG_PATH), "PNG")


def build_icns() -> None:
    if sys.platform != "darwin":
