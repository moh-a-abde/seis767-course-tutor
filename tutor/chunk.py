"""Two ways to cut passages into chunks.

Strategy A keeps one chunk per slide or page (already collapsed by parse.py).
A page that is still very long is split, so one assignment description does
not become a single 10,000-word vector.

Strategy B ignores the page breaks and cuts each document into fixed windows
of about 300 tokens with about 50 tokens of overlap.
"""

from __future__ import annotations

import re

from tutor.config import WINDOW_OVERLAP, WINDOW_WORDS

_WORDS = re.compile(r"\S+")
# A page longer than this is no longer "one slide".
_MAX_PAGE_WORDS = 450


def _words(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _WORDS.finditer(text)]


def _window(text: str, spans: list[tuple[int, int]], start: int, size: int) -> str:
    end = min(start + size, len(spans))
    return text[spans[start][0] : spans[end - 1][1]].strip()


def windows(text: str, size: int = WINDOW_WORDS, overlap: int = WINDOW_OVERLAP) -> list[str]:
    spans = _words(text)
    if not spans:
        return []
    if len(spans) <= size:
        return [text.strip()]
    step = max(1, size - overlap)
    pieces = []
    start = 0
    while start < len(spans):
        pieces.append(_window(text, spans, start, size))
        if start + size >= len(spans):
            break
        start += step
    return [p for p in pieces if p]


def _locator(passage: dict) -> str:
    return passage["locator"]


def strategy_a(passages: list[dict]) -> list[dict]:
    chunks = []
    for passage in passages:
        parts = windows(passage["text"], size=_MAX_PAGE_WORDS, overlap=30)
        if len(parts) == 1:
            chunks.append({**passage, "text": parts[0]})
            continue
        for index, part in enumerate(parts, start=1):
            chunks.append(
                {
                    **passage,
                    "text": part,
                    "locator": f"{_locator(passage)} part {index}",
                }
            )
    return chunks


def strategy_b(passages: list[dict]) -> list[dict]:
    """Window across the pages of one document. passages must share a doc."""
    if not passages:
        return []
    # Stitch pages with a marker so a window can name the pages it covers.
    segments = []
    cursor = 0
    stitched_parts = []
    for passage in passages:
        piece = passage["text"].strip()
        if not piece:
            continue
        if stitched_parts:
            stitched_parts.append("\n\n")
            cursor += 2
        start = cursor
        stitched_parts.append(piece)
        cursor += len(piece)
        segments.append((start, cursor, passage))
    stitched = "".join(stitched_parts)
    spans = _words(stitched)
    if not spans:
        return []
    step = max(1, WINDOW_WORDS - WINDOW_OVERLAP)
    chunks = []
    start_word = 0
    while start_word < len(spans):
        end_word = min(start_word + WINDOW_WORDS, len(spans))
        char_start = spans[start_word][0]
        char_end = spans[end_word - 1][1]
        covered = [p for s, e, p in segments if e > char_start and s < char_end]
        if covered:
            page_start = covered[0]["page_start"]
            page_end = covered[-1]["page_end"]
            if covered[0]["kind"] == "pdf":
                locator = f"p. {page_start}" if page_start == page_end else f"pp. {page_start}-{page_end}"
            else:
                locator = covered[0]["locator"]
                if len(covered) > 1:
                    locator = f"{locator} to {covered[-1]['locator']}"
            chunks.append(
                {
                    **covered[0],
                    "text": stitched[char_start:char_end].strip(),
                    "page_start": page_start,
                    "page_end": page_end,
                    "locator": locator,
                }
            )
        if end_word >= len(spans):
            break
        start_word += step
    return chunks


def chunk_document(passages: list[dict], strategy: str) -> list[dict]:
    if strategy.upper() == "B":
        return strategy_b(passages)
    return strategy_a(passages)
