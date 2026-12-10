"""Crawl one Canvas course through the canvas-mcp server and cache it.

Nothing here reads local lecture folders. A person with a Canvas token and a
course id gets the same kind of cache: module files, pages, assignment
descriptions, discussion prompts, announcements, and the syllabus.

Quiz questions are not fetched. The student tools do not return them, and a
tutor that stores quiz questions would be the wrong tool during the semester.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
from pathlib import Path

from tutor.config import (
    CACHE_DIR,
    COVERAGE_PATH,
    COURSE_ID,
    FILES_DIR,
    KEEP_SUFFIXES,
    MANIFEST_PATH,
    TEXT_DIR,
    course_url,
    require_canvas,
)
from tutor.fences import unfence, unfence_value
from tutor.html_text import html_to_text
from tutor.mcp_client import CanvasClient

_PATH_LINE = re.compile(r"^  Path: (.+)$", re.MULTILINE)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_text(rel: str, text: str) -> str:
    path = TEXT_DIR / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return str(path.relative_to(CACHE_DIR))


def _row(**fields) -> dict:
    return fields


def _load_manifest() -> dict[str, dict]:
    rows: dict[str, dict] = {}
    if not MANIFEST_PATH.exists():
        return rows
    for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        rows[row["key"]] = row
    return rows


def _save_manifest(rows: dict[str, dict]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows.values(), key=lambda r: (r.get("module") or "", r.get("title") or ""))
    MANIFEST_PATH.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ordered),
        encoding="utf-8",
    )


def _cached_file(content_id: int) -> Path | None:
    folder = FILES_DIR / str(content_id)
    if not folder.is_dir():
        return None
    files = [p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")]
    return files[0] if files else None


async def _download_file(client: CanvasClient, content_id: int, refresh: bool) -> tuple[str, str]:
    """Return (path relative to the cache, sha256). Skip the download when the file is already there."""
    existing = _cached_file(content_id)
    if existing is not None and not refresh:
        data = existing.read_bytes()
        rel = str(existing.relative_to(CACHE_DIR))
        return rel, _sha256(data)

    folder = FILES_DIR / str(content_id)
    if folder.exists() and refresh:
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None
    raw = ""
    for attempt in range(3):
        try:
            raw = await client.call(
                "download_course_file",
                {
                    "course_identifier": COURSE_ID,
                    "file_id": content_id,
                    "save_directory": str(folder),
                },
            )
            break
        except RuntimeError as exc:
            last_error = exc
            # A failed download can leave an empty file, and the tool refuses to overwrite.
            for leftover in folder.glob("*"):
                if leftover.is_file() and leftover.stat().st_size == 0:
                    leftover.unlink()
            if attempt == 2:
                raise
            print(f"    retry {attempt + 1} for file {content_id}")
    if last_error and not raw:
        raise last_error
    match = _PATH_LINE.search(raw)
    if not match:
        raise RuntimeError(f"download_course_file gave no path: {raw[:300]}")
    path = Path(match.group(1).strip())
    rel = str(path.relative_to(CACHE_DIR)) if path.is_relative_to(CACHE_DIR) else str(path)
    return rel, _sha256(path.read_bytes())


def _suffix_ok(title: str) -> bool:
    return Path(title).suffix.lower() in KEEP_SUFFIXES


async def _assignment_text(client: CanvasClient, content_id: int) -> str:
    raw = await client.call(
        "get_assignment_details",
        {"course_identifier": COURSE_ID, "assignment_id": content_id},
    )
    text = unfence(raw)
    # The description is HTML. Convert the whole tool output, which is harmless
    # for the plain-text lines and necessary for the description.
    return html_to_text(text)


async def _page_text(client: CanvasClient, page_url: str) -> str:
    raw = await client.call(
        "get_page_content",
        {"course_identifier": COURSE_ID, "page_url_or_id": page_url},
    )
    return html_to_text(unfence(raw))


async def _topic_text(client: CanvasClient, topic_id: int) -> str:
    raw = await client.call(
        "get_discussion_topic_details",
        {"course_identifier": COURSE_ID, "topic_id": topic_id},
    )
    return html_to_text(unfence(raw))


async def _announcements(client: CanvasClient) -> list[tuple[int, str]]:
    raw = unfence(
        await client.call("list_announcements", {"course_identifier": COURSE_ID})
    )
    found: list[tuple[int, str]] = []
    for match in re.finditer(r"ID: (\d+)\nTitle:\n(.*?)\nPosted:", raw, re.DOTALL):
        found.append((int(match.group(1)), re.sub(r"\s+", " ", match.group(2)).strip()))
    return found


async def _syllabus_text(client: CanvasClient) -> str:
    raw = await client.call(
        "get_syllabus",
        {"course_identifier": COURSE_ID, "output_format": "text"},
    )
    return html_to_text(unfence(raw))


async def crawl(refresh: bool = False) -> dict:
    require_canvas()
    if refresh and CACHE_DIR.exists():
        shutil.rmtree(CACHE_DIR)
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_DIR.mkdir(parents=True, exist_ok=True)

    stats = {"found": 0, "indexed": 0, "skipped": []}
    rows: dict[str, dict] = {} if refresh else _load_manifest()

    async with CanvasClient() as client:
        raw = await client.call(
            "get_course_structure",
            {"course_identifier": int(COURSE_ID), "include_unpublished": True},
        )
        start = raw.find("{")
        structure = unfence_value(json.loads(raw[start:]))
        modules = structure["modules"]
        print(
            f"Course {structure['course_id']}: {len(modules)} modules, "
            f"{structure['summary']['total_items']} items"
        )

        for module in modules:
            module_name = module["name"]
            subheaders: list[str] = []
            for item in module["items"]:
                stats["found"] += 1
                kind = item["type"]
                title = (item.get("title") or "Untitled").strip()
                content_id = item.get("content_id")
                try:
                    row = await _one_item(
                        client, module_name, kind, title, content_id, item, refresh
                    )
                except Exception as exc:  # one hidden file should not stop the crawl
                    stats["skipped"].append({"title": title, "type": kind, "reason": str(exc)[:200]})
                    print(f"  skip {kind}: {title[:60]} ({exc.__class__.__name__})")
                    continue
                if row is None:
                    if kind == "SubHeader":
                        subheaders.append(title)
                    else:
                        stats["skipped"].append(
                            {"title": title, "type": kind, "reason": "not indexed"}
                        )
                    continue
                rows[row["key"]] = row
                stats["indexed"] += 1
                print(f"  {kind}: {title[:70]}")

            if subheaders:
                body = (
                    f"Module: {module_name}\n\n"
                    "Section headings and readings, in module order:\n"
                    + "\n".join(f"- {line}" for line in subheaders)
                )
                key = f"overview:{module['id']}"
                rel = _write_text(f"overview-{module['id']}.txt", body)
                rows[key] = _row(
                    key=key,
                    type="Overview",
                    title=f"{module_name} (overview)",
                    module=module_name,
                    url=course_url("modules", module["id"]),
                    path=rel,
                    sha256=_sha256(body.encode()),
                )
                stats["indexed"] += 1

        try:
            for topic_id, title in await _announcements(client):
                key = f"announcement:{topic_id}"
                if key in rows and not refresh:
                    stats["indexed"] += 1
                    continue
                body = await _topic_text(client, topic_id)
                rel = _write_text(f"announcement-{topic_id}.txt", body)
                rows[key] = _row(
                    key=key,
                    type="Announcement",
                    title=title or f"Announcement {topic_id}",
                    module="Announcements",
                    url=course_url("discussion_topics", topic_id),
                    path=rel,
                    sha256=_sha256(body.encode()),
                )
                stats["indexed"] += 1
                print(f"  Announcement: {(title or '')[:70]}")
        except Exception as exc:
            stats["skipped"].append({"title": "announcements", "type": "Announcement", "reason": str(exc)[:200]})
            print(f"  announcements unavailable ({exc.__class__.__name__})")

        try:
            syllabus = await _syllabus_text(client)
            if syllabus and "No syllabus content" not in syllabus:
                rel = _write_text("syllabus.txt", syllabus)
                key = "syllabus"
                rows[key] = _row(
                    key=key,
                    type="Syllabus",
                    title="Syllabus tab",
                    module="Syllabus",
                    url=f"{course_url('assignments', 'syllabus')}",
                    path=rel,
                    sha256=_sha256(syllabus.encode()),
                )
                stats["indexed"] += 1
        except Exception as exc:
            stats["skipped"].append({"title": "syllabus", "type": "Syllabus", "reason": str(exc)[:200]})

    _save_manifest(rows)
    COVERAGE_PATH.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(
        f"Indexed {stats['indexed']} items, skipped {len(stats['skipped'])}. "
        f"Manifest: {MANIFEST_PATH}"
    )
    return stats


async def _one_item(client, module_name, kind, title, content_id, item, refresh) -> dict | None:
    if kind == "SubHeader":
        return None

    if kind == "File":
        if not _suffix_ok(title):
            return None
        rel, digest = await _download_file(client, int(content_id), refresh)
        return _row(
            key=f"file:{content_id}",
            type="File",
            title=title,
            module=module_name,
            url=course_url("files", content_id),
            path=rel,
            sha256=digest,
            content_id=content_id,
        )

    if kind == "Assignment":
        body = await _assignment_text(client, int(content_id))
        due = ""
        match = re.search(r"Due Date:.*", body)
        if match:
            due = match.group(0) + "\n"
        # The due date sits at the end of the Canvas tool output, after a long
        # description, so a page-sized chunk of the description would hide it.
        # Repeat it at the top. The full text still follows.
        text = f"Assignment: {title}\nModule: {module_name}\n{due}\n{body}"
        rel = _write_text(f"assignment-{content_id}.txt", text)
        return _row(
            key=f"assignment:{content_id}",
            type="Assignment",
            title=title,
            module=module_name,
            url=course_url("assignments", content_id),
            path=rel,
            sha256=_sha256(text.encode()),
            content_id=content_id,
        )

    if kind == "Page":
        page_url = item.get("page_url")
        if not page_url:
            return None
        body = await _page_text(client, page_url)
        text = f"Page: {title}\nModule: {module_name}\n\n{body}"
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", page_url)[:80]
        rel = _write_text(f"page-{slug}.txt", text)
        return _row(
            key=f"page:{page_url}",
            type="Page",
            title=title,
            module=module_name,
            url=course_url("pages", page_url),
            path=rel,
            sha256=_sha256(text.encode()),
        )

    if kind == "Discussion":
        body = await _topic_text(client, int(content_id))
        text = f"Discussion: {title}\nModule: {module_name}\n\n{body}"
        rel = _write_text(f"discussion-{content_id}.txt", text)
        return _row(
            key=f"discussion:{content_id}",
            type="Discussion",
            title=title,
            module=module_name,
            url=course_url("discussion_topics", content_id),
            path=rel,
            sha256=_sha256(text.encode()),
            content_id=content_id,
        )

    if kind == "ExternalUrl":
        url = item.get("external_url") or ""
        text = (
            f"Link posted in {module_name}: {title}\n"
            f"This is a link to a site outside Canvas, so the page itself is not in the index.\n"
            f"URL: {url}"
        )
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", title)[:60]
        rel = _write_text(f"link-{item['id']}-{safe}.txt", text)
        return _row(
            key=f"link:{item['id']}",
            type="ExternalUrl",
            title=title,
            module=module_name,
            url=url,
            path=rel,
            sha256=_sha256(text.encode()),
        )

    if kind == "Quiz":
        # Title only. See the module docstring.
        text = (
            f"Quiz: {title}\nModule: {module_name}\n"
            "Quiz questions and answers are not indexed."
        )
        rel = _write_text(f"quiz-{content_id}.txt", text)
        return _row(
            key=f"quiz:{content_id}",
            type="Quiz",
            title=title,
            module=module_name,
            url=course_url("quizzes", content_id) if content_id else "",
            path=rel,
            sha256=_sha256(text.encode()),
            content_id=content_id,
        )

    return None


def main(refresh: bool = False) -> None:
    asyncio.run(crawl(refresh=refresh))


if __name__ == "__main__":
    main()
