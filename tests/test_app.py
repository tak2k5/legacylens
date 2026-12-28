"""Commands, design documents, saved answers and the MCP server."""

import json

import pytest
import streamlit as st
from fake import CARDDEMO, FIX, ROOT, RULE, FakeClient, read, text_msg
from streamlit.testing.v1 import AppTest

from legacylens.agent import Agent
from legacylens.answers import AnswerCache, ask_item, measured_answers
from legacylens.citations import verify
from legacylens.cli import main
from legacylens.docgen import render
from legacylens.index import Index
from legacylens.schema import BusinessRule, RuleSet
from legacylens.tools import Toolbox


@pytest.mark.skipif(not CARDDEMO.exists(), reason="run `make data` first")
def test_measured_answers_are_the_twenty_scored_ones_with_checked_citations():
    items = measured_answers(Index.build(CARDDEMO), ROOT / "onboarding/questions.jsonl", ROOT / "reports/eval_qa.json")
    saved = json.loads((ROOT / "reports/eval_qa.json").read_text(encoding="utf-8"))["summary"]
    assert len(items) == saved["questions"] and sum(x["correct"] for x in items) == saved["correct"]
    assert all(c["ok"] for x in items if x["correct"] for c in x["citations"])
    assert measured_answers(Index.build(FIX), report="missing.json") == []


@pytest.mark.skipif(not CARDDEMO.exists(), reason="run `make data` first")
def test_page_shows_ready_answers_and_scores_except_on_the_machine_that_runs_the_timed_test(monkeypatch):
    monkeypatch.chdir(ROOT)
    for seed, shown in [("", True), ("123456", False)]:
        monkeypatch.setenv("LEGACYLENS_EXAM_SEED", seed)
        st.cache_data.clear()
        page = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        assert not page.exception and len(page.tabs) == (4 if shown else 3)
        assert ("Xem ngay, không cần nối mô hình" in [h.value for h in page.subheader]) is shown
        assert any(b.key.startswith("dq-") for b in page.button) is shown
        assert any("| F1 |" in m.value for m in page.markdown) is shown
        if shown:
            for view, text in [("50 nhãn cạnh code", "Điều kiện"), ("36 câu hỏi bẫy", "31 trên 36")]:
                next(r for r in page.radio if r.label == "Xem").set_value(view).run()
                assert not page.exception and any(text in m.value for m in page.markdown)


def test_a_document_with_rules_is_not_replaced_by_one_without(tmp_path, capsys):
    doc = tmp_path / "PAYCHK.vi.md"
    doc.write_text("has rules")
    main(["--src", str(FIX), "doc", "PAYCHK", "--rules", str(tmp_path / "none"), "--out", str(tmp_path)])
    assert doc.read_text() == "has rules" and "kept as it is" in capsys.readouterr().out


def test_answer_cache_returns_a_repeated_question_at_once_per_model(idx, tmp_path):
    answer = {"answer": "PAYCHK flags payments over 5000.", "citations": RULE["citations"]}
    client = FakeClient([read(), text_msg(json.dumps(answer))])
    item = ask_item(Agent(idx, client=client, model="fake"), "Which payments does PAYCHK flag?")
    assert item["citations"][0]["ok"] and item["vi"] is None
    AnswerCache(tmp_path / "c.jsonl").put("Which payments does PAYCHK flag?", "m", item)
    (tmp_path / "c.jsonl").open("a").write('{"key": "cut by ctrl+c"')  # a half-written line is skipped
    again = AnswerCache(tmp_path / "c.jsonl")
    assert again.get("which payments  does PAYCHK flag?", "m")["cached"] is True
    assert again.get("Which payments does PAYCHK flag?", "other-model") is None


@pytest.mark.parametrize("lang,heading", [("vi", "Quy tắc nghiệp vụ"), ("en", "Business rules")])
def test_docgen(idx, lang, heading):
    rs = RuleSet(program="PAYCHK", purpose="Checks payments.", rules=[BusinessRule.model_validate(RULE)])
    md = render(idx, "PAYCHK", rs, [verify(r, idx) for r in rs.rules], lang=lang, link_base="src/")
    assert heading in md and "src/cbl/PAYCHK.cbl#L27-L30" in md and "PROD.PAY.DAILY" in md
    assert "```mermaid" in md and "PAYJOB" in md
    assert "Chưa trích xuất" in render(idx, "PAYCHK", lang="vi")


def test_cli_offline_commands(tmp_path, capsys):
    gold = tmp_path / "gold.jsonl"
    gold.write_text(json.dumps(RULE) + "\n")
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "PAYCHK.json").write_text(json.dumps({"program": "PAYCHK", "purpose": "x", "rules": [RULE]}))
    src = ["--src", str(FIX)]
    main(src + ["stats"])
    main(src + ["doc", "ALL", "--rules", str(rules), "--out", str(tmp_path / "docs"), "--lang", "en"])
    with pytest.raises(SystemExit) as e:
        main(src + ["check-gold", "--gold", str(gold)])
    assert e.value.code == 0
    main(src + ["eval", "--gold", str(gold), "--pred", str(rules), "--out", str(tmp_path / "rep/eval.md")])
    out = capsys.readouterr().out
    assert '"programs": 2' in out and "| F1 | 100.0% | 100.0% |" in out
    assert (tmp_path / "docs/PAYCHK.en.md").exists()
    assert "| Rule qua bước kiểm tra trích dẫn | 1/1 | 1/1 |" in (tmp_path / "rep/eval.md").read_text()


