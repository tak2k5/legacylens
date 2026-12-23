"""Bring the prose of your README up to date with the README of a new LegacyLens version, keeping your numbers.

Usage: python3 scripts/cap_nhat_readme.py NEW_TEMPLATE_README [README.md]

Every "## " section of the template replaces the section of the same name in your README, and a section your README
lacks is added where the template has it. Two parts are never touched: the top (title, video link, the list under the
title) and "## Kết quả", which holds the measured numbers and the attempts tables. Running it twice changes nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

KEEP = {"## Kết quả"}
OLD_ROWS = {"| Người trả lời 20 câu": "| Người trả lời câu hỏi về code, chỉ đọc code / dùng LegacyLens"}


def sections(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(top, [(heading, body)]) where body runs up to the next '## ' heading outside a code block."""
    top: list[str] = []
    out: list[tuple[str, list[str]]] = []
    fence = False
    for line in text.splitlines():
        if line.startswith("```"):
            fence = not fence
        if not fence and line.startswith("## "):
            out.append((line.strip(), []))
        elif out:
            out[-1][1].append(line)
        else:
            top.append(line)
    return "\n".join(top), [(h, "\n".join(b)) for h, b in out]


def update(mine: str, template: str) -> str:
    top, ours = sections(mine)
    _, theirs = sections(template)
    body = dict(ours)
    order = [h for h, _ in ours]
    for i, (head, text) in enumerate(theirs):
        if head in KEEP:
            continue
        if head not in body:  # new section: after the closest earlier template section that the README has
            prev = next((h for h, _ in reversed(theirs[:i]) if h in body), None)
            order.insert(order.index(prev) + 1 if prev else 0, head)
        body[head] = text
    lines = [top] + [f"{h}\n{body[h]}" for h in order]
    out = "\n".join(lines).rstrip() + "\n"
    rows = []
    for ln in out.splitlines():  # a results row renamed since: keep its value, use the new name
        old_name = next((o for o in OLD_ROWS if ln.startswith(o)), None)
        rows.append(f"{OLD_ROWS[old_name]} |{ln.split('|', 2)[2]}" if old_name else ln)
    return "\n".join(rows) + "\n"


def main(argv: list[str]) -> None:
    if not argv:
        sys.exit(__doc__)
    template = Path(argv[0]).read_text(encoding="utf-8")
    path = Path(argv[1] if len(argv) > 1 else "README.md")
    old = path.read_text(encoding="utf-8")
    new = update(old, template)
    path.write_text(new, encoding="utf-8")
    print("README: đã cập nhật" if new != old else "README: không có gì đổi")


if __name__ == "__main__":
    main(sys.argv[1:])
