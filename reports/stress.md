# Stress test: nhiều người hỏi agent cùng lúc

**Máy đạt gần hết sức ở mức 2 người hỏi cùng lúc: 2.94 câu mỗi phút. Gấp 1.6 lần khi chỉ có một người hỏi. 1 → 8 người hỏi cùng lúc: 1.83 → 2.94 câu mỗi phút, p95 57.6 → 282.0 giây, lỗi 1/96 lần hỏi.**

Mô hình qwen2.5:14b-instruct, cách hỏi guided. Máy: Kaggle 2x Tesla T4, Ollama 4 luồng song song, cửa sổ 16384 token, repo b5e518e.

| Người hỏi cùng lúc | Câu trả lời được | Lỗi máy chủ | Sai định dạng | Chờ p50 | Chờ p95 | Câu mỗi phút | Trích dẫn qua kiểm tra |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 23/24 | 1 | 0 | 25.9 giây | 57.6 giây | 1.83 | 100.0% |
| 2 | 24/24 | 0 | 0 | 33.2 giây | 78.1 giây | 2.94 | 94.0% |
| 4 | 24/24 | 0 | 0 | 53.6 giây | 266.1 giây | 2.79 | 93.8% |
| 8 | 24/24 | 0 | 0 | 127.5 giây | 282.0 giây | 2.94 | 100.0% |

```mermaid
xychart-beta
    title "Câu mỗi phút"
    x-axis ["1 người", "2 người", "4 người", "8 người"]
    bar [1.83, 2.94, 2.79, 2.94]
```

```mermaid
xychart-beta
    title "Chờ p95 (giây)"
    x-axis ["1 người", "2 người", "4 người", "8 người"]
    bar [57.6, 78.1, 266.1, 282.0]
```

Độ đúng không phải mục đích của bài này. Chấm tự động theo từ khóa thì 44/95 câu
đạt. Cách chấm này chặt: câu trả lời đúng ý mà không chứa đúng từ khóa, hoặc trích dòng khác, vẫn bị tính là sai. Các
mức dùng loại câu khác nhau (câu đầu tiên của phần lớn chương trình hỏi mã giao dịch CICS), nên đừng so số đúng giữa
các mức. Độ đúng của hỏi đáp xem ở `eval_qa.md`.

Cách đo: mỗi người ảo hỏi liên tục, xong câu này hỏi ngay câu khác. Mỗi mức dùng một câu của mỗi chương trình trong
`onboarding/ngan_hang.jsonl`, và không câu nào lặp lại ở mức khác. Lần gọi lỗi không được thử lại. Mỗi mức chỉ có
vài chục câu, nên p95 gần như là câu chậm nhất trong các câu trả lời được.

Code của phép đo này đã được dọn khỏi bản hiện tại, xem lại ở [commit 6667309](https://github.com/tak2k5/legacylens/tree/6667309187303b819c7fc45850d7702b663c38fd).
