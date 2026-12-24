"""Agent answers as plain dicts, and a disk cache of them so a question asked before comes back at once.

The UI shows these dicts (answer, checked citations, trace). The cache key is the question text, the model and the
ask mode, so changing the model or mode never serves an old answer. `legacylens warm` fills the cache for every
question in the test bank ahead of the test, so every tester waits the same (no) time for the agent.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

CACHE = Path("out/cache_hoi_dap.jsonl")
ASK_VERSION = 2  # raise it when Agent.ask changes, so answers of the older agent are not served


def default_mode(report: str | Path = "reports/eval_qa.json") -> str:
    """The ask mode the UI and `warm` share, so the answers `warm` saves are the ones the UI looks up:
    LEGACYLENS_ASK_MODE, else the mode of the question-answering attempt chosen, else guided."""
    if os.getenv("LEGACYLENS_ASK_MODE"):
        return os.environ["LEGACYLENS_ASK_MODE"]
    try:
        return json.loads(Path(report).read_text(encoding="utf-8"))["summary"].get("mode", "agent")
    except (OSError, ValueError, KeyError, TypeError):
        return "guided"


def ask_item(agent, question: str, mode: str, asked: str | None = None) -> dict:
    """Ask the agent `asked` (default: the question) and keep the answer with its checked citations."""
    answer, checks, trace = agent.ask(asked or question, mode=mode)
    return {
        "question": question.strip(),
        "answer": answer.answer,
        "vi": None,
        "citations": [
            {
                "program": c.program,
                "start": c.start_line,
                "end": c.end_line,
                "ok": k["valid"],
                "problems": k["problems"],
            }
            for c, k in zip(answer.citations, checks, strict=True)
        ],
        "trace": {k: v for k, v in trace.as_dict().items() if k != "calls"},
    }


class AnswerCache:
    def __init__(self, path: str | Path = CACHE):
        self.path = Path(path)
        self._items: dict[str, dict] | None = None

    @staticmethod
    def key(question: str, model: str, mode: str) -> str:
        text = " ".join(question.split()).lower()
        return hashlib.sha1(f"v{ASK_VERSION}|{model}|{mode}|{text}".encode()).hexdigest()[:16]

    def _load(self) -> dict[str, dict]:
        if self._items is None:
            self._items = {}
            if self.path.exists():
                for line in self.path.read_text(encoding="utf-8").splitlines():
                    try:
                        row = json.loads(line)
                        self._items[row["key"]] = row["item"]
                    except (json.JSONDecodeError, KeyError):
                        continue  # a line cut by Ctrl+C
        return self._items

    def get(self, question: str, model: str, mode: str) -> dict | None:
        item = self._load().get(self.key(question, model, mode))
        return dict(item, cached=True) if item else None

    def put(self, question: str, model: str, mode: str, item: dict) -> None:
        key = self.key(question, model, mode)
        item = {k: v for k, v in item.items() if k != "cached"}
        self._load()[key] = item
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "item": item}, ensure_ascii=False) + "\n")
