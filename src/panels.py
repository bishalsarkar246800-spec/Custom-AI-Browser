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
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.accounts import AccountManager
from src.database import BrowserDatabase
from src.productivity import NotesStore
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
        lock_layout.addLayout(form)

        self.startup_lock_cb = QCheckBox("Require passcode on browser startup")
        self.startup_lock_cb.setChecked(self.db.privacy.lock_on_startup)
        self.startup_lock_cb.toggled.connect(self._on_startup_lock_toggled)
        lock_layout.addWidget(self.startup_lock_cb)

        lock_btn_row = QHBoxLayout()
        self.set_pass_btn = QPushButton("Enable / Update Passcode")
        self.set_pass_btn.setObjectName("PrimaryBtn")
        self.set_pass_btn.clicked.connect(self._set_passcode)

        self.lock_now_btn = QPushButton("Lock History Now")
        self.lock_now_btn.clicked.connect(self._lock_now)

        self.disable_pass_btn = QPushButton("Disable Passcode")
        self.disable_pass_btn.setObjectName("DangerBtn")
        self.disable_pass_btn.clicked.connect(self._disable_passcode)

        lock_btn_row.addWidget(self.set_pass_btn)
        lock_btn_row.addWidget(self.lock_now_btn)
        lock_btn_row.addWidget(self.disable_pass_btn)
        lock_layout.addLayout(lock_btn_row)
        layout.addWidget(lock_group)

        # Panic wipe + close
        bottom_row = QHBoxLayout()
        self.wipe_btn = QPushButton("Clear All Browsing Data (History, Cookies, Cache)")
        self.wipe_btn.setObjectName("DangerBtn")
        self.wipe_btn.clicked.connect(self._wipe_all)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)

        bottom_row.addWidget(self.wipe_btn)
        bottom_row.addStretch()
        bottom_row.addWidget(close_btn)
        layout.addLayout(bottom_row)

    def _refresh_status(self) -> None:
        enabled = self.db.privacy.is_enabled
        unlocked = self.db.privacy.is_unlocked
        if not enabled:
            self.lock_status_label.setText(
                "Status: Passcode NOT set (set a passcode to AES-encrypt history in SQLite)."
            )
            self.lock_status_label.setStyleSheet("color: #9A6B20;")
        elif unlocked:
            self.lock_status_label.setText("Status: Passcode Enabled (AES Encrypted • Unlocked in session)")
            self.lock_status_label.setStyleSheet("color: #3E756E;")
        else:
            self.lock_status_label.setText("Status: Passcode Enabled (History Locked)")
            self.lock_status_label.setStyleSheet("color: #C9533B;")

        self.startup_lock_cb.setEnabled(enabled)
        self.lock_now_btn.setEnabled(enabled and unlocked)
        self.disable_pass_btn.setEnabled(enabled)

    def _on_startup_lock_toggled(self, checked: bool) -> None:
        self.db.privacy.set_lock_on_startup(checked)

    def _set_passcode(self) -> None:
        p1 = self.passcode_input.text()
        p2 = self.confirm_input.text()
        if len(p1) < 4:
            QMessageBox.warning(self, "Weak Passcode", "Passcode must be at least 4 characters.")
            return
        if p1 != p2:
            QMessageBox.warning(self, "Mismatch", "Passcodes do not match.")
            return

        if self.db.privacy.is_enabled and not self.db.privacy.is_unlocked:
            if not ensure_history_unlocked(self.db, self):
                return

        old_privacy = None
        if self.db.privacy.is_enabled:
            old_privacy = PrivacyManager(self.db.privacy.data_dir)
            # Copy active cipher reference for re-encryption
            old_privacy._fernet = self.db.privacy._fernet

        self.db.privacy.set_passcode(p1, lock_on_startup=self.startup_lock_cb.isChecked())
        if old_privacy is not None:
            self.db.reencrypt_history(old_privacy)
        else:
            self.db.migrate_history_encryption()

        self.passcode_input.clear()
        self.confirm_input.clear()
        self._refresh_status()
        QMessageBox.information(
            self,
            "History Encrypted",
            "Privacy passcode enabled. Browsing history is now AES-encrypted in SQLite.",
        )

    def _lock_now(self) -> None:
        self.db.privacy.lock()
        self._refresh_status()

    def _disable_passcode(self) -> None:
        if not ensure_history_unlocked(self.db, self):
            return
        reply = QMessageBox.question(
            self,
            "Disable Privacy Passcode",
            "Disabling the passcode will decrypt stored history in browser.db. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            active_copy = PrivacyManager(self.db.privacy.data_dir)
            active_copy._fernet = self.db.privacy._fernet
            self.db.decrypt_all_history_in_place(active_copy)
            self.db.privacy.disable_passcode()
            self._refresh_status()

    def _wipe_all(self) -> None:
        reply = QMessageBox.question(
            self,
            "Clear All Browsing Data",
            "This will permanently delete all history, cookies, HTTP cache, and active AI page context. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.clear_all_data_callback()
            QMessageBox.information(self, "Cleared", "All browsing data has been wiped.")


class AccountDialog(QDialog):
    """Chrome-style local profile Sign Up / Sign In / Sign Out dialog."""

    account_switched = pyqtSignal()

    def __init__(self, account_manager: AccountManager, parent=None) -> None:
        super().__init__(parent)
        self.account_manager = account_manager
        self.setWindowTitle("Browser Profile & Account")
        self.resize(440, 340)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        active = self.account_manager.get_active_user()
        if active is not None:
            header = QLabel(f"Signed in as {active['name']}")
            header.setStyleSheet("font-size: 16px; font-weight: 700;")
            layout.addWidget(header)

            info = QLabel(
                f"Email: {active['email']}\n"
                f"Profile ID: {active['id']}\n\n"
                "Your history, bookmarks, cookies, and saved logins are isolated "
                "inside your own private profile folder."
            )
            info.setWordWrap(True)
            info.setStyleSheet("color: #5D574E; font-size: 12px; line-height: 1.5;")
            layout.addWidget(info)

            layout.addStretch()
            btn_row = QHBoxLayout()
            sign_out_btn = QPushButton("Sign Out")
            sign_out_btn.setObjectName("DangerBtn")
            sign_out_btn.clicked.connect(self._sign_out)

            close_btn = QPushButton("Close")
            close_btn.clicked.connect(self.accept)

            btn_row.addWidget(sign_out_btn)
            btn_row.addStretch()
            btn_row.addWidget(close_btn)
            layout.addLayout(btn_row)
            return

        title = QLabel("Profile Sign In / Sign Up")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        sub = QLabel(
            "Sign in or create a local profile so your history, bookmarks, and "
            "cookies stay separated from other users on this device."
        )
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #5D574E; font-size: 12px;")
        layout.addWidget(sub)

        tabs = QTabWidget()

        # Sign In Tab
        in_widget = QWidget()
        in_layout = QVBoxLayout(in_widget)
        in_form = QFormLayout()
        self.in_email = QLineEdit()
        self.in_email.setPlaceholderText("you@example.com")
        self.in_pass = QLineEdit()
        self.in_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.in_pass.setPlaceholderText("Password")
        in_form.addRow("Email:", self.in_email)
        in_form.addRow("Password:", self.in_pass)
        in_layout.addLayout(in_form)
        in_btn = QPushButton("Sign In")
        in_btn.setObjectName("PrimaryBtn")
        in_btn.clicked.connect(self._sign_in)
        in_layout.addWidget(in_btn)
        tabs.addTab(in_widget, "Sign In")

        # Sign Up Tab
        up_widget = QWidget()
        up_layout = QVBoxLayout(up_widget)
        up_form = QFormLayout()
        self.up_name = QLineEdit()
        self.up_name.setPlaceholderText("Full Name")
        self.up_email = QLineEdit()
        self.up_email.setPlaceholderText("you@example.com")
        self.up_pass = QLineEdit()
        self.up_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.up_pass.setPlaceholderText("Minimum 6 characters")
        up_form.addRow("Name:", self.up_name)
        up_form.addRow("Email:", self.up_email)
        up_form.addRow("Password:", self.up_pass)
        up_layout.addLayout(up_form)
        up_btn = QPushButton("Create Account")
        up_btn.setObjectName("PrimaryBtn")
        up_btn.clicked.connect(self._sign_up)
        up_layout.addWidget(up_btn)
        tabs.addTab(up_widget, "Sign Up")

        layout.addWidget(tabs)

    def _sign_in(self) -> None:
        try:
            self.account_manager.sign_in(self.in_email.text(), self.in_pass.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Sign In Failed", str(exc))
            return
        self.account_switched.emit()
        self.accept()

    def _sign_up(self) -> None:
        try:
            self.account_manager.sign_up(
                self.up_name.text(), self.up_email.text(), self.up_pass.text()
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Sign Up Failed", str(exc))
            return
        self.account_switched.emit()
        self.accept()

    def _sign_out(self) -> None:
        self.account_manager.sign_out()
        self.account_switched.emit()
        self.accept()


class DownloadsDialog(QDialog):
    """Chrome-style Downloads manager dialog (Cmd/Ctrl+J)."""

    def __init__(self, downloads: list[dict[str, Any]], parent=None) -> None:
        super().__init__(parent)
        self.downloads = downloads
        self.setWindowTitle("Downloads")
        self.resize(580, 400)
        self._build_ui()
        self._populate()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QLabel("Downloads")
        header.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(header)

        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget)

        btn_row = QHBoxLayout()
        open_btn = QPushButton("Open File")
        open_btn.setObjectName("PrimaryBtn")
        open_btn.clicked.connect(self._open_selected)

        folder_btn = QPushButton("Show in Folder")
        folder_btn.clicked.connect(self._show_in_folder)

        clear_btn = QPushButton("Clear List")
        clear_btn.clicked.connect(self._clear_list)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)

        btn_row.addWidget(open_btn)
        btn_row.addWidget(folder_btn)
        btn_row.addStretch()
        btn_row.addWidget(clear_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _populate(self) -> None:
        self.list_widget.clear()
        if not self.downloads:
            item = QListWidgetItem("No downloads in this session.")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_widget.addItem(item)
            return

        for entry in reversed(self.downloads):
            text = f"{entry['filename']}  —  {entry['status']}\n{entry['path']}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.list_widget.addItem(item)

    def _open_selected(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and Path(data["path"]).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(data["path"]))

    def _show_in_folder(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            parent_dir = Path(data["path"]).parent
            if parent_dir.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(parent_dir)))

    def _clear_list(self) -> None:
        self.downloads.clear()
        self._populate()


class CommandPalette(QDialog):
    """Vivaldi / Arc-inspired keyboard Command Palette (Cmd/Ctrl+K or Cmd/Ctrl+Shift+P)."""

    def __init__(self, entries: list[tuple[str, Callable[[], None]]], parent=None) -> None:
        super().__init__(parent)
        self.entries = entries
        self.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("CommandPaletteDialog")
        self.resize(520, 320)
        self._build_ui()
        self._filter("")

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText("Type a command, tab title, or bookmark...")
        self.search_input.textChanged.connect(self._filter)
        self.search_input.installEventFilter(self)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.itemActivated.connect(self._run_item)
        self.list_widget.itemClicked.connect(self._run_item)
        layout.addWidget(self.list_widget)
        self.search_input.setFocus()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.search_input and event.type() == event.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Escape:
                self.reject()
                return True
            if key == Qt.Key.Key_Down:
                row = min(self.list_widget.currentRow() + 1, self.list_widget.count() - 1)
                self.list_widget.setCurrentRow(row)
                return True
            if key == Qt.Key.Key_Up:
                row = max(self.list_widget.currentRow() - 1, 0)
                self.list_widget.setCurrentRow(row)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                item = self.list_widget.currentItem()
                if item:
                    self._run_item(item)
                return True
        return super().eventFilter(obj, event)

    def _filter(self, text: str) -> None:
        q = (text or "").strip().lower()
        self.list_widget.clear()
        for label, cb in self.entries:
            if not q or q in label.lower():
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, cb)
                self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _run_item(self, item: QListWidgetItem) -> None:
        cb = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        if callable(cb):
            cb()


class ScratchpadDialog(QDialog):
    """Quick local per-profile notes scratchpad (Cmd/Ctrl+Shift+E)."""

    def __init__(self, notes_store: NotesStore, parent=None) -> None:
        super().__init__(parent)
        self.notes_store = notes_store
        self.setWindowTitle("Quick Scratchpad")
        self.resize(480, 360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QLabel("Quick Notes (Saved locally to your profile)")
        header.setStyleSheet("font-size: 14px; font-weight: 700;")
        layout.addWidget(header)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("AiPromptInput")
        self.editor.setPlainText(self.notes_store.load())
        self.editor.setPlaceholderText("Jot down links, code snippets, or quick notes...")
        layout.addWidget(self.editor, 1)

        row = QHBoxLayout()
        save_btn = QPushButton("Save & Close")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save_and_close)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        row.addStretch()
        row.addWidget(cancel_btn)
        row.addWidget(save_btn)
        layout.addLayout(row)

    def _save_and_close(self) -> None:
        self.notes_store.save(self.editor.toPlainText())
        self.accept()
