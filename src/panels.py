"""History, Bookmarks, and Privacy/Security management dialogs."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.accounts import AccountManager
from src.database import BrowserDatabase
from src.security import PrivacyManager


def ensure_history_unlocked(db: BrowserDatabase, parent=None) -> bool:
    """Prompt for privacy passcode if history is locked. Returns True if unlocked."""
    if not db.privacy.is_enabled or db.privacy.is_unlocked:
        return True

    passcode, ok = QInputDialog.getText(
        parent,
        "Privacy Lock — Unlock History",
        "Enter your privacy passcode to view encrypted browsing history:",
        QLineEdit.EchoMode.Password,
    )
    if not ok:
        return False

    if db.privacy.verify_and_unlock(passcode):
        return True

    QMessageBox.warning(parent, "Access Denied", "Incorrect privacy passcode.")
    return False


class HistoryDialog(QDialog):
    """Searchable popup dialog for viewing, opening, locking, and deleting browsing history."""

    open_url_requested = pyqtSignal(str)

    def __init__(self, db: BrowserDatabase, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Browsing History")
        self.resize(660, 480)
        self._build_ui()
        self.refresh_list()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header_row = QHBoxLayout()
        header = QLabel("Browsing History")
        header.setStyleSheet("font-size: 16px; font-weight: 600;")
        header_row.addWidget(header)
        header_row.addStretch()

        if self.db.privacy.is_enabled:
            enc_badge = QLabel("AES Encrypted")
            enc_badge.setStyleSheet("color: #3E756E; font-size: 12px; font-weight: 600;")
            header_row.addWidget(enc_badge)
        layout.addLayout(header_row)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText("Search history by title or URL...")
        self.search_input.textChanged.connect(self.refresh_list)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self.list_widget)

        btn_row = QHBoxLayout()
        self.open_btn = QPushButton("Open in New Tab")
        self.open_btn.setObjectName("PrimaryBtn")
        self.open_btn.clicked.connect(self._open_selected)

        self.delete_btn = QPushButton("Delete Entry")
        self.delete_btn.clicked.connect(self._delete_selected)

        self.clear_btn = QPushButton("Clear All")
        self.clear_btn.setObjectName("DangerBtn")
        self.clear_btn.clicked.connect(self._clear_all)

        btn_row.addWidget(self.open_btn)
        btn_row.addWidget(self.delete_btn)
        btn_row.addStretch()

        if self.db.privacy.is_enabled:
            self.lock_btn = QPushButton("Lock History")
            self.lock_btn.clicked.connect(self._lock_and_close)
            btn_row.addWidget(self.lock_btn)

        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.accept)

        btn_row.addWidget(self.clear_btn)
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row)

    def refresh_list(self) -> None:
        self.list_widget.clear()
        try:
            entries = self.db.get_history(query=self.search_input.text(), limit=300)
        except PermissionError:
            locked_item = QListWidgetItem("History is locked.")
            locked_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_widget.addItem(locked_item)
            return

        if not entries:
            empty_item = QListWidgetItem("No matching history entries.")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_widget.addItem(empty_item)
            return

        for entry in entries:
            title = entry["title"] or entry["url"]
            if len(title) > 65:
                title = title[:62] + "..."
            text = f"{title}\n{entry['url']}  •  {entry['visited_at']}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.list_widget.addItem(item)

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and data.get("url"):
            self.open_url_requested.emit(data["url"])
            self.accept()

    def _open_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item:
            self._on_item_double_clicked(item)

    def _delete_selected(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and "id" in data:
            self.db.delete_history_item(int(data["id"]))
            self.refresh_list()

    def _clear_all(self) -> None:
        reply = QMessageBox.question(
            self,
            "Clear Browsing History",
            "Are you sure you want to delete all browsing history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.clear_history()
            self.refresh_list()

    def _lock_and_close(self) -> None:
        self.db.privacy.lock()
        self.accept()


class BookmarksDialog(QDialog):
    """Searchable popup dialog for viewing, opening, and deleting bookmarks."""

    open_url_requested = pyqtSignal(str)
    bookmarks_changed = pyqtSignal()

    def __init__(self, db: BrowserDatabase, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Bookmarks")
        self.resize(640, 460)
        self._build_ui()
        self.refresh_list()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QLabel("Saved Bookmarks")
        header.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(header)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText("Search bookmarks by title or URL...")
        self.search_input.textChanged.connect(self.refresh_list)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self.list_widget)

        btn_row = QHBoxLayout()
        self.open_btn = QPushButton("Open in New Tab")
        self.open_btn.setObjectName("PrimaryBtn")
        self.open_btn.clicked.connect(self._open_selected)

        self.delete_btn = QPushButton("Remove Bookmark")
        self.delete_btn.setObjectName("DangerBtn")
        self.delete_btn.clicked.connect(self._delete_selected)

        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.accept)

        btn_row.addWidget(self.open_btn)
        btn_row.addWidget(self.delete_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row)

    def refresh_list(self) -> None:
        query = self.search_input.text()
        entries = self.db.get_bookmarks(query=query, limit=300)
        self.list_widget.clear()

        if not entries:
            empty_item = QListWidgetItem("No matching bookmarks saved yet.")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_widget.addItem(empty_item)
            return

        for entry in entries:
            title = entry["title"] or entry["url"]
            if len(title) > 65:
                title = title[:62] + "..."
            text = f"★ {title}\n{entry['url']}  •  Saved {entry['created_at']}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.list_widget.addItem(item)

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and data.get("url"):
            self.open_url_requested.emit(data["url"])
            self.accept()

    def _open_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item:
            self._on_item_double_clicked(item)

    def _delete_selected(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and "id" in data:
            self.db.delete_bookmark_by_id(int(data["id"]))
            self.refresh_list()
            self.bookmarks_changed.emit()


class SecurityDialog(QDialog):
    """Privacy & Security settings dialog for passcode encryption and data wiping."""

    def __init__(
        self,
        db: BrowserDatabase,
        clear_all_data_callback: Callable[[], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.clear_all_data_callback = clear_all_data_callback
        self.setWindowTitle("Privacy & Security")
        self.resize(540, 430)
        self._build_ui()
        self._refresh_status()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        title = QLabel("Privacy & Security")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        # Active protections overview
        info_group = QGroupBox("Active Protections")
        info_layout = QVBoxLayout(info_group)
        protections = QLabel(
            "• Owner-only filesystem permissions (0700 dirs / 0600 DB & profile)\n"
            "• URL credential & token redaction before history/AI logging\n"
            "• Clipboard hijack, mixed-content & dangerous scheme blocking\n"
            "• SSRF guard on MCP URL fetches & confirmation gate for AI navigation\n"
            "• Strictly local Ollama endpoint (localhost:11434)"
        )
        protections.setStyleSheet("color: #5D574E; font-size: 12px; line-height: 1.5;")
        info_layout.addWidget(protections)
        layout.addWidget(info_group)

        # Passcode & History Encryption group
        lock_group = QGroupBox("History Encryption & Passcode Lock")
        lock_layout = QVBoxLayout(lock_group)

        self.lock_status_label = QLabel("")
        lock_layout.addWidget(self.lock_status_label)

        form = QFormLayout()
        self.passcode_input = QLineEdit()
        self.passcode_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.passcode_input.setPlaceholderText("Minimum 4 characters")
        self.confirm_input = QLineEdit()
        self.confirm_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_input.setPlaceholderText("Confirm passcode")
        form.addRow("New Passcode:", self.passcode_input)
        form.addRow("Confirm:", self.confirm_input)
