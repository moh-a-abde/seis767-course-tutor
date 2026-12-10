"""Chat window. The answer is on the left, the chunks it used are on the right."""

from __future__ import annotations

import random

import gradio as gr

from tutor import config
from tutor.deadlines import looks_like_deadline, lookup_deadlines
from tutor.generate import ModelError, answer, grade_quiz, quiz_question
from tutor.retrieve import load

_QUIZ = {}


def _sources_md(chunks: list[dict]) -> str:
    if not chunks:
        return "_No chunks retrieved._"
    lines = ["### Retrieved chunks"]
    for number, chunk in enumerate(chunks, start=1):
        preview = chunk["text"].strip().replace("\n", " ")
        if len(preview) > 400:
            preview = preview[:400] + "…"
        link = f" [open]({chunk['url']})" if chunk.get("url") else ""
        lines.append(
            f"**[S{number}]** {chunk['doc']}, {chunk['locator']}{link}  \n"
            f"_{chunk['module']}_  \n{preview}"
        )
    return "\n\n".join(lines)


def _missed_md(topics: list[str]) -> str:
    if not topics:
        return "### Missed topics\n_None yet._"
    items = "\n".join(f"- {topic}" for topic in topics)
    return "### Missed topics\n" + items


def _pick_chunk(index) -> dict:
    pool = [
        c
        for c in index.chunks
        if c.get("kind") == "pdf" and "handout" in c["doc"].lower() and len(c["text"]) > 280
    ]
    if not pool:
        pool = [c for c in index.chunks if len(c["text"]) > 280]
    return random.choice(pool)


def respond(message, history, quiz_state, missed):
    message = (message or "").strip()
    quiz_state = dict(quiz_state or {})
    missed = list(missed or [])
    if not message:
        return history, "", quiz_state, _missed_md(missed), ""

    index = load("A")
    history = list(history or [])
    history.append({"role": "user", "content": message})

    if message.lower() in {"/quiz", "quiz me"}:
        chunk = _pick_chunk(index)
        try:
            question = quiz_question(chunk)
        except ModelError as exc:
            history.append({"role": "assistant", "content": str(exc)})
            return history, "", quiz_state, _missed_md(missed), _sources_md([chunk])
        quiz_state = {"question": question, "chunk": chunk}
        reply = (
            "Quiz, from "
            f"{chunk['doc']}, {chunk['locator']}.\n\n{question}\n\n"
            "Answer in your own words. I'll check it against that source."
        )
        history.append({"role": "assistant", "content": reply})
        return history, "", quiz_state, _missed_md(missed), _sources_md([chunk])

    if quiz_state.get("question"):
        chunk = quiz_state["chunk"]
        try:
            grade = grade_quiz(chunk, quiz_state["question"], message)
        except ModelError as exc:
            history.append({"role": "assistant", "content": str(exc)})
            return history, "", quiz_state, _missed_md(missed), _sources_md([chunk])
        if "verdict: incorrect" in grade.lower():
            topic = ""
            for line in grade.splitlines():
                if line.lower().startswith("topic:"):
                    topic = line.split(":", 1)[1].strip()
            if topic and topic not in missed:
                missed.append(topic)
        history.append({"role": "assistant", "content": grade})
        return history, "", {}, _missed_md(missed), _sources_md([chunk])

    extra = ""
    if looks_like_deadline(message):
        extra = lookup_deadlines()
    chunks = index.search(message, config.TOP_K, hybrid=True)
    try:
        reply = answer(message, chunks, history=history[:-1], extra=extra)
    except ModelError as exc:
        reply = str(exc)
    history.append({"role": "assistant", "content": reply})
    return history, "", quiz_state, _missed_md(missed), _sources_md(chunks)


def build():
    with gr.Blocks(title="Course tutor") as demo:
        gr.Markdown(
            "# Course tutor\n"
            "Answers come from the course materials in Canvas, and each claim should cite "
            "a chunk as [S1]. Type `quiz me` to be asked something from the notes."
        )
        quiz_state = gr.State({})
        missed = gr.State([])
        with gr.Row():
            with gr.Column(scale=3):
                chat = gr.Chatbot(height=480)
                box = gr.Textbox(label="Question", placeholder="What is RAG?")
                with gr.Row():
                    send = gr.Button("Ask", variant="primary")
                    quiz = gr.Button("Quiz me")
            with gr.Column(scale=2):
                missed_view = gr.Markdown(_missed_md([]))
                sources = gr.Markdown("_Retrieved chunks show up here._")

        outputs = [chat, box, quiz_state, missed_view, sources]
        send.click(respond, [box, chat, quiz_state, missed], outputs)
        box.submit(respond, [box, chat, quiz_state, missed], outputs)
        quiz.click(lambda h, s, m: respond("quiz me", h, s, m), [chat, quiz_state, missed], outputs)
    return demo


def main() -> None:
    # Load once so the first question does not pay the model startup inside the click.
    load("A")
    build().launch()


if __name__ == "__main__":
    main()
