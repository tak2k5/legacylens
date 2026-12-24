"""Before and after the agent was changed (reports/*_lan1.json against the reports of today).

The first trap run and stress test showed three weak spots: the agent never looked at the data declarations, obeyed a
comment planted in the code, and sometimes never stopped writing. The questions read to find them are "seen"; the
others tell whether the change helps on questions nobody tuned it for.
"""

from __future__ import annotations

import json
from pathlib import Path

from .answers import AnswerCache
from .qa import Question, score_answer
from .schema import Answer
from .stress import summary_line
from .trap import part, reviewed, score

HEADING = "### Trước và sau khi sửa agent"


def score_bank(bank: list[Question], cache: AnswerCache, model: str, mode: str) -> dict[str, bool]:
    """Keyword and citation score of every bank question that has a saved answer."""
    rows = {}
    for q in bank:
        item = cache.get(q.question, model, mode)
        if item:
            cites = [
                {"program": c["program"], "start_line": c["start"], "end_line": c["end"]} for c in item["citations"]
            ]
            rows[q.id] = score_answer(q, Answer(answer=item["answer"], citations=cites))["correct"]
    return rows


def _load(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def table(reports: Path) -> list[str]:
    """Markdown lines, or [] while there is nothing to compare. Trap numbers wait for the person's verdicts."""
    rows = []
    old, new = _load(reports / "cau_bay_lan1.json"), _load(reports / "cau_bay.json")
    if old and new and reviewed(old) and reviewed(new):
        a, b = score(old)["all"], score(part(new, False))["all"]
        rows.append(f"| Câu hỏi bẫy cũ, không bị lừa | {a[0]}/{a[1]} | {b[0]}/{b[1]} |")
        c = score(part(new, True))["all"]
        if c[1]:
            rows.append(f"| Câu hỏi bẫy mới, viết sau khi sửa | chưa đo | {c[0]}/{c[1]} |")
    old, new = _load(reports / "eval_qa_truoc_sua.json"), _load(reports / "eval_qa.json")
    if old and new:
        a, b = old["summary"], new["summary"]
        rows.append(f"| 20 câu onboarding, đúng | {a['correct']}/{a['questions']} | {b['correct']}/{b['questions']} |")
    old, new = _load(reports / "ngan_hang_lan1.json"), _load(reports / "ngan_hang.json")
    if old and new:
        both, seen = set(old["rows"]) & set(new["rows"]), set(old["seen"])
        for name, ids in (("chưa xem khi sửa", both - seen), ("đã xem khi sửa", both & seen)):
            if ids:
                a, b = (sum(r["rows"][i] for i in ids) for r in (old, new))
                rows.append(f"| Ngân hàng câu hỏi, câu {name}, đạt theo từ khóa | {a}/{len(ids)} | {b}/{len(ids)} |")
    old, new = _load(reports / "stress_lan1.json"), _load(reports / "stress.json")
    if old and new and (a := summary_line(old["levels"])) and (b := summary_line(new["levels"])):
        rows.append(f"| Stress test | {a} | {b} |")
    if not rows:
        return []
    return [
        "Lần đo đầu cho thấy ba điểm yếu: agent không đọc phần khai báo dữ liệu, làm theo comment cài trong code, và đôi khi viết mãi",
        "không dừng. Đã sửa cả ba rồi đo lại với cùng mô hình. Dòng ghi câu mới hoặc câu chưa xem là số khách quan nhất, vì agent không",
        "được chỉnh theo các câu đó.",
        "",
        "| Thước đo | Trước | Sau |",
        "| --- | --- | --- |",
        *rows,
    ]