def test_eval_fails_when_f1_is_below_the_floor(tmp_path):
    gold, rules = tmp_path / "gold.jsonl", tmp_path / "rules"
    gold.write_text(json.dumps(RULE) + "\n" + json.dumps({**RULE, "id": "G2"}) + "\n")  # one of two found: F1 66.7%
    rules.mkdir()
    (rules / "PAYCHK.json").write_text(json.dumps({"program": "PAYCHK", "purpose": "x", "rules": [RULE]}))
    run = ["--src", str(FIX), "eval", "--gold", str(gold), "--pred", str(rules), "--out", str(tmp_path / "eval.md")]
    main([*run, "--min-f1", "0.6"])
    with pytest.raises(SystemExit) as e:
        main([*run, "--min-f1", "0.7"])
    assert "66.7% is below 70.0%" in str(e.value.code)


def test_cli_eval_qa_with_fake_llm(tmp_path, monkeypatch, capsys):
    import legacylens.agent as agent_mod

    qfile = tmp_path / "q.jsonl"
    qfile.write_text(
        json.dumps(
            {
                "id": "Q1",
                "question": "Limit?",
                "keywords": [["5000"]],
                "expected": [{"program": "PAYCHK", "start_line": 27, "end_line": 30}],
            }
        )
        + "\n"
    )
    ans = {"answer": "Over 5000 is flagged.", "citations": [{"program": "PAYCHK", "start_line": 27, "end_line": 28}]}
    monkeypatch.setattr(agent_mod, "make_client", lambda: FakeClient([read(), text_msg(json.dumps(ans))]))
    out = tmp_path / "qa.md"
    main(["--src", str(FIX), "eval-qa", "--questions", str(qfile), "--out", str(out)])
    assert "| Correct (keywords + citation) | 1 (100.0%) |" in out.read_text()
    assert json.loads(out.with_suffix(".json").read_text())["rows"][0]["citations_valid"] == 1.0


def test_eval_qa_warns_when_the_model_was_unreachable_but_counts_a_stuck_model_as_wrong(tmp_path, monkeypatch):
    import openai

    import legacylens.agent as agent_mod

    def error(cls, text):  # without the HTTP response the real ones carry
        return cls.__new__(cls, text)

    stuck, gone = error(openai.InternalServerError, "token repeat limit reached"), error(openai.APITimeoutError, "x")

    class Down(FakeClient):
        def _create(self, **kwargs):
            raise self.script.pop(0)

    qfile, out = tmp_path / "q.jsonl", tmp_path / "qa.md"
    qfile.write_text("".join(json.dumps({"id": f"Q{i}", "question": "?", "keywords": [["1"]]}) + "\n" for i in (1, 2)))
    for errors, warned in (([stuck, stuck], False), ([stuck, gone], True)):
        monkeypatch.setattr(agent_mod, "make_client", lambda errors=errors: Down(errors))
        main(["--src", str(FIX), "eval-qa", "--questions", str(qfile), "--out", str(out)])
        assert "| Correct (keywords + citation) | 0 (0.0%) |" in out.read_text()
        assert ("không gọi được mô hình ở Q2" in out.read_text()) is warned


def test_check_gold_prints_the_labels_of_one_program_next_to_their_lines(tmp_path, capsys):
    gold = tmp_path / "rules.jsonl"
    gold.write_text(json.dumps(RULE) + "\n")
    with pytest.raises(SystemExit) as e:
        main(["--src", str(FIX), "check-gold", "paychk", "--gold", str(gold)])
    assert e.value.code == 0
    out = capsys.readouterr().out
    assert "=== PAYCHK-R1" in out and "5000" in out and out.rstrip().endswith("1/1 gold rules pass the citation check")


def test_vietnamese_names_cover_every_program_and_expand_in_questions(idx):
    from legacylens.aliases import ALIASES, expand, label

    assert len(set(ALIASES.values())) == len(ALIASES) and label("COBIL00C") == "COBIL00C · thanh-toan-hoa-don"
    assert label("PAYCHK") == "PAYCHK"
    assert expand("Dang-nhap sai mat khau?") == "COSGN00C (dang-nhap) sai mat khau?"
    assert expand("them-giao-dich-x") == "them-giao-dich-x"  # only whole names
    if CARDDEMO.exists():
        assert set(ALIASES) == set(Index.build(CARDDEMO).programs)


def test_program_catalogue_reads_header_function_line(idx):
    cat = Toolbox(idx).program_catalogue()
    assert cat.count("\n") == len(idx.programs) - 1 and "PAYCHK (" in cat


def test_program_function_is_the_header_line(idx):
    tb = Toolbox(idx)
    name = sorted(idx.programs)[0]
    assert f"{name} ({idx.program(name).kind}): {tb.program_function(name) or '-'}" in tb.program_catalogue()


def test_mcp_server_exposes_the_agent_tools_and_the_citation_check(idx):
    pytest.importorskip("mcp")
    import asyncio

    from legacylens.mcp_server import build_server

    srv = build_server(idx)

    async def run():
        tools = {t.name: t for t in await srv.list_tools()}
        outline = await srv.call_tool("program_outline", {"program": "PAYCHK"})
        bad = await srv.call_tool("read_lines", {"program": "NOPE", "start": 1, "end": 3})
        cite = await srv.call_tool("check_citation", {"program": "PAYCHK", "start_line": 1, "end_line": 400})
        return tools, outline.content[0].text, bad.content[0].text, json.loads(cite.content[0].text)

    tools, outline, bad, cite = asyncio.run(run())
    names = {s["function"]["name"] for s in Toolbox(idx).specs()}
    assert names | {"list_programs", "check_citation"} == set(tools)
    assert tools["read_lines"].input_schema["required"] == ["program", "start", "end"]
    assert outline.startswith("PROGRAM PAYCHK") and bad.startswith("ERROR:") and cite["valid"] is False
