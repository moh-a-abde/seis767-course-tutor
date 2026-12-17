# Course tutor

A tutor for one Canvas course. It downloads the course through the Canvas MCP server, embeds the text, and answers from those chunks. Every claim is supposed to cite the chunk it came from. If the chunks do not contain the answer, it says so.

Nothing in the crawl reads files you already have on disk. Another student can run it with their own token and course id.

## Setup

```bash
cd "Final Project"
uv sync
cp env.template .env   # if you do not already have one
cd web && npm install && npm run build && cd ..   # builds the chat page once
```

The chat page needs Node 20 or newer to build. The built files land in `web/dist/` (gitignored) and are served by the Python server.

`.env` needs:

- `CANVAS_API_URL`, for St. Thomas `https://stthomas.instructure.com/api/v1`
- `CANVAS_API_TOKEN`, from Canvas: Account, Settings, New Access Token
- `COURSE_ID`, the number in the course URL
- `ANTHROPIC_API_KEY`

`uv sync` installs `canvas-mcp` from PyPI. That is the same server as the MCP assignment. The server hides tools that write, so the tutor allowlists `download_course_file` and nothing else. That tool only saves a course file into `data/cache/` on this machine. It does not change the course.

## Commands

```bash
uv run tutor ingest          # crawl Canvas into data/cache (gitignored)
uv run tutor index           # strategy A: one chunk per page
uv run tutor index --strategy B
uv run tutor ask "What is RAG?"
uv run tutor ask "What is RAG?" --no-llm
uv run tutor chat            # serves the chat page at http://127.0.0.1:8000
uv run tutor eval            # Recall@k and MRR on eval/questions.yaml
uv run tutor eval --answers  # also ask Claude and save the replies
```

`ingest` again skips files it already downloaded. `ingest --refresh` starts over.

## Chat

`tutor chat` starts a FastAPI server (`tutor/server.py`) that serves the React page in `web/` and its API. `--port` changes the port and `--no-browser` skips opening a tab.

- `POST /api/chat` streams server-sent events: `status`, then `sources` (the five passages), `live` if Canvas was checked, one `token` per piece of the answer, and `done` or `error`.
- `POST /api/quiz` and `POST /api/quiz/grade` run quiz mode.
- `GET /api/health` reports the passage count and the model.

On the page, a citation like `[S1]` is a button that scrolls to that passage. Cited passages are outlined, the rest are dimmed, and an answer that starts with "Not in the course notes." is marked as a refusal. A question about a due date also calls Canvas live, because a deadline can change after the crawl, and the page shows a green "Checked Canvas live" card. The Quiz tab asks one question from a handout page, grades the answer against that page, and keeps a list of missed topics in the browser.

To work on the page with hot reload, run `uv run tutor chat --no-browser` in one terminal and `cd web && npm run dev` in another. Vite proxies `/api` to port 8000.

## What gets indexed

Module files (pdf, notebook, markdown, text, docx, pptx), Canvas pages, assignment descriptions, discussion prompts, announcements, the syllabus tab, and each module's section headings.

The Files tab is hidden from students in this course, so the crawl goes through modules. Items report `Published: No` to a student token even when you can open them, so the crawl does not filter on that flag.

Quiz questions are not indexed. External links (Colab, articles) are stored as the title and the URL only.

A file in `data/manual/` (pdf, md, txt, docx, pptx) is indexed on the next `tutor index` with the module name "Added by hand." Pictures are skipped. A diagram needs a text layer, or a `.txt` caption beside it.

The top five chunks drop a later copy of a passage already in the list, so a handout page and the same deck slide do not both take a slot.

## Eval

`eval/questions.yaml` holds the questions and the page that should have been retrieved. `uv run tutor find "some phrase"` lists chunks containing a phrase, which is how the gold pages were checked. Scores land in `eval/results/`.

Downloaded course files stay in `data/cache/` and are gitignored.
