# SCM · Giao hàng SPX 2.1.0

Nhân viên soạn kiện và đặt một chuyến SPX Chuẩn trên [trang Giao hàng SCM](https://scmhobbystore.com/dau-gia?doi-tac=1&giao-hang=1). SCM dùng tài khoản SPX đã kết nối trực tiếp với Sapo. Cần quyền giao hàng trên SCM và quyền đóng gói, giao hàng tại chi nhánh Sapo của shop.

## Cài đặt một lần trên máy nhân viên

1. Giải nén SCM-SPX.zip vào một thư mục cố định. Giữ cả 7 tệp cạnh nhau, gồm manifest.json, bridge.js, worker.js, sapo.js, discount.js, assistant.js và README.md.
2. Trên Chrome, mở `chrome://extensions`. Trên Edge, mở `edge://extensions`. Bật **Chế độ dành cho nhà phát triển**, bấm **Tải tiện ích đã giải nén** và chọn thư mục chứa manifest.json. Khi nâng cấp, thay các tệp trong thư mục cũ rồi bấm **Tải lại** trên thẻ tiện ích.
3. Đăng nhập SCM và Sapo của cửa hàng trong cùng hồ sơ trình duyệt. Tải lại trang Giao hàng SCM. Khi mở một kiện đủ điều kiện, kiểm tra nhãn **Trợ lý SPX 2.1**.

## Tạo một vận đơn cho cả kiện

1. Chọn các đơn đã thanh toán, cùng người nhận và sẵn sàng tại kho. Bấm **Giao hàng**. Kiểm đếm cả hàng giao ngay và Keep Stack. Đơn chính trên Sapo cung cấp địa chỉ nhận. Nếu chỉ gửi Keep Stack, đối chiếu địa chỉ và xác nhận khách đồng ý nhận hàng.
2. Cân cả bì bằng gam. Nếu cần, điền đủ dài, rộng, cao từ 1 đến 60 cm mỗi chiều. Để trống cả ba ô để dùng kích thước trên Sapo. Kiểm tra người nhận, địa chỉ và thu hộ 0đ. Shop trả cước SPX.
3. Bấm **Xem cước và tự áp mã tốt nhất**. Tiếp tục làm việc trên SCM và giữ nguyên tab Sapo mà tiện ích mở ở nền. Tiện ích so sánh các mã SPX hiển thị trên Sapo cho phương thức lấy hàng tại shop. SCM hiển thị cước sau khi Sapo xác nhận mã tốt nhất. Cước của các mã khác là ước tính. Nếu mức giảm bằng nhau, tiện ích ưu tiên mã xuất hiện trước.
4. Đối chiếu giá trị khai báo, nơi lấy hàng, lịch lấy, cước cuối và số đơn cần đồng bộ. Bấm **Xác nhận tạo vận đơn** một lần và kiểm tra nội dung hộp xác nhận. Sapo có thể gửi email cho khách và cập nhật trạng thái giao hàng của các đơn kèm theo khi ghi mã.
5. Chờ SCM hiện mã và tình trạng đồng bộ từng đơn. Bấm **In phiếu giao hàng** rồi đối chiếu mã trên nhãn trong cửa sổ in. Chỉ bấm **Xác nhận đã gửi** sau khi bàn giao đủ hàng cho hãng.

## Kiện chỉ có quà Lì xì đã trả phí giao hàng

Nhập cân nặng thực tế. Nếu địa chỉ thiếu tỉnh hoặc thành phố, xác minh với khách và điền phần còn thiếu. Khi đã kiểm tra thông tin, tích ô xác nhận rồi bấm **Xem cước và tự áp mã tốt nhất**. Lần đầu, SCM tạo một đơn quà 0đ để Sapo báo cước SPX. Đơn này không trừ tồn kho bán lẻ. Phiếu phí giao hàng được giữ nguyên.

Khi lấy lại cước, mở lại đúng kiện để dùng cùng đơn quà. Nếu Sapo chưa nhận đúng địa chỉ, sửa trên đơn quà rồi bấm **Lấy mã vận đơn từ Sapo** để kiểm tra lại. Chỉ bấm **Xác nhận tạo vận đơn** sau khi kiểm tra cước cuối. Chờ mã SPX, in phiếu và xác nhận bàn giao khi đã gửi kiện.

## Nếu phát sinh lỗi

- Nếu thiếu địa chỉ, cần đổi người nhận hoặc lịch lấy hàng, sửa tại Sapo rồi lấy lại cước trên SCM. Đổi cân nặng hoặc kích thước cũng cần báo giá mới.
- Nếu điều kiện voucher không rõ hoặc Sapo chưa xác nhận đúng cước, tiện ích dừng trước khi gửi.
- Nếu mất kết nối sau khi xác nhận, bấm **Lấy mã vận đơn từ Sapo** trên đúng kiện. Kiểm tra cả Sapo và SPX. Đừng tạo chuyến khác. Chỉ chủ shop có thể cho phép thử lại sau ít nhất 15 phút và sau khi đã xác minh chưa có vận đơn.
- Nếu đã nhận mã nhưng còn đơn chưa đồng bộ, kiểm tra cảnh báo từng đơn rồi bấm **Đồng bộ lại mã với Sapo**. Hệ thống dùng mã hiện có.
- Tiện ích chỉ hoạt động trên trang giao hàng SCM và các tab đơn hàng, vận đơn của cửa hàng. Mỗi thao tác dùng quyền ngắn hạn do SCM cấp. Tiện ích không lấy mật khẩu, cookie hay khóa SPX. Chọn **Xóa** trong phần quản lý tiện ích để gỡ.
