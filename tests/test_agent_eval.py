"""Agent loop, citation check, scoring and doc rendering, with a scripted fake LLM (no network)."""

import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from legacylens.agent import Agent, LoopGuard, llm_settings
from legacylens.citations import verify
from legacylens.cli import main
from legacylens.docgen import render
from legacylens.evaluate import load_rules, score, to_markdown
from legacylens.index import Index
from legacylens.schema import BusinessRule, Citation, RuleSet

FIX = Path(__file__).parent / "fixtures"

RULE = {
    "id": "PAYCHK-R1",
    "program": "PAYCHK",
    "paragraph": "1000-CHECK-AMOUNT",
    "kind": "validation",
    "summary": "Payments above 5000 are flagged.",
    "condition": "PAY-AMT > 5000",
    "outcome": "WS-REASON = 200, 'AMOUNT OVER LIMIT'",
    "fields": ["PAY-AMT", "WS-REASON"],
    "citations": [{"program": "PAYCHK", "start_line": 27, "end_line": 30}],
}


def tool_msg(name, args, call_id="c1"):
    fn = NS(name=name, arguments=json.dumps(args))
    return NS(
        choices=[NS(message=NS(content=None, tool_calls=[NS(id=call_id, function=fn)]))],
        usage=NS(prompt_tokens=100, completion_tokens=10),
    )


def text_msg(text):
    return NS(choices=[NS(message=NS(content=text, tool_calls=None))], usage=NS(prompt_tokens=50, completion_tokens=40))


def read(i=0):
    return tool_msg("read_paragraph", {"program": "PAYCHK", "paragraph": "1000-CHECK-AMOUNT", "n": i}, f"r{i}")


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs["messages"], default=str)))
        return self.script.pop(0)


@pytest.fixture(scope="module")
def idx():
    return Index.build(FIX)


def test_agent_extracts_rules_and_blocks_repeated_calls(idx):
    final = {"program": "PAYCHK", "purpose": "Checks payments.", "rules": [RULE]}
    client = FakeClient(
        [
            tool_msg("read_paragraph", {"program": "PAYCHK", "paragraph": "1000-CHECK-AMOUNT"}, "c1"),
            tool_msg("read_paragraph", {"paragraph": "1000-CHECK-AMOUNT", "program": "PAYCHK"}, "c2"),  # same call
            text_msg("```json\n" + json.dumps(final) + "\n```"),
        ]
    )
    rules, checks, trace = Agent(idx, client=client, model="fake").extract_rules("PAYCHK")
    assert rules.rules[0].id == "PAYCHK-R1"
    assert checks[0]["valid"] and "5000" in checks[0]["evidence"]
    assert (trace.steps, trace.tool_calls, trace.blocked_repeats) == (3, 2, 1)
    assert trace.prompt_tokens == 250 and trace.completion_tokens == 60
    assert trace.max_prompt_tokens == 100
    assert "in English" in client.requests[0][1]["content"]
    tool_results = [m["content"] for m in client.requests[2] if m["role"] == "tool"]
    assert "5000" in tool_results[0] and tool_results[1].startswith("BLOCKED")


def test_agent_repairs_invalid_json(idx):
    bad = {"program": "PAYCHK", "purpose": "x", "rules": [{**RULE, "citations": []}]}
    good = {"program": "PAYCHK", "purpose": "x", "rules": [RULE]}
    client = FakeClient([read(0), read(1), text_msg(json.dumps(bad)), text_msg(json.dumps(good))])
    rules, _, trace = Agent(idx, client=client, model="fake").extract_rules("PAYCHK")
    assert trace.repairs == 1 and len(rules.rules) == 1
    assert "invalid" in client.requests[3][-1]["content"]


def test_agent_sends_model_back_to_the_code(idx):
    good = {"program": "PAYCHK", "purpose": "x", "rules": [RULE]}
    client = FakeClient([text_msg(""), text_msg(json.dumps(good)), read(0), read(1), text_msg(json.dumps(good))])
    rules, _, trace = Agent(idx, client=client, model="fake").extract_rules("PAYCHK")
    assert (trace.nudges, trace.tool_calls, trace.repairs) == (2, 2, 0)
    assert "empty" in client.requests[1][-1]["content"]
    assert "without reading" in client.requests[2][-1]["content"]


def test_merge_stream_rebuilds_tool_calls():
    from legacylens.agent import merge_stream

    def chunk(content=None, calls=None, finish=None, usage=None):
        choices = [] if usage else [NS(delta=NS(content=content, tool_calls=calls), finish_reason=finish)]
        return NS(choices=choices, usage=usage)

    fn = NS
    chunks = [
        chunk(calls=[NS(index=0, id="t1", function=fn(name="read_lines", arguments='{"program": '))]),
        chunk(calls=[NS(index=0, id=None, function=fn(name=None, arguments='"PAYCHK"}'))]),
        chunk(content="ok", finish="tool_calls"),
        chunk(usage=NS(prompt_tokens=7, completion_tokens=3)),
    ]
    msg, finish, usage = merge_stream(chunks)
    assert msg.content == "ok" and finish == "tool_calls" and usage.prompt_tokens == 7
    assert msg.tool_calls[0].id == "t1" and json.loads(msg.tool_calls[0].function.arguments) == {"program": "PAYCHK"}


