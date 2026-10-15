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
        return
    iconset_dir = ASSETS_DIR / "AppIcon.iconset"
    if iconset_dir.exists():
        shutil.rmtree(iconset_dir)
    iconset_dir.mkdir(parents=True, exist_ok=True)

    sizes = [
        (16, "icon_16x16.png"),
        (32, "icon_16x16@2x.png"),
        (32, "icon_32x32.png"),
        (64, "icon_32x32@2x.png"),
        (128, "icon_128x128.png"),
        (256, "icon_128x128@2x.png"),
        (256, "icon_256x256.png"),
        (512, "icon_256x256@2x.png"),
        (512, "icon_512x512.png"),
        (1024, "icon_512x512@2x.png"),
    ]
    try:
        for px, filename in sizes:
            subprocess.run(
                [
                    "sips",
                    "-z",
                    str(px),
                    str(px),
                    str(PNG_PATH),
                    "--out",
                    str(iconset_dir / filename),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(ICNS_PATH)],
            check=True,
        )
    finally:
        shutil.rmtree(iconset_dir, ignore_errors=True)


if __name__ == "__main__":
    render_png(1024)
    build_icns()
    print(f"Generated {PNG_PATH} and {ICNS_PATH}")
