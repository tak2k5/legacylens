"""Rule extraction before and after the refining step (refine.py), shown as one table.

The step was designed while looking at the labels of five programs, so its score there is flattering. The four other
programs were drawn at random and labelled before the model read them: that row is the one to quote.
"""

from __future__ import annotations

from .citations import verify
from .evaluate import score
from .index import Index
from .schema import BusinessRule

HEADING = "### Lọc và gộp rule"
NAMES = {"new": "Chưa dùng để chỉnh", "dev": "Đã dùng để chỉnh"}


def _cell(gold: list[BusinessRule], pred: list[BusinessRule], index: Index) -> dict:
    result = score(gold, pred)
    scored = [p for p in pred if p.program in set(result["programs"])]
    keep = ("programs", "gold", "predicted", "matched", "precision", "recall", "f1", "missed")
    valid = sum(verify(p, index)["valid"] for p in scored) / len(scored) if scored else None
    return {k: result[k] for k in keep} | {"citation_validity": valid}


def build(golds: dict[str, list[BusinessRule]], raw: list[BusinessRule], refined: list[BusinessRule], index: Index):
    """Refuses a program without predictions: a run that failed must not look like a low recall."""
    for name, gold in golds.items():
        missing = {g.program for g in gold} - {p.program for p in raw}
        if missing:
            raise RuntimeError(f"no extracted rules for {', '.join(sorted(missing))} ({name} programs)")
    return {n: {"raw": _cell(g, raw, index), "refined": _cell(g, refined, index)} for n, g in golds.items()}


def _prf(c: dict) -> str:
    return f"{c['precision']:.1%} / {c['recall']:.1%} / {c['f1']:.1%}"


def to_table(result: dict) -> list[str]:
    lines = [
        "| Chương trình | Nhãn | Số rule trước → sau | P / R / F1 trước | P / R / F1 sau |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name in ("new", "dev"):
        a, b = result[name]["raw"], result[name]["refined"]
        lines.append(
            f"| {NAMES[name]}: {', '.join(a['programs'])} | {a['gold']} | {a['predicted']} → {b['predicted']} "
            f"| {_prf(a)} | {_prf(b)} |"
        )
    return lines


def section(result: dict) -> list[str]:
    return [
        "Mô hình tìm được phần lớn rule nhưng tách quá nhỏ. Một bước không dùng AI (`src/legacylens/refine.py`) bỏ rule chỉ kiểm tra",
        "trạng thái file và gộp các nhánh của cùng một IF hoặc EVALUATE. Tôi chỉnh bước này trên 5 chương trình cũ, nên dòng đầu,",
        "4 chương trình chọn ngẫu nhiên và gán nhãn trước khi mô hình đọc, mới là số khách quan.",
        "",
        *to_table(result),
    ]
