"""Retrieval scores for the gold questions, and an optional pass that asks the model.

Recall@k is the fraction of in-scope questions whose gold page shows up in the
top k chunks. MRR is the mean of 1/rank of the first hit. A hit is a chunk
whose document name contains gold_doc and whose page range overlaps gold_pages.
When gold_pages is empty, the document name is enough (assignment text, a page).

Out-of-scope questions are not part of Recall or MRR. They check refusal:
the answer should say it is not in the course notes. Scope "near" is the
same check for questions that sound like the course but are not in it.
"""

from __future__ import annotations

import csv
import json

import yaml

from tutor import config
from tutor.retrieve import load

REFUSAL = "not in the course notes"


def load_questions() -> list[dict]:
    if not config.QUESTIONS_PATH.exists():
        raise SystemExit(f"Missing {config.QUESTIONS_PATH}")
    data = yaml.safe_load(config.QUESTIONS_PATH.read_text(encoding="utf-8"))
    return data["questions"]


def is_hit(chunk: dict, question: dict) -> bool:
    if question["gold_doc"].lower() not in chunk["doc"].lower():
        return False
    pages = question.get("gold_pages") or []
    if not pages:
        return True
    start = int(chunk.get("page_start") or 0)
    end = int(chunk.get("page_end") or start)
    return any(start <= int(page) <= end for page in pages)


def first_rank(chunks: list[dict], question: dict) -> int | None:
    for rank, chunk in enumerate(chunks, start=1):
        if is_hit(chunk, question):
            return rank
    return None


def summarize(rows: list[dict], ks: tuple[int, ...] = (1, 3, 5)) -> dict:
    scored = [r for r in rows if r["scope"] == "in"]
    n = len(scored) or 1
    summary = {"n": len(scored)}
    for k in ks:
        summary[f"recall@{k}"] = sum(1 for r in scored if r["rank"] and r["rank"] <= k) / n
    summary["mrr"] = sum((1 / r["rank"]) if r["rank"] else 0 for r in scored) / n
    refused = [r for r in rows if r["scope"] == "out" and r.get("answer")]
    if refused:
        summary["refusal"] = sum(REFUSAL in (r["answer"] or "").lower() for r in refused) / len(refused)
        summary["refusal_n"] = len(refused)
    near = [r for r in rows if r["scope"] == "near" and r.get("answer")]
    if near:
        summary["near_refusal"] = sum(REFUSAL in (r["answer"] or "").lower() for r in near) / len(near)
        summary["near_n"] = len(near)
    return summary


def run(strategy: str = "A", answers: bool = False, baseline: bool = False, hybrid: bool = False, k: int = 5) -> dict:
    questions = load_questions()
    index = load(strategy)
    rows = []
    for question in questions:
        chunks = index.search(question["question"], k=max(k, 5), hybrid=hybrid)
        rank = first_rank(chunks, question) if question.get("scope", "in") == "in" else None
        top = chunks[0] if chunks else {}
        row = {
            "id": question["id"],
            "scope": question.get("scope", "in"),
            "question": question["question"],
            "gold_doc": question.get("gold_doc", ""),
            "gold_pages": " ".join(str(p) for p in (question.get("gold_pages") or [])),
            "rank": rank,
            "top_doc": top.get("doc", ""),
            "top_locator": top.get("locator", ""),
            "answer": "",
            "baseline": "",
        }
        rows.append(row)
        mark = f"rank {rank}" if rank else "miss"
        print(f"{row['id']}  {row['scope']:3}  {mark:8}  {row['top_doc'][:42]} {row['top_locator']}")

    if answers or baseline:
        from tutor.generate import answer, complete

        for row, question in zip(rows, questions):
            chunks = index.search(question["question"], k=k, hybrid=hybrid)
            if answers and row["scope"] in {"in", "out", "near"}:
                row["answer"] = answer(question["question"], chunks)
            if baseline:
                row["baseline"] = complete(
                    "Answer the student's question from your own knowledge. "
                    "If you are not sure, say so. Do not invent citations.",
                    question["question"],
                    max_tokens=400,
                )

    summary = summarize(rows)
    tag = strategy.upper() + ("-hybrid" if hybrid else "")
    out = config.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / f"results_{tag}.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    (out / f"summary_{tag}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Wrote {csv_path}")
    return summary


if __name__ == "__main__":
    run()
