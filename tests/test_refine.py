"""The step after extraction: drop rules that decide nothing, merge the branches of one IF or EVALUATE."""

import json

import pytest

from legacylens.cli import main
from legacylens.index import Index
from legacylens.readme import fill
from legacylens.refine import blocks, refine, status_fields
from legacylens.rulereport import HEADING, build, to_table
from legacylens.schema import BusinessRule, Citation, RuleSet

BODY = """
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO01.
       PROCEDURE DIVISION.
       1000-CHECK.
           EVALUATE TRUE
               WHEN ORD-ID = SPACES
                   MOVE 'NEED ID' TO WS-MSG
               WHEN ORD-QTY = ZERO
                   MOVE 'NEED QTY' TO WS-MSG
               WHEN OTHER
                   CONTINUE
           END-EVALUATE.
           IF ORD-AMT > CUST-LIMIT
               MOVE 205 TO WS-REASON
           ELSE
               COMPUTE CUST-BAL = CUST-BAL + ORD-AMT.
           MOVE 'IF THIS THEN' TO WS-TEXT.
           IF ORDFILE-STATUS = '00'
               MOVE 0 TO APPL-RESULT
           END-IF.
"""


def _rule(start, end, condition, outcome="X", kind="validation"):
    return BusinessRule(
        id="DEMO01-R9",
        program="DEMO01",
        kind=kind,
        summary=f"Rule at {start}.",
        condition=condition,
        outcome=outcome,
        citations=[Citation(program="DEMO01", start_line=start, end_line=end)],
    )


def _index(tmp_path):
    (tmp_path / "cbl").mkdir()
    (tmp_path / "cbl" / "DEMO01.cbl").write_text(BODY.lstrip("\n"), encoding="utf-8")
    return Index.build(tmp_path)


def _refine(tmp_path, *rules):
    return refine(RuleSet(program="DEMO01", purpose="p", rules=list(rules)), _index(tmp_path))


def test_blocks_end_at_end_if_or_at_the_period(tmp_path):
    assert blocks(_index(tmp_path).program("DEMO01")) == [(5, 12), (13, 16), (18, 20)]


def test_branches_of_one_block_become_one_rule_with_every_citation(tmp_path):
    out, removed = _refine(
        tmp_path,
        _rule(6, 7, "ORD-ID = SPACES", "NEED ID"),
        _rule(8, 9, "ORD-QTY = ZERO", "NEED QTY"),
        _rule(13, 14, "ORD-AMT > CUST-LIMIT", "WS-REASON = 205"),
        _rule(15, 16, None, "CUST-BAL = CUST-BAL + ORD-AMT", kind="calculation"),
    )
    assert [r.id for r in out.rules] == ["DEMO01-R1", "DEMO01-R2"]
    first, second = out.rules
    assert [(c.start_line, c.end_line) for c in first.citations] == [(6, 7), (8, 9)]
    assert first.condition == "(1) ORD-ID = SPACES (2) ORD-QTY = ZERO"
    assert first.outcome == "(1) NEED ID (2) NEED QTY"
    assert second.condition == "(1) ORD-AMT > CUST-LIMIT (2) always"
    assert removed["merged"] == 2


def test_rules_without_a_business_decision_are_dropped(tmp_path):
    out, removed = _refine(
        tmp_path,
        _rule(10, 11, "OTHER", "CONTINUE"),
        _rule(17, 17, None, "WS-TEXT = 'IF THIS THEN'"),  # the IF is inside a string
        _rule(18, 20, "APPL-RESULT = 0", "APPL-RESULT = 0"),
        _rule(13, 14, "ORD-AMT > CUST-LIMIT AND APPL-RESULT = 0", "WS-REASON = 205"),
    )
    assert [r.citations[0].start_line for r in out.rules] == [13]
    assert removed == {"does nothing": 1, "no decision": 1, "file status": 1, "merged": 0}


