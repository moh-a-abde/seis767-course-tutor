"""Ask Claude to answer from the retrieved chunks and nothing else."""

from __future__ import annotations

import os
from collections.abc import Iterator

from tutor import config

SYSTEM = """You are a tutor for a single course. The student is asking about that course.

Rules:
- Use only the numbered sources in the next message. Do not add facts from outside them.
- Cite the source of a claim as [S1] or [S2], matching the labels you were given.
- If the sources do not contain the answer, say "Not in the course notes." and stop. Do not guess.
- Keep the answer short. A few sentences, or a short list when the question asks for steps.
- When a source gives a date, a page, or a number, quote it as written.
"""

QUIZ_ASK = """Write one quiz question that a student can answer from the source below and from nothing else.
The question should ask for an idea, not a page number.
Reply with the question only.

Source:
{source}
"""

QUIZ_GRADE = """Grade the student's answer using only the source. Do not use outside knowledge.

Source:
{source}

Question: {question}
Student answer: {answer}

Reply in this shape:
Verdict: correct or incorrect
Topic: a short name for the idea, used only if the answer is wrong
Note: one or two sentences saying what the source supports.
"""


def _source_block(chunks: list[dict], limit: int = 1800) -> str:
    blocks = []
    for number, chunk in enumerate(chunks, start=1):
        text = chunk["text"].strip()
        if len(text) > limit:
            text = text[:limit] + "…"
        blocks.append(
            f"[S{number}] {chunk['doc']}, {chunk['locator']} ({chunk['module']})\n{text}"
        )
    return "\n\n".join(blocks)


def _history_text(history: list[dict] | None) -> str:
    if not history:
        return ""
    lines = []
    for turn in history[-6:]:
        role = turn.get("role")
        content = turn.get("content")
        if isinstance(content, list):
            content = " ".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            who = "Student" if role == "user" else "Tutor"
            lines.append(f"{who}: {content.strip()[:1500]}")
    if not lines:
        return ""
    return "Conversation so far:\n" + "\n".join(lines) + "\n\n"


def _client():
    import anthropic

    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY is missing from .env.")
    return anthropic.Anthropic(api_key=key)


class ModelError(RuntimeError):
    """The answer model refused the call. The chunks are still usable."""


def _model_error(exc: Exception) -> ModelError:
    text = str(exc)
    if "credit balance" in text.lower():
        return ModelError(
            "Anthropic rejected the call because the account credit balance is too low. "
            "The retrieved chunks are below. Add credits at console.anthropic.com and ask again."
        )
    return ModelError(f"Anthropic rejected the call: {text[:300]}")


def complete(system: str, user: str, max_tokens: int = 700) -> str:
    import anthropic

    try:
        response = _client().messages.create(
            model=config.LLM_MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.BadRequestError as exc:
        raise _model_error(exc) from exc
    parts = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts).strip()


def stream(system: str, user: str, max_tokens: int = 700) -> Iterator[str]:
    import anthropic

    try:
        with _client().messages.stream(
            model=config.LLM_MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as response:
            yield from response.text_stream
    except anthropic.BadRequestError as exc:
        raise _model_error(exc) from exc


def _answer_prompt(
    question: str,
    chunks: list[dict],
    history: list[dict] | None = None,
    extra: str = "",
) -> str:
    return (
        _history_text(history)
        + f"Question: {question}\n\n"
        + (f"Live lookup:\n{extra}\n\n" if extra else "")
        + "Sources:\n"
        + (_source_block(chunks) if chunks else "(no retrieved chunks)")
    )


def answer(
    question: str,
    chunks: list[dict],
    history: list[dict] | None = None,
    extra: str = "",
) -> str:
    if not chunks and not extra:
        return "Not in the course notes."
    return complete(SYSTEM, _answer_prompt(question, chunks, history, extra))


def stream_answer(
    question: str,
    chunks: list[dict],
    history: list[dict] | None = None,
    extra: str = "",
) -> Iterator[str]:
    if not chunks and not extra:
        yield "Not in the course notes."
        return
    yield from stream(SYSTEM, _answer_prompt(question, chunks, history, extra))


def quiz_question(chunk: dict) -> str:
    source = f"{chunk['doc']}, {chunk['locator']} ({chunk['module']})\n{chunk['text'][:1800]}"
    return complete(
        "You write quiz questions for one course. Use only the source you are given.",
        QUIZ_ASK.format(source=source),
        max_tokens=200,
    )


def grade_quiz(chunk: dict, question: str, student_answer: str) -> str:
    source = f"{chunk['doc']}, {chunk['locator']} ({chunk['module']})\n{chunk['text'][:1800]}"
    return complete(
        "You grade a short answer against one source. Be strict and specific.",
        QUIZ_GRADE.format(source=source, question=question, answer=student_answer),
        max_tokens=300,
    )
