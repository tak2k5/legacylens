"""The timed onboarding test, taken by a tester in the UI instead of over a shared screen.

Each person does two parts of 5 questions: one by reading the code only, one with LegacyLens. The 10 questions are
drawn at random from the bank (onboarding/ngan_hang.jsonl: 5 programs, 10 questions each). Each part is about its own
two programs, so nothing read in the first part helps in the second. Testers 1 and 2, 3 and 4, ... share a paper and
swap its halves, so every question is answered once with each method. The draw is fixed per pair and seed, so a page
reload shows the same paper, and the answer file records which bank question each Qnn was. The clock starts when the tester presses Start and is kept
in a file, so a page reload does not reset it. Submitting writes the answers (Q01: ...) for `make grade-blind` and one row
to onboarding/bai_lam.csv; the score is added later by the person running the test.
"""

from __future__ import annotations

import csv
import json
import os
import random
import re
import time
from pathlib import Path

from .qa import Question

READ, TOOL = "1", "2"  # same codes as onboarding/ket_qua_bam_gio.csv: 1 = read the code only, 2 = LegacyLens
METHOD_NAMES = {READ: "chỉ đọc code", TOOL: "dùng LegacyLens"}
FIELDS = ["nguoi", "cach", "cau", "giay", "file", "phut_dem_nguoc", "cau_hoi_agent"]
DEFAULT_MINUTES = 10  # countdown shown to the tester; it warns, it never cuts the tester off


MAX_PEOPLE = 30
BANK = "onboarding/ngan_hang.jsonl"
PER_PART = 5  # questions in each part; a person answers 2 * PER_PART in about 25 minutes
PER_PAPER = 2 * PER_PART
PROGRAMS_PER_PART = 2
HALVES = (f"Q01-Q{PER_PART:02d}", f"Q{PER_PART + 1:02d}-Q{PER_PAPER:02d}")
RE_PAPER = re.compile(r"^Đề:\s*(.+)$", re.M)


def parts(person: str) -> list[tuple[str, str]]:
    """[(method, question range)] in the order the person takes them.

    Odd numbers read the code for the first half (Q01-Q05) and use LegacyLens for the second; even numbers swap. The two
    share a paper, so a harder half counts once against each method.
    """
    if not (person.isdigit() and 1 <= int(person) <= MAX_PEOPLE):
        raise ValueError(f"person must be 1-{MAX_PEOPLE}")
    if int(person) % 2:
        return [(READ, HALVES[0]), (TOOL, HALVES[1])]
    return [(READ, HALVES[1]), (TOOL, HALVES[0])]


def part_range(part: str) -> tuple[int, int]:
    """'Q06-Q10' -> (6, 10)."""
    m = re.fullmatch(r"Q(\d{1,2})-Q(\d{1,2})", part.strip())
    if not m or int(m.group(1)) > int(m.group(2)):
        raise ValueError(f"part must look like Q01-Q05, got {part!r}")
    return int(m.group(1)), int(m.group(2))


def questions_in(questions: list[Question], part: str) -> list[Question]:
    a, b = part_range(part)
    return [q for q in questions if a <= int(q.id[1:]) <= b]


def exam_seed() -> str:
    """LEGACYLENS_EXAM_SEED in .env changes every paper; without it the draw is still per person."""
    return os.getenv("LEGACYLENS_EXAM_SEED", "legacylens")


def _on_paper(q: Question, qid: str) -> Question:
    """The question as printed on a paper: renumbered, keeping its bank id."""
    return q.model_copy(update={"id": qid, "bank_id": q.id})


