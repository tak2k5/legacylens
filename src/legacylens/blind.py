"""Grade the onboarding test by hand, one answer at a time, without knowing which ones had LegacyLens.

`make grade-blind` mixes the answers of everyone who submitted and shows the question, the answer key, the code and
the answer. It never says who wrote it or in which part, so the person grading cannot favour the tool. Each verdict is
saved at once (onboarding/tra_loi/cham_tay.json, not in git); a part goes to ket_qua_bam_gio.csv when all its
questions are graded.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path

from .exam import PER_PAPER, paper_from_text, questions_in
from .index import Index
from .qa import Question

RESULT_FIELDS = ["nguoi", "cach", "cau", "giay", "dung"]
VERDICTS = {"d": True, "đ": True, "s": False}
MAX_CODE_LINES = 25
RE_QID = re.compile(r"\s*[*#]*\s*(?:Q|Câu|Cau)\s*0?(\d{1,2})\b[\s.:)\-*]*(.*)", re.I)


def parse_answers(text: str) -> dict[str, str]:
    answers: dict[str, str] = {}
    cur = None
    for line in text.splitlines():
        m = RE_QID.match(line)
        if m and 1 <= int(m.group(1)) <= PER_PAPER:
            cur = f"Q{int(m.group(1)):02d}"
            answers[cur] = m.group(2).strip()
        elif cur and line.strip():
            answers[cur] = (answers[cur] + " " + line.strip()).strip()
    return answers


def answer_key(q: Question) -> str:
    return "; ".join(" or ".join(g) for g in q.keywords)


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pending(folder: Path, bank: list[Question]) -> list[dict]:
    """Submitted parts that have no graded row yet, each with its questions and written answers."""
    done = {(r["nguoi"], r["cach"]) for r in _read_csv(folder / "ket_qua_bam_gio.csv")}
    parts = []
    for row in _read_csv(folder / "bai_lam.csv"):
        if (row["nguoi"], row["cach"]) in done:
            continue
        text = (folder / row["file"]).read_text(encoding="utf-8")
        paper = paper_from_text(text, bank)
        if paper is None:
            raise ValueError(f"{row['file']} has no 'Đề:' line, so its questions are unknown")
        parts.append({"row": row, "questions": questions_in(paper, row["cau"]), "answers": parse_answers(text)})
    return parts


def code_lines(index: Index, q: Question, limit: int | None = MAX_CODE_LINES) -> list[str]:
    out = [
        f"{n:>6}: {text.rstrip()}"
        for e in q.expected
        for n, text in index.read_lines(index.program(e.program).path, e.start_line, e.end_line)
    ]
    if limit and len(out) > limit:
        return [*out[:limit], f"        ... còn {len(out) - limit} dòng, gõ c để xem hết"]
    return out


def grade_blind(
    folder: str | Path,
    bank: list[Question],
    index: Index,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> int:
    """Returns how many answers still wait for a verdict (0 = all graded and written)."""
    folder = Path(folder)
    store = folder / "tra_loi" / "cham_tay.json"
    verdicts: dict[str, bool] = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
    parts = pending(folder, bank)
    if not parts:
        say("Không còn phần nào chờ chấm." if (folder / "bai_lam.csv").exists() else "Chưa ai nộp bài.")
        return 0

    def key(part: dict, q: Question) -> str:
        return f"{part['row']['nguoi']}/{part['row']['cach']}/{q.id}"

    todo = []
    for part in parts:
        for q in part["questions"]:
            if key(part, q) in verdicts:
                continue
            if part["answers"].get(q.id, "").strip():
                todo.append((part, q))
            else:
                verdicts[key(part, q)] = False  # nothing written: wrong, no need to ask
    todo.sort(key=lambda t: hashlib.sha1(key(*t).encode()).hexdigest())  # mixed, and the same after a break
    say(
        f"{len(todo)} câu chờ chấm. Mỗi câu gõ một chữ rồi Enter: d = đúng, s = sai, c = xem hết code, "
        "u = quay lại câu trước, q = nghỉ."
    )
    n, stopped = 0, False
    while n < len(todo):
        part, q = todo[n]
        say(f"\n===== {n + 1}/{len(todo)} · {q.bank_id or q.id}\nCÂU HỎI: {q.question}")
        say("\n".join(code_lines(index, q)))
        say(f"ĐÁP ÁN PHẢI CÓ: {answer_key(q)}")
        if q.note:
            say(f"LƯU Ý: {q.note}")
        say(f"NGƯỜI LÀM VIẾT: {part['answers'][q.id].strip()}")
        while (reply := ask(">>> d / s / c / u / q: ").strip().lower()) not in {*VERDICTS, "u", "q"}:
            say("\n".join(code_lines(index, q, None)) if reply == "c" else "Gõ d, s, c, u hoặc q.")
        if reply == "q":
            stopped = True
            break
        if reply == "u":
            n = max(n - 1, 0)
            continue
        verdicts[key(part, q)] = VERDICTS[reply]
        store.write_text(json.dumps(verdicts, ensure_ascii=False, indent=1), encoding="utf-8")
        n += 1
    store.write_text(json.dumps(verdicts, ensure_ascii=False, indent=1), encoding="utf-8")

    out, left = folder / "ket_qua_bam_gio.csv", 0
    for part in parts:
        keys = [key(part, q) for q in part["questions"]]
        missing = sum(k not in verdicts for k in keys)
        left += missing
        if missing:
            continue
        new = not out.exists()
        with out.open("a", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            if new:
                w.writerow(RESULT_FIELDS)
            r = part["row"]
            w.writerow([r["nguoi"], r["cach"], r["cau"], r["giay"], sum(verdicts[k] for k in keys)])
    say(
        f"\nĐã lưu. Còn {left} câu, chạy lại lệnh này để chấm tiếp."
        if stopped
        else "\nĐã chấm xong, kết quả nằm ở onboarding/ket_qua_bam_gio.csv."
    )
    return left
