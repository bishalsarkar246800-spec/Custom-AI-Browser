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
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def _dispatch_ui_callable(self, fn: Callable[[], None]) -> None:
        self.ui_action_requested.emit(fn)

    def _confirm_external_action(self, tool_name: str, target_url: str) -> bool:
        """Ask the user on the GUI thread before an AI tool call navigates or fetches."""
        event = threading.Event()
        holder: dict[str, Any] = {"event": event, "approved": False}
        self.confirm_action_requested.emit(tool_name, target_url, holder)
        event.wait(timeout=30.0)
        return bool(holder.get("approved", False))

    def run(self) -> None:
        if not is_local_ollama_url(self.base_url):
            self.error_occurred.emit("Security policy blocked non-local Ollama endpoint.")
            return
        tools = self.mcp_client.get_ollama_tool_schemas() if self.enable_mcp_tools else []
        try:
            self._chat_loop(tools)
        except Exception as exc:
            if not self._cancelled:
                self.error_occurred.emit(str(exc))

    def _chat_loop(self, tools: list[dict[str, Any]]) -> None:
        max_tool_rounds = 4
        use_tools = bool(tools)

        for _round in range(max_tool_rounds):
            if self._cancelled:
                return

            payload: dict[str, Any] = {
                "model": self.model,
                "messages": self.messages,
                "stream": True,
            }
            if use_tools:
                payload["tools"] = tools

            full_content: list[str] = []
            collected_tool_calls: list[dict[str, Any]] = []

            try:
                with httpx.Client(timeout=httpx.Timeout(120.0, connect=5.0)) as client:
                    with client.stream(
                        "POST", f"{self.base_url}/api/chat", json=payload
                    ) as resp:
                        if resp.status_code == 400 and use_tools:
                            # Model doesn't support native tool calling; fall back cleanly
                            use_tools = False
                            self.status_note.emit(
                                "Model does not support native tools; continuing in standard chat mode."
                            )
                            continue
                        resp.raise_for_status()

                        for line in resp.iter_lines():
                            if self._cancelled:
                                return
                            if not line:
                                continue
                            chunk = json.loads(line)
                            msg = chunk.get("message") or {}

                            token = msg.get("content") or ""
                            if token:
                                full_content.append(token)
                                self.token_received.emit(token)

                            t_calls = msg.get("tool_calls")
                            if t_calls:
                                collected_tool_calls.extend(t_calls)

                            if chunk.get("done"):
                                break
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 400 and use_tools:
                    use_tools = False
                    continue
                raise

            assistant_text = "".join(full_content)

            if collected_tool_calls:
                self.messages.append(
                    {
                        "role": "assistant",
                        "content": assistant_text,
                        "tool_calls": collected_tool_calls,
                    }
                )
                for call in collected_tool_calls:
                    fn_info = call.get("function") or {}
                    tool_name = fn_info.get("name", "")
                    raw_args = fn_info.get("arguments", {})
                    if isinstance(raw_args, str):
                        try:
                            parsed_args = json.loads(raw_args)
                        except Exception:
                            parsed_args = {}
                    else:
                        parsed_args = raw_args if isinstance(raw_args, dict) else {}

                    self.status_note.emit(f"Running MCP tool: {tool_name}...")
                    result = self.mcp_client.execute_tool(
                        name=tool_name,
                        arguments=parsed_args,
                        live_page_context=self.live_page_context,
                        ui_dispatch=self._dispatch_ui_callable,
                        confirm_callback=self._confirm_external_action,
                    )
                    self.messages.append(
                        {
                            "role": "tool",
                            "content": result,
                        }
                    )
                continue

            self.reply_completed.emit(assistant_text)
            return

        self.reply_completed.emit("".join(full_content) if "full_content" in locals() else "")


class AISidebar(QWidget):
    """Right-hand dockable Local AI & MCP Assistant widget."""

    def __init__(
        self,
        base_dir: Path,
        db: BrowserDatabase,
        get_active_page_callback: Callable[[Callable[[dict], None]], None],
        open_tab_callback: Callable[[str], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AiSidebarContainer")
        self.base_dir = Path(base_dir)
        self.db = db
        self.get_active_page_callback = get_active_page_callback
        self.open_tab_callback = open_tab_callback

        self.mcp_client = BrowserMCPClient(
            base_dir=self.base_dir,
            db=self.db,
            open_tab_callback=self.open_tab_callback,
        )

        self.ollama_online = False
        self.attached_page: dict[str, str] | None = None
        self.chat_history: list[dict[str, Any]] = []
        self._models_worker: OllamaModelsWorker | None = None
        self._chat_worker: OllamaChatWorker | None = None
        self._streaming_assistant_started = False

        self._build_ui()
        self.refresh_ollama_status()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Status row
        status_row = QHBoxLayout()
        self.status_label = QLabel("● Checking Ollama...")
        self.status_label.setObjectName("OllamaStatusLabel")
        self.refresh_btn = QPushButton("↻")
        self.refresh_btn.setFixedWidth(34)
        self.refresh_btn.setToolTip("Refresh Ollama connection & models")
        self.refresh_btn.clicked.connect(self.refresh_ollama_status)
        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.refresh_btn)
        layout.addLayout(status_row)

        # Model selector + MCP toggle
        model_row = QHBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.setToolTip("Select a local Ollama model")
        model_row.addWidget(self.model_combo, 1)

        self.mcp_checkbox = QCheckBox("MCP Tools")
        self.mcp_checkbox.setChecked(True)
        self.mcp_checkbox.setToolTip(
            "Allow the AI to invoke local MCP browser tools (read page, search bookmarks, open tabs)"
        )
        model_row.addWidget(self.mcp_checkbox)
        layout.addLayout(model_row)

        # Page context action buttons
        ctx_btn_row = QHBoxLayout()
        self.read_page_btn = QPushButton("Read Current Page")
        self.read_page_btn.setObjectName("ContextPageBtn")
        self.read_page_btn.clicked.connect(lambda: self.attach_current_page(auto_summarize=False))

        self.summarize_btn = QPushButton("Summarize Tab")
        self.summarize_btn.setObjectName("ContextPageBtn")
