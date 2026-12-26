# Trợ lý chuẩn bị giao hàng SCM

Tiện ích tùy chọn cho nhân viên kho dùng Chrome hoặc Edge trên máy tính. Nhân viên cần đăng nhập đúng tài khoản có quyền giao hàng trên Sapo của SCM. Tiện ích không cấp thêm quyền.

## Cài một lần

1. Giải nén gói do SCM cung cấp vào một thư mục cố định. Kiểm tra có `manifest.json`, `discount.js` và `assistant.js`.
2. Mở `chrome://extensions` hoặc `edge://extensions`, bật Chế độ dành cho nhà phát triển, chọn **Tải tiện ích đã giải nén** và chọn thư mục chứa `manifest.json`.
3. Mở lại liên kết SPX từ màn hình giao hàng SCM. Tiện ích chỉ hoạt động với trang đơn có mã số trên `scmgroup.mysapo.net` kết thúc bằng `#scm-ship-spx`. Nếu vừa đăng nhập, hãy mở lại liên kết từ SCM.
4. Để gỡ, vào trang quản lý tiện ích và chọn **Xóa**. Không cài tiện ích nếu chính sách thiết bị không cho phép.

## Mỗi kiện một vận đơn

1. Đối chiếu từng món trên phiếu SCM. Đơn giao ngay tự gộp các món Keep Stack đủ điều kiện của cùng tài khoản. Kiểm tra tên, số điện thoại, địa chỉ chi tiết và đảm bảo chưa có vận đơn cho kiện này. Không tự thêm hàng ngoài phiếu.
2. Cân cả kiện sau khi đóng gói, nhập số **gam** thực tế, xác nhận đã thanh toán đủ và đã kiểm tra người nhận rồi bấm **Chuẩn bị phiếu và tìm mã**. Khi nhận diện đúng bản nháp, tiện ích điền 0đ khi ô COD trống và cho phép nhập, dừng nếu COD khác 0đ hoặc chưa xác định, điền cân nặng, tìm SPX Express thuộc Sapo Express và so sánh mã trên phiếu. Nếu ô nhập hoặc mã không rõ, kiểm tra và chọn trực tiếp trên Sapo.
3. Kiểm tra lại khối lượng, kích thước, kho lấy hàng, địa chỉ, dịch vụ, quyền kiểm hàng, người trả phí, **COD 0đ**, mã đã áp dụng và cước cuối cùng do Sapo báo. Nhân viên tự xác nhận gửi một lần trên Sapo. Nếu mất kết nối, kiểm tra mã vận đơn trước khi thử lại.
4. Quay về SCM và bấm **Lấy mã vận đơn từ Sapo**. Đối chiếu mã với kiện và chỉ xác nhận đã gửi khi bàn giao cho hãng.

## Phạm vi và giới hạn

Tiện ích chỉ so sánh các mã có trạng thái khả dụng rõ ràng trên giao diện hỗ trợ. Mã giảm theo phần trăm cần cước gốc hiển thị rõ và mức trần xác định được nếu có. Nếu đã chọn mã, danh sách chưa đầy đủ hoặc chưa thể so sánh, nhân viên tự kiểm tra. Giá cước và mã có hiệu lực do Sapo xác nhận.

Đã kiểm tra trên giao diện mô phỏng, chưa kiểm chứng danh sách mã thực tế của cửa hàng. Giao diện Sapo thay đổi có thể khiến tiện ích dừng và yêu cầu kiểm tra tay. Tiện ích không lưu thông tin khách, không lấy mật khẩu, không gọi API và không có tác vụ nền. Các thay đổi trên bản nháp có thể khiến chính trang Sapo cập nhật báo giá. Tiện ích không bấm nút xác nhận tạo vận đơn.
