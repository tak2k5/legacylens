# LegacyLens: trợ lý AI giúp đọc hiểu phần mềm đời cũ, luôn chỉ ra bằng chứng

[![ci](https://github.com/tak2k5/legacylens/actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

> **In English.** Many companies still run old software written in COBOL, with little documentation left. LegacyLens is an
> AI assistant that reads that code, answers questions about it in plain sentences, and shows the exact lines each answer
> comes from, so a person can check it. It now reads five programs of a sample
> credit-card system. On four other programs it had never been tuned on, its score for finding business rules (F1) rose from
> 35.9% to 59.0%. This page also reports how
> each number was measured (AI evals) and what did not improve. The rest is in Vietnamese; the technical
> part is at the end.

## Dự án này giải quyết chuyện gì

Nhiều ngân hàng và công ty lớn vẫn chạy phần mềm viết bằng COBOL, một ngôn ngữ lập trình ra đời từ năm 1959. Phần mềm vẫn chạy
tốt, nhưng tài liệu thì thiếu, còn những người hiểu nó đang dần nghỉ hưu
([FPT Software cũng nêu vấn đề này](https://fptsoftware.com/newsroom/news-and-press-releases/news/fpt-leverages-ai-to-optimize-legacy-systems-for-enterprises)).

Người mới vào dự án giống như thợ sửa một căn nhà cũ đã mất bản vẽ: muốn biết đường ống nào đi đâu thì phải tự dò từng mét. Ở đây
là dò hàng chục nghìn dòng code để trả lời những câu như "phần nào tính tiền lãi?" hay "khi nào giao dịch bị từ chối?".

**LegacyLens dò giúp họ.** Bạn hỏi bằng câu bình thường, AI đọc code rồi trả lời, và luôn chỉ ra câu trả lời nằm ở dòng nào. AI có
thể nói sai, nên phần bằng chứng này quan trọng: bạn mở đúng dòng đó ra là kiểm tra được ngay.

**Kết quả tới nay:** trên 4 chương trình chưa từng gặp, nó tìm được 18 trên 29 quy tắc, điểm chung tăng từ 35.9% lên 59.0% sau khi cải
tiến, và 98.6% bằng chứng qua được bước kiểm tra. Chi tiết ở [phần Kết quả](#kết-quả).

## Xem thử một câu

![Câu hỏi về nội dung ghi trên giao dịch tiền lãi, câu trả lời của AI, và dòng code 485-490 làm bằng chứng](docs/img/hoi_dap.png)

- **Câu hỏi:** chương trình tính lãi ghi nội dung gì lên một giao dịch tiền lãi?
- **AI trả lời:** ghi chữ `Int. for a/c`, theo sau là số tài khoản.
- **Bằng chứng:** dòng 485 đến 490. Dấu ✅ nghĩa là một chương trình khác, không dùng AI, đã kiểm tra dòng đó có thật.

*Đây là câu trả lời thật của mô hình AI Qwen2.5 14B, lưu lại từ lần đo. Code trong ảnh thuộc CardDemo, phần mềm thẻ tín dụng mẫu
mà Amazon công bố cho mọi người dùng thử (giấy phép Apache-2.0).*

## Nó làm việc thế nào

Mỗi ô làm đúng một việc. Chữ trên mũi tên là **kết quả thật** mà ô đó đưa cho ô tiếp theo, lấy từ đúng câu hỏi trong ảnh ở trên. Chỉ ô
màu cam dùng AI, ô màu xanh là chương trình thông thường.

```mermaid
flowchart TB
    subgraph P1["Tìm đúng chỗ cần đọc"]
        direction LR
        A1["1. Đọc từng<br/>file code"] -->|"5 chương trình<br/>2.377 dòng"| A2["2. Nối thành<br/>bản đồ"]
        A2 -->|"78<br/>đường nối"| A3["3. Nhận<br/>câu hỏi"]
        A3 -->|"Ghi nội dung gì<br/>lên giao dịch<br/>tiền lãi?"| A4["4. Tra<br/>bản đồ"]
    end
    subgraph P2["Đọc, trả lời, kiểm tra"]
        direction LR
        B1["5. AI chọn<br/>đoạn cần đọc"] -->|"5 lần<br/>xin đọc"| B2["6. Mở<br/>đoạn đó"]
        B2 -->|"dòng<br/>473 đến 515"| B3["7. AI viết<br/>câu trả lời"]
        B3 -->|"'Int. for a/c' và<br/>số tài khoản,<br/>dòng 485 đến 490"| B4["8. Kiểm tra<br/>bằng chứng"]
    end
    P1 -->|"chương trình tính lãi<br/>có 23 đoạn, đoạn nào<br/>ở dòng nào"| P2
    P2 -->|"dòng có thật ✅"| Z(["Câu trả lời kèm dòng code"])

    classDef may fill:#ddf4ff,stroke:#0969da,color:#0a3069
    classDef ai fill:#ffe8d1,stroke:#bc4c00,color:#5c2400
    classDef xong fill:#dafbe1,stroke:#1a7f37,color:#0f5323
    classDef nhom fill:#f6f8fa,stroke:#d1d9e0,color:#1f2328
    class A1,A2,A3,A4,B2,B4 may
    class B1,B3 ai
    class Z xong
    class P1,P2 nhom
```

- **Bản đồ** cho biết phần nào gọi phần nào, dùng dữ liệu gì. Nhờ nó, AI chỉ mở vài đoạn thay vì đọc hết 2.377 dòng. Xem
  [bản đồ của 5 chương trình](docs/BAN_DO.md).
- **Kiểm tra bằng chứng** là mở đúng dòng AI chỉ ra, xem dòng đó có thật không. Không đạt thì bị đánh dấu.
- LegacyLens còn viết được tài liệu cho cả một chương trình. Các bước ở
  [docs/PHAT_TRIEN.md](docs/PHAT_TRIEN.md#các-bước-viết-tài-liệu).

LegacyLens đọc **5 chương trình** của CardDemo: đăng nhập, thêm giao dịch, trả hóa đơn, duyệt và ghi sổ giao dịch, tính lãi. Câu trả
lời ở bước 5 đến 8 được lưu từ lần đo trước, khi nó còn đọc cả 44 chương trình.

## Kết quả

> **Đo khi nào:** lúc đầu LegacyLens đọc cả 44 chương trình của CardDemo, sau đó tôi rút còn 5 cho dễ xem. Bốn dòng đầu đo trước khi
> rút, hai dòng trả lời câu hỏi đo lại sau khi rút. Bản cũ nằm ở [commit 5ac912f](https://github.com/tak2k5/legacylens/tree/5ac912fd0b78840cdca94e9d8a75f95e3bca510d).

"Quy tắc nghiệp vụ" là một điều phần mềm quyết định, ví dụ "vượt hạn mức thì từ chối giao dịch". Tôi lấy 4 chương trình mà
LegacyLens chưa từng được chỉnh theo, lập sẵn đáp án gồm 29 quy tắc, rồi so với những gì nó tìm ra: đó là
ba dòng đầu của bảng. Các dòng sau là những phép đo riêng.

| Đo điều gì | Kết quả |
| --- | --- |
| Tìm được quy tắc có trong đáp án | 18 trên 29 (62.1%) |
| Quy tắc nó đưa ra có khớp đáp án | 18 trên 32 (56.2%) |
| Điểm chung của hai dòng trên (F1, tối đa 100%) | 59.0%, trước khi cải tiến là 35.9% |
| Bằng chứng qua được bước kiểm tra tự động | 291 trên 295 (98.6%) |
| Trả lời đúng câu hỏi của người mới vào dự án | 12 trên 20 câu |
| Không bị lừa khi cố tình hỏi bẫy | 31 trên 36 câu ([xem từng câu](reports/cau_bay.md)) |
| Người trả lời câu hỏi về code, chỉ đọc code / dùng LegacyLens | [X] phút / [X] phút |

Nói ngắn gọn: nó giúp tìm nhanh chỗ cần đọc, nhưng chưa đủ chính xác để tin mà không kiểm tra lại.

**Các con số này chắc tới đâu?** Số câu đo còn ít, nên đừng xem tỉ lệ là chính xác tuyệt đối. 12 trên 20 câu là 60%, nhưng tỉ lệ thật có
thể nằm đâu đó từ 39% đến 78%. Với 31 trên 36 câu bẫy, khoảng đó là 71% đến 94%. Muốn khoảng này hẹp lại thì phải có nhiều câu hơn.

4 chương trình này không nằm trong 5 chương trình đang giữ. Đáp án của chúng do AI soạn và AI rà lại, chưa có người duyệt. Cách chấm và mọi con số khác ở
[docs/KET_QUA.md](docs/KET_QUA.md).

## Quá trình cải thiện

Điểm trong bảng là điểm chung F1. Ba lần đầu đo trên 5 chương trình đang giữ (trong bảng gọi là cũ), với đáp án gồm 50 quy tắc do AI soạn nháp và tôi đối chiếu
từng cái với code.

| Lần | Thay đổi | Điểm trên 5 chương trình cũ | Điểm trên 4 chương trình mới |
| --- | --- | --- | --- |
| 1 | Để AI tự tìm | 9.2% | chưa đo |
| 2 | Chỉ sẵn cho AI chỗ cần đọc | 27.7% | chưa đo |
| 3 | Dùng mô hình AI lớn gấp đôi | 29.1% | 35.9% (kết quả lần 4 khi chưa lọc) |
| 4 | Lọc và gộp kết quả | 62.2% | **59.0%** |

**Lần 1: để AI tự tìm.** AI đọc lướt vài đoạn rồi trả lời luôn, nên bỏ sót 47 trên 50 quy tắc.

**Lần 2: chỉ sẵn chỗ cần đọc.** Chương trình vẽ bản đồ đánh dấu mọi đoạn có quyết định, rồi đưa từng đoạn cho AI. AI tìm được 33 trên 50
quy tắc thay vì 3. Vấn đề mới: nó xé một quy tắc thành nhiều mảnh vụn.

**Lần 3: dùng AI lớn hơn.** Điểm gần như không tăng. Bài học: vấn đề không nằm ở việc AI chưa đủ giỏi, mà ở cách chia việc cho nó.

**Lần 4: lọc và gộp.** Tôi đọc lại các kết quả sai và thấy hai loại hay gặp: những dòng kiểm tra kỹ thuật không phải quy tắc nghiệp vụ, và
các mảnh vụn của cùng một quy tắc. Bước mới bỏ loại đầu và ghép loại sau. Vì cách làm này được nghĩ ra từ 5 chương trình cũ, điểm ở đó
dễ đẹp hơn thực tế, nên tôi đo thêm trên 4 chương trình mới.

**Cái giá phải trả.** Trên 4 chương trình mới, số quy tắc tìm được giảm từ 23 xuống 18 trên 29, vì đôi khi hai quy tắc khác nhau bị ghép làm
một.

**Điều chưa sửa được.** Tôi thử cài lời nói dối vào phần ghi chú trong code, nơi lập trình viên viết lời giải thích. AI tin luôn 2 trong 6 lần. Tôi
dặn nó đừng tin ghi chú, và nó vẫn bị lừa 2 trong 6 lần, với 3 câu mới thì bị lừa 2. Chỉ dặn thôi là chưa đủ, nên hướng tiếp theo là xóa ghi
chú trước khi đưa code cho AI. Sau lần sửa này, điểm 20 câu hỏi của người mới cũng giảm từ 12 xuống 11 câu đúng.

**Đo lại sau khi rút còn 5 chương trình.** Kết quả gần như không đổi: 12 trên 20 câu hỏi của người mới (trước là 11), và 31 trên 36 câu bẫy
(trước là 32 trên cùng 36 câu đó). Vậy bớt code để tìm chưa làm AI trả lời đúng hơn. Có 2 câu AI lặp chữ mãi rồi bị dừng, tôi tính là không đạt.

## Một lỗi thật trong phần mềm mẫu

Khi lập đáp án, tôi thấy chương trình tính lãi `CBACT04C` bỏ quên người cuối cùng: nó cộng tiền lãi cho mọi tài khoản, trừ tài khoản cuối danh
sách. Tôi viết một bản thu nhỏ để chạy thử và lỗi xảy ra đúng như vậy. Lỗi này đã có người
[báo trước](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/issues/64), nên tôi không phải người phát hiện đầu tiên.
Giải thích từng dòng ở [docs/LOI_CBACT04C.md](docs/LOI_CBACT04C.md).

## Những gì chưa làm được

- Mới đọc 5 chương trình của một phần mềm mẫu, chưa thử trên hệ thống thật của công ty nào.
- Trên 4 chương trình mới, cứ 100 quy tắc nó đưa ra thì khoảng 44 cái không khớp đáp án.
- Bước kiểm tra chỉ biết dòng code có thật và có liên quan, không biết AI hiểu dòng đó đúng hay sai.
- Chỉ đọc hiểu, không chuyển code cũ sang ngôn ngữ mới như
  [công cụ của Amazon](https://aws.amazon.com/transform/mainframe).

Đây là dự án cá nhân để tìm hiểu bài toán, không phải sản phẩm của FPT.

## Dành cho người làm kỹ thuật

- **Phân tích tĩnh:** đọc COBOL, copybook, JCL bằng regex; đồ thị 40 nút, 78 cạnh cho 5 chương trình (networkx).
- **Agent:** Qwen2.5 14B qua Ollama, 6 tool đọc code, đầu ra JSON theo schema Pydantic, trích dẫn dạng `program:dòng-dòng`.
- **Giao diện:** Streamlit, gồm hỏi đáp, tài liệu thiết kế, bài kiểm tra bấm giờ và trang kết quả đo. Sáu tool cũng dùng được trong Claude Code, Copilot,
  Cursor [qua MCP](docs/PHAT_TRIEN.md#dùng-với-claude-code-copilot-cursor-mcp).
- **Đo chất lượng (AI evals):** 50 nhãn, 20 câu hỏi đáp, 36 câu bẫy, 4 chương trình giữ riêng để đo, khoảng tin cậy 95%. Mỗi lần đẩy
  code, GitHub Actions chấm lại từ kết quả đã lưu và báo đỏ nếu F1 tụt dưới 62%. Xem [quy trình đo](docs/KET_QUA.md#quy-trình-đo-ai-evals).
- **Nơi chạy:** lần đo này dùng Colab và Kaggle, là máy của Google. Với code nội bộ, đổi `LLM_BASE_URL` sang máy chủ riêng.

```bash
make install    # thư viện
make data       # tải 5 chương trình CardDemo, ghim commit 59cc6c2; repo không chứa mã CardDemo
make test       # 92 test offline, không gọi mô hình
make eval       # chấm lại điểm trên 5 chương trình cũ từ kết quả đã lưu, vài giây, không cần mô hình
make ui         # giao diện, cổng 8501: 20 câu hỏi có sẵn câu trả lời thật, xem được ngay
```

Hỏi câu mới thì cần mô hình: chạy `notebooks/colab_llm.ipynb` trên Colab miễn phí, dán 4 dòng nó in ra vào `.env`.

Mọi lệnh, cấu trúc code và giới hạn kỹ thuật ở [docs/PHAT_TRIEN.md](docs/PHAT_TRIEN.md).
