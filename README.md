# Course tutor

A tutor for one Canvas course. It downloads the course through the Canvas MCP server, embeds the text, and answers from those chunks. Every claim is supposed to cite the chunk it came from. If the chunks do not contain the answer, it says so.

Nothing in the crawl reads files you already have on disk. Another student can run it with their own token and course id.

## Setup

```bash
cd "Final Project"
uv sync
cp env.template .env   # if you do not already have one
```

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
uv run tutor chat            # opens a local chat page
uv run tutor eval            # Recall@k and MRR on eval/questions.yaml
uv run tutor eval --answers  # also ask Claude and save the replies
```

`ingest` again skips files it already downloaded. `ingest --refresh` starts over.

In the chat, a question about a due date also calls Canvas live, because a deadline can change after the crawl. `quiz me` asks one question from a handout page and grades the answer against that page.

## What gets indexed

Module files (pdf, notebook, markdown, text, docx, pptx), Canvas pages, assignment descriptions, discussion prompts, announcements, the syllabus tab, and each module's section headings.

The Files tab is hidden from students in this course, so the crawl goes through modules. Items report `Published: No` to a student token even when you can open them, so the crawl does not filter on that flag.

Quiz questions are not indexed. External links (Colab, articles) are stored as the title and the URL only.

## Eval

`eval/questions.yaml` holds the questions and the page that should have been retrieved. `uv run tutor find "some phrase"` lists chunks containing a phrase, which is how the gold pages were checked. Scores land in `eval/results/`.

Downloaded course files stay in `data/cache/` and are gitignored.
