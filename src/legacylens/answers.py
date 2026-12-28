"""Agent answers as plain dicts, and a disk cache of them so a question asked before comes back at once.

The UI shows these dicts (answer, checked citations, trace). The cache key is the question text and the model, so
changing the model never serves an old answer. `legacylens warm` fills the cache for every
question in the test bank ahead of the test, so every tester waits the same (no) time for the agent.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .citations import verify
from .index import Index
from .qa import load_questions
from .schema import Citation

CACHE = Path("out/cache_hoi_dap.jsonl")
ASK_VERSION = 2  # raise it when Agent.ask changes, so answers of the older agent are not served


def ask_item(agent, question: str, asked: str | None = None) -> dict:
    """Ask the agent `asked` (default: the question) and keep the answer with its checked citations."""
    answer, checks, trace = agent.ask(asked or question)
    return {
        "question": question.strip(),
        "answer": answer.answer,
        "vi": None,
        "citations": [_citation(c, k) for c, k in zip(answer.citations, checks, strict=True)],
        "trace": {k: v for k, v in trace.as_dict().items() if k != "calls"},
    }


def _citation(c: Citation, check: dict) -> dict:
    return {
        "program": c.program,
        "start": c.start_line,
        "end": c.end_line,
        "ok": check["valid"],
        "problems": check["problems"],
    }


def measured_answers(
    index: Index, questions: str | Path = "onboarding/questions.jsonl", report: str | Path = "reports/eval_qa.json"
) -> list[dict]:
    """The model's real answers to the 20 scored questions, right and wrong ones, so the UI shows something without a
    model. `correct` is the verdict of `make eval-qa`."""
    if not Path(report).exists():
        return []
    rows = {r["id"]: r for r in json.loads(Path(report).read_text(encoding="utf-8"))["rows"]}
    out = []
    for q in load_questions(questions):
        r = rows.get(q.id)
        if r is None:
            continue
        cits = [Citation.model_validate(c) for c in r.get("citations", [])]
        out.append(
            {
                "question": q.question,
                "answer": r.get("answer") or "(Không có câu trả lời: mô hình lặp chữ mãi nên bị dừng.)",
                "vi": None,
                "citations": [_citation(c, verify(c, index)) for c in cits],
                "trace": {"seconds": r.get("seconds", 0), "tool_calls": r.get("tool_calls", 0)},
                "correct": r["correct"],
            }
        )
    return out


class AnswerCache:
    def __init__(self, path: str | Path = CACHE):
        self.path = Path(path)
        self._items: dict[str, dict] | None = None

    @staticmethod
    def key(question: str, model: str) -> str:
        text = " ".join(question.split()).lower()
        return hashlib.sha1(f"v{ASK_VERSION}|{model}|guided|{text}".encode()).hexdigest()[:16]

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

    def get(self, question: str, model: str) -> dict | None:
        item = self._load().get(self.key(question, model))
        return dict(item, cached=True) if item else None

    def put(self, question: str, model: str, item: dict) -> None:
        key = self.key(question, model)
        item = {k: v for k, v in item.items() if k != "cached"}
        self._load()[key] = item
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "item": item}, ensure_ascii=False) + "\n")
