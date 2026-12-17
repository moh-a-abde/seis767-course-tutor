"""The chat API's event stream. The index, Canvas, and Claude are all stubbed."""

import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from tutor import server
from tutor.generate import ModelError

CHUNK = {
    "doc": "767_lecture_06_handout.pdf",
    "locator": "page 36",
    "module": "Lecture 6",
    "url": "https://example.edu/files/1",
    "page_start": 36,
    "page_end": 36,
    "kind": "pdf",
    "text": "RAG conditions the generator on retrieved passages. It can still hallucinate.",
}


class FakeIndex:
    chunks = [CHUNK]
    model_name = "BAAI/bge-small-en-v1.5"

    def search(self, query, k, hybrid=False, dedup=True):
        return [dict(CHUNK)]


def events(body: str) -> list[tuple[str, object]]:
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


class ChatStreamTests(unittest.TestCase):
    def setUp(self):
        # No `with`, so the startup hook that loads the real index does not run.
        self.client = TestClient(server.app)
        patcher = patch.object(server, "load", return_value=FakeIndex())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_sources_then_tokens(self):
        with patch.object(server, "stream_answer", return_value=iter(["RAG ", "can [S1]."])):
            response = self.client.post("/api/chat", json={"message": "What is RAG?"})
        names = [name for name, _ in events(response.text)]
        self.assertEqual(names, ["status", "sources", "status", "token", "token", "done"])
        sources = events(response.text)[1][1]
        self.assertEqual(sources[0]["n"], 1)
        self.assertEqual(sources[0]["pages"], "36")

    def test_deadline_question_runs_live_lookup(self):
        with (
            patch.object(server, "lookup_deadlines", return_value="Part 2 due 2026-12-10") as live,
            patch.object(server, "stream_answer", return_value=iter(["Due."])),
        ):
            response = self.client.post("/api/chat", json={"message": "When is Part 2 due?"})
        live.assert_called_once()
        parsed = dict(events(response.text))
        self.assertEqual(parsed["live"]["ok"], True)

    def test_model_error_becomes_error_event(self):
        def broken(*_args, **_kwargs):
            raise ModelError("credit balance is too low")
            yield

        with patch.object(server, "stream_answer", side_effect=broken):
            response = self.client.post("/api/chat", json={"message": "What is RAG?"})
        name, data = events(response.text)[-1]
        self.assertEqual(name, "error")
        self.assertIn("credit balance", data)

    def test_empty_message_rejected(self):
        response = self.client.post("/api/chat", json={"message": "  "})
        self.assertEqual(response.status_code, 400)


class GradeParseTests(unittest.TestCase):
    def test_incorrect_with_topic(self):
        parsed = server._parse_grade(
            "Verdict: incorrect\nTopic: RAG and hallucination\nNote: The source says it can."
        )
        self.assertEqual(parsed["verdict"], "incorrect")
        self.assertEqual(parsed["topic"], "RAG and hallucination")


if __name__ == "__main__":
    unittest.main()
