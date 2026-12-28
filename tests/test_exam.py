"""The timed test with people: papers, clock, blind summary, question bank."""

from pathlib import Path

import pytest
from fake import CARDDEMO

from legacylens.citations import verify
from legacylens.index import Index

BANK = Path(__file__).parent.parent / "onboarding/ngan_hang.jsonl"


def test_written_answers_are_split_by_question():
    from legacylens.blind import parse_answers

    text = "Người 1, chỉ đọc code, Q01-Q05, 60 giây\nQ01: limit is 5000\nCâu 2 - no idea\n  still no idea\n"
    assert parse_answers(text) == {"Q01": "limit is 5000", "Q02": "no idea still no idea"}


def test_exam_keeps_the_clock_and_writes_answers_for_grading(tmp_path):
    from legacylens.blind import parse_answers
    from legacylens.exam import Exam, parts

    assert parts("1") == [("1", "Q01-Q05"), ("2", "Q06-Q10")] and parts("2")[0] == ("1", "Q06-Q10")
    ex = Exam(tmp_path)
    with pytest.raises(ValueError):
        ex.submit("1", "1", "Q01-Q10", {"Q01": "x"})
    assert ex.start("1", "1", now=100.0) == 100.0 and ex.start("1", "1", now=500.0) == 100.0  # reload keeps it
    row = ex.submit("1", "1", "Q01-Q10", {"Q02": "return code 4", "Q01": "100, 101\n102"}, now=700.0)
    assert row == {
        "nguoi": "1",
        "cach": "1",
        "cau": "Q01-Q10",
        "giay": "600",
        "file": "tra_loi/nguoi1_cach1.txt",
        "phut_dem_nguoc": "10",
        "cau_hoi_agent": "",
    }
    text = (tmp_path / row["file"]).read_text(encoding="utf-8")
    assert parse_answers(text)["Q02"] == "return code 4" and ex.is_done("1", "1") and not ex.is_done("1", "2")
    with pytest.raises(ValueError):
        ex.start("1", "1")


def test_exam_countdown_warns_but_keeps_measuring(tmp_path):
    from legacylens.exam import FIELDS, Exam

    ex = Exam(tmp_path)
    ex.start("2", "1", now=0.0, minutes=20)
    assert ex.minutes("2", "1") == 20 and ex.remaining("2", "1", now=60.0) == 1140
    assert ex.remaining("2", "1", now=1500.0) == -300  # time is up: the overrun is still counted, never cut off
    with pytest.raises(ValueError):
        ex.start("2", "2", minutes=0)
    old = tmp_path / "bai_lam.csv"  # a log from the version without the countdown column still appends cleanly
    old.write_text("nguoi,cach,cau,giay,file\n", encoding="utf-8")
    assert ex.submit("2", "1", "Q11-Q20", {"Q11": "x"}, now=1500.0)["giay"] == "1500"
    assert ex.done()[0]["file"] == "tra_loi/nguoi2_cach1.txt" and FIELDS[-1] == "cau_hoi_agent"


def test_exam_summary_compares_both_methods_only_when_both_are_graded(tmp_path):
    from legacylens.exam import summary

    f = tmp_path / "ket_qua_bam_gio.csv"
    assert summary(f) is None
    f.write_text("nguoi,cach,cau,giay,dung\n1,1,Q01-Q10,1500,4\n", encoding="utf-8")
    assert summary(f) is None  # one side only: nothing to compare yet
    f.write_text(f.read_text(encoding="utf-8") + "1,2,Q11-Q20,600,8\n", encoding="utf-8")
    s = summary(f)
    assert s["1"] == {"phut_moi_cau": 2.5, "dung": 4, "tong": 10} and s["2"]["phut_moi_cau"] == 1.0
    assert s["2"]["dung"] == 8 and s["nguoi"] == 1 and (s["paired"], s["faster"], s["better"]) == (1, 1, 1)


