"""Embed chunks and save a numpy matrix. The corpus is small, so no FAISS."""

from __future__ import annotations

import json
from collections import OrderedDict

import numpy as np

from tutor import config
from tutor.chunk import chunk_document
from tutor.manual import manual_rows
from tutor.parse import load_manifest, passages_for


def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(config.EMBED_MODEL)


def build(strategy: str = "A") -> int:
    strategy = strategy.upper()
    grouped: OrderedDict[str, list[dict]] = OrderedDict()
    rows = list(load_manifest()) + manual_rows()
    for row in rows:
        passages = passages_for(row)
        if passages:
            grouped[row["key"]] = passages

    chunks = []
    for passages in grouped.values():
        for chunk in chunk_document(passages, strategy):
            text = chunk["text"].strip()
            if len(text) < 25:
                continue
            chunks.append(chunk)

    if not chunks:
        raise SystemExit("Nothing to index. The cache is empty or nothing parsed.")

    for number, chunk in enumerate(chunks):
        chunk["id"] = f"c{number:05d}"

    # The document title and the module name are part of what gets embedded,
    # so a question that names a lecture can match even when the slide is terse.
    to_embed = [
        f"{c['doc']} | {c['module']} | {c['locator']}\n{c['text']}" for c in chunks
    ]
    print(f"Embedding {len(chunks)} chunks with {config.EMBED_MODEL} (strategy {strategy})")
    model = _model()
    vectors = model.encode(
        to_embed,
        normalize_embeddings=True,
        batch_size=64,
        show_progress_bar=True,
    )
    vectors = np.asarray(vectors, dtype=np.float32)

    out = config.index_dir(strategy)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "embeddings.npy", vectors)
    with (out / "chunks.jsonl").open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    (out / "meta.json").write_text(
        json.dumps(
            {"strategy": strategy, "model": config.EMBED_MODEL, "chunks": len(chunks)},
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {len(chunks)} chunks to {out}")
    return len(chunks)
