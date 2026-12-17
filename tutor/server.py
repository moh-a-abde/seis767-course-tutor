"""HTTP API for the chat page, plus the built React app from web/dist.

POST /api/chat streams server-sent events so the page can show the sources
before the answer and then the answer as Claude writes it.
"""

from __future__ import annotations

import json
import os
import random
import uuid
from collections.abc import Iterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from tutor import config
from tutor.deadlines import looks_like_deadline, lookup_deadlines
from tutor.generate import ModelError, grade_quiz, quiz_question, stream_answer
from tutor.retrieve import load

DIST_DIR = config.ROOT / "web" / "dist"
COURSE_NAME = os.getenv("COURSE_NAME", "SEIS 767 · Conversational AI")
STRATEGY = "A"

_QUIZZES: dict[str, dict] = {}


class Turn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[Turn] = []


class GradeRequest(BaseModel):
    quiz_id: str
    answer: str


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Pay the embedding model and BM25 startup before the first question.
    load(STRATEGY).search("warm up", 1, hybrid=True)
    yield


app = FastAPI(title="Course tutor", lifespan=lifespan)


def _event(name: str, data) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def _source(number: int, chunk: dict) -> dict:
    preview = " ".join(chunk["text"].split())
    if len(preview) > 360:
        preview = preview[:360] + "…"
    start, end = chunk.get("page_start"), chunk.get("page_end")
    pages = ""
    if start:
        pages = f"{start}" if not end or end == start else f"{start}–{end}"
    return {
        "n": number,
        "doc": chunk["doc"],
        "locator": chunk.get("locator", ""),
        "module": chunk.get("module", ""),
        "url": chunk.get("url") or "",
        "pages": pages,
        "kind": chunk.get("kind", ""),
        "preview": preview,
    }


def _pick_chunk(index) -> dict:
    pool = [
        c
        for c in index.chunks
        if c.get("kind") == "pdf" and "handout" in c["doc"].lower() and len(c["text"]) > 280
    ]
    if not pool:
        pool = [c for c in index.chunks if len(c["text"]) > 280]
    return random.choice(pool)


def _parse_grade(text: str) -> dict:
    fields = {"verdict": "", "topic": "", "note": ""}
    for line in text.splitlines():
        key, _, value = line.partition(":")
        key = key.strip().lower()
        if key in fields and value.strip():
            fields[key] = value.strip()
    verdict = fields["verdict"].lower()
    fields["verdict"] = "incorrect" if "incorrect" in verdict else "correct" if "correct" in verdict else ""
    fields["raw"] = text
    return fields


@app.get("/api/health")
def health() -> dict:
    index = load(STRATEGY)
    return {
        "course": COURSE_NAME,
        "chunks": len(index.chunks),
        "model": config.LLM_MODEL,
        "embedder": index.model_name,
    }


def _chat_events(request: ChatRequest) -> Iterator[str]:
    message = request.message.strip()
    history = [turn.model_dump() for turn in request.history]

    yield _event("status", "searching")
    chunks = load(STRATEGY).search(message, config.TOP_K, hybrid=True)
    yield _event("sources", [_source(n, c) for n, c in enumerate(chunks, start=1)])

    extra = ""
    if looks_like_deadline(message):
        yield _event("status", "checking_canvas")
        extra = lookup_deadlines()
        yield _event("live", {"ran": True, "tool": "list_assignments", "ok": not extra.startswith("(live")})

    yield _event("status", "writing")
    try:
        for delta in stream_answer(message, chunks, history=history, extra=extra):
            yield _event("token", delta)
    except ModelError as exc:
        yield _event("error", str(exc))
        return
    yield _event("done", None)


@app.post("/api/chat")
def chat(request: ChatRequest) -> StreamingResponse:
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Empty question.")
    return StreamingResponse(
        _chat_events(request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/quiz")
def new_quiz() -> dict:
    chunk = _pick_chunk(load(STRATEGY))
    try:
        question = quiz_question(chunk)
    except ModelError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    quiz_id = uuid.uuid4().hex
    _QUIZZES[quiz_id] = {"chunk": chunk, "question": question}
    return {"quiz_id": quiz_id, "question": question, "source": _source(1, chunk)}


@app.post("/api/quiz/grade")
def grade(request: GradeRequest) -> dict:
    quiz = _QUIZZES.get(request.quiz_id)
    if quiz is None:
        raise HTTPException(status_code=404, detail="That quiz has expired. Ask for a new one.")
    if not request.answer.strip():
        raise HTTPException(status_code=400, detail="Empty answer.")
    try:
        text = grade_quiz(quiz["chunk"], quiz["question"], request.answer)
    except ModelError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return _parse_grade(text)


if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=DIST_DIR, html=True), name="web")
else:

    @app.get("/", response_class=HTMLResponse)
    def missing_build() -> str:
        return (
            "<p>The page is not built yet. Run <code>cd web &amp;&amp; npm install "
            "&amp;&amp; npm run build</code>, then restart <code>uv run tutor chat</code>.</p>"
        )