def test_agent_gives_up_after_budget(idx):
    client = FakeClient([tool_msg("search_code", {"pattern": f"X{i}"}, f"c{i}") for i in range(3)])
    with pytest.raises(RuntimeError):
        Agent(idx, client=client, model="fake", max_steps=3).extract_rules("PAYCHK")


def test_ask_checks_citations(idx):
    ans = {
        "answer": "PAYCHK calls PAYPOST.",
        "citations": [
            {"program": "PAYCHK", "start_line": 23, "end_line": 23},
            {"program": "PAYCHK", "start_line": 900, "end_line": 901},
        ],
    }
    answer, checks, _ = Agent(idx, client=FakeClient([read(), text_msg(json.dumps(ans))]), model="fake").ask("who?")
    assert [c["valid"] for c in checks] == [True, False]


def test_loop_guard_normalises_argument_order():
    g = LoopGuard()
    assert g.check("t", '{"a": 1, "b": 2}') is None
    assert g.check("t", '{"b": 2, "a": 1}').startswith("BLOCKED")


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
    assert "| Recall | 50.0% |" in to_markdown(r, 0.5)


def test_load_rules_formats(tmp_path):
    (tmp_path / "rules").mkdir()
    rs = RuleSet(program="PAYCHK", purpose="x", rules=[BusinessRule.model_validate(RULE)])
    (tmp_path / "rules/PAYCHK.json").write_text(rs.model_dump_json())
    (tmp_path / "rules/PAYCHK.check.json").write_text("[]")
    (tmp_path / "g.jsonl").write_text(json.dumps(RULE) + "\n\n")
    assert len(load_rules(tmp_path / "rules")) == 1 and len(load_rules(tmp_path / "g.jsonl")) == 1


@pytest.mark.parametrize("lang,heading", [("vi", "Quy tắc nghiệp vụ"), ("en", "Business rules"), ("ja", "業務ルール")])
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
    main(src + ["graph", "--out", str(tmp_path / "rep")])
    main(src + ["doc", "ALL", "--rules", str(rules), "--out", str(tmp_path / "docs"), "--lang", "ja"])
    with pytest.raises(SystemExit) as e:
        main(src + ["check-gold", "--gold", str(gold)])
    assert e.value.code == 0
    main(src + ["eval", "--gold", str(gold), "--pred", str(rules), "--out", str(tmp_path / "rep/eval.md")])
    out = capsys.readouterr().out
    assert '"programs": 2' in out and "| F1 | 100.0% |" in out
    assert (tmp_path / "docs/PAYCHK.ja.md").exists() and (tmp_path / "rep/graph.mmd").exists()
    assert json.loads((tmp_path / "rep/eval.json").read_text())["citation_validity"] == 1.0


def test_qa_scoring():
    from legacylens.qa import Question, score_answer, summarize
    from legacylens.schema import Answer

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
    main(["--src", str(FIX), "eval-qa", "--questions", str(qfile), "--out", str(out), "--model", "fake"])
    assert "| Correct (keywords + citation) | 1 (100.0%) |" in out.read_text()
    assert json.loads(out.with_suffix(".json").read_text())["rows"][0]["citations_valid"] == 1.0


def test_shipped_data_files_parse():
    from legacylens.qa import load_questions

    root = Path(__file__).parent.parent
    gold = load_rules(root / "gold/rules.jsonl")
    assert len(gold) >= 45 and len({g.id for g in gold}) == len(gold)
    qs = load_questions(root / "onboarding/questions.jsonl")
    assert len(qs) == 20 and all(q.keywords for q in qs)


CARDDEMO = Path(__file__).parent.parent / "data/carddemo/app"


@pytest.mark.skipif(not CARDDEMO.exists(), reason="run `make data` first")
def test_gold_and_questions_cite_real_lines():
    from legacylens.qa import load_questions

    real = Index.build(CARDDEMO)
    root = Path(__file__).parent.parent
    assert all(verify(r, real)["valid"] for r in load_rules(root / "gold/rules.jsonl"))
    for q in load_questions(root / "onboarding/questions.jsonl"):
        assert all(verify(c, real)["valid"] for c in q.expected), q.id


def test_llm_settings_accepts_project_and_provider_names():
    s = llm_settings({"LLM_BASE_URL": "http://x/v1", "LLM_API_KEY": "k"})
    assert (s["base_url"], s["api_key"]) == ("http://x/v1", "k")
    assert llm_settings({"OPENAI_API_KEY": "o", "LLM_API_KEY": "k"})["api_key"] == "o"
    assert llm_settings({"LLM_BASE_URL": "http://colab/v1"})["api_key"] == "not-needed"
    with pytest.raises(RuntimeError, match="No LLM endpoint"):
        llm_settings({})


