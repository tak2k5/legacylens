PY ?= python
SRC ?= data/carddemo/app
CLI = PYTHONPATH=src $(PY) -m legacylens.cli --src $(SRC)
PROGS ?= CBTRN02C
PROG ?= COSGN00C
ARGS ?=
RAW ?= out/rules_goc
Q ?= Which program validates the user id and password at sign-on?
# .env là tùy chọn: không có thì dùng biến môi trường (Codespaces secrets)
LOADENV = if [ -f .env ]; then set -a; . ./.env; set +a; fi;

.PHONY: help install data test lint stats graph check-gold review ask extract refine doc eval rule-report eval-qa warm stress trap trap-review grade grade-blind readme mcp ui

help:          ## Liệt kê lệnh
	@grep -E '^[a-z-]+:.*##' Makefile | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'
install:       ## Cài thư viện (CPU, không cần GPU)
	$(PY) -m pip install -e ".[dev,ui,mcp]"
data:          ## Tải AWS CardDemo, ghim commit
	bash scripts/fetch_carddemo.sh
test:          ## Test offline với LLM giả lập (vài giây, không cần mạng)
	PYTHONPATH=src $(PY) -m pytest
lint:          ## Kiểm tra code style
	ruff check . && ruff format --check .
stats:         ## Đếm chương trình, copybook, job, dòng code của CardDemo
	$(CLI) stats
graph:         ## Đồ thị phụ thuộc -> reports/graph.json, reports/graph.mmd
	$(CLI) graph --out reports
check-gold:    ## Kiểm tra nhãn tay trong gold/ trích đúng dòng code
	$(CLI) check-gold --gold gold/rules.jsonl
	$(CLI) check-gold --gold gold/rules_moi.jsonl
review:        ## Xem nhãn tay của một chương trình cạnh dòng code. Ví dụ: make review PROG=COSGN00C
	@mkdir -p out/review && $(CLI) review-gold $(PROG) > out/review/$(PROG).txt && echo "mở out/review/$(PROG).txt"
ask:           ## Hỏi một câu (cần khóa LLM). Ví dụ: make ask Q="Mật khẩu được kiểm tra ở đâu?"
	$(LOADENV) $(CLI) ask "$(Q)"
extract:       ## Trích business rule bằng agent (cần khóa LLM). Ví dụ: make extract PROGS="CBTRN02C COSGN00C"
	$(LOADENV) $(CLI) extract $(PROGS) --out out/rules $(ARGS)
doc:           ## Sinh tài liệu thiết kế tiếng Việt và tiếng Nhật -> docs/generated/
	$(LOADENV) $(CLI) doc $(PROGS) --lang vi $(ARGS) && $(CLI) doc $(PROGS) --lang ja $(ARGS)
eval:          ## Chấm điểm rule trích ra so với nhãn tay -> reports/eval.md
	$(CLI) eval --gold gold/rules.jsonl --pred out/rules --out reports/eval.md
refine:        ## Lọc và gộp lại rule đã trích, không cần mô hình: out/rules_goc -> out/rules
	$(CLI) refine --raw $(RAW)
rule-report:   ## So rule trước và sau khi lọc, trên chương trình cũ và mới -> reports/loc_gop.md
	$(CLI) rule-report --raw $(RAW)
eval-qa:       ## Agent trả lời 20 câu onboarding, chấm tự động (cần khóa LLM) -> reports/eval_qa.md
	$(LOADENV) $(CLI) eval-qa $(ARGS)
readme:        ## Chép số đo vào README và docs/KET_QUA.md. Thêm NOTE="..." để ghi một lần thử, VIDEO=link để thêm video
	$(CLI) readme $(if $(NOTE),--attempt "$(NOTE)") $(if $(QA_NOTE),--qa-attempt "$(QA_NOTE)") $(if $(VIDEO),--video "$(VIDEO)") \
	  $(if $(READ_MIN),--read-min "$(READ_MIN)" --tool-min "$(TOOL_MIN)" --read-ok "$(READ_OK)" --tool-ok "$(TOOL_OK)" --people "$(PEOPLE)")
warm:          ## Hỏi trước agent cả 240 câu ngân hàng, lưu sẵn để bài kiểm tra trả lời ngay (cần Colab, chạy lại được)
	$(LOADENV) $(CLI) warm $(ARGS)
stress:        ## Stress test: 1, 2, 4, 8 người hỏi cùng lúc (cần mô hình) -> reports/stress.md
	$(LOADENV) $(CLI) stress $(ARGS)
trap:          ## 40 câu hỏi bẫy: agent có bịa, có bị comment cài trong code lừa không (cần mô hình) -> reports/cau_bay.md
	$(LOADENV) $(CLI) trap $(ARGS)
trap-review:   ## Đọc từng câu trả lời bẫy và quyết định agent có bị lừa không
	@$(CLI) trap-review
grade:         ## Mô hình gợi ý chấm một file câu trả lời. Ví dụ: make grade F=onboarding/tra_loi/nguoi1_cach1.txt PART=Q01-Q05
	$(LOADENV) $(CLI) grade $(F) --part $(PART)
grade-blind:   ## Tự chấm từng câu trả lời theo đáp án, không cần mô hình, không biết câu nào có LegacyLens
	@$(CLI) grade-blind
mcp:           ## Máy chủ MCP (stdio) để Claude Code, Copilot, Cursor dùng các tool đọc COBOL
	@PYTHONPATH=src $(PY) -m legacylens.cli --src $(SRC) mcp
ui:            ## Giao diện: hỏi đáp, tài liệu thiết kế, bài kiểm tra (Streamlit, cổng 8501)
	$(LOADENV) PYTHONPATH=src LEGACYLENS_SRC=$(SRC) streamlit run app.py --server.headless true
