"""Tools the agent may call. Each returns plain text with file line numbers so the model can cite them."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from .index import Index

MAX_LINES = 120
MAX_HITS = 40
CONSTANT_CHARS = 4500  # of one program's data declarations handed to the model with a question
RE_DATA_ITEM = re.compile(r"^(\d\d)\s+([A-Z0-9-]+)\b(.*)$", re.I | re.S)
RE_EMPTY_VALUE = re.compile(r"\b(SPACES?|ZEROE?S?|LOW-VALUES?|HIGH-VALUES?|0+|'\s*')$", re.I)
COMMENT_TAG = "[COMMENT, not code]"


class Toolbox:
    def __init__(self, index: Index):
        self.index = index
        self.tag_comments = False  # Agent.ask turns it on: a comment can be out of date, or planted
        self._tools: dict[str, tuple[Callable[..., str], dict]] = {
            "program_outline": (
                self.program_outline,
                {
                    "description": "Structure of one program: kind, files with read/write mode, transfers to other programs, copybooks, paragraphs with line ranges and PERFORM targets.",
                    "parameters": {
                        "type": "object",
                        "properties": {"program": {"type": "string"}},
                        "required": ["program"],
                    },
                },
            ),
            "read_lines": (
                self.read_lines,
                {
                    "description": f"Read source lines of a program with line numbers (at most {MAX_LINES} lines per call).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "program": {"type": "string"},
                            "start": {"type": "integer"},
                            "end": {"type": "integer"},
                        },
                        "required": ["program", "start", "end"],
                    },
                },
            ),
            "read_paragraph": (
                self.read_paragraph,
                {
                    "description": "Read one paragraph of a program by name, with line numbers.",
                    "parameters": {
                        "type": "object",
                        "properties": {"program": {"type": "string"}, "paragraph": {"type": "string"}},
                        "required": ["program", "paragraph"],
                    },
                },
            ),
            "open_copybook": (
                self.open_copybook,
                {
                    "description": "Read a copybook (record layout) with line numbers.",
                    "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
                },
            ),
            "who_uses": (
                self.who_uses,
                {
                    "description": "Who calls a program, or which programs read/write a file or include a copybook; plus the transitive impact set.",
                    "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
                },
            ),
            "search_code": (
                self.search_code,
                {
                    "description": f"Regex search over all programs; returns up to {MAX_HITS} hits as PROGRAM:line: text.",
                    "parameters": {
                        "type": "object",
                        "properties": {"pattern": {"type": "string"}},
                        "required": ["pattern"],
                    },
                },
            ),
        }

    # ---------- schema for the LLM ----------
    def specs(self) -> list[dict[str, Any]]:
        return [{"type": "function", "function": {"name": n, **spec}} for n, (_, spec) in self._tools.items()]

    def call(self, name: str, arguments: str | dict) -> str:
        if name not in self._tools:
            return f"ERROR: unknown tool {name}"
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else arguments
            return self._tools[name][0](**args)
        except Exception as exc:  # the model sees the error and can recover
            return f"ERROR: {type(exc).__name__}: {exc}"

    # ---------- tools ----------
    def program_catalogue(self) -> str:
        """One line per program: kind and the 'Function:' line of its header comment (CardDemo convention)."""
        return "\n".join(
            f"{name} ({prog.kind}): {self.program_function(name) or '-'}"
            for name, prog in sorted(self.index.programs.items())
        )

    def program_function(self, program: str) -> str:
        """The 'Function:' line of a program's header comment, with its wrapped continuation; '' when absent."""
        lines = self.index.read_lines(self.index.program(program).path, 1, 40)
        what = ""
        for i, (_, text) in enumerate(lines):
            m = re.search(r"\*\s*Function\s*:\s*(.*)", text, re.I)
            if not m:
                continue
            what = m.group(1)
            for _, more in lines[i + 1 : i + 3]:  # wrapped description
                body = more[7:].strip(" *") if len(more) > 6 and more[6] == "*" else ""
                if not body or ":" in body:
                    break
                what += " " + body
            break
        return re.sub(r"\s*\*?\s*\d{8}$", "", what).strip(" *")

    def program_outline(self, program: str) -> str:
        p = self.index.program(program)
        out = [f"PROGRAM {p.program_id} ({p.kind}, {p.loc} lines of code, file {p.path.split('/')[-1]})"]
        if p.file_ops:
            out.append("FILES:")
            seen = set()
            for op in p.file_ops:
                ds = self.index.dataset_for(p, op.file)
                key = (op.file, op.mode)
                if key not in seen:
                    seen.add(key)
                    out.append(
                        f"  {op.mode:<10} {op.file}" + (f" -> {ds}" if ds != op.file else "") + f" (line {op.line})"
                    )
        transfers = p.transfers()
        if transfers:
            out.append("TRANSFERS:")
            out += [f"  {verb} {target} (line {line})" for verb, target, line in transfers]
        if p.copybooks:
            out.append("COPYBOOKS: " + ", ".join(f"{c.name}@{c.line}" for c in p.copybooks))
        out.append("PARAGRAPHS:")
        for para in p.paragraphs:
            performs = sorted({r.name for r in para.performs})
            out.append(f"  {para.name} [{para.start}-{para.end}]" + (f" -> {', '.join(performs)}" if performs else ""))
        return "\n".join(out)

    def program_constants(self, program: str, question: str = "", limit: int = CONSTANT_CHARS) -> str:
        """What the program declares before its PROCEDURE DIVISION: files (SELECT ... ASSIGN, organization, key) and
        data items with a literal VALUE or an OCCURS count. Transaction IDs, file names, messages and page sizes live
        here, far from the paragraph that uses them. Over the limit, items sharing a word with the question stay."""
        p = self.index.program(program)
        entries: list[tuple[int, str]] = []
        start, words = 0, []
        for n, text in self.index.read_lines(p.path, 1, p.total_lines):
            if re.match(r"\s*PROCEDURE\s+DIVISION", text[7:], re.I):
                break
            if len(text) < 8 or text[6] in "*/" or not text[7:].strip():
                continue
            start = start or n
            words.append(text[7:].strip())
            if text.rstrip().endswith("."):
                entries.append((start, " ".join(words).rstrip(".")))
                start, words = 0, []
        out = []
        for n, entry in entries:
            entry = re.sub(r"\s+", " ", entry)
            item = RE_DATA_ITEM.match(entry)
            if entry.upper().startswith("SELECT "):
                out.append(f"  {entry} (line {n})")
            elif item and item[2].upper() != "FILLER":
                rest = item[3]
                value = re.search(r"\bVALUES?\b(?: IS| ARE)?\s*(.+)$", rest, re.I)
                occurs = re.search(r"\bOCCURS \d+", rest, re.I)
                if value and not RE_EMPTY_VALUE.search(value[1].strip()):
                    out.append(f"  {item[2]} = {value[1].strip()} (line {n})")
                elif occurs:
                    out.append(f"  {item[2]} {occurs[0]} (line {n})")
        if sum(len(x) + 1 for x in out) > limit:
            asked = {w for w in re.findall(r"[A-Z0-9]{3,}", question.upper()) if w != p.program_id}
            order = sorted(
                range(len(out)), key=lambda i: -len(asked & set(re.findall(r"[A-Z0-9]{3,}", out[i].upper())))
            )
            keep, size = set(), 0
            for i in order:
                if size + len(out[i]) + 1 > limit:
                    break
                keep.add(i)
                size += len(out[i]) + 1
            out = [x for i, x in enumerate(out) if i in keep] + ["  ... more: use search_code or read_lines"]
        return "\n".join(out)

    def read_lines(self, program: str, start: int, end: int) -> str:
        p = self.index.program(program)
        end = min(end, start + MAX_LINES - 1)
        lines = self.index.read_lines(p.path, start, end)
        if self.tag_comments:
            lines = [
                (n, f"{COMMENT_TAG} {t[7:].strip()}" if len(t) > 7 and t[6] in "*/" and re.search(r"\w", t[7:]) else t)
                for n, t in lines
            ]
        return "\n".join(f"{n:>5}: {t}" for n, t in lines)

    def read_paragraph(self, program: str, paragraph: str) -> str:
        p = self.index.program(program)
        para = p.paragraph(paragraph)
        if para is None:
            return f"ERROR: no paragraph {paragraph} in {p.program_id}"
        text = self.read_lines(program, para.start, para.end)
        if para.end - para.start + 1 > MAX_LINES:
            text += f"\n... truncated; continue with read_lines from {para.start + MAX_LINES}"
        return text

    def open_copybook(self, name: str) -> str:
        cb = self.index.copybooks.get(name.upper())
        if cb is None:
            return f"ERROR: copybook {name} not in source tree (system copybook or missing)"
        lines = self.index.read_lines(cb.path, 1, min(cb.total_lines, MAX_LINES))
        return f"COPYBOOK {cb.name}\n" + "\n".join(f"{n:>5}: {t}" for n, t in lines)

    def who_uses(self, name: str) -> str:
        direct = self.index.callers(name)
        if not direct:
            return f"No program, file or copybook named {name} has users in the graph."
        lines = [f"  {d['from'].split(':', 1)[1]} {d['rel']} (line {d['line']})" for d in direct]
        impact = self.index.impact(name)
        return "DIRECT:\n" + "\n".join(lines) + f"\nIMPACT ({len(impact)} programs): {', '.join(impact)}"

    def search_code(self, pattern: str) -> str:
        rx = re.compile(pattern, re.I)
        hits = []
        for p in self.index.programs.values():
            for n, t in self.index.read_lines(p.path, 1, p.total_lines):
                if len(t) > 6 and t[6] in "*/":
                    continue
                if rx.search(t):
                    hits.append(f"{p.program_id}:{n}: {t.strip()}")
                    if len(hits) >= MAX_HITS:
                        return "\n".join(hits) + "\n... more hits, narrow the pattern"
        return "\n".join(hits) or "no hits"