def test_context_warning(idx, monkeypatch, capsys):
    monkeypatch.setenv("LLM_CONTEXT", "1000")
    agent = Agent(idx, client=FakeClient([read(), text_msg(json.dumps({"answer": "x", "citations": []}))]))
    agent.ask("q")
    assert "WARNING" not in capsys.readouterr().err
    agent.context = 50
    agent.client = FakeClient([read(), text_msg(json.dumps({"answer": "x", "citations": []}))])
    agent.ask("q")
    assert "WARNING" in capsys.readouterr().err


def test_streaming_is_on_for_colab_tunnels(idx, monkeypatch):
    monkeypatch.delenv("LLM_STREAM", raising=False)
    tunnel = NS(base_url="https://abc.trycloudflare.com/v1/", chat=None)
    assert Agent(idx, client=tunnel).stream is True
    assert Agent(idx, client=NS(base_url="https://api.groq.com/openai/v1", chat=None)).stream is False
    monkeypatch.setenv("LLM_STREAM", "0")
    assert Agent(idx, client=tunnel).stream is False


def test_review_gold_prints_each_label_next_to_its_lines(tmp_path, capsys):
    gold = tmp_path / "rules.jsonl"
    gold.write_text(json.dumps(RULE) + "\n")
    main(["--src", str(FIX), "review-gold", "paychk", "--gold", str(gold)])
    out = capsys.readouterr().out
    assert "=== PAYCHK-R1" in out and "5000" in out and out.rstrip().endswith("1 gold rules for paychk")


def test_readme_fill(tmp_path):
    from legacylens.readme import fill

    root = Path(__file__).parent.parent
    readme = re.sub(r"(?m)^(\| Người trả lời[^|]*\|).*$", r"\1 [X] phút / [X] phút |", (root / "README.md").read_text())
    # the real page already holds attempts from make readme; start without both tables
    page = re.sub(r"### Các lần thử[^\n]*\n\n(?:\|.*\n)+\n?", "", (root / "docs/KET_QUA.md").read_text())
    rep = tmp_path
    (rep / "eval.json").write_text(
        json.dumps({"programs": ["A"], "precision": 0.5, "recall": 0.25, "f1": 1 / 3, "citation_validity": 0.9})
    )
    runs = [
        {"program": "A", "model": "m1", "prompt_tokens": 1, "completion_tokens": 1, "seconds": 1},
        {"program": "A", "model": "qwen", "prompt_tokens": 90, "completion_tokens": 10, "seconds": 20},
        {"program": "B", "model": "qwen", "prompt_tokens": 999, "completion_tokens": 1, "seconds": 99},
    ]
    (rep / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs))
    (rep / "eval_qa.json").write_text(
        json.dumps({"summary": {"correct": 12, "questions": 20, "citation_hit_rate": 0.7, "model": "qwen"}})
    )
    human = {"read_min": "40", "tool_min": "15", "read_ok": "7", "tool_ok": "9", "people": "2 người"}
    text, _ = fill(readme, rep, part="readme")
    text, _ = fill(text, rep, human, part="readme")
    text, _ = fill(text, rep, video="https://youtu.be/x", part="readme")
    same, changed = fill(text, rep, attempt="Bản đầu", part="readme")
    assert same == text and not changed  # attempts live on the details page
    assert "| Trả lời đúng câu hỏi của người mới vào dự án | 12 trên 20 câu |" in text
    assert "40 / 15 phút mỗi câu; đúng 7 / 9 (2 người)" in text
    assert "[X]" not in text and "Video demo: https://youtu.be/x" in text

    page, _ = fill(page, rep, part="details")
    page, _ = fill(page, rep, attempt="Bản đầu", part="details")
    (rep / "eval.json").write_text(json.dumps({"programs": ["A"], "precision": 0.1, "recall": 0.1, "f1": 0.1}))
    after, _ = fill(page, rep, attempt="Worse", part="details")
    assert "| Precision / Recall / F1 | 50.0% / 25.0% / 33.3% |" in after and "10.0% / 10.0% / 10.0%" in after
    assert "12/20, trích đúng dòng 70.0%" in page
    assert "100 token, 20.0 giây (mô hình qwen)" in page  # latest run of scored programs only
    assert "| 1 | Bản đầu | qwen | 50.0% / 25.0% / 33.3% | 100 |" in page
    assert "| 2 | Worse |" in after and after.count("### Các lần thử\n") == 1
    assert "](reports/" not in after  # links work from docs/