def test_exam_scales_to_a_group_and_draws_the_comparison(tmp_path):
    from legacylens.exam import parts, report_markdown, summary

    assert parts("3") == parts("1") and parts("20") == parts("2")
    with pytest.raises(ValueError):
        parts("31")
    f = tmp_path / "ket_qua_bam_gio.csv"
    f.write_text(
        "nguoi,cach,cau,giay,dung\n1,1,Q01-Q10,1500,4\n1,2,Q11-Q20,600,8\n2,1,Q11-Q20,1200,5\n2,2,Q01-Q10,1300,5\n"
        "3,1,Q01-Q10,900,3\n",
        encoding="utf-8",
    )
    s = summary(f)
    assert s["nguoi"] == s["paired"] == 2 and s["mot_phan"] == 1 and s["faster"] == 1 and s["better"] == 1
    assert (s["1"]["dung"], s["1"]["tong"]) == (9, 20)  # person 3 did one part only: left out of the totals
    md = report_markdown(s)
    assert md.count("xychart-beta") == 3 and 'x-axis ["Người 1", "Người 2"]' in md
    assert "| 3 | 1.5 | 3/10 | - | - |" in md


def test_question_bank_has_ten_questions_for_each_of_the_five_programs():
    from legacylens.qa import load_questions

    bank = load_questions(BANK)
    per: dict[str, list] = {}
    for q in bank:
        assert q.id.startswith(f"{q.program}-") and [e.program for e in q.expected] == [q.program], q.id
        per.setdefault(q.program, []).append(q.id)
    assert len(bank) == 50 == len({q.id for q in bank}) and len(per) == 5
    assert all(len(ids) == 10 for ids in per.values())


@pytest.mark.skipif(not CARDDEMO.exists(), reason="run `make data` first")
def test_question_bank_answers_are_in_the_cited_lines():
    """Every keyword group of the answer key appears in the cited code, so a question can be answered from it."""
    from legacylens.qa import load_questions

    real = Index.build(CARDDEMO)
    for q in load_questions(BANK):
        assert all(verify(c, real)["valid"] for c in q.expected), q.id
        e = q.expected[0]
        text = "\n".join(t for _, t in real.read_lines(real.program(e.program).path, e.start_line, e.end_line))
        for group in q.keywords:
            assert any(w.lower() in text.lower() for w in group), (q.id, group)


def test_exam_paper_keeps_the_two_parts_on_different_programs_and_records_it(tmp_path):
    from legacylens.blind import parse_answers
    from legacylens.exam import Exam, paper, paper_from_text, questions_in
    from legacylens.qa import load_questions

    bank = load_questions(BANK)
    p1 = paper(bank, "1", seed="s")
    assert [q.id for q in p1] == [f"Q{i:02d}" for i in range(1, 11)]
    for n in range(1, 31):
        p = paper(bank, str(n), seed="s")
        first, second = ({q.program for q in questions_in(p, half)} for half in ("Q01-Q05", "Q06-Q10"))
        assert len(first) == len(second) == 2 and not first & second  # nothing read in one part helps in the other
        assert len({q.bank_id for q in p}) == 10
    assert all(q.program in q.question for q in p1)  # can be pasted into Hỏi đáp as is
    for n in range(1, 31):
        assert sum(q.topic == "transid" for q in paper(bank, str(n), seed="s")) <= 1
    assert paper(bank, "1", seed="s") == p1  # a reload shows the same paper
    assert paper(bank, "2", seed="s") == p1  # testers 1 and 2 answer the same questions with the methods swapped
    assert [q.bank_id for q in paper(bank, "3", seed="s")] != [q.bank_id for q in p1]
    assert [q.bank_id for q in paper(bank, "1", seed="t")] != [q.bank_id for q in p1]
    with pytest.raises(ValueError):
        paper(bank, "31")
    ex = Exam(tmp_path)
    ex.start("1", "2", now=0.0)
    row = ex.submit("1", "2", "Q06-Q10", {"Q06": "x"}, now=60.0, questions=p1, asked_agent=4)
    text = (tmp_path / row["file"]).read_text(encoding="utf-8")
    back = paper_from_text(text, bank)
    assert back == questions_in(p1, "Q06-Q10") and parse_answers(text) == {"Q06": "x"} and row["cau_hoi_agent"] == "4"
    assert paper_from_text("Q01: no paper line", bank) is None
    with pytest.raises(ValueError):
        paper_from_text("Đề: Q01=NOPE-01", bank)


