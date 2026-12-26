# SCM · Giao hàng SPX 2.0.0

Dùng trên Chrome hoặc Edge máy tính. Nhân viên cần quyền Giao hàng trên SCM và quyền xử lý vận chuyển trong Sapo của cửa hàng. Tài khoản SPX của shop phải được kết nối trong Sapo.

## Cài đặt một lần

1. Giải nén gói vào một thư mục cố định. Giữ nguyên 7 tệp, gồm manifest.json, bridge.js, worker.js, sapo.js, discount.js, assistant.js và README.md.
2. Mở chrome://extensions hoặc edge://extensions, bật Chế độ dành cho nhà phát triển và chọn Tải tiện ích đã giải nén. Chọn thư mục chứa manifest.json. Nếu nâng cấp, thay toàn bộ tệp, bấm Tải lại và kiểm tra quyền mới của bản 2.0.
3. Đăng nhập SCM và Sapo của SCM trong cùng hồ sơ trình duyệt. Tải lại trang Giao hàng tại https://scmhobbystore.com/dau-gia?doi-tac=1&giao-hang=1.

## Một kiện cho nhiều đơn

1. Mở khách hàng, chọn toàn bộ đơn đủ điều kiện rồi bấm **Giao hàng**. Khi có đơn giao ngay, SCM gộp cả Keep Stack đã thanh toán, sẵn tại kho của cùng người mua. Kiểm đếm từng món theo phiếu soạn. Địa chỉ gửi lấy từ đơn giao ngay. Nếu sai hoặc thiếu, sửa trên Sapo trước khi làm tiếp.
2. Nhập cân nặng cả bì bằng gam. Kiểm tra tên, địa chỉ, điện thoại và COD 0đ. Phí khách đã trả được hiển thị riêng với cước SPX trừ của shop. Không thu phí lần hai.
3. Chọn **Xem cước và mã giảm giá SPX**. Giữ tab Sapo do tiện ích mở. Kiểm tra mã, cước cuối, kích thước, kho, bảo hiểm và lịch lấy hàng. Bản này hỗ trợ dịch vụ SPX Chuẩn kết nối trực tiếp trong Sapo, Shop trả phí. Kích thước và lịch lấy theo phiếu Sapo. Nếu cần thay đổi, thao tác trên Sapo và kiểm tra lại cước trước khi gửi.
4. Khi đã kiểm tra đúng kiện, bấm **Tạo vận đơn** và xác nhận số tiền. Chỉ xác nhận một lần. Sapo có thể gửi email vận chuyển cho khách. Chờ SCM cập nhật mã rồi chọn **In phiếu giao hàng**. Đối chiếu mã trên nhãn trước khi in. Phiếu soạn nội bộ dùng để kiểm hàng.
5. Chỉ bấm **Xác nhận đã gửi** khi đã bàn giao đủ hàng cho hãng. Trong danh sách đã gửi, nhấp mã SPX để xem hành trình.

## Nếu thiếu thông tin

- Khi chưa có đơn giao ngay, có thể soạn Keep Stack trước. Đối chiếu địa chỉ và yêu cầu gửi với khách trước khi tạo vận đơn trên Sapo. Không tự tạo phiếu thu tiền.
- Khi Sapo thiếu địa chỉ, voucher không rõ điều kiện hoặc cước thay đổi, kiểm tra trực tiếp trên Sapo. Nếu đã có vận đơn, dùng **Lấy mã vận đơn từ Sapo** trên đúng kiện.
- Khi mất kết nối sau khi gửi, kiểm tra cả Sapo và SPX. Không bấm tạo lại. Nếu xác minh chưa có vận đơn sau tối thiểu 15 phút, chủ shop mới mở lại được thao tác.
- Tiện ích chỉ dùng trong trang SCM và các tab đơn hàng hoặc phiếu giao hàng của shop. Mỗi thao tác dùng quyền ngắn hạn do SCM kiểm tra. Tiện ích không lấy mật khẩu, cookie hoặc khóa SPX. Để gỡ, chọn Xóa trên trang quản lý tiện ích.