def test_parse_tolerates_small_model_shapes():
    from legacylens.agent import _parse
    from legacylens.schema import RuleSet

    text = """```json
{
  "program": "cosgn00c",
  "purpose": "Sign-on.",
  "rules": [
    {"id": "R1", "kind": "Validation", "summary": "User id is required",
     "fields": "USERIDI, WS-ERR-FLG", "citations": [{"program": "COSGN00C", "lines": "118-122"}],},
    {"kind": "navigation", "description": "Admin goes to COADM01C", "citations": ["COSGN00C:230-235"]},
    {"kind": "weird", "summary": "Bad range swapped", "citations": [{"start_line": 90, "end_line": 88}]},
    {"kind": "validation", "summary": "No citation, must be dropped", "citations": []},
  ]
}
```"""
    rs, err, dropped = _parse(text, RuleSet, "COSGN00C")
    assert err is None and dropped == 1 and rs.program == "COSGN00C"
    r1, r2, r3 = rs.rules
    assert r1.kind == "validation" and r1.fields == ["USERIDI", "WS-ERR-FLG"]
    assert (r1.citations[0].start_line, r1.citations[0].end_line) == (118, 122)
    assert r2.kind == "routing" and r2.summary.startswith("Admin") and r2.program == "COSGN00C"
    assert r3.kind == "other" and (r3.citations[0].start_line, r3.citations[0].end_line) == (88, 90)
    assert r2.citations[0].start_line == 230


def test_parse_reports_real_errors():
    from legacylens.agent import _parse
    from legacylens.schema import RuleSet

    rs, err, _ = _parse('{"program": "X", "rules": [ {"summary": "a" } }', RuleSet, "X")
    assert rs is None and "no JSON object" not in err


def test_agent_caps_runaway_tool_calls_and_keeps_program_name(idx):
    fn = NS(name="read_paragraph", arguments=json.dumps({"program": "PAYCHK", "paragraph": "1000-CHECK-AMOUNT"}))
    flood = NS(
        choices=[NS(message=NS(content=None, tool_calls=[NS(id=f"f{i}", function=fn) for i in range(700)]))],
        usage=NS(prompt_tokens=100, completion_tokens=10),
    )
    wrong_name = {"program": "OTHERPGM", "purpose": "x", "rules": [{**RULE, "program": "OTHERPGM"}]}
    client = FakeClient([flood, read(1), text_msg(json.dumps(wrong_name))])
    rules, _, trace = Agent(idx, client=client, model="fake").extract_rules("PAYCHK")
    assert trace.tool_calls == 6 and trace.capped_calls == 695
    assert rules.program == "PAYCHK" and rules.rules[0].program == "PAYCHK"


def test_parse_rejects_non_ruleset_and_dedupes_ids():
    from legacylens.agent import _parse
    from legacylens.schema import RuleSet

    rs, err, _ = _parse('{"name": "read_lines", "arguments": {"program": "X", "start": 1, "end": 5}}', RuleSet, "X")
    assert rs is None and err
    two = {"rules": [RULE, RULE]}
    rs, err, _ = _parse(json.dumps(two), RuleSet, "PAYCHK")
    assert err is None and len({r.id for r in rs.rules}) == 2


def test_numeric_keywords_match_whole_numbers():
    from legacylens.qa import Question, score_answer
    from legacylens.schema import Answer

    q = Question(id="Q", question="?", keywords=[["4"]])
    assert not score_answer(q, Answer(answer="see line 42"))["keywords_ok"]
    assert score_answer(q, Answer(answer="it ends with RETURN-CODE 4."))["keywords_ok"]


def test_agent_stops_reading_when_context_is_nearly_full(idx, monkeypatch):
    monkeypatch.setenv("LLM_CONTEXT", "150")
    good = {"program": "PAYCHK", "purpose": "x", "rules": [RULE]}
    client = FakeClient([read(0), read(1), text_msg(json.dumps(good))])
    rules, _, trace = Agent(idx, client=client, model="fake").extract_rules("PAYCHK")
    assert len(rules.rules) == 1
    assert "nearly full" in client.requests[1][-1]["content"]


def test_merge_stream_without_index_keeps_calls_apart():
    from legacylens.agent import merge_stream

    def c(id_, name, args):
        tc = NS(id=id_, function=NS(name=name, arguments=args))
        return NS(choices=[NS(delta=NS(content=None, tool_calls=[tc]), finish_reason=None)], usage=None)

    msg, _, _ = merge_stream([c("a", "read_lines", '{"start": 1}'), c("b", "read_lines", '{"start": 9}')])
    assert [t.function.arguments for t in msg.tool_calls] == ['{"start": 1}', '{"start": 9}']


