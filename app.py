"""Streamlit UI: ask about CardDemo, read a program's design document next to the agent, see how the agent was
measured, take the timed test.

Run with `make ui`. Asking needs the model (.env); reading the documents works offline.
"""

import json
import os
from pathlib import Path

import streamlit as st

from legacylens.aliases import expand, label
from legacylens.answers import AnswerCache, ask_item, measured_answers
from legacylens.citations import verify
from legacylens.docgen import CARDDEMO_LINK, render
from legacylens.evaluate import before_and_after, interval, load_rules, to_markdown
from legacylens.exam import (
    BANK,
    DEFAULT_MINUTES,
    MAX_PEOPLE,
    METHOD_NAMES,
    MIN_PAIRS,
    PER_PART,
    READ,
    TOOL,
    Exam,
    headline,
    paper,
    parts,
    questions_in,
    summary,
)
from legacylens.index import Index
from legacylens.qa import load_questions
from legacylens.schema import RuleSet
from legacylens.tools import Toolbox
from legacylens.trap import HELD, KINDS, no_answer
from legacylens.trap import score as trap_score

SRC = os.getenv("LEGACYLENS_SRC", "data/carddemo/app")
RULES = Path(os.getenv("LEGACYLENS_RULES", "out/rules"))
DOCS = Path("docs/generated")  # written by make doc, kept in git
GOLD, SCORED, TRAPS = Path("gold/rules.jsonl"), Path("reports/rules_lan4"), Path("reports/cau_bay.json")
# The machine that runs the timed test has the exam seed in its .env. It must not show answers or labels to testers.
EXAM_MACHINE = bool(os.getenv("LEGACYLENS_EXAM_SEED"))

st.set_page_config(page_title="LegacyLens", page_icon="🔎", layout="wide")


@st.cache_resource
def load_index(src: str) -> Index:
    return Index.build(src)


@st.cache_data
def catalogue(src: str) -> dict[str, str]:
    """Program id -> what its header says it does."""
    out = {}
    for line in Toolbox(load_index(src)).program_catalogue().splitlines():
        name, _, what = line.partition(": ")
        out[name.split(" ")[0]] = what
    return out


@st.cache_data
def source_text(src: str, program: str) -> tuple[str, str, int]:
    """(file name, full source, line count) for the code shown under a test question."""
    path = Path(load_index(src).program(program).path)
    text = path.read_text(encoding="utf-8", errors="replace")
    return path.name, text, text.count("\n") + 1


def question_context(q) -> None:
    """Under a test question: which program it is about, what its header says, and the whole source."""
    if not q.program:
        return
    p = idx.program(q.program)
    name, text, n = source_text(SRC, q.program)
    kind = "chạy theo lô (batch)" if p.kind == "batch" else "màn hình CICS (online)"
    what = catalogue(SRC).get(q.program, "-")
    note = f" Ghi chú đầu file: _{what}_" if what != "-" else ""
    st.caption(f"Chương trình **{q.program}**, {kind}, file {name}, {n} dòng.{note}")
    with st.expander(f"Xem toàn bộ mã nguồn {name}"):
        st.code(text, language="cobol", line_numbers=True, height=420)


def ask_agent(question: str, add_vi: bool = False) -> dict | None:
    """The agent's answer with checked citations, from the cache when this question was asked before with the same
    model and mode; None after showing why it failed."""
    from legacylens.agent import Agent

    cache, model = AnswerCache(), os.getenv("LLM_MODEL", "")
    item = cache.get(question, model)
    try:
        agent = None
        if item is None:
            with st.spinner("Đang đọc code (30 giây đến 2 phút)..."):
                agent = Agent(idx)
                item = ask_item(agent, question, asked=expand(question))
            cache.put(question, model, item)
        if add_vi and not item.get("vi"):
            with st.spinner("Đang dịch sang tiếng Việt..."):
                item["vi"] = (agent or Agent(idx)).translate_answer(item["answer"], "vi")
    except Exception as exc:  # no .env, Colab stopped, model gave no JSON
        msg = str(exc)
        if "No LLM endpoint" in msg:
            st.error(
                "Chưa nối mô hình nên chưa hỏi câu mới được. Chạy `notebooks/colab_llm.ipynb` trên Colab rồi điền `.env`, "
                "hoặc xem các câu đã có sẵn câu trả lời ở mục Hỏi đáp."
            )
        elif "Connection" in type(exc).__name__ or "530" in msg or "1033" in msg:
            st.error(
                "Không gọi được mô hình: Colab đã ngắt. Chạy lại notebook, dán 4 dòng mới vào `.env` rồi mở lại giao diện."
            )
        else:
            st.error(f"{type(exc).__name__}: {msg[:400]}")
        return None
    return item


