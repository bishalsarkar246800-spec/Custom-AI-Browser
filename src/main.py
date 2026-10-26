"""Application entry point for Custom Local-AI Web Browser."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Disable QUIC/HTTP3 to prevent ERR_CONNECTION_CLOSED behind campus/corporate firewalls
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-quic")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

# Ensure project root is on sys.path when invoked as `python src/main.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.browser import BrowserWindow  # noqa: E402
from src.panels import ensure_history_unlocked  # noqa: E402


def load_stylesheet(app: QApplication, qss_path: Path) -> None:
    """Apply the retro QSS stylesheet if present."""
    if qss_path.exists():
        text = qss_path.read_text(encoding="utf-8")
        assets_dir = qss_path.parent.as_posix()
        text = text.replace("{{ASSETS_DIR}}", assets_dir)
        app.setStyleSheet(text)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Retro Browser")
    app.setOrganizationName("LocalAI")
    logo_path = PROJECT_ROOT / "assets" / "logo.png"
    if logo_path.exists():
        app.setWindowIcon(QIcon(str(logo_path)))
    # Match web pages (e.g. Google) to our light retro theme instead of macOS dark gray
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except Exception:
        pass

    load_stylesheet(app, PROJECT_ROOT / "assets" / "style.qss")

    window = BrowserWindow(base_dir=PROJECT_ROOT)

    # Enforce startup passcode lock if the user opted into it
    if window.db.privacy.lock_on_startup:
        if not ensure_history_unlocked(window.db, window):
            window.close()
            return 0

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