def test_chunked_mode_reads_decision_paragraphs_and_keeps_citations_inside(idx):
    agent = Agent(idx, client=FakeClient([]), model="fake")
    chunks = agent.chunks("PAYCHK")
    assert chunks and all(e - s < 60 for _, s, e in chunks)
    para, s, e = next(c for c in chunks if c[1] <= 27 <= c[2])
    first = {
        "rules": [
            {**RULE, "id": "CBTRN02C-R1", "citations": [{"start_line": 27, "end_line": 30}]},
            {**RULE, "summary": "cites lines it was not shown", "citations": [{"start_line": 900, "end_line": 901}]},
        ]
    }
    script = [text_msg(json.dumps(first) if c[1] == s else '{"rules": []}') for c in chunks]
    client = FakeClient([*script, text_msg("Checks payments.")])
    rules, checks, trace = Agent(idx, client=client, model="fake").extract_rules_chunked("PAYCHK")
    assert [r.id for r in rules.rules] == ["PAYCHK-R1"] and rules.rules[0].paragraph
    assert trace.dropped_rules == 1 and trace.tool_calls == 0 and trace.steps == len(chunks) + 1
    assert checks[0]["valid"] and rules.purpose == "Checks payments."
    assert all("tools" not in str(r[0]) for r in client.requests)


def test_unreachable_rows_are_detected():
    from legacylens.cli import _unreachable_row

    assert _unreachable_row({"error": "Connection error."})
    assert _unreachable_row({"error": "x", "error_type": "unreachable"})
    assert not _unreachable_row({"error": "agent did not return valid JSON", "error_type": "RuntimeError"})
    assert not _unreachable_row({"correct": True})


def test_guided_ask_gives_static_context_and_refuses_early_give_up(idx):
    give_up = {"answer": "The limit is not found in the code base.", "citations": []}
    good = {
        "answer": "Payments above 5000 are flagged.",
        "citations": [{"program": "PAYCHK", "start_line": 27, "end_line": 30}],
    }
    client = FakeClient([read(0), text_msg(json.dumps(give_up)), read(1), text_msg(json.dumps(good))])
    answer, checks, trace = Agent(idx, client=client, model="fake").ask("What limit does PAYCHK check?", mode="guided")
    first = client.requests[0][1]["content"]
    assert "Static analysis" in first and "PAYCHK" in first and "1000-CHECK-AMOUNT" in first
    assert "Do not conclude it is absent" in client.requests[2][-1]["content"]
    assert "5000" in answer.answer and checks[0]["valid"] and trace.nudges == 1
    plain = FakeClient([read(0), text_msg(json.dumps(give_up))])
    answer, _, _ = Agent(idx, client=plain, model="fake").ask("What limit does PAYCHK check?")
    assert "not found" in answer.answer and "Static analysis" not in plain.requests[0][1]["content"]


def test_readme_records_question_answering_attempts(tmp_path):
    from legacylens.readme import fill

    text = "# T\n\n| Agent trả lời đúng 20 câu onboarding | [X] |\n\n## Cách chấm\n"
    (tmp_path / "eval_qa.json").write_text(
        json.dumps({"summary": {"correct": 2, "questions": 20, "citation_hit_rate": 0.1, "model": "q7"}})
    )
    text, changed = fill(text, tmp_path, qa_attempt="Agent gốc")
    (tmp_path / "eval_qa.json").write_text(
        json.dumps({"summary": {"correct": 9, "questions": 20, "citation_hit_rate": 0.5, "model": "q7"}})
    )
    text, _ = fill(text, tmp_path, qa_attempt="Có ngữ cảnh tĩnh")
    assert "| 1 | Agent gốc | q7 | 2/20 | 10.0% |" in text and "| 2 | Có ngữ cảnh tĩnh | q7 | 9/20 | 50.0% |" in text
    assert "[X]" in text  # an attempt never touches the main table


def test_translate_keeps_codes_and_falls_back_to_english(idx):
    rs = RuleSet(program="PAYCHK", purpose="Checks payments.", rules=[BusinessRule.model_validate(RULE)])
    vi = {
        "purpose": "Kiểm tra thanh toán.",
        "rules": [
            {
                "id": "PAYCHK-R1",
                "summary": "Thanh toán trên 5000 bị gắn cờ.",
                "condition": "PAY-AMT > 5000",
                "outcome": "WS-REASON = 200",
            }
        ],
    }
    done, ok = Agent(idx, client=FakeClient([text_msg(json.dumps(vi, ensure_ascii=False))]), model="f").translate(
        rs, "vi"
    )
    assert ok and done.rules[0].summary.startswith("Thanh toán") and done.rules[0].citations == rs.rules[0].citations
    assert done.purpose == "Kiểm tra thanh toán."
    same, ok = Agent(idx, client=FakeClient([text_msg("xin lỗi")]), model="f").translate(rs, "ja")
    assert not ok and same is rs


def test_translate_sends_long_rule_sets_in_batches(idx):
    base = BusinessRule.model_validate(RULE)
    rs = RuleSet(
        program="PAYCHK",
        purpose="Checks payments.",
        rules=[base.model_copy(update={"id": f"PAYCHK-R{i}"}) for i in range(10)],
    )
    replies = [
        {"purpose": "P", "rules": [{"id": f"PAYCHK-R{i}", "summary": f"S{i}"} for i in range(8)]},
        {"rules": [{"id": f"PAYCHK-R{i}", "summary": f"S{i}"} for i in range(8, 10)]},
    ]
    client = FakeClient([text_msg(json.dumps(r)) for r in replies])
    done, ok = Agent(idx, client=client, model="f").translate(rs, "ja")
    assert ok and [r.summary for r in done.rules] == [f"S{i}" for i in range(10)] and done.purpose == "P"
    assert done.rules[9].condition == base.condition  # a value the model left out keeps the English text