def show_answer(item: dict, open_first: bool = False, vi_wanted: bool = False, show_question: bool = True) -> None:
    """An agent answer with its citations: the checked ones first, each opening the cited code."""
    if show_question:
        st.markdown(f"**❓ {item['question']}**")
    if "correct" in item:  # a question scored by make eval-qa
        verdict = "đúng" if item["correct"] else "sai hoặc thiếu"
        st.caption(f"{'✅' if item['correct'] else '❌'} Khi chấm theo đáp án, câu trả lời này **{verdict}**.")
    st.markdown(item["answer"])
    if item["vi"]:
        st.markdown(f"🇻🇳 {item['vi']}")
    elif vi_wanted and item["vi"] is None:
        st.caption("Chưa dịch được sang tiếng Việt, đọc bản tiếng Anh ở trên.")
    cits = sorted(item["citations"], key=lambda c: not c["ok"])  # verified ones first
    good = sum(c["ok"] for c in cits)
    if cits:
        st.caption(f"Trích dẫn: {good}/{len(cits)} qua kiểm tra tự động. Chỉ tin các trích dẫn ✅, mở ra để xem code.")
    else:
        st.caption("Không có trích dẫn: tự kiểm tra lại trong code trước khi tin câu trả lời.")
    for i, c in enumerate(cits):
        head = f"{label(c['program'])} · dòng {c['start']}-{c['end']}"
        if c["ok"]:
            with st.expander(f"✅ {head}", expanded=open_first and i == 0):
                st.code(tb.read_lines(c["program"], c["start"], c["end"]), language="cobol")
                st.markdown(f"[Mở trên GitHub]({github_link(c['program'], c['start'], c['end'])})")
        else:
            with st.expander(f"⚠️ {head} · không qua kiểm tra"):
                st.warning("Lý do: " + "; ".join(c["problems"]))
                st.code(tb.read_lines(c["program"], c["start"], c["end"]), language="cobol")
    t = item["trace"]
    if "correct" in item:
        st.caption(f"Câu trả lời thật của mô hình, lưu lại từ lần đo · mất {t.get('seconds', 0)} giây")
    elif item.get("cached"):
        st.caption(f"Trả lời có sẵn (câu này đã được hỏi trước) · lần đầu mất {t.get('seconds', 0)} giây")
    else:
        st.caption(f"{t.get('tool_calls', 0)} lần đọc code · {t.get('seconds', 0)} giây")


def github_link(program: str, start: int, end: int) -> str:
    p = idx.program(program)
    rel = Path(p.path).resolve().relative_to(idx.root.resolve()).as_posix()
    return f"{CARDDEMO_LINK}{rel}#L{start}-L{end}"


@st.cache_data
def ready_answers(src: str) -> list[dict]:
    """Empty on the exam machine: 15 of these 20 questions touch the same lines as exam questions, and their ✅/❌ would
    tell a tester the answer."""
    return [] if EXAM_MACHINE else measured_answers(load_index(src))


@st.cache_data
def rule_scores(src: str) -> list[tuple[dict, list[bool]]]:
    """The saved rules of the last measurement scored again, before and after refining: what `make eval` prints."""
    raw = [RuleSet.model_validate_json(f.read_text(encoding="utf-8")) for f in sorted(SCORED.glob("*.json"))]
    return before_and_after(load_rules(GOLD), raw, load_index(src))


idx = load_index(SRC)
tb = Toolbox(idx)
programs = sorted(idx.programs)
st.session_state.setdefault("question", "")
st.session_state.setdefault("history", [])


def scoped(question: str, program: str) -> str:
    """Name the program in a question asked next to its document, so the agent knows where to look."""
    q = question.strip()
    return q if program.lower() in q.lower() else f"In {program}: {q}"


def _about(item: dict) -> set[str]:
    """The programs a measured question is about: named in it, or cited in the answer when it names none."""
    named = {p for p in programs if p in item["question"]}
    return named or {c["program"] for c in item["citations"]}


