"""`tutor ingest`, `tutor index`, `tutor ask`, `tutor chat`, `tutor eval`."""

from __future__ import annotations

import argparse

from tutor import config
from tutor.retrieve import load


def _cmd_ingest(args: argparse.Namespace) -> None:
    from tutor.ingest_canvas import main as ingest_main

    ingest_main(refresh=args.refresh)


def _cmd_index(args: argparse.Namespace) -> None:
    from tutor.index import build

    build(args.strategy)


def _cmd_ask(args: argparse.Namespace) -> None:
    index = load(args.strategy)
    chunks = index.search(args.question, args.k, hybrid=args.hybrid)
    for number, chunk in enumerate(chunks, start=1):
        preview = chunk["text"].strip().replace("\n", " ")[:180]
        print(
            f"[S{number}] {chunk['score']:.3f}  {chunk['doc']} {chunk['locator']}  "
            f"pp {chunk['page_start']}-{chunk['page_end']}"
        )
        print(f"    {preview}")
    if args.no_llm:
        return
    from tutor.deadlines import looks_like_deadline, lookup_deadlines
    from tutor.generate import answer

    extra = lookup_deadlines() if looks_like_deadline(args.question) else ""
    print()
    print(answer(args.question, chunks, extra=extra))


def _cmd_find(args: argparse.Namespace) -> None:
    index = load(args.strategy)
    needle = args.phrase.lower()
    shown = 0
    for chunk in index.chunks:
        if needle in chunk["text"].lower() or needle in chunk["doc"].lower():
            print(f"{chunk['doc']} {chunk['locator']} (pages {chunk['page_start']}-{chunk['page_end']})")
            shown += 1
            if shown >= args.limit:
                break
    if not shown:
        print("No chunk contains that phrase.")


def _cmd_chat(args: argparse.Namespace) -> None:
    import threading
    import webbrowser

    import uvicorn

    from tutor.server import DIST_DIR

    if not DIST_DIR.exists():
        print("The chat page is not built. Run: cd web && npm install && npm run build")
    url = f"http://127.0.0.1:{args.port}"
    if not args.no_browser:
        threading.Timer(4.0, webbrowser.open, args=(url,)).start()
    print(f"Course tutor at {url}")
    uvicorn.run("tutor.server:app", host="127.0.0.1", port=args.port, log_level="warning")


def _cmd_eval(args: argparse.Namespace) -> None:
    from tutor.evaluate import run

    run(
        strategy=args.strategy,
        answers=args.answers,
        baseline=args.baseline,
        hybrid=args.hybrid,
        k=args.k,
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="tutor", description="Course tutor over Canvas materials.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    ingest = sub.add_parser("ingest", help="Download the course through the Canvas MCP server.")
    ingest.add_argument("--refresh", action="store_true", help="Delete the cache and crawl again.")
    ingest.set_defaults(func=_cmd_ingest)

    index = sub.add_parser("index", help="Parse, chunk, and embed the cache.")
    index.add_argument("--strategy", choices=["A", "B", "a", "b"], default="A")
    index.set_defaults(func=_cmd_index)

    ask = sub.add_parser("ask", help="Ask one question and print the chunks.")
    ask.add_argument("question")
    ask.add_argument("--strategy", default="A")
    ask.add_argument("--k", type=int, default=config.TOP_K)
    ask.add_argument("--no-llm", action="store_true")
    ask.add_argument("--hybrid", action="store_true", help="Fuse cosine retrieval with BM25.")
    ask.set_defaults(func=_cmd_ask)

    find = sub.add_parser("find", help="Show chunks that contain a phrase. Used to mark gold pages.")
    find.add_argument("phrase")
    find.add_argument("--strategy", default="A")
    find.add_argument("--limit", type=int, default=15)
    find.set_defaults(func=_cmd_find)

    chat = sub.add_parser("chat", help="Serve the chat page and its API.")
    chat.add_argument("--port", type=int, default=8000)
    chat.add_argument("--no-browser", action="store_true", help="Do not open a browser tab.")
    chat.set_defaults(func=_cmd_chat)

    evaluate = sub.add_parser("eval", help="Score retrieval on eval/questions.yaml.")
    evaluate.add_argument("--strategy", default="A")
    evaluate.add_argument("--k", type=int, default=5)
    evaluate.add_argument("--answers", action="store_true", help="Also ask Claude, and save the replies.")
    evaluate.add_argument("--baseline", action="store_true", help="Ask Claude with no retrieved sources.")
    evaluate.add_argument("--hybrid", action="store_true")
    evaluate.set_defaults(func=_cmd_eval)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
