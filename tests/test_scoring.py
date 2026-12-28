"""Citation check, matching rules with gold labels, scoring answers, and the data files in the repo."""

import json

import pytest
from fake import CARDDEMO, ROOT, RULE

from legacylens.citations import verify
from legacylens.evaluate import interval, load_rules, score
from legacylens.index import Index
from legacylens.qa import Question, load_questions, score_answer, summarize
from legacylens.schema import Answer, BusinessRule, Citation, RuleSet


def test_citation_check_catches_wrong_lines(idx):
    good = BusinessRule.model_validate(RULE)
    assert verify(good, idx)["valid"]
    wrong = BusinessRule.model_validate({**RULE, "citations": [{"program": "PAYCHK", "start_line": 1, "end_line": 3}]})
    assert "none of the rule" in verify(wrong, idx)["problems"][0]
    past = BusinessRule.model_validate(
        {**RULE, "citations": [{"program": "PAYCHK", "start_line": 30, "end_line": 400}]}
    )
    problems = " ".join(verify(past, idx)["problems"])
    assert "past the end" in problems and "wider than" in problems
    assert not verify(Citation(program="NOPE", start_line=1, end_line=1), idx)["valid"]
    with pytest.raises(ValueError):
        Citation(program="PAYCHK", start_line=5, end_line=4)


def test_interval_is_wide_for_a_small_set_and_stays_between_0_and_1():
    assert interval(12, 20) == "39%-78%" and interval(1200, 2000) == "58%-62%"
    assert interval(7, 7).endswith("-100%") and interval(0, 7).startswith("0%-") and interval(0, 0) == "-"


def test_scoring_is_one_to_one_and_rejects_wide_citations():
    gold = [
        BusinessRule.model_validate(RULE),
        BusinessRule.model_validate(
            {**RULE, "id": "G2", "citations": [{"program": "PAYCHK", "start_line": 33, "end_line": 34}]}
        ),
    ]
    exact = BusinessRule.model_validate({**RULE, "id": "P1"})
    dup = BusinessRule.model_validate({**RULE, "id": "P2"})
    wide = BusinessRule.model_validate(
        {**RULE, "id": "P3", "citations": [{"program": "PAYCHK", "start_line": 1, "end_line": 36}]}
    )
    other = BusinessRule.model_validate(
        {**RULE, "id": "P4", "program": "MENU01", "citations": [{"program": "MENU01", "start_line": 9, "end_line": 12}]}
    )
    r = score(gold, [exact, dup, wide, other])
    assert r["programs"] == ["PAYCHK"] and r["predicted"] == 3  # MENU01 has no gold, not scored
    assert r["matched"] == 1 and r["precision"] == pytest.approx(1 / 3, abs=1e-3) and r["recall"] == 0.5
    assert r["missed"] == ["G2"] and set(r["extra"]) == {"P2", "P3"}


def test_load_rules_formats(tmp_path):
    (tmp_path / "rules").mkdir()
    rs = RuleSet(program="PAYCHK", purpose="x", rules=[BusinessRule.model_validate(RULE)])
    (tmp_path / "rules/PAYCHK.json").write_text(rs.model_dump_json())
    (tmp_path / "rules/PAYCHK.check.json").write_text("[]")
    (tmp_path / "g.jsonl").write_text(json.dumps(RULE) + "\n\n")
    assert len(load_rules(tmp_path / "rules")) == 1 and len(load_rules(tmp_path / "g.jsonl")) == 1


def test_qa_scoring():
    q = Question(
        id="Q",
        question="?",
        keywords=[["5000"], ["reject", "flag"]],
        expected=[Citation(program="PAYCHK", start_line=27, end_line=30)],
    )
    good = Answer(
        answer="Amounts over 5000 are flagged.", citations=[Citation(program="PAYCHK", start_line=28, end_line=28)]
    )
    wrong_lines = Answer(
        answer="Amounts over 5000 are flagged.", citations=[Citation(program="PAYCHK", start_line=1, end_line=2)]
    )
    missing_kw = Answer(answer="Amounts over 5000.", citations=good.citations)
    rows = [score_answer(q, a) for a in (good, wrong_lines, missing_kw)]
    assert [r["correct"] for r in rows] == [True, False, False]
    assert rows[2]["keyword_groups_matched"] == "1/2"
    no_expected = Question(id="Q2", question="?", keywords=[["PAYCHK"]])
    assert score_answer(no_expected, Answer(answer="PAYCHK", citations=[]))["correct"] is True
    s = summarize(rows)
    assert s["correct"] == 1 and s["citation_hit_rate"] == pytest.approx(2 / 3, abs=1e-3)


def test_numeric_keywords_match_whole_numbers():
    q = Question(id="Q", question="?", keywords=[["4"]])
    assert not score_answer(q, Answer(answer="see line 42"))["keywords_ok"]
    assert score_answer(q, Answer(answer="it ends with RETURN-CODE 4."))["keywords_ok"]


def test_shipped_data_files_parse():
    gold = load_rules(ROOT / "gold/rules.jsonl")
    assert len(gold) >= 45 and len({g.id for g in gold}) == len(gold)
    qs = load_questions(ROOT / "onboarding/questions.jsonl")
    assert len(qs) == 20 and all(q.keywords for q in qs)


@pytest.mark.skipif(not CARDDEMO.exists(), reason="run `make data` first")
def test_gold_and_questions_cite_real_lines():
    real = Index.build(CARDDEMO)
    assert all(verify(r, real)["valid"] for r in load_rules(ROOT / "gold/rules.jsonl"))
    for q in load_questions(ROOT / "onboarding/questions.jsonl"):
        assert all(verify(c, real)["valid"] for c in q.expected), q.id