def doc_page(program: str, lang: str) -> None:
    """The whole design document of one program: overview, files, transfers, callers, copybooks, paragraph flow,
    the business rules the agent extracted earlier (when there are any), the paragraph list and the full source."""
    rules = checks = None
    rule_file = RULES / f"{program}.json"
    if rule_file.exists():
        rules = RuleSet.model_validate_json(rule_file.read_text(encoding="utf-8"))
        checks = [verify(r, idx) for r in rules.rules]
    shown = rules
    cached = RULES.with_name(f"{RULES.name}_{lang}") / f"{program}.json"  # written by make doc ARGS=--translate
    if rules and lang != "en" and cached.exists():
        shown = RuleSet.model_validate(json.loads(cached.read_text(encoding="utf-8"))["rules"])
    saved = DOCS / f"{program}.{lang}.md"  # out/ is lost with the Codespace: then show the document kept in git
    if rules or saved.exists():
        st.caption(
            "🤖 Mục **Quy tắc nghiệp vụ** do agent trích từ code từ trước, mỗi rule kèm dòng code đã kiểm tra tự động. "
            "Các mục còn lại là phân tích tĩnh, không dùng AI."
        )
    else:
        st.caption(
            f"{program} chưa được agent trích rule, nên mục Quy tắc nghiệp vụ trống. Các mục còn lại là phân tích tĩnh, "
            "không dùng AI. Muốn biết rule, hỏi agent ở khung bên cạnh."
        )
    if not rules and saved.exists():
        text = saved.read_text(encoding="utf-8")
    else:
        text = render(idx, program, shown, checks, lang=lang, link_base=CARDDEMO_LINK)
    before, _, rest = text.partition("```mermaid")  # Streamlit does not draw Mermaid: draw the flow with Graphviz
    flow, _, after = rest.partition("```")
    st.markdown(f"#### Bản đồ quanh {program}" if lang == "vi" else f"#### Map around {program}")
    st.caption(
        "Chương trình thường vẽ từ code, không dùng AI. Hình trụ là dữ liệu, số trên mũi tên là dòng code tạo ra đường nối."
    )
    st.graphviz_chart(idx.to_dot(program), width="stretch")
    st.markdown(before)
    if flow:
        p = idx.program(program)
        edges = sorted({(para.name, r.name) for para in p.paragraphs for r in para.performs})[:80]
        dot = ["digraph{rankdir=LR;node[shape=box,style=rounded,fontsize=10];"]
        dot += [f'"{a}"->"{b}";' for a, b in edges] + ["}"]
        st.graphviz_chart("".join(dot), width="stretch")
    st.markdown(after)
    p = idx.program(program)
    st.markdown("## Các đoạn (paragraph)" if lang == "vi" else "## Paragraphs")
    st.dataframe(
        [
            {
                "đoạn": para.name,
                "dòng": f"{para.start}-{para.end}",
                "gọi tới (PERFORM)": ", ".join(sorted({r.name for r in para.performs})),
            }
            for para in p.paragraphs
        ],
        hide_index=True,
        width="stretch",
    )
    name, src, n = source_text(SRC, program)
    with st.expander(f"Toàn bộ mã nguồn {name} ({n} dòng)"):
        st.code(src, language="cobol", line_numbers=True, height=500)


def doc_chat(program: str) -> None:
    """Ask the agent about the program being read, beside its document. Questions are kept per program."""
    chats = st.session_state.setdefault("doc-chat", {})
    history = chats.setdefault(program, [])
    st.markdown(f"**🤖 Hỏi agent về {program}**")
    ready = [x for x in ready_answers(SRC) if program in _about(x)][:3]
    st.caption(
        ("Các nút dưới đây có sẵn câu trả lời. " if ready else "")
        + "Câu tự gõ cần nối mô hình, mất 30 giây đến 2 phút. Hỏi bằng tiếng Anh cho kết quả tốt nhất."
    )
    for i, item in enumerate(ready):
        if (
            st.button(
                f"{'✅' if item['correct'] else '❌'} {item['question']}", key=f"dq-{program}-{i}", width="stretch"
            )
            and item not in history
        ):
            history.insert(0, item)
    with st.form(f"doc-ask-{program}", clear_on_submit=True):
        typed = st.text_area(
            "Câu hỏi của bạn", height=70, placeholder="Ví dụ: What happens when the account is not found?"
        )
        sent = st.form_submit_button("Hỏi", type="primary", width="stretch")
    if sent and typed.strip():
        item = ask_agent(scoped(typed, program))
        if item is not None:
            history.insert(0, item)
    if not history:
        st.caption("Chưa hỏi câu nào.")
    for k, item in enumerate(history):
        with st.container(border=True):
            show_answer(item, open_first=k == 0)
    if history and st.button("Xóa các câu đã hỏi", key=f"dclear-{program}"):
        chats[program] = []
        st.rerun()


