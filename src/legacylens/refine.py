"""Turn the many small rules a model writes into one rule per decision. No model is called here.

Reading a program piece by piece finds most rules but splits them: one EVALUATE with eleven WHEN branches becomes
eleven rules, and every file status check becomes a rule too. This step works on the source lines a rule cites:

1. drop a rule that only tests a file status or an I/O result flag, cites no decision, or does nothing (CONTINUE);
2. merge the rules that sit in the same innermost IF or EVALUATE block, keeping every citation.

It never adds a rule or a line the model did not cite, and the rules before this step stay in out/rules.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .index import Index
from .parser import Program, _mask_strings, code_lines
from .schema import BusinessRule, RuleSet

RE_DECISION = re.compile(r"\b(IF|EVALUATE|WHEN|COMPUTE|ADD|SUBTRACT|MULTIPLY|DIVIDE|XCTL|INVALID KEY|RETURN-CODE)\b")
RE_FIELD = re.compile(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b")
# file status fields, and the flags CardDemo sets from them
RE_IO_FIELD = re.compile(r"-STATUS$|^APPL-(AOK|EOF|RESULT)$")
RE_BLOCK = re.compile(r"(?<![A-Z0-9-])(END-IF|END-EVALUATE|IF|EVALUATE)(?![A-Z0-9-])")
SLACK = 1  # a model's range is often one line off the block it describes


def blocks(prog: Program) -> list[tuple[int, int]]:
    """Line range of every IF and EVALUATE. A block without END-IF ends at the period, as in COBOL."""
    done: list[tuple[int, int]] = []
    open_: list[tuple[int, str]] = []
    for n, text in code_lines(Path(prog.path)):
        code = _mask_strings(text).upper()
        for m in RE_BLOCK.finditer(code):
            word = m.group(1)
            if not word.startswith("END-"):
                open_.append((n, word))
            elif open_:
                done.append((open_.pop()[0], n))
        if code.rstrip().endswith("."):
            done += [(start, n) for start, _ in open_]
            open_ = []
    return sorted(done)


def _span(rule: BusinessRule) -> tuple[int, int]:
    return min(c.start_line for c in rule.citations), max(c.end_line for c in rule.citations)


def why_drop(rule: BusinessRule, code: dict[int, str]) -> str | None:
    """The reason a rule is not a business decision, or None to keep it."""
    fields = set(RE_FIELD.findall(_mask_strings((rule.condition or "").upper())))
    if fields and all(RE_IO_FIELD.search(f) for f in fields):
        return "file status"
    cited = [code.get(n, "") for c in rule.citations for n in range(c.start_line, c.end_line + 1)]
    if not any(RE_DECISION.search(line) for line in cited):
        return "no decision"
    if (rule.outcome or "").strip().rstrip(".").upper() == "CONTINUE":
        return "does nothing"
    return None


def _join(parts: list[str | None]) -> str | None:
    """Number the branches, so condition 2 still goes with outcome 2."""
    if not any(parts):
        return None
    return " ".join(f"({i}) {p or 'always'}" for i, p in enumerate(parts, 1))


def _merge(rules: list[BusinessRule]) -> BusinessRule:
    if len(rules) == 1:
        return rules[0].model_copy()
    return rules[0].model_copy(
        update={
            "kind": Counter(r.kind for r in rules).most_common(1)[0][0],
            "summary": " ".join(dict.fromkeys(r.summary.strip() for r in rules)),
            "condition": _join([r.condition for r in rules]),
            "outcome": _join([r.outcome for r in rules]),
            "fields": list(dict.fromkeys(f for r in rules for f in r.fields)),
            "citations": [c for r in rules for c in r.citations],
        }
    )


def refine(rules: RuleSet, index: Index) -> tuple[RuleSet, dict[str, int]]:
    """Return the shorter rule set and how many rules each step removed."""
    prog = index.program(rules.program)
    code = {n: _mask_strings(text).upper() for n, text in code_lines(Path(prog.path))}
    ranges = blocks(prog)
    removed: Counter[str] = Counter()
    groups: dict[object, list[BusinessRule]] = {}
    for i, rule in enumerate(rules.rules):
        reason = why_drop(rule, code)
        if reason:
            removed[reason] += 1
            continue
        start, end = _span(rule)
        around = [(b - a, a, b) for a, b in ranges if a - SLACK <= start and end <= b + SLACK]
        groups.setdefault(min(around)[1:] if around else i, []).append(rule)
    out = [_merge(g) for g in groups.values()]
    removed["merged"] = sum(len(g) - 1 for g in groups.values())
    for i, r in enumerate(out, 1):
        r.id = f"{prog.program_id}-R{i}"
    return RuleSet(program=rules.program, purpose=rules.purpose, rules=out), dict(removed)
