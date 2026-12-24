"""Stress test: how the agent holds up when several people ask at the same time.

One level = `people` threads asking without a pause until the level's questions run out. Level k uses question k of
every program in the bank, so all levels have the same mix of programs and no question comes back at a later level
(a repeated prompt would be served from the model server's cache and look faster than it is).
Failed requests are not retried here: they are what the test counts.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from .qa import Question, dump_row


def level_questions(bank: list[Question], level: int) -> list[Question]:
    """Question number `level` (0, 1, ...) of every program."""
    by: dict[str, list[Question]] = {}
    for q in bank:
        by.setdefault(q.program or q.id, []).append(q)
    return [qs[level] for _, qs in sorted(by.items()) if level < len(qs)]


def percentile(values: list[float], p: float) -> float:
    """Nearest rank, so the result is always a time that was really measured."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


def _is_server_error(exc: Exception) -> bool:
    import openai

    return isinstance(exc, openai.APIConnectionError | openai.APIStatusError)  # timeouts are connection errors


def run_level(
    make_agent: Callable, questions: list[Question], people: int, mode: str, deadline: float | None = None
) -> dict:
    """Ask every question with `people` threads; no new question starts after `deadline` (time.monotonic())."""
    todo, rows, lock = list(questions), [], threading.Lock()

    def person() -> None:
        agent = make_agent()
        while True:
            with lock:
                if not todo or (deadline is not None and time.monotonic() > deadline):
                    return
                q = todo.pop(0)
            t0 = time.monotonic()
            try:
                answer, checks, trace = agent.ask(q.question, mode=mode)
                row = dump_row(q, answer, checks, trace.as_dict()) | {"error": None}
            except Exception as exc:  # counted, the other people keep asking
                kind = "server" if _is_server_error(exc) else "format"
                row = {"id": q.id, "correct": False, "error": kind, "detail": f"{type(exc).__name__}: {exc}"[:200]}
            row["wait"] = round(time.monotonic() - t0, 2)
            with lock:
                rows.append(row)

    start = time.monotonic()
    with ThreadPoolExecutor(people) as pool:
        for f in [pool.submit(person) for _ in range(people)]:
            f.result()
    minutes = (time.monotonic() - start) / 60
    good = [r for r in rows if not r["error"]]
    valid = [r["citations_valid"] for r in good if r["citations_valid"] is not None]
    waits = [r["wait"] for r in good]
    return {
        "people": people,
        "planned": len(questions),
        "asked": len(rows),
        "answered": len(good),
        "server_errors": sum(r["error"] == "server" for r in rows),
        "format_errors": sum(r["error"] == "format" for r in rows),
        "p50": round(percentile(waits, 50), 1) if waits else None,
        "p95": round(percentile(waits, 95), 1) if waits else None,
        "per_minute": round(len(good) / minutes, 2) if minutes else 0.0,
        "correct": sum(r["correct"] for r in good),
        "citations_valid": round(sum(valid) / len(valid), 3) if valid else None,
        "rows": sorted(rows, key=lambda r: r["id"]),
    }


def best_level(levels: list[dict]) -> dict | None:
    """Where the server is full: the fewest people that reach 90% of the best answers per minute. More people than
    that mostly wait longer. Only levels that ran to the end count."""
    full = [lv for lv in levels if lv["asked"] == lv["planned"] and lv["answered"]]
    if not full:
        return None
    top = max(lv["per_minute"] for lv in full)
    return min((lv for lv in full if lv["per_minute"] >= 0.9 * top), key=lambda lv: lv["people"])


def summary_line(levels: list[dict], lang: str = "vi") -> str | None:
    """One line for the README and the CV, true whether or not more people get more answers per minute."""
    full = [lv for lv in levels if lv["asked"] == lv["planned"] and lv["answered"]]
    if not full:
        return None
    lo, hi = min(full, key=lambda lv: lv["people"]), max(full, key=lambda lv: lv["people"])
    asked, errors = sum(lv["asked"] for lv in full), sum(lv["server_errors"] for lv in full)
    people, rate, p95 = (str(lo[k]) if lo is hi else f"{lo[k]} → {hi[k]}" for k in ("people", "per_minute", "p95"))
    if lang == "en":
        return f"{people} concurrent users: {rate} answers/min, p95 {p95} s, {errors} of {asked} requests failed"
    return f"{people} người hỏi cùng lúc: {rate} câu mỗi phút, p95 {p95} giây, lỗi {errors}/{asked} lần hỏi"