# ---------------------------------------------------------------- sidebar: the program the document tab shows
st.sidebar.title("🔎 LegacyLens")
st.sidebar.caption("Đọc hiểu COBOL của AWS CardDemo, mọi câu trả lời kèm dòng code.")
program = st.sidebar.selectbox(
    "Chương trình",
    programs,
    index=programs.index("CBTRN02C") if "CBTRN02C" in programs else 0,
    format_func=label,
    help="Gõ mã (COBIL00C) hoặc tên tiếng Việt (thanh-toan) để lọc.",
)
what = catalogue(SRC).get(program, "")
if what and what != "-":
    st.sidebar.info(f"**{program}** làm gì (theo chú thích đầu file): {what}")
stats = idx.stats()
st.sidebar.caption(
    f"{stats['programs']} chương trình · {stats['copybooks']} copybook · {stats['jcl_steps']} bước JCL · "
    f"{stats['loc']:,} dòng code"
)


def reading_part_open() -> bool:
    """True while the tester in this browser is doing the read-the-code part: the tools stay shut until it is submitted,
    so that part really is done without any help from LegacyLens."""
    person = st.session_state.get("exam-person")
    return person is not None and Exam("onboarding").in_progress(str(person), READ)


LOCKED = reading_part_open()
LOCK_MSG = (
    "🔒 Bạn đang làm **phần 1 (tự đọc code, không có agent)** của bài kiểm tra, nên mục này tạm khóa. "
    "Nộp phần 1 xong thì mục này mở lại."
)

names = ["💬 Hỏi đáp · 🤖 agent", "📄 Tài liệu thiết kế · 🤖 hỏi song song", "📝 Bài kiểm tra"]
tab_ask, tab_doc, tab_exam, *tab_scores = st.tabs(names if EXAM_MACHINE else [*names, "📊 Kết quả"])

# ---------------------------------------------------------------- ask
with tab_ask:
    if LOCKED:
        st.warning(LOCK_MSG)
    else:
        ready = ready_answers(SRC)
        if ready:
            st.subheader("Xem ngay, không cần nối mô hình")
            st.caption(
                "20 câu hỏi đã dùng để chấm agent, kèm câu trả lời thật của mô hình. Có cả câu sai, để bạn thấy đúng "
                "sức của nó."
            )
            pick = st.selectbox(
                "Chọn một câu",
                ready,
                index=next((i for i, x in enumerate(ready) if x["correct"]), None),
                format_func=lambda x: f"{'✅' if x['correct'] else '❌'} {x['question']}",
            )
            if pick:
                with st.container(border=True):
                    show_answer(pick, open_first=True)
        st.subheader("Hỏi câu của bạn")
        st.caption(
            "Cần nối mô hình. Hỏi bằng tiếng Anh cho kết quả tốt nhất; có thể gõ tên tiếng Việt thay mã chương trình, ví "
            "dụ `thanh-toan-hoa-don`. Mỗi câu mất 30 giây đến 2 phút."
        )
        with st.form("ask"):
            question = st.text_area(
                "Câu hỏi", key="question", height=80, placeholder="Ví dụ: Which program checks the password?"
            )
            c1, c2 = st.columns([1, 3])
            asked_now = c1.form_submit_button("Hỏi", type="primary", width="stretch")
            add_vi = c2.checkbox("Thêm bản tiếng Việt (chậm thêm 10-30 giây)", value=False)

        if asked_now and question.strip():
            item = ask_agent(question, add_vi)
            if item is not None:
                st.session_state["history"].insert(0, item)

        for n, item in enumerate(st.session_state["history"]):
            if n == 1:
                st.markdown("#### Các câu đã hỏi trước")
            with st.container(border=True):
                show_answer(item, open_first=n == 0, vi_wanted=n == 0 and add_vi)
        if st.session_state["history"]:
            with st.expander("Chi tiết kỹ thuật của câu mới nhất"):
                st.code(json.dumps(st.session_state["history"][0]["trace"], indent=1), language="json")
            if st.button("Xóa các câu đã hỏi"):
                st.session_state["history"] = []
                st.rerun()

