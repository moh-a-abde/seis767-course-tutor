"""Talk to canvas-mcp-server over stdio.

Ingestion and the live deadline lookup both go through here, so the tutor is
an MCP client and canvas-mcp is the server. The same server is the one from
the MCP assignment; this project installs it from PyPI.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tutor.config import CANVAS_API_TOKEN, CANVAS_API_URL, ROOT


def server_command() -> str:
    """The canvas-mcp-server that belongs to this project's environment."""
    beside = Path(sys.executable).parent / "canvas-mcp-server"
    if beside.exists():
        return str(beside)
    found = shutil.which("canvas-mcp-server")
    if found:
        return found
    raise SystemExit(
        "canvas-mcp-server is not installed. Run `uv sync` in the Final Project directory."
    )


def server_params() -> StdioServerParameters:
    env = os.environ.copy()
    env["CANVAS_API_URL"] = CANVAS_API_URL
    env["CANVAS_API_TOKEN"] = CANVAS_API_TOKEN
    # The stdio server hides every tool that writes, including the one that
    # saves a course file onto this machine. Allow that one. No Canvas write
    # (assignments, pages, grades, messages) is allowlisted.
    env["ALLOWED_WRITE_TOOLS"] = "download_course_file"
    # The server also calls load_dotenv() on its cwd. Point it at our .env.
    return StdioServerParameters(
        command=server_command(),
        args=[],
        env=env,
        cwd=str(ROOT),
    )


class CanvasClient:
    """One server process, many tool calls."""

    def __init__(self) -> None:
        self._stdio = None
        self.session: ClientSession | None = None

    async def __aenter__(self) -> "CanvasClient":
        self._stdio = stdio_client(server_params())
        read, write = await self._stdio.__aenter__()
        self.session = ClientSession(read, write)
        await self.session.__aenter__()
        await self.session.initialize()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.session is not None:
            await self.session.__aexit__(exc_type, exc, tb)
        if self._stdio is not None:
            await self._stdio.__aexit__(exc_type, exc, tb)

    async def call(self, name: str, arguments: dict, timeout: float = 180) -> str:
        assert self.session is not None
        result = await self.session.call_tool(
            name, arguments, read_timeout_seconds=timeout
        )
        parts: list[str] = []
        for block in result.content:
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
        text = "\n".join(parts).strip()
        if getattr(result, "isError", False) or text.startswith("Error"):
            raise RuntimeError(f"{name} failed: {text[:500]}")
        return text
