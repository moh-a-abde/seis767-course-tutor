"""Files dropped in data/manual/ are indexed with the course.

A picture is not in KEEP_SUFFIXES, so it is skipped. A diagram needs a text
layer, or a .txt caption next to it, before the tutor can retrieve it.
Quiz items and classmate replies do not belong in this folder.
"""

from __future__ import annotations

from tutor.config import KEEP_SUFFIXES, MANUAL_DIR


def manual_rows() -> list[dict]:
    if not MANUAL_DIR.exists():
        return []
    rows = []
    skipped = []
    for path in sorted(MANUAL_DIR.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() not in KEEP_SUFFIXES:
            skipped.append(path.name)
            continue
        rows.append(
            {
                "key": f"manual:{path.name}",
                "type": "Manual",
                "title": path.stem.replace("-", " "),
                "module": "Added by hand",
                "url": "",
                "path": str(path.resolve()),
            }
        )
    if rows or skipped:
        print(f"Manual folder: {len(rows)} text file(s).", end="")
        if skipped:
            print(f" Skipped {', '.join(skipped)} (no text layer).", end="")
        print()
    return rows
