# Chạy, cấu trúc và mở rộng

Code stress test và tài liệu tiếng Nhật đã được dọn bớt, xem lại trong lịch sử ở [commit 6667309](https://github.com/tak2k5/legacylens/tree/6667309187303b819c7fc45850d7702b663c38fd).
Bản đọc cả 44 chương trình của CardDemo, kèm 4 chương trình dùng để đo, nằm ở [commit 5ac912f](https://github.com/tak2k5/legacylens/tree/5ac912fd0b78840cdca94e9d8a75f95e3bca510d).

## Chạy

Không cần GPU, chạy được trên Codespaces 2 nhân. Phần LLM mặc định là mô hình open-weight Qwen2.5 Instruct chạy
bằng Ollama trên Colab T4 miễn phí (`notebooks/colab_llm.ipynb` in ra URL để điền vào `.env`). Phần chạy lâu có thể chạy trên Kaggle
bằng Run All (`notebooks/kaggle_do_lai.ipynb`: câu hỏi bẫy, hỏi đáp; `notebooks/kaggle_trich_rule.ipynb`: trích rule; hai file này ghim đúng bản code đã đo). Code gọi qua API kiểu
OpenAI nên cũng chạy với vLLM, LiteLLM hay API trả phí mà không phải sửa.

```bash
make install            # thư viện
make data               # tải 5 chương trình CardDemo
make test               # 92 test offline, LLM giả lập, vài giây (thiếu `make data` thì vài test bị bỏ qua)
make eval               # chấm lại rule đã lưu, trước và sau khi lọc -> reports/eval.md
make eval ARGS="--min-f1 0.62"   # như trên, báo lỗi nếu F1 thấp hơn 62%; GitHub Actions chạy lệnh này
make check-gold         # nhãn tay trong gold/ phải trích đúng dòng
make check-gold PROG=COSGN00C   # như trên, và in từng nhãn của chương trình đó cạnh dòng code
make ui                 # giao diện, cổng 8501
make mcp                # máy chủ MCP cho Claude Code, Copilot, Cursor
make stats              # đếm chương trình, dòng code, nút và cạnh của đồ thị

# Các lệnh dưới gọi mô hình: chạy notebooks/colab_llm.ipynb, rồi cp .env.example .env và dán 4 dòng LLM_
make ask Q="Where is the password checked?"
make extract PROGS="CBTRN02C COSGN00C"       # trích rule -> out/rules_goc (bản gốc), out/rules (đã lọc)
make eval PRED=out/rules_goc                 # chấm rule vừa trích
make doc PROGS=CBTRN02C ARGS=--translate     # viết tài liệu tiếng Việt từ out/rules -> docs/generated/
make eval-qa            # hỏi 20 câu rồi chấm -> reports/eval_qa.md
make trap               # 36 câu hỏi bẫy, rồi make trap-review để người quyết định từng câu
make warm               # hỏi trước các câu của bài kiểm tra, để giao diện trả lời ngay
```

Giao diện có bốn mục: **Hỏi đáp** (20 câu có sẵn câu trả lời thật, và ô hỏi câu mới), **Tài liệu thiết kế** (bản đồ và tài liệu đầy đủ của một chương
trình, bên cạnh là khung hỏi agent về chương trình đó, bật tắt được), **Bài kiểm tra** (bài bấm giờ với người thật)
và **Kết quả** (điểm chấm lại tại chỗ, 50 nhãn cạnh dòng code, 36 câu bẫy kèm câu trả lời). Khi `.env` có `LEGACYLENS_EXAM_SEED`, tức là
máy đang chạy bài kiểm tra, mục Kết quả và 20 câu có sẵn tự ẩn để không lộ đáp án.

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

## Các bước viết tài liệu

Sơ đồ khi hỏi một câu nằm ở [README](../README.md#nó-làm-việc-thế-nào). Khi viết tài liệu cho cả một chương trình thì đi đường khác: đọc
mọi đoạn có quyết định, rồi lọc và gộp. Ví dụ là `CBTRN02C`, chương trình duyệt và ghi sổ giao dịch thẻ trong ngày. Ô màu cam dùng AI.

```mermaid
flowchart TB
    subgraph P1["Tìm quy tắc"]
        direction LR
        A1["1. Chọn đoạn<br/>có quyết định"] -->|"11 trên<br/>27 đoạn"| A2["2. AI viết quy tắc<br/>cho từng đoạn"]
        A2 -->|"41 quy tắc, như: vượt<br/>hạn mức thì từ chối,<br/>dòng 407 đến 413"| A3["3. Kiểm tra<br/>bằng chứng"]
    end
    subgraph P2["Dọn lại và viết"]
        direction LR
        B1["4. Bỏ mục<br/>không phải quy tắc"] -->|"bỏ 26,<br/>còn 15"| B2["5. Gộp mảnh của<br/>cùng một quy tắc"]
        B2 -->|"còn 12<br/>quy tắc"| B3["6. AI dịch<br/>sang tiếng Việt"]
    end
    P1 -->|"41 trên 41 đạt ✅"| P2
    P2 -->|"Một giao dịch không được<br/>vượt quá giới hạn tín dụng<br/>của tài khoản."| Z(["Tài liệu thiết kế"])

    classDef may fill:#ddf4ff,stroke:#0969da,color:#0a3069
    classDef ai fill:#ffe8d1,stroke:#bc4c00,color:#5c2400
    classDef xong fill:#dafbe1,stroke:#1a7f37,color:#0f5323
    classDef nhom fill:#f6f8fa,stroke:#d1d9e0,color:#1f2328
    class A1,A3,B1,B2 may
    class A2,B3 ai
    class Z xong
    class P1,P2 nhom
```

Số ở bước 1 đến 5 lấy từ lần đo thứ 4. Câu dịch ở bước 6 lấy từ [tài liệu mẫu](generated/CBTRN02C.vi.md), làm từ lần đo thứ 3. Bước dịch chỉ
chạy khi có `--translate`.

## Cấu trúc

```
src/legacylens/
  parser.py     COBOL cột cố định, copybook, JCL
  index.py      gom cả cây mã, đồ thị, impact analysis, vẽ bản đồ quanh một chương trình
  tools.py      6 tool cho agent, trả text có số dòng
  agent.py      vòng lặp tool calling, LoopGuard, đếm token, sửa JSON lỗi
  schema.py     BusinessRule, Citation, RuleSet, Answer
  citations.py  kiểm tra trích dẫn
  refine.py     lọc rule thừa, gộp các nhánh cùng một IF hoặc EVALUATE (không dùng AI)
  evaluate.py   precision, recall, F1 so với nhãn tay
  qa.py         chấm câu trả lời onboarding
  answers.py    câu trả lời đã đo cho giao diện, và lưu câu đã hỏi để hỏi lại thì có ngay
  docgen.py     tài liệu thiết kế vi / en
  mcp_server.py các tool qua MCP cho trợ lý lập trình
  trap.py       câu hỏi bẫy: agent có bịa hay bị lừa không
  exam.py       bài kiểm tra bấm giờ, rút đề ngẫu nhiên
  blind.py      người chấm từng câu, trộn lẫn, không biết câu nào có LegacyLens
  cli.py        lệnh dòng lệnh
app.py          giao diện Streamlit
gold/           nhãn tay
onboarding/     20 câu chấm agent, ngân hàng 50 câu cho bài kiểm tra với người thật
tests/          test offline với COBOL mẫu tự viết và LLM giả lập
```

## Giới hạn đã biết

- Parser dùng regex theo dòng, không phải grammar COBOL đầy đủ: chưa xử lý `COPY ... REPLACING`, `EVALUATE`
  lồng phức tạp chỉ được đọc như văn bản, `CALL` động mà biến nhận giá trị từ `LINKAGE` thì giữ nguyên tên biến.
- Giải `MOVE biến TO biến` theo bắc cầu nên có thể dư đích.
- Chỉ đọc 5 chương trình, nên "không ai dùng" phải hiểu là "không ai trong 5 chương trình này dùng". Ví dụ menu COMEN01C mở COTRN02C,
  nhưng COMEN01C không nằm trong 5 chương trình, nên `who_uses COTRN02C` không liệt kê nó.
- Cùng một file nhưng màn hình gọi là `ACCTDAT`, phần chạy theo lô gọi là `ACCTDATA.VSAM.KSDS`: bản đồ coi là hai file.
- Nếu đọc thêm chương trình khác của CardDemo (thêm file vào `scripts/fetch_carddemo.sh`), bản đồ còn sót các kiểu nối sau: đích nằm
  trong bảng (menu COMEN01C, COADM01C); dữ liệu IMS (`EXEC DLI`, `CBLTDLI`) và DB2 (`EXEC SQL`); job chạy qua chương trình trung gian
  (`DFSRRC00`, `RUN PROGRAM`) hoặc do màn hình gửi đi (CORPT00C); `CALL` nằm trong copybook (`CSUTLDPY`).
- Kiểm tra trích dẫn chỉ xác nhận dòng có chứa bằng chứng, không chứng minh rule diễn giải đúng; độ đúng đo bằng
  nhãn tay.
