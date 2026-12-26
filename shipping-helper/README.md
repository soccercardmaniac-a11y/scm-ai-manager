# Trợ lý SPX cho kho SCM · 1.1.0

Dùng Chrome hoặc Edge trên máy tính và tài khoản có quyền giao hàng tại Sapo của SCM. Tiện ích chỉ hỗ trợ điền bản nháp. Nhân viên tự xác nhận gửi.

## Cài hoặc cập nhật

1. Giải nén gói SCM vào thư mục cố định. Gói gồm `manifest.json`, `discount.js`, `assistant.js` và `README.md`.
2. Mở `chrome://extensions` hoặc `edge://extensions`, bật chế độ nhà phát triển và chọn **Tải tiện ích đã giải nén**. Nếu nâng cấp, thay các tệp trong thư mục đã cài, bấm **Tải lại** trên thẻ tiện ích rồi mở lại đơn từ SCM.
3. Mở đơn qua liên kết của SCM. Sau khi đăng nhập Sapo, nếu cần, mở lại liên kết. Để gỡ, bấm **Xóa** trên trang tiện ích.

## Mỗi kiện một vận đơn

1. Kiểm tra toàn bộ món trên phiếu, gồm cả Keep Stack đã gộp. Đối chiếu người nhận, điện thoại, địa chỉ, thanh toán và kiểm tra kiện chưa có vận đơn.
2. Chọn đúng **Kênh vận chuyển**. Liên kết kết thúc bằng `#scm-ship-spx` chọn sẵn SPX qua Sapo Express. Đuôi `#scm-ship-spx-direct` chọn sẵn SPX trực tiếp. Đổi kênh cần xác nhận lại thông tin. Nếu Sapo chỉ ghi “SPX Express”, có nhiều tài khoản trùng tên hoặc kênh đã chọn khác với yêu cầu, hãy kiểm tra trực tiếp trên Sapo.
3. Nhập số **gam** cả bì và tích xác nhận, sau đó bấm **Chuẩn bị phiếu và tìm mã**. Tiện ích chỉ điền 0đ khi ô COD trống và cho sửa. Nếu không xác nhận được COD 0đ, tiện ích dừng.
4. Đối chiếu cân nặng, kích thước, kho, dịch vụ, kiểm hàng, người trả phí, COD 0đ, mã đã áp dụng và cước cuối cùng trên Sapo. Nhân viên tự xác nhận gửi một lần. Nếu mất kết nối, kiểm tra vận đơn trước khi thử lại.
5. Về SCM, bấm **Lấy mã vận đơn từ Sapo**. Đối chiếu mã và chỉ xác nhận đã gửi khi thực sự bàn giao cho hãng.

## Mã giảm giá

Tiện ích so sánh số tiền tiết kiệm của các mã khả dụng hiện rõ trên Sapo. Mã phần trăm cần cước gốc và mức trần rõ ràng nếu có. Cước dự kiến sau giảm chỉ hiện khi xác định được cước gốc. Khi đã có mã, thiếu dữ liệu hoặc bảng giá thay đổi, kiểm tra tay. Sapo xác nhận phí cuối cùng.

Tiện ích chỉ hoạt động trên trang đơn tương ứng của `scmgroup.mysapo.net`. Không lưu dữ liệu, đọc khóa, gọi API hoặc tự xác nhận vận chuyển. Thay đổi bản nháp có thể khiến Sapo tính lại phí. Đã kiểm tra bằng giao diện mô phỏng. Nếu Sapo đổi giao diện hoặc thiếu nhãn nhận diện, hãy kiểm tra trực tiếp.