def test_five_question_parts_are_summarised_with_a_plain_conclusion(tmp_path):
    from legacylens.exam import headline, part_range, report_markdown, summary

    assert part_range("Q06-Q10") == (6, 10) and part_range("Q11-Q20") == (11, 20)
    with pytest.raises(ValueError):
        part_range("Q10-Q01")
    f = tmp_path / "ket_qua_bam_gio.csv"
    rows = ["nguoi,cach,cau,giay,dung"]
    for n in range(1, 7):  # read: 3 min per question, 2/5 right; LegacyLens: 1.5 min, 4/5 right
        rows += [f"{n},1,Q01-Q05,900,2", f"{n},2,Q06-Q10,450,4"]
    f.write_text("\n".join(rows) + "\n", encoding="utf-8")
    s = summary(f)
    assert s["1"] == {"phut_moi_cau": 3.0, "dung": 12, "tong": 30} and s["2"]["phut_moi_cau"] == 1.5
    line = headline(s)
    assert "nhanh hơn 50% (3.0 → 1.5 phút mỗi câu)" in line and "đúng nhiều hơn 40 điểm %" in line
    assert "6 người nhanh hơn" in line and "chưa đủ" not in line
    assert "| 1 | 3.0 | 2/5 | 1.5 | 4/5 |" in report_markdown(s)
    f.write_text("\n".join(rows[:3]) + "\n", encoding="utf-8")
    assert "chưa đủ để kết luận" in headline(summary(f))


def test_exam_draft_survives_a_reload_and_goes_away_on_submit(tmp_path):
    from legacylens.exam import Exam

    ex = Exam(tmp_path)
    ex.save_draft("3", "1", {"Q01": "x"})  # not started: nothing to keep
    assert ex.load_draft("3", "1") == {"answers": {}, "asked": []} and not ex.in_progress("3", "1")
    ex.start("3", "1", now=0.0)
    assert ex.in_progress("3", "1")
    ex.save_draft("3", "1", {"Q01": "COSGN00C", "Q02": ""}, asked=["Q02", "Q02"])
    assert ex.load_draft("3", "1") == {"answers": {"Q01": "COSGN00C", "Q02": ""}, "asked": ["Q02"]}
    ex.submit("3", "1", "Q01-Q05", {"Q01": "COSGN00C"}, now=60.0)
    assert ex.load_draft("3", "1")["answers"] == {} and not ex.in_progress("3", "1")
    ex.save_draft("3", "1", {"Q01": "late"})  # after submit: ignored
    assert ex.load_draft("3", "1")["answers"] == {}


def test_warm_for_n_people_covers_exactly_their_part_two(monkeypatch):
    from legacylens.exam import TOOL, paper, part_two_ids, parts, questions_in
    from legacylens.qa import load_questions

    monkeypatch.setenv("LEGACYLENS_EXAM_SEED", "123456")
    bank = load_questions(Path(__file__).parent.parent / "onboarding/ngan_hang.jsonl")
    ids = part_two_ids(bank, 20)
    for n in range(1, 21):
        tool_part = dict(parts(str(n)))[TOOL]
        assert {q.bank_id for q in questions_in(paper(bank, str(n)), tool_part)} <= ids
    assert part_two_ids(bank, 1) <= ids and len(part_two_ids(bank, 1)) == 5
    assert ids <= {q.id for q in bank} and len(ids) <= 100
