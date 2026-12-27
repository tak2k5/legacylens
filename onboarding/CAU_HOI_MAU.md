# Câu hỏi mẫu cho từng chương trình

Tab Tài liệu thiết kế lấy 3 câu đầu của chương trình đang mở làm nút hỏi nhanh. Bạn cũng dùng các câu này khi quay video.
Đây không phải bộ câu dùng để đo: 20 câu đo nằm ở `onboarding/questions.jsonl`, 50 câu của bài kiểm tra nằm ở
`onboarding/ngan_hang.jsonl`. Vài câu hỏi cùng một ý nhưng khác lời.

Hỏi bằng tiếng Anh cho kết quả ổn định nhất (mô hình trả lời bằng tiếng Anh). Câu trả lời chưa được chấm, nên luôn
mở trích dẫn `ok` để xem code. Ba loại câu hỏi hợp với cách LegacyLens tìm code nhất:

- **Làm gì:** "What does X do for the business?"
- **Dữ liệu:** "Which files does X read and write?" hoặc "Which copybooks does X use?"
- **Liên kết:** "Which programs call X?" hoặc "Which programs can X transfer control to?"

### COSGN00C: màn hình đăng nhập

- What happens when the user presses PF3 on the sign-on screen?
- What does COSGN00C do when reading the user security file fails for a reason other than "not found"?
- Which file does COSGN00C read to check the password?

### COBIL00C: thanh toán hóa đơn

- What does the bill payment screen do when the user answers N to the confirmation?
- How does COBIL00C update the account balance after the payment is written?
- How is the transaction ID of a bill payment generated?
- What happens when COBIL00C is started without a COMMAREA?

### CBTRN02C: ghi sổ giao dịch hằng ngày

- How does CBTRN02C update the cycle credit and cycle debit when it posts a transaction?
- Which file does CBTRN02C read the daily transactions from?
- Does CBTRN02C check the credit limit before or after the expiration date?

### CBACT04C: tính lãi hằng tháng

- How is the transaction ID of an interest charge built in CBACT04C?
- For which transaction categories does CBACT04C skip the interest calculation?
- How does CBACT04C know that it has moved on to a new account?

### COTRN02C: thêm giao dịch

- What does PF5 do on the add transaction screen?
- Which merchant fields are mandatory when adding a transaction?
- What happens when the user types a card number instead of an account ID?
- What does COTRN02C do when the new transaction ID already exists?