def headline(levels: list[dict]) -> str:
    best, line = best_level(levels), summary_line(levels)
    if best is None:
        return "Chưa có mức nào chạy hết câu hỏi, nên chưa kết luận được."
    one = next((lv for lv in levels if lv["people"] == 1 and lv["answered"] and lv["asked"] == lv["planned"]), None)
    if one is best and len(levels) > 1:
        what = "Máy đã hết sức từ một người hỏi: thêm người thì chỉ chờ lâu hơn, số câu mỗi phút không tăng."
    else:
        what = f"Máy đạt gần hết sức ở mức {best['people']} người hỏi cùng lúc: {best['per_minute']} câu mỗi phút."
        if one and best is not one and one["per_minute"]:
            what += f" Gấp {best['per_minute'] / one['per_minute']:.1f} lần khi chỉ có một người hỏi."
    return f"{what} {line}."


def to_markdown(result: dict) -> str:
    levels = result["levels"]
    out = [
        "# Stress test: nhiều người hỏi agent cùng lúc",
        "",
        f"**{headline(levels)}**",
        "",
        f"Mô hình {result['model']}, cách hỏi {result['mode']}. {result['note']}".rstrip(),
        "",
        "| Người hỏi cùng lúc | Câu trả lời được | Lỗi máy chủ | Sai định dạng | Chờ p50 | Chờ p95 | Câu mỗi phút | Trích dẫn qua kiểm tra |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for lv in levels:
        cut = "" if lv["asked"] == lv["planned"] else f" (hết giờ, định hỏi {lv['planned']})"
        sec = [f"{lv[k]} giây" if lv[k] is not None else "-" for k in ("p50", "p95")]
        ok = f"{lv['citations_valid']:.1%}" if lv["citations_valid"] is not None else "-"
        out.append(
            f"| {lv['people']} | {lv['answered']}/{lv['asked']}{cut} | {lv['server_errors']} | {lv['format_errors']} | "
            f"{sec[0]} | {sec[1]} | {lv['per_minute']} | {ok} |"
        )
    shown = [lv for lv in levels if lv["answered"]]
    if shown:
        axis = ", ".join(f'"{lv["people"]} người"' for lv in shown)
        for title, key in (("Câu mỗi phút", "per_minute"), ("Chờ p95 (giây)", "p95")):
            bars = ", ".join(str(lv[key]) for lv in shown)
            out += ["", "```mermaid", "xychart-beta", f'    title "{title}"', f"    x-axis [{axis}]"]
            out += [f"    bar [{bars}]", "```"]
    answered = sum(lv["answered"] for lv in levels)
    out += [
        "",
        f"Độ đúng không phải mục đích của bài này. Chấm tự động theo từ khóa thì {sum(lv['correct'] for lv in levels)}/{answered} câu",
        "đạt. Cách chấm này chặt: câu trả lời đúng ý mà không chứa đúng từ khóa, hoặc trích dòng khác, vẫn bị tính là sai. Các",
        "mức dùng loại câu khác nhau (câu đầu tiên của phần lớn chương trình hỏi mã giao dịch CICS), nên đừng so số đúng giữa",
        "các mức. Độ đúng của hỏi đáp xem ở `eval_qa.md`.",
        "",
        "Cách đo: mỗi người ảo hỏi liên tục, xong câu này hỏi ngay câu khác. Mỗi mức dùng một câu của mỗi chương trình trong",
        "`onboarding/ngan_hang.jsonl`, và không câu nào lặp lại ở mức khác. Lần gọi lỗi không được thử lại. Mỗi mức chỉ có",
        "vài chục câu, nên p95 gần như là câu chậm nhất trong các câu trả lời được.",
    ]
    return "\n".join(out) + "\n"
