"""Local MCP Client & Browser Tool Bridge with security controls.

Connects the Local AI Sidebar to `mcp_servers/browser_mcp_server.py` using the
official `mcp` stdio client SDK while enforcing:
- URL scheme & SSRF validation
- Privacy passcode enforcement on history access
- Explicit user confirmation gate for AI-initiated external navigation/fetches
- Automatic cleanup of temporary context files on exit
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Callable

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.database import BrowserDatabase
from src.security import (
    enforce_private_permissions,
    is_safe_http_url,
    sanitize_url,
    validate_public_fetch_url,
)


class BrowserMCPClient:
    """Bridges Ollama tool-calling and the local MCP server tools."""

    def __init__(
        self,
        base_dir: Path,
        db: BrowserDatabase,
        open_tab_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.db = db
        self.open_tab_callback = open_tab_callback
        self.server_script = self.base_dir / "mcp_servers" / "browser_mcp_server.py"
        self.active_tab_state_path = self.base_dir / "data" / ".active_tab_context.json"
        self.action_queue_path = self.base_dir / "data" / ".mcp_action_queue.json"
        self._cached_tools: list[dict[str, Any]] | None = None

    def update_active_tab_snapshot(self, title: str, url: str, text: str) -> None:
        """Persist a sanitized active-tab snapshot with owner-only 0600 permissions."""
        self.active_tab_state_path.parent.mkdir(parents=True, exist_ok=True)
        enforce_private_permissions(self.active_tab_state_path.parent, is_dir=True)
        payload = {
            "title": title,
            "url": sanitize_url(url),
            "text": text,
        }
        self.active_tab_state_path.write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        enforce_private_permissions(self.active_tab_state_path, is_dir=False)

    def cleanup_sensitive_files(self) -> None:
        """Delete temporary active-tab context and queued action files on shutdown/wipe."""
        for path in (self.active_tab_state_path, self.action_queue_path):
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass

    def get_ollama_tool_schemas(self) -> list[dict[str, Any]]:
        """Return MCP tools formatted for Ollama `/api/chat` tool-calling."""
        if self._cached_tools is not None:
            return self._cached_tools

        try:
            tools = asyncio.run(self._fetch_tools_from_mcp_server())
            if tools:
                self._cached_tools = tools
                return tools
        except Exception:
            pass

        self._cached_tools = self._default_tool_schemas()
        return self._cached_tools

    async def _fetch_tools_from_mcp_server(self) -> list[dict[str, Any]]:
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(self.server_script)],
            cwd=str(self.base_dir),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.list_tools()
                ollama_tools = []
                for tool in result.tools:
                    ollama_tools.append(
                        {
                            "type": "function",
                            "function": {
                                "name": tool.name,
                                "description": tool.description or "",
                                "parameters": tool.inputSchema
                                or {"type": "object", "properties": {}},
                            },
                        }
                    )
                return ollama_tools

    async def _call_mcp_server_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> str:
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(self.server_script)],
            cwd=str(self.base_dir),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments=arguments)
                parts: list[str] = []
                for block in result.content:
                    text = getattr(block, "text", None)
                    if text is not None:
                        parts.append(text)
                    else:
                        parts.append(str(block))
                if parts:
                    return "\n".join(parts)
                structured = getattr(result, "structured_content", None)
                if structured is None:
                    structured = getattr(result, "structuredContent", None)
                if structured is not None:
                    payload = (
                        structured["result"]
                        if isinstance(structured, dict) and "result" in structured
                        else structured
                    )
                    return json.dumps(payload, ensure_ascii=False)
                return "[]"

    def execute_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        live_page_context: dict[str, str] | None = None,
        ui_dispatch: Callable[[Callable[[], None]], None] | None = None,
        confirm_callback: Callable[[str, str], bool] | None = None,
    ) -> str:
        """Execute a named MCP tool safely with validation and confirmation checks."""
