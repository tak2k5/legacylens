# Một lỗi gặp khi gán nhãn: tài khoản cuối không được cộng lãi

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
