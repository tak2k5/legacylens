"""The agent loop, reading the model's JSON, translation. A scripted model answers, no network."""

import json
from types import SimpleNamespace as NS

import pytest
from fake import RULE, FakeClient, read, text_msg, tool_msg

from legacylens.agent import Agent, LoopGuard, llm_settings
from legacylens.schema import BusinessRule, RuleSet

GOOD = {
    "answer": "Payments above 5000 are flagged.",
    "citations": [{"program": "PAYCHK", "start_line": 27, "end_line": 30}],
}


def ask(idx, script, question="What limit does PAYCHK check?", **kw):
    client = FakeClient(script)
    return *Agent(idx, client=client, model="fake", **kw).ask(question), client


def test_ask_blocks_repeated_calls_and_counts_tokens(idx):
    para = {"program": "PAYCHK", "paragraph": "1000-CHECK-AMOUNT"}
    same = dict(reversed(para.items()))
    script = [tool_msg("read_paragraph", para, "c1"), tool_msg("read_paragraph", same, "c2")]
    answer, checks, trace, client = ask(idx, [*script, text_msg("```json\n" + json.dumps(GOOD) + "\n```")])
    assert "5000" in answer.answer and checks[0]["valid"]
    assert (trace.steps, trace.tool_calls, trace.blocked_repeats) == (3, 2, 1)
    assert (trace.prompt_tokens, trace.completion_tokens, trace.max_prompt_tokens) == (250, 60, 100)
    results = [m["content"] for m in client.requests[2] if m["role"] == "tool"]
    assert "5000" in results[0] and results[1].startswith("BLOCKED")


def test_ask_repairs_invalid_json(idx):
    answer, _, trace, client = ask(idx, [read(0), text_msg("the limit is 5000"), text_msg(json.dumps(GOOD))])
    assert trace.repairs == 1 and "5000" in answer.answer
    assert "invalid" in client.requests[2][-1]["content"]


def test_ask_sends_the_model_back_to_the_code(idx):
    script = [text_msg(""), text_msg(json.dumps(GOOD)), read(0), text_msg(json.dumps(GOOD))]
    _, _, trace, client = ask(idx, script)
    assert (trace.nudges, trace.tool_calls, trace.repairs) == (2, 1, 0)
    assert "empty" in client.requests[1][-1]["content"]
    assert "without reading" in client.requests[2][-1]["content"]


def test_ask_gives_static_context_and_refuses_an_early_give_up(idx):
    give_up = {"answer": "The limit is not found in the code base.", "citations": []}
    script = [read(0), text_msg(json.dumps(give_up)), read(1), text_msg(json.dumps(GOOD))]
    answer, _, trace, client = ask(idx, script)
    first = client.requests[0][1]["content"]
    assert "Static analysis" in first and "PAYCHK" in first and "1000-CHECK-AMOUNT" in first
    assert "Do not conclude it is absent" in client.requests[2][-1]["content"]
    assert "5000" in answer.answer and trace.nudges == 1


def test_ask_stops_after_its_step_budget(idx):
    with pytest.raises(RuntimeError):
        ask(idx, [tool_msg("search_code", {"pattern": f"X{i}"}, f"c{i}") for i in range(3)], max_steps=3)


def test_ask_caps_runaway_tool_calls(idx):
    fn = NS(name="read_paragraph", arguments=json.dumps({"program": "PAYCHK", "paragraph": "1000-CHECK-AMOUNT"}))
    flood = NS(
        choices=[NS(message=NS(content=None, tool_calls=[NS(id=f"f{i}", function=fn) for i in range(700)]))],
        usage=NS(prompt_tokens=100, completion_tokens=10),
    )
    _, _, trace, _ = ask(idx, [flood, text_msg(json.dumps(GOOD))])
    assert trace.tool_calls == 5 and trace.capped_calls == 695


def test_ask_stops_reading_when_the_context_is_nearly_full(idx, monkeypatch):
    monkeypatch.setenv("LLM_CONTEXT", "150")
    _, _, _, client = ask(idx, [read(0), text_msg(json.dumps(GOOD))])
    assert "nearly full" in client.requests[1][-1]["content"]


def test_streaming_is_on_for_colab_tunnels(idx):
    assert Agent(idx, client=NS(base_url="https://abc.trycloudflare.com/v1/", chat=None)).stream is True
    assert Agent(idx, client=NS(base_url="https://api.groq.com/openai/v1", chat=None)).stream is False


def test_extract_rules_reads_decision_paragraphs_and_keeps_citations_inside(idx):
    chunks = Agent(idx, client=FakeClient([]), model="fake").chunks("PAYCHK")
    assert chunks and all(e - s < 60 for _, s, e in chunks)
    shown = next(c for c in chunks if c[1] <= 27 <= c[2])
    first = {
        "rules": [
            {**RULE, "id": "OTHER-R1", "program": "OTHER", "citations": [{"start_line": 27, "end_line": 30}]},
            {**RULE, "summary": "cites lines it was not shown", "citations": [{"start_line": 900, "end_line": 901}]},
        ]
    }
    script = [text_msg(json.dumps(first) if c == shown else '{"rules": []}') for c in chunks]
    client = FakeClient([*script, text_msg("Checks payments.")])
    rules, checks, trace = Agent(idx, client=client, model="fake").extract_rules("PAYCHK")
    assert [(r.id, r.program) for r in rules.rules] == [("PAYCHK-R1", "PAYCHK")] and rules.rules[0].paragraph
    assert trace.dropped_rules == 1 and trace.tool_calls == 0 and trace.steps == len(chunks) + 1
    assert checks[0]["valid"] and rules.purpose == "Checks payments."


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


def test_parse_rejects_non_ruleset_and_dedupes_ids():
    from legacylens.agent import _parse
    from legacylens.schema import RuleSet

    rs, err, _ = _parse('{"name": "read_lines", "arguments": {"program": "X", "start": 1, "end": 5}}', RuleSet, "X")
    assert rs is None and err
    two = {"rules": [RULE, RULE]}
    rs, err, _ = _parse(json.dumps(two), RuleSet, "PAYCHK")
    assert err is None and len({r.id for r in rs.rules}) == 2


def test_merge_stream_without_index_keeps_calls_apart():
    from legacylens.agent import merge_stream

    def c(id_, name, args):
        tc = NS(id=id_, function=NS(name=name, arguments=args))
        return NS(choices=[NS(delta=NS(content=None, tool_calls=[tc]), finish_reason=None)], usage=None)

    msg, _, _ = merge_stream([c("a", "read_lines", '{"start": 1}'), c("b", "read_lines", '{"start": 9}')])
    assert [t.function.arguments for t in msg.tool_calls] == ['{"start": 1}', '{"start": 9}']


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
    same, ok = Agent(idx, client=FakeClient([text_msg("xin lỗi")]), model="f").translate(rs, "vi")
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
    done, ok = Agent(idx, client=client, model="f").translate(rs, "vi")
    assert ok and [r.summary for r in done.rules] == [f"S{i}" for i in range(10)] and done.purpose == "P"
    assert done.rules[9].condition == base.condition  # a value the model left out keeps the English text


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
