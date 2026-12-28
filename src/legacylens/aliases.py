"""Vietnamese names without diacritics for the five CardDemo programs, so a reader can find a program by what it does.

The real program ids stay the key everywhere (citations, gold labels, GitHub links); these names are only shown next to
them and can be typed in a question instead of the id. Each name follows the "Function:" line of the program header.
"""

from __future__ import annotations

import re

ALIASES = {
    "CBACT04C": "tinh-lai-hang-thang",
    "CBTRN02C": "ghi-so-giao-dich-hang-ngay",
    "COBIL00C": "thanh-toan-hoa-don",
    "COSGN00C": "dang-nhap",
    "COTRN02C": "them-giao-dich",
}
_BY_NAME = {v: k for k, v in ALIASES.items()}


def label(program: str) -> str:
    """'COBIL00C · thanh-toan-hoa-don', or the id alone when there is no name."""
    name = ALIASES.get(program)
    return f"{program} · {name}" if name else program


def expand(question: str) -> str:
    """Put the program id in front of every Vietnamese name typed in the question, so the agent finds the program."""
    names = sorted(_BY_NAME, key=len, reverse=True)
    pattern = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, names)) + r")(?![\w-])", re.I)
    return pattern.sub(lambda m: f"{_BY_NAME[m.group(1).lower()]} ({m.group(1).lower()})", question)
