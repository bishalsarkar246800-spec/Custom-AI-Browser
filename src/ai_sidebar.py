"""Collapsible Local AI Sidebar powered by Ollama and MCP tools."""

from __future__ import annotations

import html
import json
import threading
from pathlib import Path
from typing import Any, Callable

import httpx
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QKeyEvent, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from src.database import BrowserDatabase
from src.mcp_client import BrowserMCPClient
from src.security import is_local_ollama_url, is_safe_http_url, sanitize_url

OLLAMA_BASE_URL = "http://localhost:11434"


class ChatInputBox(QPlainTextEdit):
    """Prompt input where Enter submits and Shift+Enter inserts a newline."""

    submit_requested = pyqtSignal()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if (
            event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        ):
            event.accept()
            self.submit_requested.emit()
            return
        super().keyPressEvent(event)


class OllamaModelsWorker(QThread):
    """Background worker to probe local Ollama health and fetch installed models."""

    models_loaded = pyqtSignal(bool, list, str)

    def __init__(self, base_url: str = OLLAMA_BASE_URL, parent=None) -> None:
        super().__init__(parent)
        self.base_url = base_url.rstrip("/")

    def run(self) -> None:
        if not is_local_ollama_url(self.base_url):
            self.models_loaded.emit(False, [], "Blocked non-local Ollama endpoint.")
            return
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            self.models_loaded.emit(True, models, "")
        except Exception as exc:
            self.models_loaded.emit(False, [], str(exc))


class OllamaChatWorker(QThread):
    """Background worker streaming chat completions and executing MCP tool calls."""

    token_received = pyqtSignal(str)
    status_note = pyqtSignal(str)
    ui_action_requested = pyqtSignal(object)
    confirm_action_requested = pyqtSignal(str, str, object)
    reply_completed = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(
        self,
        model: str,
        messages: list[dict[str, Any]],
        mcp_client: BrowserMCPClient,
        enable_mcp_tools: bool = True,
        live_page_context: dict[str, str] | None = None,
        base_url: str = OLLAMA_BASE_URL,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.model = model
        self.messages = list(messages)
        self.mcp_client = mcp_client
        self.enable_mcp_tools = enable_mcp_tools
        self.live_page_context = live_page_context
        self.base_url = base_url.rstrip("/")