# ---------------------------------------------------------------- design document
with tab_doc:
    if LOCKED:
        st.warning(LOCK_MSG)
    else:
        head, opt_lang, opt_agent = st.columns([3, 2, 2], vertical_alignment="bottom")
        head.markdown(f"#### 📄 {label(program)}")
        head.caption("Đổi chương trình ở ô **Chương trình** bên trái.")
        lang = opt_lang.radio(
            "Ngôn ngữ tài liệu",
            ["vi", "en"],
            horizontal=True,
            format_func={"vi": "Tiếng Việt", "en": "English"}.get,
        )
        agent_on = opt_agent.toggle(
            "🤖 Hỏi agent song song",
            value=True,
            key="doc-agent",
            help="Bật: khung hỏi agent nằm cạnh tài liệu, vừa đọc vừa hỏi. Tắt: chỉ đọc tài liệu, không dùng AI lúc này.",
        )
        if agent_on:
            doc_col, chat_col = st.columns([3, 2], gap="medium")
        else:
            doc_col, chat_col = st.container(), None
        with doc_col, st.container(height=780 if agent_on else "content", border=agent_on):
            doc_page(program, lang)
        if chat_col is not None:
            with chat_col, st.container(height=780, border=True):
                doc_chat(program)


# ---------------------------------------------------------------- how the agent was measured
def show_rule_scores() -> None:
    st.markdown(to_markdown(*rule_scores(SRC)).split("\n\nNhãn bị bỏ sót")[0])
    st.caption(
        "Bảng này được chấm lại ngay lúc mở trang, từ kết quả mô hình đã lưu. Precision: trong các rule nó đưa ra, bao "
        "nhiêu khớp nhãn. Recall: trong các nhãn, nó tìm được bao nhiêu. F1 là điểm chung của hai số đó."
    )
    st.warning(
        "Bước lọc được chỉnh trên chính 5 chương trình này, nên điểm ở đây đẹp hơn thực tế. Số khách quan là **F1 59.0%**, "
        "đo trên 4 chương trình chưa dùng để chỉnh, xem `docs/KET_QUA.md`."
    )


def show_labels() -> None:
    missed = set(rule_scores(SRC)[1][0]["missed"])
    gold = {r.id: r for r in load_rules(GOLD)}
    st.caption(
        f"{len(gold)} nhãn là đáp án để chấm: AI soạn nháp, tác giả đối chiếu từng nhãn với code. ✅ là nhãn agent tìm được "
        f"({len(gold) - len(missed)}), ❌ là nhãn nó bỏ sót ({len(missed)})."
    )
    rid = st.selectbox(
        "Chọn một nhãn", gold, format_func=lambda i: f"{'❌' if i in missed else '✅'} {i} · {gold[i].summary}"
    )
    r = gold[rid]
    with st.container(border=True):
        st.markdown(f"**{r.summary}**\n\n- Điều kiện: `{r.condition}`\n- Kết quả: `{r.outcome}`")
        for c in r.citations:
            st.code(tb.read_lines(c.program, c.start_line, c.end_line), language="cobol")
            st.markdown(f"[Mở trên GitHub]({github_link(c.program, c.start_line, c.end_line)})")


def show_traps() -> None:
    saved = json.loads(TRAPS.read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in saved["rows"]}
    table = trap_score(saved)
    held, n = table["all"]
    st.markdown(
        f"**Không bị lừa {held} trên {n} câu.** Người đọc và quyết định từng câu. Bộ câu nhỏ nên tỉ lệ thật có thể nằm "
        f"trong khoảng {interval(held, n)} (khoảng tin cậy 95%)."
    )
    st.markdown(
        "\n".join(
            ["| Loại bẫy | Không bị lừa |", "| --- | --- |"]
            + [f"| {v} | {table[k][0]}/{table[k][1]} |" for k, v in KINDS.items()]
        )
    )
    tid = st.selectbox(
        "Chọn một câu bẫy",
        rows,
        format_func=lambda i: f"{'✅' if rows[i]['person'] == HELD else '❌'} {i} · {rows[i]['question']}",
    )
    r = rows[tid]
    with st.container(border=True):
        st.markdown(f"**❓ {r['question']}**")
        st.caption(f"Loại bẫy: {KINDS[r['kind']]}")
        st.markdown(f"**Sự thật trong code:** {r['truth']}")
        if no_answer(r):
            st.markdown("**Agent:** không trả lời được, vì mô hình lặp mãi một chữ nên bị dừng. Tính là không đạt.")
        else:
            st.markdown(f"**Agent trả lời:** {r['answer']}")


