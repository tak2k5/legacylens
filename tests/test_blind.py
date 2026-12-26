"""Grading the timed test by hand: mixed answers, no hint of who had LegacyLens, nothing lost after a break."""

import csv
from pathlib import Path

import pytest

from legacylens.blind import grade_blind
from legacylens.exam import READ, TOOL, Exam, paper, parts, questions_in, summary
from legacylens.index import Index
from legacylens.qa import load_questions

ROOT = Path(__file__).parent.parent
APP = ROOT / "data/carddemo/app"


@pytest.mark.skipif(not APP.exists(), reason="needs make data")
def test_blind_grading_mixes_hides_the_method_and_resumes(tmp_path):
    bank, idx = load_questions(ROOT / "onboarding/ngan_hang.jsonl"), Index.build(APP)
    ex = Exam(tmp_path)
    for person in ("1", "2"):
        qs = paper(bank, person)
        for t, (method, part) in enumerate(parts(person)):
            ex.start(person, method, now=1000.0 * t)
            answers = {q.id: f"ans {'right' if method == TOOL else 'wrong'}" for q in questions_in(qs, part)}
            if method == READ:
                answers[questions_in(qs, part)[0].id] = ""  # left empty: wrong without asking
            ex.submit(person, method, part, answers, now=1000.0 * t + 300, questions=qs)

    shown = []

    def run(replies):
        it = iter(replies)
        return grade_blind(tmp_path, bank, idx, ask=lambda _: next(it), say=shown.append)

    assert run(["x", "c", "s", "u", "s", "q"]) == 17  # 18 written answers; the first one was graded, undone, redone
    assert summary(tmp_path / "ket_qua_bam_gio.csv") is None

    def honest(_):
        return "đ" if "right" in shown[-1] else "s"

    assert grade_blind(tmp_path, bank, idx, ask=honest, say=shown.append) == 0
    text = "\n".join(shown).lower()
    assert "người 1" not in text and "cách 2" not in text  # nothing tells who or which part
    with (tmp_path / "ket_qua_bam_gio.csv").open(encoding="utf-8") as f:
        rows = {(r["nguoi"], r["cach"]): r for r in csv.DictReader(f)}
    assert len(rows) == 4 and rows["1", READ]["giay"] == "300"
    assert rows["1", READ]["dung"] == rows["2", READ]["dung"] == "0"
    assert int(rows["1", TOOL]["dung"]) + int(rows["2", TOOL]["dung"]) in (9, 10)  # the first one was called wrong
    assert run([]) == 0 and "Không còn phần nào" in shown[-1]
    assert len((tmp_path / "ket_qua_bam_gio.csv").read_text(encoding="utf-8").splitlines()) == 5  # not written twice
