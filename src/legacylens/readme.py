"""Write measured numbers into the README and docs/KET_QUA.md, so nobody copies them by hand.

The README says the main numbers in plain words, and has the human test and the video link. docs/KET_QUA.md has every
other row, the attempts and the before/after tables. `fill` works on one page at a time, and `part` says which one it is.

Reads reports/eval.json (make eval), reports/eval_qa.json (make eval-qa) and reports/runs.jsonl (make extract).
Only rows whose source file exists are changed; the others keep their current text. A plain run refreshes the
measured rows. A run with an attempt, human results or a video link changes only that, so the main table keeps the run
you chose.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import rulereport
from .compare import HEADING, table
from .stress import summary_line
from .trap import reviewed, score

STRESS_ROW = "Stress test (`make stress`)"
TRAP_ROW = "Câu hỏi bẫy (`make trap`)"

ATTEMPTS_HEADER = [
    "### Các lần thử",
    "",
    "| Lần | Thay đổi | Mô hình | P / R / F1 | Token mỗi chương trình |",
    "| --- | --- | --- | --- | --- |",
]

QA_ATTEMPTS_HEADER = [
    "### Các lần thử hỏi đáp",
    "",
    "| Lần | Thay đổi | Mô hình | Đúng / 20 câu | Trích đúng dòng |",
    "| --- | --- | --- | --- | --- |",
]


def _add_attempt(lines: list[str], header: list[str], row: str) -> int:
    """Append a row to the table under header (created before '## Cách chấm' if missing); return its number."""
    if header[0] not in lines:
        at = next(i for i, ln in enumerate(lines) if ln.startswith("## Cách chấm"))
        lines[at:at] = [*header, ""]
    start = lines.index(header[0])
    end = start + 4
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    n = end - (start + 4) + 1
    lines.insert(end, f"| {n} | {row} |")
    return n


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1%}"


HUMAN_ROW = "Người trả lời câu hỏi về code, chỉ đọc code / dùng LegacyLens"


def _set_row(lines: list[str], label: str, value: str) -> None:
    for i, line in enumerate(lines):
        if line.startswith(f"| {label} |"):
            lines[i] = f"| {label} | {value} |"
            return
    raise ValueError(f"README row not found: {label}")


def _replace_section(lines: list[str], heading: str, body: list[str]) -> None:
    """Drop the older text of this section, from its heading to the next one, and write it again."""
    if heading in lines:
        i = lines.index(heading)
        j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("#")), len(lines))
        del lines[i:j]
    else:
        i = next((k for k, ln in enumerate(lines) if ln.startswith("## Cách chấm")), len(lines))
    lines[i:i] = [heading, "", *body, ""]


def _headline(ev: dict, refined: Path) -> str:
    """Once the refining step is measured, the programs it was not designed on come first."""
    if not refined.exists():
        return f"{_pct(ev['precision'])} / {_pct(ev['recall'])} / {_pct(ev['f1'])}"
    cells = json.loads(refined.read_text(encoding="utf-8"))
    new, dev = (cells[k]["refined"] for k in ("new", "dev"))
    return (
        f"{_pct(new['precision'])} / {_pct(new['recall'])} / {_pct(new['f1'])} trên {len(new['programs'])} chương trình chưa dùng "
        f"để chỉnh; {_pct(dev['precision'])} / {_pct(dev['recall'])} / {_pct(dev['f1'])} trên {len(dev['programs'])} "
        "chương trình đã dùng để chỉnh"
    )


def _citations(ev: dict, refined: Path) -> str:
    """The share for the rules as the model wrote them: a merged rule holds more words, so it passes more easily."""
    if not refined.exists():
        return _pct(ev.get("citation_validity"))
    raw = [c["raw"] for c in json.loads(refined.read_text(encoding="utf-8")).values()]
    total = sum(c["predicted"] for c in raw)
    valid = sum(round(c["citation_validity"] * c["predicted"]) for c in raw)
    return f"{valid / total:.1%} ({valid}/{total} rule gốc của mô hình, trước khi lọc và gộp)"


def _plain_rows(reports: Path) -> dict[str, str]:
    """The README rows, for a reader who does not know the words precision and recall."""

    def load(name: str) -> dict | None:
        path = reports / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def of(part: int, whole: int) -> str:
        return f"{part} trên {whole} ({part / whole:.1%})"

    rows: dict[str, str] = {}
    if cells := load("loc_gop.json"):
        before, after = cells["new"]["raw"], cells["new"]["refined"]
        raw = [c["raw"] for c in cells.values()]
        rows["Tìm được quy tắc có trong đáp án"] = of(after["matched"], after["gold"])
        rows["Quy tắc nó đưa ra có khớp đáp án"] = of(after["matched"], after["predicted"])
        rows["Điểm chung của hai dòng trên (F1, tối đa 100%)"] = (
            f"{_pct(after['f1'])}, trước khi cải tiến là {_pct(before['f1'])}"
        )
        rows["Bằng chứng qua được bước kiểm tra tự động"] = of(
            sum(round(c["citation_validity"] * c["predicted"]) for c in raw), sum(c["predicted"] for c in raw)
        )
    if qa := load("eval_qa.json"):
        rows["Trả lời đúng câu hỏi của người mới vào dự án"] = (
            f"{qa['summary']['correct']} trên {qa['summary']['questions']} câu"
        )
    if (trap := load("cau_bay.json")) and reviewed(trap):  # no number before a person has read every answer
        held, n = score(trap)["all"]
        rows["Không bị lừa khi cố tình hỏi bẫy"] = f"{held} trên {n} câu ([xem từng câu](reports/cau_bay.md))"
    return rows


def last_runs(runs_path: Path, programs: list[str] | None) -> list[dict]:
    """Latest extract run of each program (the one whose rules are in out/rules)."""
    latest: dict[str, dict] = {}
    for line in runs_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            latest[row["program"]] = row
    return [r for p, r in latest.items() if programs is None or p in programs]


def fill(
    text: str,
    reports: Path,
    human: dict | None = None,
    attempt: str | None = None,
    video: str | None = None,
    qa_attempt: str | None = None,
    part: str = "all",
):
    """Fill one page: part "readme" is the README, "details" is docs/KET_QUA.md, "all" is a README holding everything."""
    lines = text.splitlines()
    tables = part != "readme"
    changed: list[str] = []
    plain = attempt is None and human is None and video is None and qa_attempt is None  # a run for the measured rows
    if plain and not tables:
        for label, value in _plain_rows(reports).items():
            _set_row(lines, label, value)
            changed.append(label)
    ev = json.loads((reports / "eval.json").read_text()) if (reports / "eval.json").exists() else None
    runs = (
        last_runs(reports / "runs.jsonl", ev["programs"] if ev else None) if (reports / "runs.jsonl").exists() else []
    )
    model = runs[-1]["model"] if runs else None
    tokens = round(sum(r["prompt_tokens"] + r["completion_tokens"] for r in runs) / len(runs)) if runs else None
    seconds = round(sum(r["seconds"] for r in runs) / len(runs), 1) if runs else None
    main = plain and tables
    if ev and main:
        _set_row(lines, "Precision / Recall / F1", _headline(ev, reports / "loc_gop.json"))
        _set_row(lines, "Trích dẫn qua kiểm tra", _citations(ev, reports / "loc_gop.json"))
        changed += ["Precision / Recall / F1", "Trích dẫn qua kiểm tra"]
    if runs and main:
        _set_row(lines, "Token và thời gian mỗi chương trình", f"{tokens} token, {seconds} giây (mô hình {model})")
        changed.append("Token và thời gian")
    qa_path = reports / "eval_qa.json"
    if qa_path.exists() and main:
        qa = json.loads(qa_path.read_text())["summary"]
        label = next((ln.split("|")[1].strip() for ln in lines if ln.startswith("| Agent trả lời đúng")), None)
        if label:
            _set_row(
                lines,
                label,
                f"{qa['correct']}/{qa['questions']}, trích đúng dòng {_pct(qa.get('citation_hit_rate'))} "
                f"(mô hình {qa.get('model')})",
            )
            changed.append("Hỏi đáp onboarding")
    stress_path = reports / "stress.json"
    if stress_path.exists() and main:
        line = summary_line(json.loads(stress_path.read_text(encoding="utf-8"))["levels"])
        if line:
            lines = [ln for ln in lines if not ln.startswith(f"| {STRESS_ROW}")]
            after = max(
                i for i, ln in enumerate(lines) if ln.startswith(("| Agent trả lời đúng", "| Token và thời gian"))
            )
            lines.insert(after + 1, f"| {STRESS_ROW} | {line} ([reports/stress.md](reports/stress.md)) |")
            changed.append("Stress test")
    trap_path = reports / "cau_bay.json"
    if trap_path.exists() and main:
        trap = json.loads(trap_path.read_text(encoding="utf-8"))
        if reviewed(trap):  # no number before a person has read every answer
            held, n = score(trap)["all"]
            lines = [ln for ln in lines if not ln.startswith(f"| {TRAP_ROW}")]
            above = ("| Agent trả lời đúng", "| Token và thời gian", f"| {STRESS_ROW}")
            after = max(i for i, ln in enumerate(lines) if ln.startswith(above))
            lines.insert(
                after + 1,
                f"| {TRAP_ROW} | Không bị lừa {held}/{n} câu, tôi đọc lại từng câu "
                "([reports/cau_bay.md](reports/cau_bay.md)) |",
            )
            changed.append("Câu hỏi bẫy")
    refined = reports / "loc_gop.json"
    if refined.exists() and main:
        _replace_section(lines, rulereport.HEADING, rulereport.section(json.loads(refined.read_text(encoding="utf-8"))))
        changed.append("Lọc và gộp rule")
    versus = table(reports) if main else []
    if versus:
        _replace_section(lines, HEADING, versus)
        changed.append("Trước và sau khi sửa agent")
    if human and part != "details":
        _set_row(
            lines,
            HUMAN_ROW,
            f"{human['read_min']} / {human['tool_min']} phút mỗi câu; đúng {human['read_ok']} / {human['tool_ok']} "
            f"({human['people']})",
        )
        changed.append("Bài kiểm tra với người thật")
    if attempt and tables:
        if not ev:
            raise ValueError("run `make eval` before recording an attempt")
        prf = f"{_pct(ev['precision'])} / {_pct(ev['recall'])} / {_pct(ev['f1'])}"
        n = _add_attempt(lines, ATTEMPTS_HEADER, f"{attempt} | {model} | {prf} | {tokens}")
        changed.append(f"Lần thử {n}")
    if qa_attempt and tables:
        if not qa_path.exists():
            raise ValueError("run `make eval-qa` before recording a question-answering attempt")
        qa = json.loads(qa_path.read_text())["summary"]
        row = f"{qa_attempt} | {qa.get('model')} | {qa['correct']}/{qa['questions']} | {_pct(qa.get('citation_hit_rate'))}"
        n = _add_attempt(lines, QA_ATTEMPTS_HEADER, row)
        changed.append(f"Lần thử hỏi đáp {n}")
    if video and part != "details":
        lines = [ln for ln in lines if not ln.startswith("Video demo")]
        title = next(i for i, ln in enumerate(lines) if ln.startswith("# "))
        lines[title + 1 : title + 1] = ["", f"Video demo: {video}"]
        changed.append("Video")
    out = "\n".join(lines) + "\n"
    if part == "details":  # this page is one folder down
        out = out.replace("](reports/", "](../reports/")
    return re.sub(r"\n{3,}", "\n\n", out), changed
