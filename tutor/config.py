"""Paths, model names, and the .env next to the project."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

CACHE_DIR = ROOT / "data" / "cache"
MANUAL_DIR = ROOT / "data" / "manual"
FILES_DIR = CACHE_DIR / "files"
TEXT_DIR = CACHE_DIR / "text"
MANIFEST_PATH = CACHE_DIR / "manifest.jsonl"
COVERAGE_PATH = CACHE_DIR / "coverage.json"
INDEX_ROOT = ROOT / "data" / "index"
QUESTIONS_PATH = ROOT / "eval" / "questions.yaml"
RESULTS_DIR = ROOT / "eval" / "results"

CANVAS_API_URL = os.getenv("CANVAS_API_URL", "").rstrip("/")
CANVAS_API_TOKEN = os.getenv("CANVAS_API_TOKEN", "")
COURSE_ID = os.getenv("COURSE_ID", "")

EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
# bge models want this on the query and not on the passage.
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
LLM_MODEL = os.getenv("LLM_MODEL", "claude-haiku-4-5")
TOP_K = int(os.getenv("TOP_K", "5"))

# Strategy B window, in words. ~300 tokens at 0.75 words per token, with ~50 tokens of overlap.
WINDOW_WORDS = 225
WINDOW_OVERLAP = 40

KEEP_SUFFIXES = {".pdf", ".ipynb", ".md", ".txt", ".docx", ".pptx"}


def require_canvas() -> None:
    missing = [
        name
        for name, value in (
            ("CANVAS_API_URL", CANVAS_API_URL),
            ("CANVAS_API_TOKEN", CANVAS_API_TOKEN),
            ("COURSE_ID", COURSE_ID),
        )
        if not value
    ]
    if missing:
        raise SystemExit(
            "Missing " + ", ".join(missing) + " in Final Project/.env. See env.template."
        )


def web_base() -> str:
    """https://school.instructure.com, without /api/v1."""
    url = CANVAS_API_URL
    if url.endswith("/api/v1"):
        url = url[: -len("/api/v1")]
    return url.rstrip("/")


def course_url(kind: str, identifier: str | int) -> str:
    return f"{web_base()}/courses/{COURSE_ID}/{kind}/{identifier}"


def index_dir(strategy: str) -> Path:
    return INDEX_ROOT / strategy.upper()
