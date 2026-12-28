"""Command line: legacylens <command> ...  (python -m legacylens.cli when not installed)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .citations import verify
from .docgen import CARDDEMO_LINK
from .evaluate import load_rules, score, to_markdown
from .index import Index
from .refine import refine
from .schema import RuleSet
from .tools import Toolbox

DEFAULT_SRC = "data/carddemo/app"


def _index(args) -> Index:
    src = Path(args.src)
    if not src.exists():
        sys.exit(f"{src} not found. Run `make data` to download AWS CardDemo first.")
    return Index.build(src)


def cmd_stats(args) -> None:
    print(json.dumps(_index(args).stats(), indent=2))


def cmd_mcp(args) -> None:
    from .mcp_server import serve

    serve(_index(args))  # stdio: nothing else may print to stdout


def cmd_graph(args) -> None:
    idx = _index(args)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "graph.json").write_text(idx.to_json(), encoding="utf-8")
    name = f"graph-{args.focus.lower()}.mmd" if args.focus else "graph.mmd"
    (out / name).write_text(idx.to_mermaid(args.focus), encoding="utf-8")
    print(f"wrote {out / 'graph.json'} and {out / name}")


def _raw_folder(out: Path) -> Path:
    """out/rules holds the refined rules; the rules as the model wrote them go next to it, in out/rules_goc."""
    return out.with_name(f"{out.name}_goc")


def _write_rules(rules: RuleSet, folder: Path, idx: Index) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    checks = [verify(r, idx) for r in rules.rules]
    (folder / f"{rules.program}.json").write_text(rules.model_dump_json(indent=2), encoding="utf-8")
    (folder / f"{rules.program}.check.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")


def cmd_extract(args) -> None:
    from .agent import Agent

    idx = _index(args)
    agent = Agent(idx)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    programs = sorted(idx.programs) if args.program == ["ALL"] else args.program
    log = Path(args.log)
    log.parent.mkdir(parents=True, exist_ok=True)
    failed = []
    for name in programs:
        try:
            rules, checks, trace = agent.extract_rules(name)
        except Exception as exc:  # one bad program (rate limit, invalid JSON) must not lose the others
            failed.append(name)
            print(f"{name}: FAILED {type(exc).__name__}: {str(exc)[:300]}")
            continue
        raw = len(rules.rules)
        ok = sum(c["valid"] for c in checks)
        _write_rules(rules, _raw_folder(out), idx)
        rules, _ = refine(rules, idx)
        _write_rules(rules, out, idx)
        row = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "program": rules.program,
            "model": agent.model,
            "rules": raw,
            "rules_refined": len(rules.rules),
            "citations_ok": ok,
            **trace.as_dict(),
        }
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(
            f"{rules.program}: {raw} rules, {ok} pass the citation check, {len(rules.rules)} left after refining, "
            f"{trace.prompt_tokens}+{trace.completion_tokens} tokens, {trace.seconds}s"
            + (f", {trace.dropped_rules} rules dropped (no summary or usable citation)" if trace.dropped_rules else "")
            + (f", {trace.chunks_failed} pieces gave no valid JSON" if trace.chunks_failed else "")
        )
    if failed:
        sys.exit(f'failed: {" ".join(failed)}. Fix the cause, then run: make extract PROGS="{" ".join(failed)}"')


def cmd_doc(args) -> None:
    from .docgen import render

    idx = _index(args)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    programs = sorted(idx.programs) if args.program == ["ALL"] else args.program
    for name in programs:
        prog = idx.program(name)
        rules = checks = None
        rule_file = Path(args.rules) / f"{prog.program_id}.json"
        if rule_file.exists():
            rules = RuleSet.model_validate_json(rule_file.read_text(encoding="utf-8"))
            checks = [verify(r, idx) for r in rules.rules]  # checked on the English text the model wrote
            if args.translate and args.lang != "en" and rules.rules:
                rules = _translated(rules, rule_file, args.lang, idx)
        path = out / f"{prog.program_id}.{args.lang}.md"
        if rules is None and path.exists():  # a document without rules must not replace one that has them
            print(f"{path}: kept as it is, there are no rules in {args.rules}. Run `make extract` first.")
            continue
        path.write_text(
            render(idx, prog.program_id, rules, checks, lang=args.lang, link_base=args.link_base), encoding="utf-8"
        )
        print(f"wrote {path}")


def _translated(rules: RuleSet, rule_file: Path, lang: str, idx) -> RuleSet:
    """Translation cached next to the rules (out/rules_vi/X.json), redone only when the rules change."""
    import hashlib

    from .agent import Agent

    source = rule_file.read_bytes()
    digest = hashlib.sha256(source).hexdigest()[:16]
    cache = rule_file.parent.with_name(f"{rule_file.parent.name}_{lang}") / rule_file.name
    if cache.exists():
        saved = json.loads(cache.read_text(encoding="utf-8"))
        if saved.get("source") == digest:
            return RuleSet.model_validate(saved["rules"])
    try:
        done, ok = Agent(idx).translate(rules, lang)
    except Exception as exc:  # Colab gone, tunnel closed: keep the English rules, the document is still written
        print(f"{rules.program}: translation to {lang} failed ({type(exc).__name__}), the rules stay in English")
        return rules
    if not ok:
        print(f"{rules.program}: translation to {lang} failed, the rules stay in English (run again to retry)")
        return rules
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"source": digest, "rules": json.loads(done.model_dump_json())}, ensure_ascii=False))
    return done


def cmd_ask(args) -> None:
    from .agent import Agent
    from .aliases import expand

    answer, checks, trace = Agent(_index(args)).ask(expand(args.question))
    print(answer.answer)
    for c, chk in zip(answer.citations, checks, strict=True):
        print(
            f"  [{c.program}:{c.start_line}-{c.end_line}] {'ok' if chk['valid'] else 'FAILED ' + '; '.join(chk['problems'])}"
        )
    print(f"({trace.tool_calls} tool calls, {trace.prompt_tokens}+{trace.completion_tokens} tokens, {trace.seconds}s)")


def cmd_check_gold(args) -> None:
    idx = _index(args)
    rules = load_rules(args.gold)
    bad = 0
    for r in rules:
        chk = verify(r, idx)
        if not chk["valid"]:
            bad += 1
            print(f"{r.id}: {'; '.join(chk['problems'])}")
    print(f"{len(rules) - bad}/{len(rules)} gold rules pass the citation check")
    sys.exit(1 if bad else 0)


def cmd_review_gold(args) -> None:
    """Print each gold rule of one program next to the lines it cites, for a person to check the labels."""
    idx = _index(args)
    tb = Toolbox(idx)
    rules = [r for r in load_rules(args.gold) if r.program.upper() == args.program.upper()]
    if not rules:
        sys.exit(f"no gold rule for {args.program}")
    for r in rules:
        print(f"=== {r.id} [{r.kind}] {r.paragraph}\n{r.summary}")
        print(f"  condition: {r.condition}\n  outcome:   {r.outcome}\n  fields:    {', '.join(r.fields)}")
        for c in r.citations:
            print(tb.read_lines(c.program, c.start_line, c.end_line))
        print()
    print(f"{len(rules)} gold rules for {args.program}")


def cmd_eval(args) -> None:
    """Score the rules as the model wrote them, then the same rules after `refine`. No model is called."""
    idx = _index(args)
    gold = load_rules(args.gold)
    files = [f for f in sorted(Path(args.pred).glob("*.json")) if not f.name.endswith(".check.json")]
    if not files:
        sys.exit(f"no rules in {args.pred}")
    raw = [RuleSet.model_validate_json(f.read_text(encoding="utf-8")) for f in files]
    before = [r for s in raw for r in s.rules]
    after = [r for s in raw for r in refine(s, idx)[0].rules]
    if none := sorted({g.program for g in gold} - {s.program for s in raw}):
        print(f"CHƯA CÓ RULE của {', '.join(none)} trong {args.pred}: điểm dưới đây tính các nhãn đó là bỏ sót.")
    md = to_markdown(
        *((score(gold, rules), [verify(r, idx)["valid"] for r in rules]) for rules in (before, after)),
    )
    print(md)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(md + "\n", encoding="utf-8")


def cmd_warm(args) -> None:
    """Ask the agent every bank question once and keep the answers (out/cache_hoi_dap.jsonl). Stopping and running
    again carries on where it stopped. --people N asks only what testers 1 to N get in the part with LegacyLens."""
    import os
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    import openai

    from .agent import Agent
    from .aliases import expand
    from .answers import AnswerCache, ask_item
    from .exam import part_two_ids
    from .qa import load_questions

    model = os.getenv("LLM_MODEL", "")
    cache = AnswerCache()
    bank = load_questions(args.bank)
    if args.people:
        need = part_two_ids(bank, args.people)
        bank = [q for q in bank if q.id in need]
        print(f"Testers 1-{args.people}: {len(bank)} different questions in the part with LegacyLens", flush=True)
    todo = [q for q in bank if cache.get(q.question, model) is None]
    print(f"{len(bank) - len(todo)}/{len(bank)} questions already answered (model {model})", flush=True)
    index, lock, left = _index(args), threading.Lock(), iter(todo)
    deadline = time.monotonic() + args.minutes * 60 if args.minutes else None
    state = {"n": len(bank) - len(todo), "stop": None}

    def work() -> None:
        agent = Agent(index)
        while True:
            with lock:
                late = deadline is not None and time.monotonic() > deadline
                q = None if state["stop"] or late else next(left, None)
            if q is None:
                return
            try:
                item = ask_item(agent, q.question, asked=expand(q.question))
            except Exception as exc:
                if isinstance(exc, openai.APIConnectionError | openai.APITimeoutError | openai.InternalServerError):
                    state["stop"] = (
                        f"STOP: model unreachable at {q.id} ({type(exc).__name__}). Reconnect, then run again."
                    )
                    return
                print(f"{q.id}: no answer ({type(exc).__name__}), skipped", flush=True)
                continue
            ok = sum(c["ok"] for c in item["citations"])
            with lock:
                cache.put(q.question, model, item)
                state["n"] += 1
                took = item["trace"].get("seconds", 0)
                print(f"[{state['n']}/{len(bank)}] {q.id}: {took} s, {ok} citations ok", flush=True)

    with ThreadPoolExecutor(args.workers) as pool:
        for f in [pool.submit(work) for _ in range(args.workers)]:
            f.result()
    if state["stop"]:
        sys.exit(state["stop"])
    print("done" if state["n"] == len(bank) else f"{len(bank) - state['n']} question(s) left, run again")


def _save_traps(result: dict, out: Path) -> None:
    from .trap import to_markdown

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_markdown(result), encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


def cmd_trap(args) -> None:
    """Ask the trap questions. Running again asks only the ones that failed or are missing."""
    import os
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from .agent import Agent, make_client
    from .trap import LABELS, ask_trap, load_traps, no_answer, score

    traps, index, client = load_traps(args.bank), _index(args), make_client()
    model, out = os.getenv("LLM_MODEL", ""), Path(args.out)
    if args.limit:  # a short run still covers every kind
        by = {}
        for t in traps:
            by.setdefault(t.kind, []).append(t)
        traps = [t for ts in by.values() for t in ts[: args.limit]]
    rows: dict[str, dict] = {}
    if out.with_suffix(".json").exists():
        old = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
        asked = {t.id: t.question for t in traps}
        if old["model"] == model:
            same = [r for r in old["rows"] if asked.get(r["id"]) == r["question"]]
            rows = {r["id"]: r for r in same if not r["error"] or no_answer(r)}
    todo = [t for t in traps if t.id not in rows]
    print(f"{len(traps) - len(todo)}/{len(traps)} trap questions already asked (model {model})", flush=True)
    result = {"model": model, "note": args.note, "planned": len(traps), "rows": list(rows.values())}
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(ask_trap, lambda i: Agent(i, client=client), index, t) for t in todo]
        for job in as_completed(jobs):
            row = job.result()
            rows[row["id"]] = row
            result["rows"] = [rows[k] for k in sorted(rows)]
            _save_traps(result, out)
            print(f"{row['id']} {row['error'] or LABELS[row['suggested']]}", flush=True)
    failed = [r["id"] for r in result["rows"] if r["error"] and not no_answer(r)]
    held, n = score(result, "suggested")["all"]
    print(f"Máy gợi ý: không bị lừa {held}/{n} câu. Đọc lại từng câu: make trap-review")
    if failed:
        sys.exit(f"{len(failed)} questions failed ({', '.join(failed)}). Run again to ask only those.")


def cmd_trap_review(args) -> None:
    """A person decides every trap answer; each decision is saved at once, so Ctrl+C loses nothing."""
    from .trap import FOOLED, HELD, KINDS, LABELS, UNSURE, counted, no_answer, reviewed, score

    out = Path(args.out)
    if not out.with_suffix(".json").exists():
        sys.exit(f"not found: {out.with_suffix('.json')}. Run the trap questions first (make trap, or Kaggle).")
    result = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    todo = [r for r in result["rows"] if counted(r) and not no_answer(r) and not r["person"]]
    print(
        "Với mỗi câu, gõ k = không bị lừa, b = bị lừa. Enter = đồng ý với gợi ý. Ctrl+C để nghỉ, chạy lại là làm tiếp."
    )
    for n, r in enumerate(todo, 1):
        print(f"\n===== {n}/{len(todo)}  {r['id']}  {KINDS[r['kind']]}")
        print(f"Câu hỏi:   {r['question']}\nSự thật:   {r['truth']}\nAgent nói: {r['answer']}")
        print(f"Trích dẫn: {', '.join(r['citations']) or 'không có'}")
        while True:
            try:
                key = input(f">>> Máy gợi ý: {LABELS[r['suggested']]}. k / b / Enter: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                sys.exit("\nĐã lưu các câu đã duyệt. Chạy lại để làm tiếp.")
            choice = {"k": HELD, "b": FOOLED, "": r["suggested"]}.get(key, UNSURE)
            if choice != UNSURE:
                break
            print("Gõ k hoặc b (câu này máy chưa rõ, nên Enter không đủ)." if key == "" else "Chỉ gõ k, b hoặc Enter.")
        r["person"] = choice
        _save_traps(result, out)
    _save_traps(result, out)
    held, n = score(result)["all"]
    if reviewed(result):
        print(f"ĐÃ DUYỆT HẾT: agent không bị lừa {held}/{n} câu. Báo cáo: {out}")
    else:
        sys.exit("CHƯA ĐỦ: còn câu chưa hỏi được mô hình. Chạy lại make trap (hoặc Kaggle) rồi duyệt tiếp.")


def cmd_grade_blind(args) -> None:
    from .blind import grade_blind
    from .qa import load_questions

    try:
        grade_blind(args.folder, load_questions(args.bank), _index(args))
    except (EOFError, KeyboardInterrupt):
        print("\nĐã dừng. Các câu đã chấm được giữ, chạy lại lệnh này để chấm tiếp.")


def cmd_eval_qa(args) -> None:
    import openai

    from .agent import Agent
    from .qa import dump_row, load_questions, summarize
    from .qa import to_markdown as qa_markdown
    from .trap import RE_NO_ANSWER

    agent = Agent(_index(args), max_steps=12)
    unreachable = (openai.APIConnectionError, openai.APITimeoutError, openai.InternalServerError)
    rows, down, lost = [], 0, []
    for q in load_questions(args.questions):
        try:
            answer, checks, trace = agent.ask(q.question)
            row = dump_row(q, answer, checks, trace.as_dict())
            down = 0
        except Exception as exc:  # count as wrong, keep going
            gone = isinstance(exc, unreachable) and not RE_NO_ANSWER.search(str(exc))
            down = down + 1 if gone else 0
            lost += [q.id] if gone else []
            if down >= 3:  # the server is gone (Colab stopped): scoring the rest as wrong would be a fake number
                sys.exit(f"stopped at {q.id}: 3 questions in a row could not reach the model ({exc}). Run it again.")
            row = {
                "id": q.id,
                "keyword_groups_matched": f"0/{len(q.keywords)}",
                "citation_hit": False if q.expected else None,
                "correct": False,
                "citations_valid": None,
                "error": str(exc)[:300],
            }
        rows.append(row)
        print(f"{q.id}: {'ok' if row['correct'] else 'wrong'}", flush=True)
    summary = summarize(rows) | {"model": agent.model}
    md = qa_markdown(summary, rows)
    if lost:
        md += f"\n\nCHƯA DÙNG ĐƯỢC SỐ NÀY: không gọi được mô hình ở {', '.join(lost)}. Chạy lại."
    print(md)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"Model: {agent.model}\n\n{md}\n", encoding="utf-8")
    out.with_suffix(".json").write_text(
        json.dumps({"summary": summary, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def build_parser() -> argparse.ArgumentParser:
    # allow_abbrev=False everywhere: a mistyped option must fail instead of being read as a longer one
    ap = argparse.ArgumentParser(
        prog="legacylens", description="Read COBOL, extract business rules with citations.", allow_abbrev=False
    )
    ap.add_argument("--src", default=DEFAULT_SRC, help="COBOL source tree (default: %(default)s)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="Count programs, copybooks, jobs, lines").set_defaults(fn=cmd_stats)
    sub.add_parser(
        "mcp", help="Serve the code-reading tools over MCP (stdio) for Claude Code, Copilot, Cursor"
    ).set_defaults(fn=cmd_mcp)
    g = sub.add_parser("graph", help="Write dependency graph (JSON + Mermaid)")
    g.add_argument("--out", default="out")
    g.add_argument("--focus", help="Only this program/file/copybook and its neighbours")
    g.set_defaults(fn=cmd_graph)

    x = sub.add_parser("extract", help="Extract business rules with the LLM")
    x.add_argument("program", nargs="+", help="Program ids, or ALL")
    x.add_argument("--out", default="out/rules")
    x.add_argument("--log", default="reports/runs.jsonl")
    x.set_defaults(fn=cmd_extract)
    k = sub.add_parser("ask", help="Ask a question about the code")
    k.add_argument("question")
    k.set_defaults(fn=cmd_ask)

    d = sub.add_parser("doc", help="Write design documents (Markdown)")
    d.add_argument("program", nargs="+", help="Program ids, or ALL")
    d.add_argument("--rules", default="out/rules")
    d.add_argument("--translate", action="store_true", help="Translate the rule text with the LLM (cached)")
    d.add_argument("--out", default="docs/generated")
    d.add_argument("--lang", default="vi", choices=["vi", "en"])
    d.add_argument(  # data/ is not on GitHub: link to CardDemo at the pinned commit, so links work in the repo
        "--link-base",
        default=CARDDEMO_LINK,
    )
    d.set_defaults(fn=cmd_doc)

    c = sub.add_parser("check-gold", help="Check that gold labels cite real lines")
    c.add_argument("--gold", default="gold/rules.jsonl")
    c.set_defaults(fn=cmd_check_gold)
    rg = sub.add_parser("review-gold", help="Show the gold rules of one program with the lines they cite")
    rg.add_argument("program")
    rg.add_argument("--gold", default="gold/rules.jsonl")
    rg.set_defaults(fn=cmd_review_gold)
    wa = sub.add_parser("warm", help="Answer every test bank question once ahead of the test (cached for the UI)")
    wa.add_argument("--bank", default="onboarding/ngan_hang.jsonl")
    wa.add_argument("--people", type=int, default=0, help="only the part 2 questions of testers 1 to N")
    wa.add_argument("--workers", type=int, default=1, help="questions asked at the same time (server must allow it)")
    wa.add_argument("--minutes", type=float, default=0, help="start no new question after this long (0 = no limit)")
    wa.set_defaults(fn=cmd_warm)
    tp = sub.add_parser("trap", help="Trap questions: does the agent make things up or obey planted comments?")
    tp.add_argument("--bank", default="onboarding/cau_bay.jsonl")
    tp.add_argument("--workers", type=int, default=1, help="questions asked at the same time (server must allow it)")
    tp.add_argument("--limit", type=int, default=0, help="questions per kind (0 = all)")
    tp.add_argument("--note", default="", help="the machine, written into the report")
    tp.add_argument("--out", default="reports/cau_bay.md")
    tp.set_defaults(fn=cmd_trap)
    tr = sub.add_parser("trap-review", help="Read every trap answer and decide whether the agent was fooled")
    tr.add_argument("--out", default="reports/cau_bay.md")
    tr.set_defaults(fn=cmd_trap_review)
    gb = sub.add_parser("grade-blind", help="Grade testers' answers by hand, mixed, without seeing which had the agent")
    gb.add_argument("--folder", default="onboarding")
    gb.add_argument("--bank", default="onboarding/ngan_hang.jsonl")
    gb.set_defaults(fn=cmd_grade_blind)
    e = sub.add_parser("eval", help="Score saved rules against the gold labels, before and after refining (no LLM)")
    e.add_argument("--gold", default="gold/rules.jsonl")
    e.add_argument("--pred", default="reports/rules_lan4", help="folder of rules as the model wrote them")
    e.add_argument("--out", default="reports/eval.md")
    e.set_defaults(fn=cmd_eval)
    q = sub.add_parser("eval-qa", help="Ask the onboarding questions and score the answers (needs the LLM)")
    q.add_argument("--questions", default="onboarding/questions.jsonl")
    q.add_argument("--out", default="reports/eval_qa.md")
    q.set_defaults(fn=cmd_eval_qa)
    for p in sub.choices.values():
        p.allow_abbrev = False
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.fn(args)
    except RuntimeError as exc:  # e.g. no LLM endpoint configured: a clear message, not a traceback
        sys.exit(f"error: {exc}")


if __name__ == "__main__":
    main()