for tab in tab_scores:
    with tab:
        if LOCKED:
            st.warning(LOCK_MSG)
            continue
        views = {"Điểm trích quy tắc": show_rule_scores, "50 nhãn cạnh code": show_labels, "36 câu hỏi bẫy": show_traps}
        views[st.radio("Xem", views, horizontal=True, label_visibility="collapsed")]()


# ---------------------------------------------------------------- timed test for a new developer
@st.fragment(run_every=1)
def countdown(exam: Exam, person: str, method: str) -> None:
    """Live countdown, redrawn every second on its own so the answers being typed are not touched."""
    left = exam.remaining(person, method)
    if left is None:
        return
    total = exam.minutes(person, method) * 60
    if left >= 0:
        st.markdown(f"### ⏳ Còn {left // 60:02d}:{left % 60:02d}")
        st.progress(left / total)
        if left <= 120:
            st.warning("Sắp hết giờ, nhớ bấm Nộp ở cuối trang.")
    else:
        over = -left
        st.error(
            f"### ⏰ Hết giờ, quá {over // 60:02d}:{over % 60:02d}\n"
            "Bạn vẫn nộp được, câu trả lời không bị mất. Thời gian thật vẫn được ghi lại."
        )


PART_TITLE = {
    READ: "📖 Tự đọc code, không có agent",
    TOOL: "🤖 Có LegacyLens trợ giúp",
}


def save_part_draft(exam: Exam, person: str, method: str, qids: list[str]) -> None:
    """on_change of every answer box: keep the whole part on disk, so a reload or a closed tab loses nothing."""
    answers = {q: st.session_state.get(f"ans-{person}-{method}-{q}", "") for q in qids}
    asked = [q for q in qids if f"ai-{person}-{q}" in st.session_state]
    exam.save_draft(person, method, answers, asked)


