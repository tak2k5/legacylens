# Bài kiểm tra onboarding với người thật

Câu hỏi: một người mới, chưa từng đọc CardDemo, hiểu code nhanh hơn và đúng hơn bao nhiêu khi có LegacyLens so với
khi chỉ tự đọc code. Mỗi người làm cả hai cách, nên mỗi người tự so với chính mình.

Người làm bài làm trên mục **📝 Bài kiểm tra** của giao diện (`make ui`). Mỗi người nhận một đề 10 câu rút ngẫu nhiên
từ `ngan_hang.jsonl`: 50 câu về 5 chương trình CardDemo, 10 câu mỗi chương trình. Mỗi phần hỏi về 2 chương trình, và hai
phần không trùng chương trình nào, nên code đã đọc ở phần 1 không giúp gì cho phần 2. Câu hỏi ghi tên chương trình; mỗi đề
có nhiều nhất một câu hỏi mã giao dịch CICS. Đề cố định theo số thứ tự của người làm bài. File câu trả lời ghi dòng `Đề: Q01=COSGN00C-03 ...`, nên lúc chấm luôn biết câu nào là câu nào.

- Phần 1 (5 câu): tự đọc code, không có agent. Dưới mỗi câu có ghi chú đầu file và toàn bộ mã nguồn. Từ lúc bắt đầu
  tới lúc nộp phần này, mục Hỏi đáp và Tài liệu thiết kế bị khóa trong trình duyệt của người làm bài.
- Phần 2 (5 câu): có LegacyLens, chỉ mở sau khi nộp phần 1. Dưới mỗi câu có nút **🤖 Gửi câu này cho LegacyLens, xem
  gợi ý**: agent trả lời câu đó kèm dòng code trích dẫn, người làm bài đọc rồi tự viết câu trả lời. `make warm` hỏi
  trước cả ngân hàng nên nút này trả lời ngay, và mọi người nhận cùng một câu trả lời cho cùng một câu hỏi.
- Người số lẻ đọc code ở Q01-Q05, người số chẵn đọc code ở Q06-Q10. Người 1 và 2, 3 và 4... nhận cùng một đề nhưng đổi hai
  nửa cho nhau, nên mỗi câu được làm một lần bằng mỗi cách. Vì vậy nên mời đủ cặp, và hai người trong cặp không trao đổi bài.
- Ai cũng làm phần đọc code trước, nên phần 2 có lợi hơn một chút vì đã quen kiểu câu hỏi. Đây là giới hạn của cách đo.

Kết quả là hai con số cho mỗi cách: phút mỗi câu (nhanh tới đâu) và tỉ lệ câu đúng (hiểu đúng tới đâu), kèm một câu kết
luận ở đầu `reports/bai_kiem_tra.md`. Người chạy bài kiểm tra chấm từng câu theo đáp án và code bằng
`make grade-blind`: các câu bị trộn, không hiện câu nào có LegacyLens, nên người chấm không thiên vị.

Các câu trong ngân hàng do AI soạn nháp từ mã nguồn. Test `test_question_bank_answers_are_in_the_cited_lines` kiểm tra
mọi nhóm từ khóa của đáp án đều có trong vùng dòng được trích.

`questions.jsonl` là 20 câu cố định để chấm agent (`make eval-qa`), không dùng cho người làm bài.
