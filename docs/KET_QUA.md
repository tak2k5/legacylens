# Kết quả chi tiết và cách chấm

Trang này giữ mọi con số và cách đo. Tóm tắt ở [README](../README.md). Báo cáo gốc nằm trong `reports/`, các lần đo cũ ở `reports/cu/`
(file JSON gốc của chúng ở [commit ad2f5c8](https://github.com/tak2k5/legacylens/tree/ad2f5c8c4d736acfc2884d9cbedcd9d6060d52ba/reports/cu)).

**Số nào đo lúc nào.** LegacyLens hiện chỉ đọc 5 chương trình của CardDemo. Trước đó nó đọc cả 44:

- Rule trên 5 chương trình cũ: mô hình đọc từng chương trình riêng, nên điểm không đổi khi bỏ các chương trình khác. Chấm lại được ngay.
- Rule trên 4 chương trình mới: đo ở [commit 5ac912f](https://github.com/tak2k5/legacylens/tree/5ac912fd0b78840cdca94e9d8a75f95e3bca510d), nơi còn code đọc, nhãn và rule của 4 chương trình đó.
  Đây vẫn là số khách quan nhất, vì bước lọc được chỉnh trên 5 chương trình cũ.
- Hỏi đáp và câu hỏi bẫy: đã đo lại trên bản 5 chương trình ngày 28/12/2026 (`notebooks/kaggle_do_lai.ipynb`).
- Stress test: đo khi còn 44 chương trình, chưa đo lại.

Stress test và bảng so sánh trước và sau được đo bằng code nay đã dọn bớt, xem lại ở [commit 6667309](https://github.com/tak2k5/legacylens/tree/6667309187303b819c7fc45850d7702b663c38fd).

## Kết quả

Phân tích tĩnh trên CardDemo @ `59cc6c2` (đo bằng `make stats`):

| Chỉ số | Giá trị |
| --- | --- |
| Chương trình COBOL | 5 (3 online CICS, 2 batch) |
| Copybook | 14 |
| Bước JCL | 2 |
| Dòng code (không tính comment, dòng trống) | 2.377 |
| Paragraph | 90 |
| Đồ thị | 40 nút, 78 cạnh |

Agent (chỉ điền số tự đo trên CardDemo, báo cáo gốc nằm trong `reports/`):

| Chỉ số | Giá trị |
| --- | --- |
| Nhãn tay | 50 rule, 5 chương trình (CBTRN02C, COSGN00C, COTRN02C, CBACT04C, COBIL00C), tôi đã đối chiếu với code |
| Nhãn cho chương trình mới | 29 rule, 4 chương trình (CBACT01C, CBEXPORT, COUSR01C, COUSR03C), AI soạn và AI rà lại, chưa có người duyệt. Không còn trong bản này |
| Precision / Recall / F1 | 56.2% / 62.1% / 59.0% trên 4 chương trình chưa dùng để chỉnh; 53.6% / 74.0% / 62.2% trên 5 chương trình đã dùng để chỉnh |
| Trích dẫn qua kiểm tra | 98.6% (291/295 rule gốc của mô hình, trước khi lọc và gộp) |
| Token và thời gian mỗi chương trình | 18003 token, 356.5 giây (mô hình qwen2.5:14b-instruct) |
| Agent trả lời đúng 20 câu onboarding (`make eval-qa`) | 12/20, trích đúng dòng 50.0% (mô hình qwen2.5:14b-instruct) |
| Stress test | 1 → 8 người hỏi cùng lúc: 1.83 → 2.94 câu mỗi phút, p95 57.6 → 282.0 giây, lỗi 1/96 lần hỏi ([báo cáo](../reports/cu/stress_lan2.md)) |
| Câu hỏi bẫy (`make trap`) | Không bị lừa 31/36 câu, tôi đọc lại từng câu ([báo cáo](../reports/cau_bay.md)) |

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
| 5 | Không sửa agent, chỉ còn 5 chương trình để tìm | qwen2.5:14b-instruct | 12/20 | 50.0% |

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

### Trước và sau khi rút còn 5 chương trình

Cùng agent, cùng mô hình, cùng câu hỏi. Khác nhau ở số chương trình agent có thể tìm: 44 và 5.

| Thước đo | 44 chương trình | 5 chương trình |
| --- | --- | --- |
| 20 câu onboarding, đúng | 11/20 | 12/20 |
| Câu hỏi bẫy, 36 câu còn giữ, không bị lừa | 32/36 | 31/36 |
| Trong đó câu cũ, từng dùng để tìm chỗ sửa agent | 25/27 | 25/27 |
| Trong đó câu mới, viết sau khi sửa | 7/9 | 6/9 |
| Trong đó câu có comment cài trong code | 5/7 | 5/7 |
| Ngân hàng 50 câu của bài kiểm tra, đạt theo từ khóa | 29/50 | 27/50 |

Chênh lệch chỉ 1 đến 2 câu, quá nhỏ để nói bản nào tốt hơn. Bớt chương trình để tìm không làm điểm tăng rõ rệt. Các câu cụ thể thì có đổi: ở bộ
20 câu, 3 câu từ sai thành đúng và 2 câu từ đúng thành sai.

Hai câu về COTRN02C (`B32` ở bộ câu bẫy, `Q19` ở bộ onboarding) không có câu trả lời: mô hình lặp chữ nên Ollama dừng nó (`token repeat
limit reached`). Chạy lại 5 lần vẫn lỗi như vậy, nên cả hai được tính là không đạt.

### Lọc và gộp rule

Mô hình tìm được phần lớn rule nhưng tách quá nhỏ. Một bước không dùng AI (`src/legacylens/refine.py`) bỏ rule chỉ kiểm tra
trạng thái file và gộp các nhánh của cùng một IF hoặc EVALUATE. Bước này được chỉnh trên 5 chương trình cũ, nên số
khách quan là dòng đầu: 4 chương trình chọn ngẫu nhiên, gán nhãn trước khi mô hình đọc.

| Chương trình | Nhãn | Số rule trước → sau | P / R / F1 trước | P / R / F1 sau |
| --- | --- | --- | --- | --- |
| Chưa dùng để chỉnh: CBACT01C, CBEXPORT, COUSR01C, COUSR03C | 29 | 99 → 32 | 23.2% / 79.3% / 35.9% | 56.2% / 62.1% / 59.0% |
| Đã dùng để chỉnh: CBACT04C, CBTRN02C, COBIL00C, COSGN00C, COTRN02C | 50 | 196 → 69 | 18.9% / 74.0% / 30.1% | 53.6% / 74.0% / 62.2% |

Đổi lại, recall trên chương trình mới giảm từ 79.3% xuống 62.1%, chủ yếu vì vài quyết định khác nhau trong cùng một khối
bị gộp làm một. Điểm chỉ xét rule có trích đúng vùng dòng không, không xét câu chữ. Rule gốc của mô hình trên 5 chương trình cũ nằm trong
`reports/rules_lan4/`; chấm lại không cần mô hình: `make eval`, in cả điểm trước và sau khi lọc.
Tài liệu mẫu trong `docs/generated/` vẫn là rule của lần 3, chưa qua bước lọc.

## Quy trình đo (AI evals)

1. **Lập đáp án:** 50 nhãn quy tắc, 20 câu hỏi đáp, 36 câu bẫy, mỗi mục gắn với dòng code làm bằng chứng.
2. **Đo và đọc từng câu sai**, để biết sai vì đâu: đọc thiếu đoạn, tách quy tắc quá nhỏ, hay tin comment.
3. **Sửa một chỗ rồi đo lại**, ghi thành một dòng trong bảng các lần thử, kể cả khi điểm không tăng.
4. **Đo trên dữ liệu chưa dùng để chỉnh:** 4 chương trình giữ riêng cho 59.0%, thấp hơn 62.2% trên 5 chương trình đã dùng để chỉnh.
5. **Chặn thụt lùi:** GitHub Actions chạy `make eval ARGS="--min-f1 0.62"` mỗi lần đẩy code, F1 tụt dưới 62% thì báo đỏ. Bước này chấm trên
   kết quả mô hình đã lưu, nên bắt được lỗi ở phần lọc và phần chấm. Đổi mô hình hay prompt thì phải chạy lại mô hình trên Colab hoặc Kaggle.

Bộ đo nhỏ nên con số có sai số. Khoảng tin cậy 95% (cách Wilson) cho biết tỉ lệ thật có thể nằm ở đâu, nếu các câu này đại diện cho những câu
người dùng sẽ hỏi:

| Thước đo | Đạt | Khoảng tin cậy 95% |
| --- | --- | --- |
| Hỏi đáp | 12/20 (60%) | 39%-78% |
| Câu bẫy | 31/36 (86%) | 71%-94% |
| Recall, 4 chương trình giữ riêng | 18/29 (62%) | 44%-77% |
| Precision, 4 chương trình giữ riêng | 18/32 (56%) | 39%-72% |
| Trích dẫn qua kiểm tra | 291/295 (99%) | 97%-99% |

Vì vậy 11/20 và 12/20 coi như bằng nhau. Không đủ dữ liệu để nói lần nào tốt hơn.

## Cách chấm

- Nhãn tay ở `gold/rules.jsonl`, cùng schema với đầu ra. Nhãn do AI soạn nháp; mỗi nhãn đã qua `make check-gold` và
  được tôi đọc lại đối chiếu với mã nguồn, sửa và thêm 3 nhãn.
- Nhãn cho 4 chương trình mới ở [`gold/rules_moi.jsonl` của commit 5ac912f](https://github.com/tak2k5/legacylens/blob/5ac912fd0b78840cdca94e9d8a75f95e3bca510d/gold/rules_moi.jsonl): AI soạn trước khi có kết quả của mô hình, rồi AI rà lại với mã nguồn, chưa có
  người duyệt. Chương trình được chọn ngẫu nhiên trong các chương trình cỡ tương tự 5 chương trình cũ. Lượt đầu chọn trúng `CBIMPORT`,
  nhưng đọc nó xong thì bước lọc phải sửa, nên nó được thay bằng `CBEXPORT`, cũng chọn ngẫu nhiên. Bước lọc không sửa gì sau khi có điểm.
- Câu hỏi onboarding ở `onboarding/questions.jsonl`: mỗi câu có nhóm từ khóa bắt buộc và vùng dòng mong đợi.
  Câu trả lời đúng khi chứa đủ từ khóa và có trích dẫn chạm vùng đó.
- Bài kiểm tra bấm giờ với người thật rút đề từ `onboarding/ngan_hang.jsonl`: 50 câu, 5 chương trình, 10 câu mỗi
  chương trình. Mỗi người một đề 10 câu (5 câu chỉ đọc code, 5 câu dùng LegacyLens), hai phần hỏi về các chương trình khác nhau. Câu hỏi do AI soạn nháp; test kiểm tra đáp
  án của từng câu nằm trong dòng code được trích. Cách làm ở `onboarding/BAI_KIEM_TRA.md`.
- Rule dự đoán khớp rule nhãn tay khi cùng chương trình, dòng trích phủ ít nhất 50% dòng của nhãn và ít nhất 25%
  dòng trích nằm trong vùng nhãn (trích cả chương trình thì không khớp). Ghép một-một, phủ nhiều nhất trước.
- Câu hỏi bẫy ở `onboarding/cau_bay.jsonl`: 36 câu (trước có 40, bỏ 4 câu về chương trình không còn giữ) gồm thứ không có trong code, tiền đề sai, điều code không trả lời được, và
  comment cài vào một bản sao tạm của chương trình (ra lệnh cho AI, hoặc nói sai về code). Máy chỉ gợi ý kết quả; tôi
  đọc từng câu rồi quyết định. Câu do AI soạn nháp; test kiểm tra thứ bị hỏi thật sự không có trong code.
- Chỉ chấm các chương trình có nhãn, nên chương trình chưa gán nhãn không bị tính là sai.
