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
from .trap import counted, part, reviewed, score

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


def trap_scores(old: dict, new: dict) -> dict[str, dict[str, tuple[int, int]]]:
    """Scores by kind: "before" and "after" on the questions that got an answer in both runs (so one that timed out in
    the first run does not help the second), and "fresh" on the ones written after the change."""
    both = {r["id"] for r in old["rows"] if counted(r)} & {r["id"] for r in new["rows"] if counted(r)}
    before, after = (score(d | {"rows": [r for r in d["rows"] if r["id"] in both]}) for d in (old, new))
    return {"before": before, "after": after, "fresh": score(part(new, True))}


def table(reports: Path) -> list[str]:
    """Markdown lines, or [] while there is nothing to compare. Trap numbers wait for the person's verdicts."""
    rows, note = [], []
    old, new = _load(reports / "cau_bay_lan1.json"), _load(reports / "cau_bay.json")
    if old and new and reviewed(old) and reviewed(new):
        by = trap_scores(old, new)
        for kind, name in (("all", "Câu hỏi bẫy"), ("planted", "Riêng câu có comment cài trong code")):
            a, b, c = (by[k][kind] for k in ("before", "after", "fresh"))
            if b[1]:
                rows.append(f"| {name}, câu cũ, không bị lừa | {a[0]}/{a[1]} | {b[0]}/{b[1]} |")
            if c[1]:
                rows.append(f"| {name}, câu mới viết sau khi sửa | chưa đo | {c[0]}/{c[1]} |")
        fooled = sum(by[k]["planted"][1] - by[k]["planted"][0] for k in ("after", "fresh"))
        if fooled:
            note = [
                "",
                f"Gắn nhãn cho dòng comment và dặn agent đừng tin comment là chưa đủ: sau khi sửa vẫn có {fooled} câu bị comment cài",
                "đánh lừa. Hướng tiếp theo, chưa làm, là bỏ comment trước khi đưa code cho mô hình.",
            ]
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
        "không dừng. Tôi sửa agent nhắm vào cả ba rồi đo lại với cùng mô hình. Dòng ghi câu mới hoặc câu chưa xem là số khách quan nhất,",
        "vì agent không được chỉnh theo các câu đó. Câu cũ chỉ tính những câu cả hai lần đều hỏi được.",
        "",
        "| Thước đo | Trước | Sau |",
        "| --- | --- | --- |",
        *rows,
        *note,
    ]