def paper(bank: list[Question], person: str, seed: str | None = None) -> list[Question]:
    """The person's questions as Q01-Q10, drawn at random but repeatable, the same for both people of a pair.

    Each half is about PROGRAMS_PER_PART programs that the other half does not touch. Questions sharing a topic (the CICS
    transaction ID of a screen, asked for every screen) appear once at most.
    """
    parts(person)  # validates the number
    by_program: dict[str, list[Question]] = {}
    for q in bank:
        by_program.setdefault(q.program or q.id.rsplit("-", 1)[0], []).append(q)
    need = 2 * PROGRAMS_PER_PART
    if len(by_program) < need:
        raise ValueError(f"the bank needs {need} programs, it has {len(by_program)}")
    rng = random.Random(f"{exam_seed() if seed is None else seed}:{(int(person) + 1) // 2}")
    programs, picked, topics = rng.sample(sorted(by_program), need), [], set()
    for i in range(PER_PAPER):
        half = i // PER_PART
        # questions 1-3 of a half are about its first program, 4-5 about the second
        p = programs[half * PROGRAMS_PER_PART + i % PER_PART * PROGRAMS_PER_PART // PER_PART]
        q = rng.choice([q for q in by_program[p] if q not in picked and (q.topic is None or q.topic not in topics)])
        topics.add(q.topic)
        picked.append(q)
    return [_on_paper(q, f"Q{i:02d}") for i, q in enumerate(picked, 1)]


def part_two_ids(bank: list[Question], people: int) -> set[str]:
    """Bank ids that testers 1 to `people` can send to LegacyLens, so `make warm` can skip the rest."""
    ids = set()
    for n in range(1, people + 1):
        questions = paper(bank, str(n))
        for method, part in parts(str(n)):
            if method == TOOL:
                ids |= {q.bank_id for q in questions_in(questions, part)}
    return ids


def paper_line(questions: list[Question]) -> str:
    """'Đề: Q01=COSGN00C-03 Q02=...', written into the answer file so grading never depends on the seed."""
    return "Đề: " + " ".join(f"{q.id}={q.bank_id}" for q in questions if q.bank_id)


def paper_from_text(text: str, bank: list[Question]) -> list[Question] | None:
    """The paper an answer file was written for, from its 'Đề:' line; None for files without one."""
    m = RE_PAPER.search(text[:2000])
    if not m:
        return None
    by_id = {q.id: q for q in bank}
    out = []
    for pair in m.group(1).split():
        qid, _, bid = pair.partition("=")
        if bid not in by_id:
            raise ValueError(f"{bid} is not in the question bank")
        out.append(_on_paper(by_id[bid], qid))
    return out


class Exam:
    def __init__(self, folder: str | Path = "onboarding"):
        self.folder = Path(folder)
        self.answers = self.folder / "tra_loi"
        self.log = self.folder / "bai_lam.csv"

    def _clock(self, person: str, method: str) -> Path:
        return self.answers / f".bat_dau_nguoi{person}_cach{method}"

    def done(self) -> list[dict]:
        if not self.log.exists():
            return []
        with self.log.open(encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def is_done(self, person: str, method: str) -> bool:
        return any(r["nguoi"] == person and r["cach"] == method for r in self.done())

    def _read_clock(self, person: str, method: str) -> tuple[float, int] | None:
        clock = self._clock(person, method)
        if not clock.exists():
            return None
        start, *rest = clock.read_text().split()
        return float(start), int(rest[0]) if rest else DEFAULT_MINUTES

    def _draft(self, person: str, method: str) -> Path:
        return self.answers / f".nhap_nguoi{person}_cach{method}.json"

    def save_draft(self, person: str, method: str, answers: dict[str, str], asked: list[str] | None = None) -> None:
        """Keep what the tester typed so far (and which questions they asked the agent), so a page reload loses
        nothing. Only while the part is open; the draft is deleted on submit."""
        if self.started(person, method) is None or self.is_done(person, method):
            return
        draft = {"answers": answers, "asked": sorted(set(asked or []))}
        self._draft(person, method).write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")

    def load_draft(self, person: str, method: str) -> dict:
        try:
            draft = json.loads(self._draft(person, method).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"answers": {}, "asked": []}
        return {"answers": dict(draft.get("answers", {})), "asked": list(draft.get("asked", []))}

    def in_progress(self, person: str, method: str) -> bool:
        """Started and not yet submitted."""
        return self.started(person, method) is not None and not self.is_done(person, method)

    def started(self, person: str, method: str) -> float | None:
        clock = self._read_clock(person, method)
        return clock[0] if clock else None

    def minutes(self, person: str, method: str) -> int:
        """The countdown the tester chose when pressing Start."""
        clock = self._read_clock(person, method)
        return clock[1] if clock else DEFAULT_MINUTES

    def remaining(self, person: str, method: str, now: float | None = None) -> int | None:
        """Seconds left on the countdown; negative once time is up (the overrun is still measured)."""
        start = self.started(person, method)
        if start is None:
            return None
        return round(self.minutes(person, method) * 60 - ((time.time() if now is None else now) - start))

    def start(self, person: str, method: str, now: float | None = None, minutes: int = DEFAULT_MINUTES) -> float:
        """Start the clock once; pressing Start again (or reloading the page) keeps the first time."""
        if self.is_done(person, method):
            raise ValueError(f"person {person} already submitted the part '{METHOD_NAMES[method]}'")
        old = self.started(person, method)
        if old is not None:
            return old
        self.answers.mkdir(parents=True, exist_ok=True)
        t = time.time() if now is None else now
        if not 1 <= int(minutes) <= 180:
            raise ValueError("countdown must be 1-180 minutes")
        self._clock(person, method).write_text(f"{t} {int(minutes)}")
        return t

    def submit(
        self,
        person: str,
        method: str,
        part: str,
        answers: dict[str, str],
        now: float | None = None,
        questions: list[Question] | None = None,
        asked_agent: int | None = None,
    ) -> dict:
        started = self.started(person, method)
        if started is None:
            raise ValueError("press Start before submitting")
        if self.is_done(person, method):
            raise ValueError("this part was already submitted")
        seconds = round((time.time() if now is None else now) - started)
        name = f"nguoi{person}_cach{method}.txt"
        body = [f"Người {person}, {METHOD_NAMES[method]}, {part}, {seconds} giây"]
        if questions:
            body.append(paper_line(questions_in(questions, part)))
        body.append("")
        body += [f"{qid}: {text.strip()}" for qid, text in sorted(answers.items())]
        (self.answers / name).write_text("\n".join(body) + "\n", encoding="utf-8")
        row = {
            "nguoi": person,
            "cach": method,
            "cau": part,
            "giay": str(seconds),
            "file": f"tra_loi/{name}",
            "phut_dem_nguoc": str(self.minutes(person, method)),
            "cau_hoi_agent": "" if asked_agent is None else str(asked_agent),
        }
        new = not self.log.exists()
        fields = FIELDS
        if not new:  # a log written by an older version keeps its own columns
            with self.log.open(encoding="utf-8") as f:
                fields = next(csv.reader(f), FIELDS)
        with self.log.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow(row)
        self._clock(person, method).unlink()
        self._draft(person, method).unlink(missing_ok=True)
        return row


def summary(path: str | Path = "onboarding/ket_qua_bam_gio.csv") -> dict | None:
    """Graded results per method: minutes per question and questions answered correctly.

    Only people graded both ways count: each person is compared with themselves, so someone who did one part only
    would tilt one side. Returns None until at least one person has both parts graded. `per_person` keeps everyone
    (the report shows a dash for a missing part); `nguoi` and `paired` count the people with both parts, `mot_phan`
    those with one part only, `faster` and `better` how many were faster / got more right with LegacyLens.
    """
    path = Path(path)
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    def n(r: dict) -> int:  # questions in that part, from its label
        a, b = part_range(r["cau"])
        return b - a + 1

    people: dict[str, dict] = {}
    for r in rows:
        people.setdefault(r["nguoi"], {})[r["cach"]] = {
            "phut_moi_cau": round(int(r["giay"]) / 60 / n(r), 1),
            "dung": int(r["dung"]),
            "tong": n(r),
            "giay": int(r["giay"]),
        }
    pairs = [p for p in people.values() if READ in p and TOOL in p]
    if not pairs:
        return None
    out: dict = {}
    for method in (READ, TOOL):
        asked = sum(p[method]["tong"] for p in pairs)
        out[method] = {
            "phut_moi_cau": round(sum(p[method]["giay"] for p in pairs) / 60 / asked, 1),
            "dung": sum(p[method]["dung"] for p in pairs),
            "tong": asked,
        }
    out["per_person"] = dict(sorted(people.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0))
    out["nguoi"] = out["paired"] = len(pairs)
    out["mot_phan"] = len(people) - len(pairs)
    out["faster"] = sum(p[TOOL]["phut_moi_cau"] < p[READ]["phut_moi_cau"] for p in pairs)
    out["better"] = sum(p[TOOL]["dung"] / p[TOOL]["tong"] > p[READ]["dung"] / p[READ]["tong"] for p in pairs)
    return out


MIN_PAIRS = 6  # below this, the page and the report say the group is too small to draw a conclusion


def headline(s: dict) -> str:
    """One sentence that says what the two numbers mean: how much faster, and how much more often right."""
    read, tool = s[READ], s[TOOL]
    pct = [round(100 * m["dung"] / m["tong"]) for m in (read, tool)]
    r, t = read["phut_moi_cau"], tool["phut_moi_cau"]
    if r and t != r:
        speed = f"{'nhanh' if t < r else 'chậm'} hơn {round(100 * abs(r - t) / r)}% ({r} → {t} phút mỗi câu)"
    else:
        speed = f"nhanh như nhau ({r} phút mỗi câu)"
    d = pct[1] - pct[0]
    right = f"đúng {'nhiều' if d > 0 else 'ít'} hơn {abs(d)} điểm %" if d else "đúng như nhau"
    out = (
        f"Khi dùng LegacyLens, người mới đọc CardDemo trả lời {speed} và {right} ({pct[0]}% → {pct[1]}% câu đúng). "
        f"Trong {s['paired']} người làm đủ hai phần, {s['faster']} người nhanh hơn và {s['better']} người đúng nhiều "
        "hơn khi dùng LegacyLens."
    )
    if s["paired"] < MIN_PAIRS:
        out += f" Mới có {s['paired']} người làm đủ hai phần, chưa đủ để kết luận (cần ít nhất {MIN_PAIRS})."
    return out


def report_markdown(s: dict) -> str:
    """reports/bai_kiem_tra.md: the comparison as GitHub-rendered Mermaid charts plus the per-person table."""
    read, tool = s[READ], s[TOOL]
    top_min = max(read["phut_moi_cau"], tool["phut_moi_cau"], 1) * 1.2
    pct = [round(100 * m["dung"] / m["tong"]) for m in (read, tool)]
    both = {k: p for k, p in s["per_person"].items() if READ in p and TOOL in p}  # a half-done person has no pair
    names = [f"Người {k}" for k in both]
    by = [[p[m]["phut_moi_cau"] for p in both.values()] for m in (READ, TOOL)]
    lines = [
        "# Bài kiểm tra onboarding với người thật",
        "",
        f"**{headline(s)}**",
        "",
        f"{s['nguoi']} người chưa từng đọc CardDemo. Mỗi người làm {PER_PART} câu khi chỉ đọc code và {PER_PART} câu khi dùng "
        "LegacyLens, rút ngẫu nhiên từ ngân hàng 50 câu, hai phần hỏi về các chương trình khác nhau. Phút mỗi câu đo "
        "tốc độ tìm ra câu trả lời; tỉ lệ câu đúng đo mức hiểu đúng code. Thời gian do giao diện tự bấm, số câu đúng do "
        "người chạy bài kiểm tra quyết định theo đáp án và code."
        + (f" {s['mot_phan']} người chỉ làm một phần nên không được tính." if s.get("mot_phan") else ""),
        "",
        f"- Chỉ đọc code: {read['phut_moi_cau']} phút mỗi câu, đúng {read['dung']}/{read['tong']} ({pct[0]}%)",
        f"- Dùng LegacyLens: {tool['phut_moi_cau']} phút mỗi câu, đúng {tool['dung']}/{tool['tong']} ({pct[1]}%)",
        f"- Trong {s['paired']} người làm đủ hai cách: {s['faster']} người nhanh hơn, {s['better']} người đúng nhiều "
        "hơn khi dùng LegacyLens",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Phút mỗi câu (thấp hơn là tốt hơn)"',
        '    x-axis ["Chỉ đọc code", "Dùng LegacyLens"]',
        f'    y-axis "phút" 0 --> {top_min:.1f}',
        f"    bar [{read['phut_moi_cau']}, {tool['phut_moi_cau']}]",
        "```",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Tỉ lệ câu đúng (%)"',
        '    x-axis ["Chỉ đọc code", "Dùng LegacyLens"]',
        '    y-axis "%" 0 --> 100',
        f"    bar [{pct[0]}, {pct[1]}]",
        "```",
        "",
        "Từng người làm đủ hai cách, phút mỗi câu: cột là chỉ đọc code, đường là dùng LegacyLens.",
        "",
        "```mermaid",
        "xychart-beta",
        "    x-axis [" + ", ".join(f'"{n}"' for n in names) + "]",
        f'    y-axis "phút" 0 --> {max(by[0] + by[1] + [1]) * 1.2:.1f}',
        "    bar [" + ", ".join(map(str, by[0])) + "]",
        "    line [" + ", ".join(map(str, by[1])) + "]",
        "```",
        "",
        "| Người | Chỉ đọc code: phút/câu | Chỉ đọc code: đúng | LegacyLens: phút/câu | LegacyLens: đúng |",
        "| --- | --- | --- | --- | --- |",
    ]
    for k, p in s["per_person"].items():
        cell = [
            (f"{p[m]['phut_moi_cau']}", f"{p[m]['dung']}/{p[m]['tong']}") if m in p else ("-", "-")
            for m in (READ, TOOL)
        ]
        lines.append(f"| {k} | {cell[0][0]} | {cell[0][1]} | {cell[1][0]} | {cell[1][1]} |")
    return "\n".join(lines) + "\n"
