# Stress test: nhiều người hỏi agent cùng lúc

**Máy đã hết sức từ một người hỏi: thêm người thì chỉ chờ lâu hơn, số câu mỗi phút không tăng. 1 → 8 người hỏi cùng lúc: 1.63 → 1.41 câu mỗi phút, p95 73.5 → 287.9 giây, lỗi 4/96 lần hỏi.**

Mô hình qwen2.5:14b-instruct, cách hỏi guided. Máy: Kaggle 2x Tesla T4, Ollama 4 luồng song song, cửa sổ 16384 token, repo 1a6bd20.

| Người hỏi cùng lúc | Câu trả lời được | Lỗi máy chủ | Sai định dạng | Chờ p50 | Chờ p95 | Câu mỗi phút | Trích dẫn qua kiểm tra |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 24/24 | 0 | 0 | 27.2 giây | 73.5 giây | 1.63 | 99.0% |
| 2 | 24/24 | 0 | 0 | 33.8 giây | 138.7 giây | 1.61 | 94.4% |
| 4 | 21/24 | 3 | 0 | 65.4 giây | 141.6 giây | 1.45 | 100.0% |
| 8 | 23/24 | 1 | 0 | 138.3 giây | 287.9 giây | 1.41 | 95.3% |

```mermaid
xychart-beta
    title "Câu mỗi phút"
    x-axis ["1 người", "2 người", "4 người", "8 người"]
    bar [1.63, 1.61, 1.45, 1.41]
```

```mermaid
xychart-beta
    title "Chờ p95 (giây)"
    x-axis ["1 người", "2 người", "4 người", "8 người"]
    bar [73.5, 138.7, 141.6, 287.9]
```

Độ đúng không phải mục đích của bài này. Chấm tự động theo từ khóa thì 29/92 câu
đạt. Cách chấm này chặt: câu trả lời đúng ý mà không chứa đúng từ khóa, hoặc trích dòng khác, vẫn bị tính là sai. Các
mức dùng loại câu khác nhau (câu đầu tiên của phần lớn chương trình hỏi mã giao dịch CICS), nên đừng so số đúng giữa
các mức. Độ đúng của hỏi đáp xem ở `eval_qa.md`.

Cách đo: mỗi người ảo hỏi liên tục, xong câu này hỏi ngay câu khác. Mỗi mức dùng một câu của mỗi chương trình trong
`onboarding/ngan_hang.jsonl`, và không câu nào lặp lại ở mức khác. Lần gọi lỗi không được thử lại. Mỗi mức chỉ có
vài chục câu, nên p95 gần như là câu chậm nhất trong các câu trả lời được.
