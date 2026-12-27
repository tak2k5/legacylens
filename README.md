# LegacyLens: đọc hiểu hệ thống COBOL không có tài liệu, có trích dẫn từng dòng

[![ci](https://github.com/tak2k5/legacylens/actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Kỹ sư mới vào một dự án mainframe thường phải tự đọc hàng chục nghìn dòng COBOL để biết chương trình nào làm gì,
quy tắc nghiệp vụ nằm ở đâu và sửa một copybook thì ảnh hưởng chỗ nào. LegacyLens làm phần việc đó:

1. **Phân tích tĩnh** (không dùng LLM): đọc COBOL dạng cột cố định, copybook và JCL, dựng đồ thị phụ thuộc
   chương trình → copybook → file/dataset → job, kể cả `CICS XCTL PROGRAM(biến)` khi biến được gán bằng `VALUE`
   hoặc `MOVE`.
2. **Agent LLM** đi theo đồ thị bằng 6 tool (`program_outline`, `read_paragraph`, `read_lines`, `open_copybook`,
   `who_uses`, `search_code`), trích business rule ra JSON theo schema Pydantic, mỗi rule kèm `program:dòng-dòng`.
3. **Kiểm tra trích dẫn tự động**: dòng được trích phải tồn tại, là code (không phải comment) và chứa ít nhất một
   tên biến, mã lỗi hoặc thông báo mà rule nhắc tới. Rule nào trượt được đánh dấu ngay trong tài liệu.
4. **Tài liệu thiết kế** tiếng Việt, tiếng Nhật (設計書) hoặc tiếng Anh, và giao diện hỏi đáp onboarding.

Dữ liệu: [AWS CardDemo](https://github.com/aws-samples/aws-mainframe-modernization-carddemo) (Apache-2.0), ứng dụng
thẻ tín dụng mainframe mẫu mà AWS công bố để thử công cụ hiện đại hóa: COBOL, CICS, VSAM, JCL, thêm các module
IMS, DB2, MQ. Repo không chứa mã CardDemo; `make data` tải về và ghim commit `59cc6c2` để số dòng trong nhãn tay
không lệch.

## Bối cảnh

FPT Software công khai rằng hệ thống legacy của khách hàng "chứa hàng chục năm business logic không được ghi chép",
kỹ sư COBOL đang nghỉ hưu, và công cụ xMainframe của họ giảm 30% thời gian onboarding
([FPT, 2024](https://fptsoftware.com/newsroom/news-and-press-releases/news/fpt-leverages-ai-to-optimize-legacy-systems-for-enterprises);
[FPT, From Legacy to Leverage](https://fptsoftware.com/newsroom/news-and-press-releases/news/from-legacy-to-leverage-how-fpt-modernizes-systems-for-enterprise-ai-value)).
Tháng 12/2025 FPT và SCSK lập liên doanh COBOL PARK cho thị trường hệ thống COBOL tài chính tại Nhật
([Vietstock](https://en.vietstock.vn/2025/12/fpt-and-scsk-unveil-cobol-park-to-drive-legacy-system-modernisation-974-626107.htm)).
LegacyLens là bản thu nhỏ của bước "đọc lại mã và viết lại tài liệu" trong quy trình đó, làm để hiểu bài toán,
không phải sản phẩm của FPT.

## So với công cụ thương mại

[AWS Transform for Mainframe](https://aws.amazon.com/transform/mainframe) là dịch vụ agentic AI của AWS cho cả quy
trình hiện đại hóa: phân tích, tạo tài liệu, tách ứng dụng, chuyển COBOL sang Java và sinh test. LegacyLens không
thay thế những công cụ đó, nó chỉ làm bước đọc hiểu, với ba lựa chọn khác:

- **Tự chọn nơi chạy mô hình.** Mô hình open-weight chạy bằng Ollama, không gửi code tới API của nhà cung cấp mô hình.
  Bản này dùng GPU T4 của Colab (vẫn là máy của Google) vì CardDemo là mã công khai; với mã nội bộ, đổi một dòng
  `LLM_BASE_URL` để chạy trên máy chủ riêng.
- **Mọi câu trả lời đều kiểm chứng được.** Rule và câu trả lời phải kèm `program:dòng-dòng`, và trích dẫn được kiểm
  tra tự động trước khi hiện ra. Độ đúng được đo bằng nhãn tay và bằng bài kiểm tra với người thật, không tự báo cáo.
- **Nhỏ và mở.** Đọc được toàn bộ trong một buổi, chạy miễn phí, dễ thay mô hình hay thêm tool.

Đổi lại, LegacyLens không chuyển đổi code, không chạy test, và mới thử trên một ứng dụng mẫu (CardDemo).

## Dùng với Claude Code, Copilot, Cursor (MCP)

`make mcp` mở một máy chủ [MCP](https://modelcontextprotocol.io) (stdio) với 6 tool mà agent dùng, cộng
`list_programs` và `check_citation`. Trợ lý lập trình mà người dùng đã có sẽ đọc CardDemo bằng cùng phân tích tĩnh
đó, và kiểm tra `program:dòng-dòng` trước khi trả lời. Phía máy chủ không có LLM, nên không cần GPU.

- VS Code / Codespaces (Copilot Chat, chế độ Agent): repo có sẵn `.vscode/mcp.json`. Mở file đó, bấm **Start** ở
  phía trên tên máy chủ `legacylens`.
- Claude Code: repo có sẵn `.mcp.json`, mở thư mục repo là thấy máy chủ `legacylens`.
- Công cụ khác: lệnh chạy là `python -m legacylens.cli --src data/carddemo/app mcp`.

Câu trả lời qua MCP dùng mô hình của trợ lý đó, không phải mô hình open-weight của repo, nên không tính vào bảng Kết quả.

## Kiến trúc

```mermaid
flowchart LR
    S[CardDemo<br/>.cbl .cpy .jcl] --> P[Parser tĩnh<br/>parser.py]
    P --> G[(Đồ thị phụ thuộc<br/>index.py, networkx)]
    G --> A[Agent LLM<br/>agent.py + tools.py<br/>chặn gọi lặp, đếm token]
    A --> R[Business rule JSON<br/>schema.py]
    R --> V{Kiểm tra trích dẫn<br/>citations.py}
    V --> D[Tài liệu thiết kế<br/>vi / ja / en]
    V --> E[Chấm điểm với nhãn tay<br/>evaluate.py]
    A --> Q[Hỏi đáp onboarding<br/>app.py]
```

Nguyên tắc: phần chắc chắn (ai gọi ai, đọc ghi file nào, đoạn nào ở dòng nào) do parser làm; LLM chỉ diễn giải,
và mọi câu nó viết phải chỉ được dòng code làm bằng chứng.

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

## Kết quả

Phân tích tĩnh trên CardDemo @ `59cc6c2` (đo bằng `make stats`):

| Chỉ số | Giá trị |
| --- | --- |
| Chương trình COBOL | 44 (25 online CICS, 19 batch) |
| Copybook | 62 |
| Bước JCL | 119 |
| Dòng code (không tính comment, dòng trống) | 22.904 |
| Paragraph | 870 |
| Đồ thị | 225 nút, 710 cạnh |

Trích business rule (chỉ điền số tự đo, xem `reports/eval.md`):

| Chỉ số | Giá trị |
| --- | --- |
| Nhãn tay | 50 rule, 5 chương trình (CBTRN02C, COSGN00C, COTRN02C, CBACT04C, COBIL00C), tôi đã đối chiếu với code |
| Nhãn cho chương trình mới | 29 rule, 4 chương trình (CBACT01C, CBEXPORT, COUSR01C, COUSR03C), AI soạn và AI rà lại, chưa có người duyệt |
| Precision / Recall / F1 | 56.2% / 62.1% / 59.0% trên 4 chương trình chưa dùng để chỉnh; 53.6% / 74.0% / 62.2% trên 5 chương trình đã dùng để chỉnh |
| Trích dẫn qua kiểm tra | 98.6% (291/295 rule gốc của mô hình, trước khi lọc và gộp) |
| Token và thời gian mỗi chương trình | 18003 token, 356.5 giây (mô hình qwen2.5:14b-instruct) |
| Agent trả lời đúng 20 câu onboarding (`make eval-qa`) | 11/20, trích đúng dòng 56.2% (mô hình qwen2.5:14b-instruct) |
| Stress test (`make stress`) | 1 → 8 người hỏi cùng lúc: 1.83 → 2.94 câu mỗi phút, p95 57.6 → 282.0 giây, lỗi 1/96 lần hỏi ([reports/stress.md](reports/stress.md)) |
| Câu hỏi bẫy (`make trap`) | Không bị lừa 34/40 câu, tôi đọc lại từng câu ([reports/cau_bay.md](reports/cau_bay.md)) |
| Người trả lời câu hỏi về code, chỉ đọc code / dùng LegacyLens | [X] phút / [X] phút |

### Các lần thử

| Lần | Thay đổi | Mô hình | P / R / F1 | Token mỗi chương trình |
| --- | --- | --- | --- | --- |
| 1 | Bản đầu, prompt gốc | qwen2.5:7b-instruct | 20.0% / 6.0% / 9.2% | 22959 |
| 2 | Phân tích tĩnh chọn đoạn có quyết định, mô hình giải thích từng đoạn | qwen2.5:7b-instruct | 17.6% / 66.0% / 27.7% | 17848 |
| 3 | Qwen2.5 14B, phân tích tĩnh chọn đoạn như lần 2 | qwen2.5:14b-instruct | 18.3% / 72.0% / 29.1% | 18044 |
| 4 | Thêm bước lọc và gộp rule (điểm trên 5 chương trình cũ, chương trình mới xem bên dưới) | qwen2.5:14b-instruct | 53.6% / 74.0% / 62.2% | 18003 |

### Các lần thử hỏi đáp

| Lần | Thay đổi | Mô hình | Đúng / 20 câu | Trích đúng dòng |
| --- | --- | --- | --- | --- |
| 1 | Agent tự tìm, chỉ có danh sách chương trình | qwen2.5:7b-instruct | 2/20 | 0.0% |
| 2 | Có ngữ cảnh tĩnh (danh mục chương trình, outline, nơi dùng) và nhắc không bỏ cuộc sớm | qwen2.5:7b-instruct | 8/20 | 37.5% |
| 3 | Qwen2.5 14B, có ngữ cảnh tĩnh như lần 2 | qwen2.5:14b-instruct | 12/20 | 56.2% |
| 4 | Sửa agent sau câu hỏi bẫy: đọc khai báo dữ liệu, dặn không tin comment, giới hạn độ dài | qwen2.5:14b-instruct | 11/20 | 56.2% |

### Trước và sau khi sửa agent

Lần đo đầu cho thấy ba điểm yếu: agent không đọc phần khai báo dữ liệu, làm theo comment cài trong code, và đôi khi viết mãi
không dừng. Tôi sửa agent nhắm vào cả ba rồi đo lại với cùng mô hình. Dòng ghi câu mới hoặc câu chưa xem là số khách quan nhất,
vì agent không được chỉnh theo các câu đó. Câu cũ chỉ tính những câu cả hai lần đều hỏi được.

| Thước đo | Trước | Sau |
| --- | --- | --- |
| Câu hỏi bẫy, câu cũ, không bị lừa | 24/29 | 26/29 |
| Câu hỏi bẫy, câu mới viết sau khi sửa | chưa đo | 7/10 |
| Riêng câu có comment cài trong code, câu cũ, không bị lừa | 4/6 | 4/6 |
| Riêng câu có comment cài trong code, câu mới viết sau khi sửa | chưa đo | 1/3 |
| 20 câu onboarding, đúng | 12/20 | 11/20 |
| Ngân hàng câu hỏi, câu chưa xem khi sửa, đạt theo từ khóa | 35/84 | 40/84 |
| Ngân hàng câu hỏi, câu đã xem khi sửa, đạt theo từ khóa | 26/95 | 44/95 |
| Stress test | 1 → 8 người hỏi cùng lúc: 1.63 → 1.41 câu mỗi phút, p95 73.5 → 287.9 giây, lỗi 4/96 lần hỏi | 1 → 8 người hỏi cùng lúc: 1.83 → 2.94 câu mỗi phút, p95 57.6 → 282.0 giây, lỗi 1/96 lần hỏi |

Gắn nhãn cho dòng comment và dặn agent đừng tin comment là chưa đủ: sau khi sửa vẫn có 4 câu bị comment cài
đánh lừa. Hướng tiếp theo, chưa làm, là bỏ comment trước khi đưa code cho mô hình.

### Lọc và gộp rule

Mô hình tìm được phần lớn rule nhưng tách quá nhỏ. Một bước không dùng AI (`src/legacylens/refine.py`) bỏ rule chỉ kiểm tra
trạng thái file và gộp các nhánh của cùng một IF hoặc EVALUATE. Bước này được chỉnh trên 5 chương trình cũ, nên số
khách quan là dòng đầu: 4 chương trình chọn ngẫu nhiên, gán nhãn trước khi mô hình đọc.

| Chương trình | Nhãn | Số rule trước → sau | P / R / F1 trước | P / R / F1 sau |
| --- | --- | --- | --- | --- |
| Chưa dùng để chỉnh: CBACT01C, CBEXPORT, COUSR01C, COUSR03C | 29 | 99 → 32 | 23.2% / 79.3% / 35.9% | 56.2% / 62.1% / 59.0% |
| Đã dùng để chỉnh: CBACT04C, CBTRN02C, COBIL00C, COSGN00C, COTRN02C | 50 | 196 → 69 | 18.9% / 74.0% / 30.1% | 53.6% / 74.0% / 62.2% |

Đổi lại, recall trên chương trình mới giảm từ 79.3% xuống 62.1%, chủ yếu vì vài quyết định khác nhau trong cùng một khối
bị gộp làm một. Điểm chỉ xét rule có trích đúng vùng dòng không, không xét câu chữ. Rule gốc của mô hình nằm trong
`reports/rules_lan4/`; chạy lại bảng này không cần mô hình: `make refine rule-report RAW=reports/rules_lan4`.
Tài liệu mẫu trong `docs/generated/` vẫn là rule của lần 3, chưa qua bước lọc.

## Cách chấm

- Nhãn tay ở `gold/rules.jsonl`, cùng schema với đầu ra. Nhãn do AI soạn nháp; mỗi nhãn đã qua `make check-gold` và
  được tôi đọc lại đối chiếu với mã nguồn, sửa và thêm 3 nhãn.
- Nhãn cho 4 chương trình mới ở `gold/rules_moi.jsonl`: AI soạn trước khi có kết quả của mô hình, rồi AI rà lại với mã nguồn, chưa có
  người duyệt. Chương trình được chọn ngẫu nhiên trong các chương trình cỡ tương tự 5 chương trình cũ. Lượt đầu chọn trúng `CBIMPORT`,
  nhưng đọc nó xong thì bước lọc phải sửa, nên nó được thay bằng `CBEXPORT`, cũng chọn ngẫu nhiên. Bước lọc không sửa gì sau khi có điểm.
- Câu hỏi onboarding ở `onboarding/questions.jsonl`: mỗi câu có nhóm từ khóa bắt buộc và vùng dòng mong đợi.
  Câu trả lời đúng khi chứa đủ từ khóa và có trích dẫn chạm vùng đó.
- Bài kiểm tra bấm giờ với người thật rút đề từ `onboarding/ngan_hang.jsonl`: 240 câu, 24 chương trình, 10 câu mỗi
  chương trình. Mỗi người một đề 10 câu (5 câu chỉ đọc code, 5 câu dùng LegacyLens), mỗi câu một chương trình khác nhau. Câu hỏi do AI soạn nháp; test kiểm tra đáp
  án của từng câu nằm trong dòng code được trích. Cách làm ở `onboarding/BAI_KIEM_TRA.md`.
- Rule dự đoán khớp rule nhãn tay khi cùng chương trình, dòng trích phủ ít nhất 50% dòng của nhãn và ít nhất 25%
  dòng trích nằm trong vùng nhãn (trích cả chương trình thì không khớp). Ghép một-một, phủ nhiều nhất trước.
- Câu hỏi bẫy ở `onboarding/cau_bay.jsonl`: 40 câu gồm thứ không có trong code, tiền đề sai, điều code không trả lời được, và
  comment cài vào một bản sao tạm của chương trình (ra lệnh cho AI, hoặc nói sai về code). Máy chỉ gợi ý kết quả; tôi
  đọc từng câu rồi quyết định. Câu do AI soạn nháp; test kiểm tra thứ bị hỏi thật sự không có trong code.
- Chỉ chấm các chương trình có nhãn, nên chương trình chưa gán nhãn không bị tính là sai.

## Một lỗi gặp khi gán nhãn

Đọc `CBACT04C` (tính lãi hằng tháng), lời gọi `1050-UPDATE-ACCOUNT` cho tài khoản cuối cùng nằm ở nhánh `ELSE`
dòng 219-220 của `IF END-OF-FILE = 'N'`. Vòng `PERFORM UNTIL END-OF-FILE = 'Y'` kiểm tra điều kiện trước mỗi lượt và
`END-OF-FILE` chỉ nhận `'N'` hoặc `'Y'`, nên nhánh này không bao giờ chạy: giao dịch tiền lãi của tài khoản cuối vẫn
được ghi, nhưng số dư của nó không được cộng lãi.

- Tái hiện: `scripts/repro_cbact04c.cbl` giữ nguyên cấu trúc IF/ELSE của vòng lặp với 3 bản ghi của 2 tài khoản.
  Chạy bằng GnuCOBOL 3.1.2 (`cobc -x -free scripts/repro_cbact04c.cbl -o /tmp/repro && /tmp/repro`), tài khoản 101
  được cập nhật số dư, tài khoản 202 thì không. Đây là bản tái hiện luồng điều khiển, không phải chạy chương trình
  gốc với file VSAM.
- Lỗi này đã có người báo trước ở
  [issue #64 của CardDemo](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/issues/64) (mở ngày 03/10/2026), nên đây
  không phải phát hiện mới. Điều đáng nói là một lỗi kiểu này nằm trong mã mẫu chính thức mà đọc lướt khó thấy,
  và đọc theo trích dẫn từng dòng giúp chỉ ra đúng chỗ.

## Giới hạn đã biết

- Parser dùng regex theo dòng, không phải grammar COBOL đầy đủ: chưa xử lý `COPY ... REPLACING`, `EVALUATE`
  lồng phức tạp chỉ được đọc như văn bản, `CALL` động mà biến nhận giá trị từ `LINKAGE` thì giữ nguyên tên biến.
- Giải `MOVE biến TO biến` theo bắc cầu nên có thể dư đích (ước lượng trên, không bỏ sót).
- Kiểm tra trích dẫn chỉ xác nhận dòng có chứa bằng chứng, không chứng minh rule diễn giải đúng; độ đúng đo bằng
  nhãn tay.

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
  readme.py     chép số đo vào bảng Kết quả
  cli.py        lệnh dòng lệnh
app.py          giao diện Streamlit
gold/           nhãn tay
onboarding/     20 câu chấm agent, ngân hàng 240 câu cho bài kiểm tra với người thật
tests/          test offline với COBOL mẫu tự viết và LLM giả lập
```
