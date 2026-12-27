# Chạy, cấu trúc và mở rộng

## Chạy

Không cần GPU, chạy được trên Codespaces 2 nhân. Phần LLM mặc định là mô hình open-weight Qwen2.5 Instruct (hoặc Qwen3 8B) chạy
bằng Ollama trên Colab T4 miễn phí (`notebooks/colab_llm.ipynb` in ra URL để điền vào `.env`). Phần chạy lâu có thể chạy trên Kaggle bằng
Save & Run All (`notebooks/kaggle_tat_ca.ipynb`: stress test, câu hỏi bẫy, hỏi đáp; `notebooks/kaggle_trich_rule.ipynb`: trích rule). Code gọi qua API kiểu
OpenAI nên cũng chạy với vLLM, LiteLLM hay API trả phí mà không phải sửa.

```bash
make install            # thư viện
make test               # 103 test offline, LLM giả lập, vài giây (4 test cần `make data`)
make data               # tải CardDemo
make stats graph        # thống kê + reports/graph.json, reports/graph.mmd
make check-gold         # nhãn tay trong gold/ phải trích đúng dòng
make review PROG=COSGN00C   # xem nhãn tay cạnh dòng code
cp .env.example .env    # dán 4 dòng LLM_ mà notebook Colab in ra (hoặc đặt làm Codespaces secrets)
make ask Q="Where is the password checked?"  # thử nối mô hình
make extract PROGS="CBTRN02C COSGN00C"   # agent trích rule -> out/rules/, chi phí -> reports/runs.jsonl
make extract PROGS=CBTRN02C ARGS="--mode chunks"   # phân tích tĩnh chọn đoạn, mô hình giải thích từng đoạn
make eval               # reports/eval.md
make eval-qa            # agent trả lời 20 câu onboarding -> reports/eval_qa.md
make doc PROGS="CBTRN02C" ARGS=--translate   # docs/generated/CBTRN02C.vi.md và .ja.md
make warm               # hỏi trước các câu của bài kiểm tra, để giao diện trả lời ngay
make stress             # 1, 2, 4, 8 người hỏi cùng lúc: thời gian chờ, câu mỗi phút, lỗi
make trap               # 40 câu hỏi bẫy: agent có bịa hay bị lừa không (trap-review để người quyết định)
make ui                 # giao diện, cổng 8501
make mcp                # máy chủ MCP cho Claude Code, Copilot, Cursor
```

Giao diện có ba mục: **Hỏi đáp** (câu hỏi về cả hệ thống), **Tài liệu thiết kế** (tài liệu đầy đủ của một chương
trình, bên cạnh là khung hỏi agent về chương trình đó, bật tắt được) và **Bài kiểm tra** (bài bấm giờ với người thật).

Lệnh lẻ: `PYTHONPATH=src python -m legacylens.cli --src data/carddemo/app --help`.

## Dùng với Claude Code, Copilot, Cursor (MCP)

`make mcp` mở một máy chủ [MCP](https://modelcontextprotocol.io) (stdio) với 6 tool mà agent dùng, cộng
`list_programs` và `check_citation`. Trợ lý lập trình mà người dùng đã có sẽ đọc CardDemo bằng cùng phân tích tĩnh
đó, và kiểm tra `program:dòng-dòng` trước khi trả lời. Phía máy chủ không có LLM, nên không cần GPU.

- VS Code / Codespaces (Copilot Chat, chế độ Agent): repo có sẵn `.vscode/mcp.json`. Mở file đó, bấm **Start** ở
  phía trên tên máy chủ `legacylens`.
- Claude Code: repo có sẵn `.mcp.json`, mở thư mục repo là thấy máy chủ `legacylens`.
- Công cụ khác: lệnh chạy là `python -m legacylens.cli --src data/carddemo/app mcp`.

Câu trả lời qua MCP dùng mô hình của trợ lý đó, không phải mô hình open-weight của repo, nên không tính vào bảng kết quả.

## Cấu trúc

```
src/legacylens/
  parser.py     COBOL cột cố định, copybook, JCL
  index.py      gom cả cây mã, đồ thị, impact analysis, xuất JSON/Mermaid
  tools.py      6 tool cho agent, trả text có số dòng
  agent.py      vòng lặp tool calling, LoopGuard, đếm token, sửa JSON lỗi
  schema.py     BusinessRule, Citation, RuleSet, Answer
  citations.py  kiểm tra trích dẫn
  refine.py     lọc rule thừa, gộp các nhánh cùng một IF hoặc EVALUATE (không dùng AI)
  evaluate.py   precision, recall, F1 so với nhãn tay
  qa.py         chấm câu trả lời onboarding
  answers.py    lưu câu trả lời của agent để hỏi lại thì có ngay
  docgen.py     tài liệu thiết kế vi / ja / en
  mcp_server.py các tool qua MCP cho trợ lý lập trình
  stress.py     stress test: nhiều người hỏi cùng lúc
  trap.py       câu hỏi bẫy: agent có bịa hay bị lừa không
  compare.py    bảng trước và sau khi sửa agent
  rulereport.py bảng trước và sau khi lọc rule, chương trình cũ và mới
  exam.py       bài kiểm tra bấm giờ, rút đề ngẫu nhiên
  grade.py      mô hình gợi ý chấm bài người làm
  blind.py      người chấm từng câu, trộn lẫn, không biết câu nào có LegacyLens
  readme.py     chép số đo vào README và docs/KET_QUA.md
  cli.py        lệnh dòng lệnh
app.py          giao diện Streamlit
gold/           nhãn tay
onboarding/     20 câu chấm agent, ngân hàng 240 câu cho bài kiểm tra với người thật
tests/          test offline với COBOL mẫu tự viết và LLM giả lập
```

## Giới hạn đã biết

- Parser dùng regex theo dòng, không phải grammar COBOL đầy đủ: chưa xử lý `COPY ... REPLACING`, `EVALUATE`
  lồng phức tạp chỉ được đọc như văn bản, `CALL` động mà biến nhận giá trị từ `LINKAGE` thì giữ nguyên tên biến.
- Giải `MOVE biến TO biến` theo bắc cầu nên có thể dư đích (ước lượng trên, không bỏ sót).
- Kiểm tra trích dẫn chỉ xác nhận dòng có chứa bằng chứng, không chứng minh rule diễn giải đúng; độ đúng đo bằng
  nhãn tay.