def test_program_catalogue_reads_header_function_line(idx):
    from legacylens.tools import Toolbox

    cat = Toolbox(idx).program_catalogue()
    assert cat.count("\n") == len(idx.programs) - 1 and "PAYCHK (" in cat


def test_cli_modes_are_not_read_as_model():
    from legacylens.cli import build_parser

    ap = build_parser()
    a = ap.parse_args(["eval-qa", "--mode", "guided"])
    assert a.mode == "guided" and a.model is None
    assert (
        ap.parse_args(["ask", "q?"]).mode is None  # the UI mode
        and ap.parse_args(["extract", "X", "--mode", "chunks"]).mode == "chunks"
    )
    with pytest.raises(SystemExit):
        ap.parse_args(["eval-qa", "--mod", "x"])  # no silent abbreviation


def test_grade_parses_answers_and_uses_the_model_reason(idx, tmp_path):
    from legacylens.grade import grade_text, parse_answers
    from legacylens.qa import Question

    text = "Người 1, chỉ đọc code, Q01-Q05, 60 giây\nQ01: limit is 5000\nCâu 2 - no idea\n  still no idea\n"
    assert parse_answers(text) == {"Q01": "limit is 5000", "Q02": "no idea still no idea"}
    qs = [
        Question(
            id="Q01",
            question="Limit?",
            keywords=[["5000"]],
            expected=[{"program": "PAYCHK", "start_line": 1, "end_line": 3}],
        ),
        Question(id="Q02", question="Reason?", keywords=[["200"]]),
        Question(id="Q03", question="Menu?", keywords=[["MENU01"]]),
    ]
    replies = [text_msg('{"correct": true, "reason": "Đúng mức 5000."}'), text_msg("không biết")]
    model_ok, kw_ok, report = grade_text(
        Agent(idx, client=FakeClient(replies), model="f"), qs, text, "a.txt", "Q01-Q05"
    )
    assert (model_ok, kw_ok) == (1, 1)
    assert "| Q01 | đúng | Đúng mức 5000. | đủ |" in report and "| Q02 | ? |" in report
    assert "| Q03 | sai | Không có câu trả lời. |" in report and report.rstrip().endswith("từ khóa đủ 1/5.")


def test_vietnamese_names_cover_every_program_and_expand_in_questions(idx):
    from legacylens.aliases import ALIASES, expand, label

    assert len(set(ALIASES.values())) == len(ALIASES) and label("COBIL00C") == "COBIL00C · thanh-toan-hoa-don"
    assert label("PAYCHK") == "PAYCHK"
    assert expand("Dang-nhap sai mat khau?") == "COSGN00C (dang-nhap) sai mat khau?"
    assert expand("them-giao-dich-x") == "them-giao-dich-x"  # only whole names
    if CARDDEMO.exists():
        assert set(ALIASES) == set(Index.build(CARDDEMO).programs)


def test_sample_questions_come_from_the_guide_then_general_ones():
    from legacylens.aliases import sample_questions

    guide = "### COSGN00C: dang nhap\n\n- What does PF3 do?\n- Which file?\n\n## Khac\n\n| COUSR01C | Which fields are required? |\n"
    assert sample_questions("COSGN00C", guide)[:2] == ["What does PF3 do?", "Which file?"]
    assert sample_questions("COUSR01C", guide)[0] == "Which fields are required?"
    assert sample_questions("XYZ")[0] == "What does XYZ do for the business?" and len(sample_questions("XYZ")) == 3


def test_exam_keeps_the_clock_and_writes_answers_for_grading(tmp_path):
    from legacylens.exam import Exam, parts
    from legacylens.grade import parse_answers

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


BANK = Path(__file__).parent.parent / "onboarding/ngan_hang.jsonl"


def test_question_bank_has_ten_questions_for_each_of_24_programs():
    from legacylens.qa import load_questions

    bank = load_questions(BANK)
    per: dict[str, list] = {}
    for q in bank:
        assert q.id.startswith(f"{q.program}-") and [e.program for e in q.expected] == [q.program], q.id
        per.setdefault(q.program, []).append(q.id)
    assert len(bank) == 240 == len({q.id for q in bank}) and len(per) == 24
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


