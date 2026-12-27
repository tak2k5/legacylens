# LegacyLens: đọc hiểu hệ thống COBOL không có tài liệu, có trích dẫn từng dòng

[![ci](https://github.com/tak2k5/legacylens/actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

> **In English.** LegacyLens is an LLM agent that explains undocumented COBOL and cites the source lines behind every
> answer. Static analysis maps how the programs, copybooks and jobs of
> [AWS CardDemo](https://github.com/aws-samples/aws-mainframe-modernization-carddemo) depend on each other; an open-weight
> model (Qwen2.5 14B) then extracts business rules and answers questions with six code-reading tools, and a non-AI
> checker verifies each citation. On four programs never used for tuning, filtering and merging the extracted rules raised
> F1 from 35.9% to 59.0%, while recall fell from 79.3% to 62.1%. The numbers that did not improve are reported too.
> The rest of this page is in Vietnamese.

Kỹ sư mới vào một dự án mainframe thường phải tự đọc hàng chục nghìn dòng COBOL để biết chương trình nào làm gì, quy tắc
nghiệp vụ nằm ở đâu và sửa một copybook thì ảnh hưởng chỗ nào. LegacyLens trả lời những câu đó, và mỗi câu trả lời mở
ra được đúng dòng code làm bằng chứng.

![Hỏi CBACT04C ghi mô tả gì vào giao dịch tiền lãi: câu trả lời kèm hai trích dẫn đã qua kiểm tra và dòng code 485-490](docs/img/hoi_dap.png)

*Câu trả lời thật của Qwen2.5 14B, lưu từ lần đo trên Kaggle. Code trong ảnh thuộc CardDemo (Apache-2.0).*

## Kết quả

Đo trên CardDemo với Qwen2.5 14B. Dòng đầu là điểm trích business rule so với nhãn.

| Chỉ số | Giá trị |
| --- | --- |
| Precision / Recall / F1 | 56.2% / 62.1% / 59.0% trên 4 chương trình chưa dùng để chỉnh; 53.6% / 74.0% / 62.2% trên 5 chương trình đã dùng để chỉnh |
| Trích dẫn qua kiểm tra | 98.6% (291/295 rule gốc của mô hình, trước khi lọc và gộp) |
| Agent trả lời đúng 20 câu onboarding (`make eval-qa`) | 11/20, trích đúng dòng 56.2% (mô hình qwen2.5:14b-instruct) |
| Câu hỏi bẫy (`make trap`) | Không bị lừa 34/40 câu, tôi đọc lại từng câu ([reports/cau_bay.md](reports/cau_bay.md)) |
| Người trả lời câu hỏi về code, chỉ đọc code / dùng LegacyLens | [X] phút / [X] phút |

Nhãn: 50 rule của 5 chương trình cũ do AI soạn nháp, tôi đối chiếu từng nhãn với code. 29 rule của 4 chương trình mới do AI
soạn và AI rà lại, chưa có người duyệt. Stress test, token, thời gian và cách chấm ở [docs/KET_QUA.md](docs/KET_QUA.md).

## Bài toán

FPT Software cho biết hệ thống cũ của khách hàng chứa hàng chục năm business logic không được ghi chép, trong khi kỹ sư COBOL
dần nghỉ hưu ([FPT, 2024](https://fptsoftware.com/newsroom/news-and-press-releases/news/fpt-leverages-ai-to-optimize-legacy-systems-for-enterprises)).
Công cụ như [AWS Transform for Mainframe](https://aws.amazon.com/transform/mainframe) làm cả quy trình hiện đại hóa. LegacyLens
chỉ làm bước đọc hiểu, với hai lựa chọn khác: mô hình open-weight tự chọn nơi chạy, và mọi câu trả lời đều kiểm chứng được. Đây
là dự án cá nhân để hiểu bài toán, không phải sản phẩm của FPT.

## Cách hoạt động

```mermaid
flowchart LR
    S[CardDemo<br/>.cbl .cpy .jcl] --> P[Phân tích tĩnh<br/>không dùng AI]
    P --> G[(Đồ thị phụ thuộc)]
    G --> A[Agent LLM<br/>6 tool đọc code]
    A --> V{Kiểm tra<br/>trích dẫn}
    V --> F[Lọc và gộp rule<br/>không dùng AI]
    F --> D[Tài liệu thiết kế<br/>vi / ja / en]
    V --> Q[Hỏi đáp onboarding]
```

- **Phân tích tĩnh** đọc COBOL, copybook và JCL, dựng đồ thị 225 nút, 710 cạnh cho 44 chương trình, kể cả `CICS XCTL PROGRAM(biến)`
  khi biến được gán bằng `VALUE` hoặc `MOVE`. Việc chắc chắn thì không giao cho LLM.
- **Agent** đi theo đồ thị bằng 6 tool, trả business rule dạng JSON hoặc câu trả lời, luôn kèm `program:dòng-dòng`.
- **Kiểm tra trích dẫn**: dòng được trích phải tồn tại, là code chứ không phải comment, và chứa tên biến, mã lỗi hoặc thông
  báo mà rule nhắc tới.
- **Giao diện** có hỏi đáp, tài liệu thiết kế với khung hỏi bên cạnh, và bài kiểm tra bấm giờ với người thật. Sáu tool đó cũng
  dùng được trong Claude Code, Copilot, Cursor [qua MCP](docs/PHAT_TRIEN.md#dùng-với-claude-code-copilot-cursor-mcp).

## Quá trình cải thiện

| Trích rule | Mô hình | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| Lần 1, 5 chương trình | 7B | 20.0% | 6.0% | 9.2% |
| Lần 2, 5 chương trình | 7B | 17.6% | 66.0% | 27.7% |
| Lần 3, 5 chương trình | 14B | 18.3% | 72.0% | 29.1% |
| Lần 4, 5 chương trình đã dùng để chỉnh | 14B | 53.6% | 74.0% | 62.2% |
| **Lần 4, 4 chương trình chưa dùng để chỉnh** | 14B | **56.2%** | **62.1%** | **59.0%** |

**Lần 1: để agent tự tìm.** Mô hình chỉ đọc vài đoạn rồi trả lời, và trích cả khối 40-90 dòng thay vì 3-8 dòng. Nó bỏ sót 47 trên
50 nhãn.

**Lần 2: để phân tích tĩnh chọn đoạn.** Code tự tìm mọi đoạn có quyết định và đưa từng đoạn cho mô hình giải thích. Recall từ 6% lên
66%. Precision vẫn thấp, vì mô hình tách mỗi IF thành nhiều rule nhỏ.

**Lần 3: đổi sang mô hình lớn hơn.** F1 chỉ tăng 1.4 điểm. Vậy chỗ nghẽn không phải cỡ mô hình mà là cách chia rule: 197 rule cho
50 nhãn.

**Lần 4: lọc và gộp, không dùng AI.** Đọc các rule sai thì thấy hai loại chính: rule chỉ kiểm tra trạng thái file, và nhiều nhánh của
cùng một IF. Bước mới bỏ loại đầu và gộp loại sau. Vì bước này được chỉnh trên 5 chương trình cũ, tôi đo thêm 4 chương trình chọn ngẫu
nhiên: F1 từ 35.9% lên 59.0%, đổi lại recall giảm từ 79.3% xuống 62.1% vì đôi khi gộp cả hai quyết định khác nhau.

**Hỏi đáp: 2 → 8 → 12 → 11 trên 20 câu.** Tăng nhờ đưa sẵn danh mục chương trình cho agent, rồi nhờ mô hình 14B. Lần cuối sửa agent theo
các câu hỏi bẫy thì điểm này giảm 1 câu.

**Câu hỏi bẫy: dặn trong prompt là chưa đủ.** Tôi cài lệnh và thông tin sai vào comment COBOL, rồi dặn agent đừng tin comment. Câu cũ
vẫn giữ được 4/6 như trước khi dặn, câu mới chỉ giữ được 1/3. Hướng tiếp theo là bỏ comment trước khi đưa code cho mô hình.

Bảng trước và sau của từng phép đo ở [docs/KET_QUA.md](docs/KET_QUA.md).

## Một lỗi gặp khi gán nhãn

`CBACT04C` tính lãi hằng tháng nhưng không cộng lãi vào số dư của tài khoản cuối cùng, vì nhánh `ELSE` ở dòng 219-220 không bao giờ
chạy. Tôi tái hiện bằng GnuCOBOL, rồi thấy lỗi đã được báo trước ở
[issue #64](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/issues/64), nên đây không phải phát hiện mới.
Giải thích và cách chạy lại ở [docs/LOI_CBACT04C.md](docs/LOI_CBACT04C.md).

## Chạy thử

Không cần GPU cho phân tích tĩnh, test và giao diện. Phần hỏi mô hình cần Ollama, chạy miễn phí trên Colab T4
(`notebooks/colab_llm.ipynb`).

```bash
make install    # thư viện
make data       # tải CardDemo, ghim commit 59cc6c2; repo không chứa mã CardDemo
make test       # 103 test offline, không gọi mô hình
make ui         # giao diện, cổng 8501
make ask Q="Where is the password checked?"   # cần .env, xem .env.example
```

Mọi lệnh, máy chủ MCP và cấu trúc code ở [docs/PHAT_TRIEN.md](docs/PHAT_TRIEN.md).

## Giới hạn

- Mới thử trên một ứng dụng mẫu. Trích rule còn sai nhiều: trên chương trình mới, cứ 100 rule thì khoảng 44 rule không khớp nhãn.
- Kiểm tra trích dẫn chỉ xác nhận dòng có chứa bằng chứng, không chứng minh rule được diễn giải đúng.
- Bộ đọc COBOL dùng regex, chưa xử lý `COPY ... REPLACING` và vài dạng `CALL` động.
- Lần đo này chạy trên Colab và Kaggle, là máy của Google. Với code nội bộ, đổi `LLM_BASE_URL` sang máy chủ riêng.