def test_status_fields_come_from_the_declarations(tmp_path):
    (tmp_path / "cbl").mkdir()
    (tmp_path / "cbl" / "DEMO02.cbl").write_text(
        """       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO02.
       ENVIRONMENT DIVISION.
           SELECT ORDFILE ASSIGN TO ORDFILE
                  FILE STATUS IS WS-ORD-ST.
       WORKING-STORAGE SECTION.
       01  WS-ORD-ST            PIC XX.
           88  WS-ORD-OK        VALUE '00'.
       01  ACCT-ACTIVE-STATUS   PIC X.
           88  ACCT-IS-ACTIVE   VALUE 'Y'.
""",
        encoding="utf-8",
    )
    names = status_fields(Index.build(tmp_path).program("DEMO02"))
    assert {"WS-ORD-ST", "WS-ORD-OK"} <= names
    assert not {"ACCT-ACTIVE-STATUS", "ACCT-IS-ACTIVE"} & names


def test_a_missing_record_is_a_business_case(tmp_path):
    out, _ = _refine(tmp_path, _rule(18, 20, "IO-STATUS = '23'"), _rule(18, 20, "IO-STATUS NOT = '23'"))
    assert [r.condition for r in out.rules] == ["IO-STATUS = '23'"]


def test_the_input_is_not_changed(tmp_path):
    rules = RuleSet(program="DEMO01", purpose="p", rules=[_rule(6, 7, "ORD-ID = SPACES"), _rule(8, 9, "ORD-QTY = 0")])
    before = rules.model_dump_json()
    refine(rules, _index(tmp_path))
    assert rules.model_dump_json() == before


def test_report_puts_unseen_programs_first_and_refuses_a_missing_program(tmp_path):
    idx = _index(tmp_path)
    gold = [_rule(5, 12, "x")]
    raw = [_rule(6, 7, "ORD-ID = SPACES"), _rule(8, 9, "ORD-QTY = ZERO"), _rule(17, 17, None)]
    done, _ = refine(RuleSet(program="DEMO01", purpose="p", rules=raw), idx)
    result = build({"dev": gold, "new": gold}, raw, done.rules, idx)
    assert (result["new"]["raw"]["matched"], result["new"]["raw"]["predicted"]) == (0, 3)
    assert result["new"]["refined"]["f1"] == 1.0
    rows = to_table(result)
    assert "Chưa dùng để chỉnh" in rows[2] and "Đã dùng để chỉnh" in rows[3]
    with pytest.raises(RuntimeError, match="DEMO01"):
        build({"dev": gold, "new": gold}, [], [], idx)


def test_refine_command_keeps_the_raw_rules_and_readme_shows_the_table(tmp_path, capsys):
    _index(tmp_path)
    raw, out, reports = tmp_path / "rules_goc", tmp_path / "rules", tmp_path / "reports"
    raw.mkdir()
    rules = RuleSet(program="DEMO01", purpose="p", rules=[_rule(6, 7, "ORD-ID = SPACES"), _rule(8, 9, "ORD-QTY = 0")])
    (raw / "DEMO01.json").write_text(rules.model_dump_json(), encoding="utf-8")
    src = ["--src", str(tmp_path)]
    main([*src, "refine", "--raw", str(raw), "--out", str(out)])
    assert "2 -> 1 rules" in capsys.readouterr().out
    assert len(json.loads((raw / "DEMO01.json").read_text())["rules"]) == 2
    gold = tmp_path / "gold.jsonl"
    gold.write_text(_rule(5, 12, "x").model_dump_json() + "\n", encoding="utf-8")
    both = ["--gold", str(gold), "--pred", str(out)]
    main([*src, "rule-report", *both, "--new-gold", str(gold), "--raw", str(raw), "--out", str(reports / "loc_gop.md")])
    main([*src, "eval", *both, "--out", str(reports / "eval.md")])
    page = "# T\n\n| Precision / Recall / F1 | x |\n| Trích dẫn qua kiểm tra | x |\n\n## Cách chấm\n"
    text, _ = fill(page, reports)
    assert "100.0% / 100.0% / 100.0% trên 1 chương trình chưa dùng để chỉnh" in text
    again, _ = fill(text, reports)
    assert again == text and text.count(HEADING) == 1
