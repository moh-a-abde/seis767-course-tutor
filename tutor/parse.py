"""Turn cached files into passage records.

PDFs become one record per page. Slide decks repeat a slide once per animation
build, so a page whose text is contained in the next page is dropped and the
surviving record keeps the page range.
"""

from __future__ import annotations

import json
import re
import zipfile
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf as fitz
import nbformat

from tutor.config import CACHE_DIR, MANIFEST_PATH

_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip().lower()


def _same_build(previous: str, current: str) -> bool:
    """True when two consecutive pages are the same slide at two build steps."""
    a, b = _norm(previous), _norm(current)
    if len(a) < 40 or len(b) < 40:
        return False
    if a in b or b in a:
        return True
    sample = 1200
    return SequenceMatcher(None, a[:sample], b[:sample]).ratio() >= 0.92


def collapse_builds(pages: list[dict]) -> list[dict]:
    """pages: {page, text}. Returns {page_start, page_end, text}."""
    kept: list[dict] = []
    for page in pages:
        text = (page.get("text") or "").strip()
        if len(_norm(text)) < 25:
            continue
        if kept and _same_build(kept[-1]["text"], text):
            # Keep the longer build. Animation usually adds text, but not always.
            if len(_norm(text)) >= len(_norm(kept[-1]["text"])):
                kept[-1]["text"] = text
            kept[-1]["page_end"] = page["page"]
            continue
        kept.append({"page_start": page["page"], "page_end": page["page"], "text": text})
    return kept


def pdf_records(path: Path) -> list[dict]:
    doc = fitz.open(path)
    pages = []
    for number, page in enumerate(doc, start=1):
        pages.append({"page": number, "text": page.get_text("text")})
    doc.close()
    records = []
    for item in collapse_builds(pages):
        start, end = item["page_start"], item["page_end"]
        locator = f"p. {start}" if start == end else f"pp. {start}-{end}"
        records.append({**item, "locator": locator, "kind": "pdf"})
    return records


def notebook_records(path: Path) -> list[dict]:
    nb = nbformat.read(path, as_version=4)
    records = []
    for index, cell in enumerate(nb.cells, start=1):
        source = cell.source if isinstance(cell.source, str) else "".join(cell.source)
        source = source.strip()
        if cell.cell_type == "markdown":
            text = source
        elif cell.cell_type == "code" and 0 < len(source) <= 800:
            text = "Code:\n" + source
        else:
            continue
        if len(_norm(text)) < 25:
            continue
        records.append(
            {
                "page_start": index,
                "page_end": index,
                "text": text,
                "locator": f"cell {index}",
                "kind": "notebook",
            }
        )
    return records


def _xml_text(blob: bytes) -> str:
    # Office XML. Tags out, text nodes kept. Good enough for a paragraph.
    text = re.sub(r"<[^>]+>", " ", blob.decode("utf-8", errors="ignore"))
    return _WS.sub(" ", text).strip()


def docx_records(path: Path) -> list[dict]:
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    text = _xml_text(xml)
    if len(text) < 25:
        return []
    return [{"page_start": 1, "page_end": 1, "text": text, "locator": "document", "kind": "docx"}]


def pptx_records(path: Path) -> list[dict]:
    records = []
    with zipfile.ZipFile(path) as zf:
        slides = sorted(
            name for name in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        )
        for index, name in enumerate(slides, start=1):
            text = _xml_text(zf.read(name))
            if len(text) < 25:
                continue
            records.append(
                {
                    "page_start": index,
                    "page_end": index,
                    "text": text,
                    "locator": f"slide {index}",
                    "kind": "pptx",
                }
            )
    return records


def text_records(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if len(_norm(text)) < 25:
        return []
    return [{"page_start": 1, "page_end": 1, "text": text, "locator": "section", "kind": "text"}]


_PARSERS = {
    ".pdf": pdf_records,
    ".ipynb": notebook_records,
    ".docx": docx_records,
    ".pptx": pptx_records,
    ".md": text_records,
    ".txt": text_records,
}


def load_manifest() -> list[dict]:
    if not MANIFEST_PATH.exists():
        raise SystemExit("No cache yet. Run `uv run tutor ingest` first.")
    return [
        json.loads(line)
        for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def passages_for(row: dict) -> list[dict]:
    """Records for one manifest row, with doc, module, and url filled in."""
    raw = Path(row["path"])
    path = raw if raw.is_absolute() else CACHE_DIR / raw
    if not path.exists():
        return []
    parser = _PARSERS.get(path.suffix.lower(), text_records)
    try:
        records = parser(path)
    except Exception as exc:
        print(f"  could not parse {row['title']}: {exc}")
        return []
    passages = []
    for record in records:
        passages.append(
            {
                **record,
                "doc": row["title"],
                "module": row.get("module") or "",
                "url": row.get("url") or "",
                "source_type": row.get("type") or "",
            }
        )
    return passages