def test_exam_paper_draws_one_question_per_program_and_records_it(tmp_path):
    from legacylens.exam import Exam, paper, paper_from_text, questions_in
    from legacylens.grade import parse_answers
    from legacylens.qa import load_questions

    bank = load_questions(BANK)
    p1 = paper(bank, "1", seed="s")
    assert [q.id for q in p1] == [f"Q{i:02d}" for i in range(1, 11)]
    assert len({q.program for q in p1}) == 10  # no two questions about the same program
    assert all(q.program in q.question for q in p1)  # can be pasted into Hỏi đáp as is
    for n in range(1, 31):
        assert sum(q.topic == "transid" for q in paper(bank, str(n), seed="s")) <= 1
    assert paper(bank, "1", seed="s") == p1  # a reload shows the same paper
    assert [q.bank_id for q in paper(bank, "2", seed="s")] != [q.bank_id for q in p1]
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


def test_program_function_is_the_header_line(idx):
    from legacylens.tools import Toolbox

    tb = Toolbox(idx)
    name = sorted(idx.programs)[0]
    assert f"{name} ({idx.program(name).kind}): {tb.program_function(name) or '-'}" in tb.program_catalogue()


def test_mcp_server_exposes_the_agent_tools_and_the_citation_check(idx):
    pytest.importorskip("mcp")
    import asyncio

    from legacylens.mcp_server import build_server
    from legacylens.tools import Toolbox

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


def test_qwen3_is_asked_not_to_think_unless_llm_think_is_set(idx, monkeypatch):
    monkeypatch.delenv("LLM_THINK", raising=False)
    final = text_msg("```json\n" + json.dumps({"program": "PAYCHK", "purpose": "x", "rules": [RULE]}) + "\n```")
    for model, think, expect in [
        ("qwen3:8b", None, True),
        ("qwen3:8b", "1", False),
        ("qwen2.5:7b-instruct", None, False),
    ]:
        if think:
            monkeypatch.setenv("LLM_THINK", think)
        client = FakeClient([read(0), read(1), read(2), final] + [text_msg("Checks payments.")] * 4)
        Agent(idx, client=client, model=model).extract_rules("PAYCHK")
        assert client.requests[0][0]["content"].endswith("/no_think") is expect, model
        assert all(m["content"].count("/no_think") <= 1 for r in client.requests for m in r if m["role"] == "system")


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


def test_answer_cache_returns_a_repeated_question_at_once_per_model_and_mode(idx, tmp_path):
    from legacylens.answers import AnswerCache, ask_item

    answer = {"answer": "PAYCHK flags payments over 5000.", "citations": RULE["citations"]}
    client = FakeClient([read(), text_msg(json.dumps(answer))])
    item = ask_item(Agent(idx, client=client, model="fake"), "Which payments does PAYCHK flag?", "agent")
    assert item["citations"][0]["ok"] and item["vi"] is None
    cache = AnswerCache(tmp_path / "c.jsonl")
    cache.put("Which payments does PAYCHK flag?", "m", "agent", item)
    (tmp_path / "c.jsonl").open("a").write('{"key": "cut by ctrl+c"')  # a half-written line is skipped
    again = AnswerCache(tmp_path / "c.jsonl")
    assert again.get("which payments  does PAYCHK flag?", "m", "agent")["cached"] is True
    assert again.get("Which payments does PAYCHK flag?", "m", "guided") is None
    assert again.get("Which payments does PAYCHK flag?", "other-model", "agent") is None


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


def test_ui_and_warm_share_the_ask_mode(tmp_path, monkeypatch):
    from legacylens.answers import default_mode

    report = tmp_path / "eval_qa.json"
    monkeypatch.delenv("LEGACYLENS_ASK_MODE", raising=False)
    assert default_mode(report) == "guided"  # no report yet
    report.write_text(json.dumps({"summary": {"mode": "agent"}}), encoding="utf-8")
    assert default_mode(report) == "agent"
    monkeypatch.setenv("LEGACYLENS_ASK_MODE", "guided")
    assert default_mode(report) == "guided"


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


