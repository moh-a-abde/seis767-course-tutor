"""A live tool: ask Canvas for assignment due dates at chat time.

The index is a snapshot. A due date can change after the crawl, so a question
about a deadline goes back to Canvas through the same MCP server.
"""

from __future__ import annotations

import asyncio
import re

from tutor.config import COURSE_ID
from tutor.fences import unfence
from tutor.mcp_client import CanvasClient

_DUE_WORDS = re.compile(
    r"\b(due|deadline|when is|when are|what date|lock date|closes)\b",
    re.IGNORECASE,
)


def looks_like_deadline(question: str) -> bool:
    return _DUE_WORDS.search(question) is not None


async def _fetch() -> str:
    async with CanvasClient() as client:
        raw = await client.call(
            "list_assignments",
            {"course_identifier": COURSE_ID, "raw_dates": True},
        )
    return unfence(raw)


def lookup_deadlines() -> str:
    """Return the assignment list Canvas has right now. Empty string on failure."""
    try:
        return asyncio.run(_fetch())
    except Exception as exc:
        return f"(live deadline lookup failed: {exc.__class__.__name__})"