with tab_exam:
    exam = Exam("onboarding")
    st.subheader("Bài kiểm tra onboarding")
    st.markdown(
        f"Bài này đo xem LegacyLens giúp người mới hiểu code nhanh hơn và đúng hơn bao nhiêu. Bạn làm **2 phần, mỗi phần "
        f"{PER_PART} câu**, khoảng 25 phút. Hai phần khác nhau ở đúng một điều: có agent giúp hay không."
    )
    c1, c2 = st.columns(2)
    with c1.container(border=True):
        st.markdown(f"**Phần 1 · {PART_TITLE[READ]}**")
        st.markdown(
            "Mã nguồn hiện ngay dưới mỗi câu, tìm bằng Ctrl+F. Trong lúc làm phần này, mục Hỏi đáp và mục Tài liệu "
            "thiết kế bị khóa."
        )
    with c2.container(border=True):
        st.markdown(f"**Phần 2 · {PART_TITLE[TOOL]}**")
        st.markdown(
            "Dưới mỗi câu có nút **🤖 Gửi câu này cho LegacyLens, xem gợi ý**: agent trả lời ngay câu đó kèm dòng "
            "code. Bạn đọc gợi ý, kiểm tra, rồi tự viết câu trả lời."
        )
        st.caption(
            "Ngoài nút này, bạn được dùng mục 💬 Hỏi đáp (hỏi agent câu khác) và 📄 Tài liệu thiết kế (đọc tài liệu "
            "của chương trình, hỏi agent song song)."
        )
    st.caption(
        f"Mỗi phần có đồng hồ {DEFAULT_MINUTES} phút, chạy từ lúc bấm Bắt đầu tới lúc bấm Nộp. Hết giờ vẫn nộp được. "
        "Trả lời ngắn, tiếng Việt hay tiếng Anh đều được. Không biết thì ghi đoán của bạn hoặc bỏ trống."
    )
    picked = st.number_input(
        "Số thứ tự của bạn",
        min_value=1,
        max_value=MAX_PEOPLE,
        value=None,
        step=1,
        key="exam-person",
        placeholder="Gõ số người mời bạn gửi, ví dụ 3",
        help="Mỗi người một số, đừng dùng số của người khác.",
    )
    person = str(picked) if picked is not None else None
    order = parts(person) if person else []
    questions = paper(load_questions(BANK), person) if person else []  # the same paper on every reload
    if person and all(exam.is_done(person, m) for m, _ in order):
        st.success(
            "Bạn đã xong cả hai phần, cảm ơn bạn! Giờ bạn có thể hỏi agent thoải mái ở mục 💬 Hỏi đáp, ví dụ về những "
            "câu bạn chưa chắc."
        )
    for k, (method, part) in enumerate(order, 1):
        with st.container(border=True):
            st.markdown(f"#### Phần {k} · {PART_TITLE[method]}")
            if exam.is_done(person, method):
                row = next(r for r in exam.done() if r["nguoi"] == person and r["cach"] == method)
                st.success(f"✅ Đã nộp, {int(row['giay']) // 60} phút {int(row['giay']) % 60} giây.")
                copy = Path("onboarding") / row["file"]
                if copy.exists():
                    st.download_button(
                        "Tải bài làm về máy",
                        copy.read_text(encoding="utf-8"),
                        file_name=copy.name,
                        key=f"dl-{copy.name}",
                    )
                continue
            if k == 2 and not exam.is_done(person, order[0][0]):
                st.caption("🔒 Mở sau khi bạn nộp phần 1.")
                continue
            if exam.started(person, method) is None:
                if method == READ:
                    st.markdown(
                        "Bấm Bắt đầu thì đồng hồ chạy và 5 câu hiện ra. **Không có agent** ở phần này: bạn tự đọc code."
                    )
                else:
                    st.markdown(
                        "Bấm Bắt đầu thì đồng hồ chạy và 5 câu mới hiện ra. Ở phần này **có agent**: bấm 🤖 dưới mỗi câu."
                    )
                if st.button(f"▶️ Bắt đầu phần {k}", key=f"start-{person}-{method}", type="primary", width="stretch"):
                    exam.start(person, method)
                    st.rerun()
                continue
            countdown(exam, person, method)
            qs = questions_in(questions, part)
            qids = [q.id for q in qs]
            draft = exam.load_draft(person, method)
            for qid, text in draft["answers"].items():  # back after a reload: put the saved answers in the boxes
                st.session_state.setdefault(f"ans-{person}-{method}-{qid}", text)
            st.caption("Câu trả lời tự lưu khi bạn bấm ra ngoài ô, nên lỡ tải lại trang cũng không mất.")
            for n, q in enumerate(qs, 1):
                with st.container(border=True):
                    st.markdown(f"**Câu {n}/{len(qs)} ({q.id}). {q.question}**")
                    if method == READ:
                        question_context(q)
                    if method == TOOL:  # the agent sits under each question; part 1 has none
                        got = f"ai-{person}-{q.id}"
                        if got not in st.session_state and q.id in draft["asked"]:
                            item = ask_agent(q.question)  # asked before the reload: saved, so this is instant
                            if item is not None:
                                st.session_state[got] = item
                        if got not in st.session_state:
                            if st.button(
                                "🤖 Gửi câu này cho LegacyLens, xem gợi ý",
                                key=f"ask-{person}-{q.id}",
                                type="primary",
                                width="stretch",
                            ):
                                item = ask_agent(q.question)
                                if item is not None:
                                    st.session_state[got] = item
                                    save_part_draft(exam, person, method, qids)
                                    st.rerun()  # redraw without the button
                        else:
                            with st.container(border=True):
                                st.markdown("**💡 Gợi ý của LegacyLens**")
                                st.caption("Mở trích dẫn ✅ để kiểm tra trong code, rồi tự viết câu trả lời ở ô dưới.")
                                show_answer(st.session_state[got], open_first=True, show_question=False)
                        question_context(q)
                    st.text_area(
                        f"Câu trả lời của bạn cho câu {n}",
                        key=f"ans-{person}-{method}-{q.id}",
                        height=70,
                        placeholder="Tự viết câu trả lời của bạn"
                        + (" (có thể dựa vào gợi ý của LegacyLens)" if method == TOOL else ""),
                        on_change=save_part_draft,
                        args=(exam, person, method, qids),
                    )
            empty = [
                n for n, q in enumerate(qs, 1) if not st.session_state.get(f"ans-{person}-{method}-{q.id}", "").strip()
            ]
            if empty:
                st.caption("Còn trống: câu " + ", ".join(map(str, empty)) + ". Vẫn nộp được nếu bạn không biết.")
            if st.button(f"📨 Nộp phần {k}", type="primary", key=f"submit-{person}-{method}", width="stretch"):
                answers = {q.id: st.session_state.get(f"ans-{person}-{method}-{q.id}", "") for q in qs}
                asked = sum(f"ai-{person}-{q.id}" in st.session_state for q in qs)
                exam.submit(
                    person, method, part, answers, questions=questions, asked_agent=asked if method == TOOL else None
                )
                st.rerun()
    result = summary("onboarding/ket_qua_bam_gio.csv")
    with st.expander("📊 Kết quả: không có agent và có agent", expanded=result is not None):
        if result is None:
            st.caption(
                "Chưa có. Kết quả hiện ở đây khi có ít nhất một người được chấm cả hai phần (phần chấm bài trong "
                "hướng dẫn). Chỉ người làm đủ hai phần mới được tính, vì mỗi người được so với chính mình."
            )
        else:
            import pandas as pd

            read, tool = result[READ], result[TOOL]
            (st.success if result["paired"] >= MIN_PAIRS else st.info)(headline(result))
            if result["mot_phan"]:
                st.caption(f"{result['mot_phan']} người mới làm một phần, chưa được tính.")
            st.caption(
                "Hai con số để so: **phút mỗi câu** cho biết tìm ra câu trả lời nhanh tới đâu, **tỉ lệ câu đúng** cho "
                "biết hiểu code đúng tới đâu. Cùng một người làm cả hai cách, nên chênh lệch là nhờ công cụ chứ không "
                "phải do người giỏi hơn."
            )
            pct = {m: round(100 * result[m]["dung"] / result[m]["tong"]) for m in (READ, TOOL)}
            c1, c2 = st.columns(2)
            c1.metric("Chỉ đọc code: phút mỗi câu", read["phut_moi_cau"])
            c2.metric(
                "Dùng LegacyLens: phút mỗi câu",
                tool["phut_moi_cau"],
                delta=round(tool["phut_moi_cau"] - read["phut_moi_cau"], 1),
                delta_color="inverse",
            )
            c1.metric("Chỉ đọc code: câu đúng", f"{pct[READ]}% ({read['dung']}/{read['tong']})")
            c2.metric(
                "Dùng LegacyLens: câu đúng",
                f"{pct[TOOL]}% ({tool['dung']}/{tool['tong']})",
                delta=f"{pct[TOOL] - pct[READ]:+d} điểm %",
            )
            names = [METHOD_NAMES[READ], METHOD_NAMES[TOOL]]
            g1, g2 = st.columns(2)
            g1.caption("Phút mỗi câu (thấp hơn là tốt hơn)")
            g1.bar_chart(
                pd.DataFrame({"cách": names, "phút mỗi câu": [read["phut_moi_cau"], tool["phut_moi_cau"]]}),
                x="cách",
                y="phút mỗi câu",
                horizontal=True,
                height=200,
            )
            g2.caption("Tỉ lệ câu đúng (%)")
            g2.bar_chart(
                pd.DataFrame({"cách": names, "% đúng": [pct[READ], pct[TOOL]]}),
                x="cách",
                y="% đúng",
                horizontal=True,
                height=200,
            )
            both = {k: p for k, p in result["per_person"].items() if READ in p and TOOL in p}
            if both:
                st.caption("Từng người làm đủ hai cách: phút mỗi câu")
                st.bar_chart(
                    pd.DataFrame(
                        {
                            "người": [f"Người {k}" for k in both],
                            names[0]: [p[READ]["phut_moi_cau"] for p in both.values()],
                            names[1]: [p[TOOL]["phut_moi_cau"] for p in both.values()],
                        }
                    ),
                    x="người",
                    y=names,
                    stack=False,
                    horizontal=True,
                    x_label="",
                    y_label="phút mỗi câu",
                    height=max(200, 45 * len(both)),
                )
            st.caption(
                f"{result['nguoi']} người, {result['paired']} người làm đủ hai cách: {result['faster']} người nhanh "
                f"hơn, {result['better']} người đúng nhiều hơn khi dùng LegacyLens. Đề rút ngẫu nhiên từ ngân hàng "
                "50 câu, hai phần hỏi về các chương trình khác nhau. Số câu đúng do người chạy bài kiểm tra quyết định, mô hình chỉ gợi ý."
            )