def test_stress_levels_never_repeat_a_question_and_count_failures(monkeypatch):
    import threading

    import openai

    from legacylens import stress
    from legacylens.qa import load_questions
    from legacylens.schema import Answer

    bank = load_questions(Path(__file__).parent.parent / "onboarding/ngan_hang.jsonl")
    sets = [{q.id for q in stress.level_questions(bank, k)} for k in range(4)]
    assert all(len(s) == 24 for s in sets) and len(set.union(*sets)) == 96

    together, barrier = [], threading.Barrier(4)

    class Trace:
        def as_dict(self):
            return {"seconds": 1}

    class Stub:
        def ask(self, question, mode):
            if len(together) < 4:  # passes only when 4 people really ask at the same time
                together.append(question)
                barrier.wait(timeout=5)
            if question == bad[0]:
                raise openai.APIConnectionError.__new__(openai.APIConnectionError)
            if question == bad[1]:
                raise ValueError("no JSON")
            return Answer(answer="x", citations=[]), [], Trace()

    questions = stress.level_questions(bank, 0)
    bad = [questions[5].question, questions[6].question]
    lv = stress.run_level(Stub, questions, 4, "guided")
    assert (lv["asked"], lv["answered"], lv["server_errors"], lv["format_errors"]) == (24, 22, 1, 1)
    late = stress.run_level(Stub, questions, 2, "guided", deadline=0)
    assert late["asked"] == 0 and late["p95"] is None

    assert stress.percentile([5, 1, 3, 2, 4], 50) == 3 and stress.percentile([1, 2, 3], 95) == 3
    levels = [lv | {"people": 1, "per_minute": 1.0}, lv | {"per_minute": 2.5}, lv | {"people": 6, "per_minute": 2.6}]
    levels.append(late | {"people": 8})
    assert stress.best_level(levels)["people"] == 4 and "Gấp 2.5 lần" in stress.headline(levels)
    text = stress.to_markdown({"model": "m", "mode": "guided", "note": "", "levels": levels})
    flat = [lv | {"people": n, "per_minute": r, "p95": p} for n, r, p in ((1, 1.6, 73.5), (8, 1.4, 287.9))]
    assert "Máy đã hết sức từ một người hỏi" in stress.headline(flat)
    assert "1 → 8 người hỏi cùng lúc: 1.6 → 1.4 câu mỗi phút, p95 73.5 → 287.9 giây" in stress.headline(flat)
    assert stress.summary_line(flat, "en").startswith("1 → 8 concurrent users: 1.6 → 1.4 answers/min")
    assert "| 4 | 22/24 | 1 | 1 |" in text and "hết giờ, định hỏi 24" in text
    assert "chưa kết luận" in stress.headline([late])


def test_readme_gets_one_stress_row(tmp_path):
    from legacylens.readme import fill

    (tmp_path / "stress.json").write_text(
        json.dumps(
            {
                "levels": [
                    {
                        "people": 4,
                        "asked": 2,
                        "planned": 2,
                        "answered": 2,
                        "server_errors": 0,
                        "per_minute": 2.5,
                        "p95": 9.1,
                    }
                ]
            }
        )
    )
    text = "# T\n\n| Agent trả lời đúng 20 câu | 12/20 |\n| Người trả lời | [X] |\n"
    once, changed = fill(text, tmp_path)
    assert changed == ["Stress test"] and fill(once, tmp_path)[0] == once
    assert (
        once.index("Agent trả lời")
        < once.index("4 người hỏi cùng lúc: 2.5 câu mỗi phút, p95 9.1 giây")
        < once.index("| Người trả lời")
    )


def test_readme_update_keeps_the_numbers_and_refreshes_the_prose(tmp_path):
    import runpy

    root = Path(__file__).parent.parent
    update = runpy.run_path(str(root / "scripts/cap_nhat_readme.py"))["update"]
    template = (
        "# LegacyLens\n\n## Bối cảnh\n\nnew\n\n## So với công cụ thương mại\n\nnew\n\n## Chạy\n\n```bash\nmake warm\n```\n\n"
        "## Kết quả\n\n| [X] |\n"
    )
    mine = (
        "# LegacyLens\n\nVideo demo 2 phút: https://youtu.be/x\n\n## Bối cảnh\n\nold\n\n## Chạy\n\n```bash\n"
        "make gold-ok  # old\n## not a heading inside code\n```\n\n## Kết quả\n\n| Người trả lời 20 câu, chỉ đọc code | 4 / 2 |"
        "\n\n### Các lần thử\n\n| 1 | a |\n\n## Riêng của tôi\n\nx\n"
    )
    out = update(mine, template)
    assert "Video demo 2 phút: https://youtu.be/x" in out and "gold-ok" not in out and "make warm" in out
    assert "| Người trả lời câu hỏi về code, chỉ đọc code / dùng LegacyLens | 4 / 2 |" in out
    assert "### Các lần thử\n\n| 1 | a |" in out and "## Riêng của tôi\n\nx" in out
    assert out.index("## Bối cảnh") < out.index("## So với công cụ thương mại") < out.index("## Chạy")
    assert out.count("## Chạy") == 1 and update(out, template) == out


def test_a_reply_that_never_stops_is_cut_and_not_fed_back(idx):
    good = {"answer": "5000.", "citations": [{"program": "PAYCHK", "start_line": 27, "end_line": 30}]}
    endless = text_msg('{"answer": "' + "and so on " * 500)
    client = FakeClient([read(0), endless, text_msg(json.dumps(good))])
    make = client.chat.completions.create

    def create(**kwargs):
        resp = make(**kwargs)
        if resp.choices[0].message is endless or "and so on" in (resp.choices[0].message.content or ""):
            resp.choices[0].finish_reason = "length"
        return resp

    client.chat.completions.create = create
    answer, _, trace = Agent(idx, client=client, model="fake").ask("What limit does PAYCHK check?")
    assert answer.answer == "5000." and trace.repairs == 1
    assert "at most 5 sentences" in client.requests[2][-1]["content"]
    assert len(client.requests[2][-2]["content"]) == 300
