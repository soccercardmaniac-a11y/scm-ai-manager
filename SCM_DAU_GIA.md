# Đấu giá không cọc trên SCM Hobby Store

## Đăng một món bán thật

1. Mở [Quản lý đấu giá](https://scmhobbystore.com/dau-gia?quan-tri=1) bằng tài khoản chủ cửa hàng. Chọn **Tạo phiên**. Chọn loại sản phẩm (Box, Pack, Thẻ lẻ, Phụ kiện, Khác) hoặc để tự nhận diện theo tên. Nhập tên, tình trạng, giá khởi điểm theo đồng, giờ mở và giờ chốt theo giờ Việt Nam. Chọn tối đa 4 ảnh, đặt ảnh bìa ở đầu.
2. Chọn **Lưu nháp** và xem lại. **Đăng giới thiệu** chỉ để khách xem. Nếu giờ bắt đầu còn ở tương lai, chọn **Lên lịch đấu giá**. Nếu giờ bắt đầu đã đến hoặc để trống và giờ chốt vẫn ở tương lai, chọn **Mở ngay**. Kiểm tra giá khởi điểm và giờ chốt trước khi xác nhận mở bán thật. Khi mở ngay, hệ thống ghi nhận thời điểm xác nhận làm giờ bắt đầu và giữ nguyên giờ chốt. Sau khi xác nhận, thông tin được khóa. Dành riêng một món cho mỗi phiên vì lịch đấu giá không tự trừ tồn kho bán lẻ.
3. Theo dõi người dẫn đầu và lịch sử giá công khai. Chủ cửa hàng không được tham gia.
4. Để chốt sớm, mở chi tiết phiên đang đấu và chọn **Kết thúc ngay**. Kiểm tra giá và số lượt trước khi xác nhận. Nếu có lượt trả giá mới trong lúc xác nhận, hãy kiểm tra lại thông tin được cập nhật. Phiên có người trả giá sẽ chốt theo giá công khai, đưa hàng vào giỏ người thắng và tính 12 giờ từ thời điểm chốt thực tế. Phiên chưa có ai trả giá sẽ kết thúc với trạng thái không có người thắng. Cả hai trường hợp đều không thể mở lại.
5. **Hủy phiên** sẽ dừng đấu và không công nhận người thắng. Chỉ dùng khi muốn hủy kết quả.

## Xem và tìm phiên

[Trang đấu giá](https://scmhobbystore.com/dau-gia) mặc định hiển thị dạng **Lưới**. Chọn **Danh sách** để xem từng phiên theo hàng ngang. Khi tải lại trang, trình duyệt giữ bố cục đã chọn theo đường dẫn. Khách có thể tìm tên có dấu hoặc không dấu, kết hợp loại sản phẩm và khoảng giá. Khoảng giá tính theo giá công khai hiện tại, gồm cả hai mốc. Khi chưa có lượt đặt, hệ thống dùng giá khởi điểm. Chọn **Kết thúc sớm nhất** để theo dõi phiên sắp chốt. Mở **Xem nhanh** trong mỗi ô để xem mô tả, bước giá và thời điểm chốt.

## Thông tin liên hệ trước khi đấu giá

Khách đăng nhập bằng bất kỳ phương thức nào đều cần có email và số di động Việt Nam đúng định dạng. Có thể [bổ sung tại đây](https://scmhobbystore.com/dau-gia?xac-minh=1). SCM dùng thông tin có sẵn, chỉ hỏi phần còn thiếu và lưu thông tin bổ sung theo mã khách trong hệ thống đấu giá. Thông tin đăng nhập và giao hàng bên Sapo được giữ nguyên.

Hiện khách không cần mã SMS hay mã cấp thủ công. Số tự khai chưa được xác thực và không dùng làm bằng chứng sở hữu số. Muốn yêu cầu xác minh lại khi đã chuẩn bị dịch vụ, đặt `SCM_BID_PHONE_VERIFY=1`. Việc thêm khóa SMS riêng lẻ không tự đổi điều kiện trả giá.

## Email khi bị vượt giá

Khi một người khác giành vị trí dẫn đầu, SCM báo cho người vừa bị vượt. Quy tắc này áp dụng cho cả lượt đơn và hàng loạt. Tự nâng Max Bid, lần đầu đặt thấp hơn người dẫn hoặc vẫn dẫn nhờ giá tự động đều không phát thư. Thư dùng ngôn ngữ đã lưu khi đặt giá và chỉ hiển thị thông tin công khai. Nút Đặt giá lại mở phiên để khách xác nhận.

Trong Render, mở dịch vụ SCM AI Manager → Environment. Cấu hình một trong hai cách sau và triển khai lại. Giữ thông tin bí mật trong Render.

- Resend — xác minh tên miền scmhobbystore.com rồi đặt `SCM_OUTBID_RESEND_KEY` bằng khóa chỉ có quyền gửi của tên miền này. Địa chỉ gửi là dau-gia@scmhobbystore.com.
- Gmail — đặt `SCM_OUTBID_GMAIL_USER` bằng địa chỉ Gmail của cửa hàng và `SCM_OUTBID_GMAIL_APP_PASSWORD` bằng mật khẩu ứng dụng riêng cho SCM.

Sau khi kết nối Resend, máy chủ kiểm tra từng khóa mới bằng một thư mẫu không chứa thông tin khách, gửi tới địa chỉ mô phỏng `delivered@resend.dev`. Thư này tính vào hạn mức. Trạng thái `outbid_sender=accepted` cho biết Resend đã chấp nhận yêu cầu. Máy chủ mới bắt đầu gửi thư cho khách sau bước này. Trạng thái này không chứng minh thư đã vào hộp thư đến.

SCM dùng email chính của đúng tài khoản Sapo. Nếu Sapo cung cấp cờ xác minh, chỉ dùng địa chỉ có cờ xác minh thành công. Địa chỉ tự khai bổ sung trên trang đấu giá không được dùng để gửi email. Khi thiếu cấu hình hoặc có cả hai loại khóa, hệ thống ngừng tạo thông báo. Có thể tắt gửi bằng cách gỡ khóa và triển khai lại.

Khách đăng nhập tại `/dau-gia?thong-bao=1` để bật hoặc tắt email cho tài khoản của mình. Mặc định bật khi có dịch vụ gửi. Hệ thống bỏ qua email đang chờ nếu khách đã tắt, giành lại vị trí dẫn đầu, phiên đã đóng hoặc sự kiện quá 5 phút. Mỗi sự kiện thử tối đa 4 lần khi lỗi tạm thời. Nhật ký hàng chờ được dọn sau 7 ngày, không lưu địa chỉ hoặc nội dung thư trong hàng chờ.

## Cấu hình OTP khi kích hoạt lại

Tạo [dự án eOTP](https://eotp.com.vn/app/register) cho website `scmhobbystore.com`. Chọn tích hợp API, SMS, 6 chữ số và 300 giây. Cần dự án đã duyệt, tắt chế độ thử và đủ số dư trước khi dùng. Xem [hướng dẫn eOTP](https://eotp.com.vn/docs/).

Trong [Environment của máy chủ SCM](https://dashboard.render.com/web/srv-dchkec2jnfac73b6uoqg/env), thêm các biến dưới đây. Chỉ nhập khóa vào trang Render của cửa hàng. Giữ nguyên các biến Sapo và cấu hình ổ lưu trữ.

| Biến Render | Giá trị |
| --- | --- |
| `SCM_EOTP_API_KEY` | API key của dự án |
| `SCM_EOTP_SECRET_KEY` | Secret key của dự án |
| `SCM_EOTP_DAILY_LIMIT` | Số yêu cầu gửi tối đa trong 24 giờ liên tục, ví dụ `10` để bắt đầu |
| `SCM_EOTP_ENABLED` | Chỉ nhập `1` khi cửa hàng đã sẵn sàng cho phép gửi SMS tính phí |

Lưu và triển khai. Kiểm tra trạng thái tại [Xác thực SĐT](https://scmhobbystore.com/dau-gia?quan-tri=1&muc=xac-minh). Mỗi yêu cầu gửi được tính vào hạn mức của SCM, kể cả khi chưa thấy phản hồi. Mỗi số và mỗi tài khoản có thời gian chờ 60 giây và tối đa 6 lần yêu cầu trong 24 giờ. Tin nhắn do eOTP tính phí theo chính sách của dự án.

Khi đã kích hoạt, [biểu mẫu đăng ký](https://scmhobbystore.com/account/register) yêu cầu mã OTP trước khi gửi thông tin tài khoản cho Sapo. Mật khẩu chỉ gửi đến Sapo. Nếu đổi email hoặc số điện thoại, khách phải xác minh lại. Khách có 15 phút để đăng ký sau khi xác minh. Khi khách đăng nhập vào mục đấu giá, SCM đối chiếu email, số điện thoại và thời gian tạo tài khoản với Sapo. Nếu quá 30 ngày mới vào mục đấu giá, hồ sơ thiếu dữ liệu hoặc tài khoản được tạo qua kênh khác, khách cần xác minh lại trước khi trả giá.

Trước khi bật SMS, chỉ lưu cặp khóa trên Render và kiểm tra `sms_sandbox=sandbox_verified`. Đây là thử gửi và kiểm tra mã miễn phí trên môi trường thử của eOTP. Khi có số dư và hạn mức, bật gửi và đặt `SCM_BID_PHONE_VERIFY=1` để kiểm tra người đặt giá. Giữ người thắng được thanh toán các phiên đã chốt.

Trước lần kích hoạt đầu, máy chủ sao lưu biểu mẫu gốc trên ổ lưu trữ riêng. Muốn khôi phục, đặt `SCM_EOTP_ENABLED=0` và `SCM_BID_PHONE_VERIFY=0` rồi triển khai lại. Chỉ khôi phục nếu cả bản sao lưu, giao diện đang dùng và biểu mẫu có OTP đều khớp. Hệ thống dừng nếu cửa hàng đã sửa biểu mẫu sau khi bật OTP.

Quy tắc chặn đăng ký áp dụng cho biểu mẫu của giao diện Sapo này. SCM không thay đổi cơ chế tạo tài khoản nội bộ của Sapo. Khi bật yêu cầu xác minh đấu giá, máy chủ sẽ kiểm tra số đã xác thực khi nhận giá, kể cả với tài khoản tạo từ nơi khác.

## Trả giá và chốt

Khách dùng tài khoản mua hàng Sapo tại [Đấu giá](https://scmhobbystore.com/dau-gia). Không nạp ví, đặt cọc hoặc trừ tiền tự động. Mức tối đa chỉ hiển thị cho chính người đặt. Cùng mức tối đa thì ưu tiên người gửi thành công trước.

Khi chỉ có một người tham gia, giá chốt bằng giá khởi điểm. Với phiên khởi điểm 0đ, giá chốt khi có một người trả giá là 1.000đ, bằng bước giá đầu tiên. Khi có cạnh tranh, hệ thống tính giá theo mức tối đa cao thứ hai của một người khác cộng một bước, giới hạn ở mức tối đa của người thắng. Người đang dẫn đầu có thể tăng trần riêng mà không đẩy giá công khai. Xem **Bảng bước giá** trên website để tra các mức bằng đồng Việt Nam. Máy chủ quyết định thời điểm nhận giá. Đóng phiên đúng giờ, không tự gia hạn.

## Thanh toán và giữ hàng

- Khi chốt, món thắng tự vào [Giỏ thắng đấu giá](https://scmhobbystore.com/cart#scm-wins) của tài khoản thắng. Khách có **12 giờ từ lúc thắng** để thanh toán, tính từ giờ chốt thực tế, kể cả khi ngoại tuyến. Phiên đã chốt theo hạn 24 giờ trước đây vẫn giữ nguyên hạn đã cấp. Xem hạn chính xác của từng món trong giỏ. Quá hạn, dừng nhận thanh toán. Chủ cửa hàng kiểm tra đơn phát sinh và trạng thái đối soát trước khi đăng lại.
- Khách chọn **Thanh toán gộp** cho 2–20 món thắng đủ điều kiện từ SCM và các đối tác. Mỗi đơn có một QR của SCM, một mức phí giao hàng và hạn sớm nhất trong các món đã chọn. Món đã có đơn chờ thanh toán không được cộng lại vào QR mới. Khách có thể thanh toán từng món hoặc ghép hàng mua ngay theo hướng dẫn trong giỏ. Không áp mã ưu đãi lên giá thắng.
- Giỏ thắng là dữ liệu riêng của tài khoản trên máy chủ. Sapo chỉ nhận mặt hàng thanh toán khi người thắng bấm nút. Mỗi phiên có một mã SCM-WIN riêng, tồn tối đa một. Mã này có thể hiển thị tạm trong danh mục khi khách mở thanh toán. Máy chủ thu hồi sau khi phát hiện đơn hoặc sau 15 phút, tối đa đến hạn mua. Khách có thể quay lại giỏ trước hạn thanh toán của từng món. Không tự sửa giá, tồn kho hay trạng thái hiển thị của mã này.
- Tại [Thanh toán](https://scmhobbystore.com/dau-gia?quan-tri=1&muc=thanh-toan), chọn **Duyệt đơn** hoặc **Hủy đơn** trên dòng **Cần đối soát**. Kiểm tra người thắng, mã đơn, tổng tiền và danh sách món trước khi xác nhận. Với đơn gộp, quyết định áp dụng cho cả đơn.
- **Duyệt đơn** ghi nhận giao dịch QR hợp lệ kể cả khi khách trả muộn. Nếu Sapo còn báo chờ nhưng sao kê đã báo có, chủ shop có thể duyệt thủ công cho đơn chỉ gồm hàng đấu giá đã hết hạn thanh toán chung. Đối chiếu đúng khách, tổng tiền gồm cả phí giao hàng và mã đơn. Nhập mã giao dịch ngân hàng, tích xác nhận đã nhận đủ tiền rồi bấm **Xác nhận duyệt đơn**. Không nhập mật khẩu, OTP hoặc số tài khoản. Không yêu cầu khách chuyển lại.
- Khi duyệt thủ công, SCM đánh dấu đã trả tiền, lưu dấu kiểm tra mã trùng và chỉ hiển thị bốn ký tự cuối cho chủ shop. Thao tác này không ghi thu trên Sapo. SCM tự đối chiếu lại với Sapo. **Chờ Sapo** cho biết chưa có xác nhận. **Đã khớp Sapo** cho biết giao dịch và đơn đã khớp. Với **Cần đối chiếu Sapo**, kiểm tra lại sao kê và thông tin đơn trước khi giao. Chưa mở đối soát cho đối tác nếu khoản thu chưa khớp.
- Tại [Keep Stack](https://scmhobbystore.com/dau-gia?quan-tri=1&muc=keep-stack), giữ riêng hàng đã trả tiền theo khách. Không tính phí lưu giữ và không tự hết hạn. Sau khi giao thực tế chọn **Xác nhận đã giao**. Đơn giao hàng bình thường xử lý qua Sapo.

## Khi người thắng không thanh toán

1. Nếu đơn vẫn **Cần đối soát**, kiểm tra cả Sapo và tài khoản nhận tiền. Sau khi hết hạn, chỉ chọn **Hủy đơn** khi chắc chắn khách chưa trả tiền. SCM gửi yêu cầu hủy đơn đấu giá chưa thanh toán đến Sapo và kiểm tra kết quả. Các món còn hạn được phép thanh toán lại. Nếu đơn có cả hàng mua ngay hoặc khoản thu chưa rõ, cần xử lý tại Sapo trước.
2. Với phiên quá hạn đã xác định chưa thanh toán, **Cấm người chơi** và **Đăng lại** là hai lựa chọn độc lập, có thể thực hiện theo bất kỳ thứ tự nào. Thao tác hủy hoặc đăng lại không tự cấm khách. **Cấm người chơi** khóa vĩnh viễn quyền đặt giá và nâng giá của khách đã chấp nhận quy định. Khách vẫn có thể thanh toán các món khác và nhận hàng Keep Stack. Lượt thắng trước quy định này không bị khóa hồi tố.
3. Bấm **Đăng lại** rồi **Tạo bản nháp**. Mỗi phiên gốc tạo tối đa một bản nháp mới, giữ tên, ảnh, mô tả, loại và giá khởi điểm. Nhập thời gian mới, lưu rồi chọn **Mở ngay** hoặc **Lên lịch đấu giá**. Phiên cũ giữ nguyên lịch sử. Nếu phát hiện giao dịch hợp lệ đến muộn hoặc mâu thuẫn với kết luận cũ, hệ thống dừng áp dụng lệnh khóa tương ứng và chặn bán lại để đối soát.

## Chuyển đổi

Giữ nguyên dữ liệu giao dịch cũ. Phiên thử cọc trước đây chỉ để xem, không bán hàng và hoàn cọc về số dư cũ khi chốt. Khách còn số dư được yêu cầu rút. Chủ cửa hàng xử lý tại mục **Rút tiền cũ**. Hướng dẫn cũ bên dưới chỉ dùng để đối chiếu lịch sử hệ thống. Các thao tác thu cọc, nạp tiền và lập phiên bằng lệnh cũ đã được thay thế trên website.

Máy chủ hiện dùng SQLite trên ổ bền vững của Render. Giữ nguyên dữ liệu, khóa Sapo, quyền chủ cửa hàng và sao lưu khi nâng cấp. Không chuyển sang cấu hình PostgreSQL cũ vì chưa có lộ trình di chuyển dữ liệu phiên mới.

<details>
<summary>Tài liệu lưu trữ của các phiên bản dùng ví</summary>

# Vận hành đấu giá SCM

Khách vào [Đấu giá thẻ](https://scmhobbystore.com/dau-gia) bằng tài khoản cửa hàng. Mục tập trả giá dùng số liệu riêng. Không nhập số dư thử vào sổ thật.

## Quản lý trên website

Đăng nhập bằng tài khoản chủ cửa hàng rồi vào **Đấu giá thẻ → Quản lý đấu giá** hoặc [mở trang quản lý](https://scmhobbystore.com/dau-gia?quan-tri=1). Tài khoản này không thể tham gia trả giá.

1. Chọn **Tạo phiên**. Nhập tên thẻ, mô tả tình trạng, giá khởi điểm và bước giá theo đồng. Chọn tối đa 4 ảnh JPG, PNG hoặc WebP, mỗi ảnh tối đa 20 MB. Ảnh đầu tiên làm bìa. Giờ mở và giờ chốt theo giờ Việt Nam.
   - Trình duyệt tự thu gọn ảnh. Nếu một ảnh lỗi, các ảnh hợp lệ vẫn được giữ. Với ảnh HEIC, cần trình duyệt có thể mở định dạng này hoặc xuất ảnh sang JPEG.
   - Có thể bấm **Kiểm tra ảnh** để thử ghi và đọc lại ảnh mới trên máy chủ. Sau khi kiểm tra, bản thử được dọn đi. Thao tác này không tạo phiên. Bấm **Lưu nháp** để giữ ảnh.
2. Chọn **Lưu nháp** để xem lại. Giờ mở và giờ chốt có thể bổ sung sau. Khi đăng, thẻ xuất hiện trong mục Đấu giá, không tự tạo sản phẩm bán lẻ hoặc trừ tồn kho Sapo. Cất riêng thẻ để tránh bán trùng.
3. Chọn **Đăng giới thiệu** rồi xác nhận để khách xem. Thẻ tự ẩn khi đến giờ chốt nếu đã đặt giờ. Bản giới thiệu không tự chuyển thành phiên thu cọc. Dùng **Ẩn để chỉnh sửa** khi cần thay đổi. Tìm bản đã cất trong bộ lọc **Lưu trữ** để khôi phục.
4. **Mở nhận giá** chỉ hoạt động khi đủ điều kiện vận hành bên dưới, sản phẩm cọc hợp lệ, có ảnh, giờ mở ở tương lai, giờ chốt sau giờ mở và giá khởi điểm từ 1.000.000đ theo cấu hình hiện hành. Kiểm tra kỹ trước khi xác nhận vì nội dung và giá sẽ khóa. Chọn **Cập nhật** để xem giá mới, người tham gia và tình trạng cọc. Hủy phiên trả cọc đã ghi nhận về ví, giao dịch đang chờ cần đối soát riêng.
5. Trong **Thanh toán**, chọn phiên thắng để xem số còn phải thu. Chuẩn bị sản phẩm trên Sapo theo đúng giá và SKU hiển thị rồi gắn mã sản phẩm. Chỉ đối soát thành công mới ghi nhận thanh toán.
6. Trong **Rút tiền**, chọn mã khách để tra cứu liên hệ. Xác minh người nhận riêng, duyệt yêu cầu, tự chuyển khoản rồi ghi mã giao dịch sau khi thành công. Chỉ từ chối khi chưa chi tiền.

Máy chủ đối chiếu tài khoản Sapo đã xác thực với `SCM_AUCTION_OWNER_REF` trong Render ở từng yêu cầu quản trị. Mã đối chiếu không dùng để đăng nhập. Không ghi mã thật vào kho mã nguồn. Nếu đổi tài khoản chủ, gỡ quyền cũ và đối chiếu lại với chủ cửa hàng trước khi cấp quyền mới. Không cấp quyền qua tên hiển thị hoặc email tự nhập.

Mỗi lần làm mới, máy chủ phát hai số ngẫu nhiên để Sapo ký cùng mã khách đăng nhập. Thời hạn 90 giây tính từ lúc máy chủ phát yêu cầu. Trình duyệt tự lấy xác nhận mới khi cần, không dựa vào đồng hồ được lưu sẵn trong mẫu Sapo. Dịch vụ dùng một tiến trình để giữ các yêu cầu ngắn hạn này trong bộ nhớ.

Bản quản lý dùng ổ SQLite đang gắn trên SCM. Tệp JPEG ở `/var/data/scm-auction-media` nằm riêng với bản sao sổ. Sao lưu cả thư mục này khi sao lưu dữ liệu ra ổ khác. Đường dẫn ảnh chỉ mở công khai khi thẻ đang giới thiệu hoặc thuộc phiên đang mở, sắp mở hoặc đã có người thắng. Ẩn thẻ không thể thu hồi bản ảnh người xem đã tải trước đó.

## Ba trạng thái

- **Đăng ký** — Sapo ký xác nhận khách đã đăng nhập. Máy chủ kiểm tra chữ ký và hạn 90 giây. Khi khách chủ động kích hoạt, hệ thống ghi thời điểm đăng ký vào trường riêng của hồ sơ Sapo. Không có quyền xác nhận tiền từ trình duyệt.
- **Theo dõi số dư** — Khi sổ giao dịch đã được nối, khách đã đăng ký có số dư ban đầu 0đ. Một tài khoản Sapo có một dòng số dư. Tiền khả dụng, tiền đang cọc và khoản chờ rút được tách riêng.
- **Nhận cọc** — Chỉ mở sau khi kiểm tra lưu trữ, quy trình đối soát, thể lệ phiên và sản phẩm cọc. Nếu chưa có phiên, không có giao dịch.

## Lưu trữ và vận hành

Dùng máy chủ hoạt động liên tục, đồng hồ chuẩn và nguồn lưu trữ có sao lưu. Có hai lựa chọn trong mã nguồn.

- **PostgreSQL** — Cài thêm `pip install -r requirements-auction.txt` trong quá trình build. Đặt `SCM_AUCTION_DSN` trỏ đến cơ sở dữ liệu riêng của SCM trong phần biến bí mật của máy chủ. Tài khoản kết nối cần quyền trên lược đồ dành cho dịch vụ. Dùng đường truyền nội bộ bảo mật hoặc TLS theo yêu cầu nhà cung cấp.
- **SQLite** — Dùng một máy chủ có ổ bền vững gắn thực sự tại `/var/data`, đặt `SCM_AUCTION_DISK=/var/data`. Ứng dụng chỉ tạo tệp trên điểm gắn đã xác nhận. Giữ bản sao lưu nhất quán của SQLite.

Không đưa biến bí mật hoặc dữ liệu khách lên Git. Không xóa hoặc thay DSN khi đã có giao dịch. Chạy `python scm_ops.py check` trên máy chủ để kiểm tra cân đối. Kiểm tra lại dữ liệu sau khi triển khai lại và thử phục hồi bản sao lưu trước khi mở thu tiền. Nếu có lỗi, tạm dừng nhận mới và giữ các đơn đang chờ để đối chiếu. Tắt nhận cọc bằng cách bỏ `SCM_AUCTION_ENABLE`. Giữ máy chủ và công việc đối soát hoạt động.

### Cấu hình Render

Nhánh `scm-auction-storage` có các cấu hình cho cùng một máy chủ. Tắt đồng bộ tự động cấu hình hạ tầng. Máy chủ vẫn nhận mã ứng dụng từ nhánh `main`. Giữ nguyên các khóa Sapo đã có trong Render.

**SCM dùng ổ bền vững và SQLite.** Tệp `render-auction-host.yaml` chỉ dùng để nâng gói máy chủ trước khi có ổ. Sau đó áp dụng `render-auction-disk.yaml` để gắn ổ 1 GB. Luôn giữ ổ và `SCM_AUCTION_DISK=/var/data` khi thay đổi cấu hình. Không chuyển về tệp máy chủ trống sau khi đã gắn ổ. Hạn chế cập nhật mã khi phiên đang chạy vì máy chủ dùng ổ riêng sẽ dừng ngắn lúc triển khai.

Ứng dụng kiểm tra điểm gắn, bảng dữ liệu và số dư trước khi phục vụ ví. Mỗi lần khởi động, máy chủ chạy luồng thử trong bộ nhớ riêng, tạo bản sao SQLite bằng API sao lưu, khôi phục thử sang tệp tạm rồi đối chiếu. Kiểm tra các mục `ledger=attached`, `storage=disk`, `sqlite_test=isolated_passed`, `restore_test=passed`, `backup=verified`, `audit=balanced` và `scheduler=ready`. Khi triển khai lại, `volume=reopened` cho biết máy chủ đọc lại được cơ sở dữ liệu cũ.

Bản sao được tạo mỗi 5 phút trong `/var/data/scm-ledger-backups`, giữ 3 bản gần nhất và tối đa 3 bản của ngày trước. Nếu sao lưu lỗi, dừng nhận cọc và kiểm tra dung lượng. Khi sổ đã tồn tại mà tệp gốc biến mất, hệ thống dừng kết nối ví. Không tự khởi tạo sổ rỗng thay thế.

Các bản sao này cùng ổ với dữ liệu gốc. Trước khi vận hành tiền thật, sao lưu định kỳ sang nơi lưu trữ tách biệt có mã hóa và kiểm soát truy cập. Nếu cần phục hồi, ngừng nhận giao dịch, lưu riêng bản hiện có, kiểm tra bản sao rồi đối chiếu mã thanh toán Sapo, tiền cọc, đơn thắng và tiền đã chi kể từ lúc sao lưu. Tránh phục hồi trực tiếp ảnh chụp toàn ổ cho dữ liệu đang mở. Giữ bí mật tệp sao lưu và mọi thông tin khách hàng.

**Phương án PostgreSQL nếu cần chuyển đổi sau này.** Chỉ thay cấu hình sau khi sao lưu, di chuyển dữ liệu và đối chiếu đầy đủ. Render có thể gắn chuỗi kết nối nội bộ vào `SCM_AUCTION_DSN` và chặn kết nối công khai tới PostgreSQL.

- `render-auction-trial.yaml` dùng tài nguyên miễn phí. Cơ sở dữ liệu của gói này hết hạn sau 30 ngày và không có sao lưu. Khi `SCM_AUCTION_TRIAL=1` chỉ cho phép đăng ký và xem ví. Chưa thể cọc, trả giá hay rút. Cần nâng cấp trước khi hết hạn nếu muốn giữ dữ liệu.
- `render-auction.yaml` dùng máy chủ chạy liên tục và PostgreSQL 1 GB có phí. Đọc kỹ mục thay đổi trên Render và chi phí trước khi duyệt. Nếu nâng cấp từ bản thử, xác nhận giữ nguyên mã cơ sở dữ liệu, kiểm tra sao lưu, sau đó đặt `SCM_AUCTION_TRIAL=0` trên máy chủ. Render giữ lại biến cũ nếu chỉ bỏ biến khỏi tệp. Đổi gói không tự cho phép thu tiền.

Khi khởi động với PostgreSQL, máy chủ kiểm tra cân đối sổ và thử luồng cọc, trả giá, hoàn tiền, yêu cầu rút, hủy yêu cầu và dùng lại cọc trong các bảng tạm riêng của một kết nối. Giao dịch kiểm thử luôn hủy bỏ. Kiểm tra kết quả `postgres_test=passed_rolled_back`, `ledger=attached`, `audit=balanced` và `scheduler=ready`. Mục `qr_metadata` chỉ phản ánh cấu trúc giao dịch web mẫu. Phải xác nhận riêng tình huống thanh toán cọc thật.

## Kiểm tra QR Sapo

Mở [Thanh toán đấu giá](https://scmhobbystore.com/dau-gia?quan-tri=1&muc=thanh-toan) bằng tài khoản quản lý. Để trống ô mã đơn và bấm **Kiểm tra QR** để đối chiếu các đơn web đã trả gần đây. Có thể nhập mã đơn hoặc ID Sapo. Thao tác này chỉ đọc dữ liệu. Kết quả khớp đơn bán lẻ xác nhận SCM đọc được biên nhận ngân hàng, chưa kiểm chứng việc thu cọc cho một phiên.

**Thử QR 20.000₫** chỉ dành cho chủ cửa hàng khi chưa mở thu cọc. Đây là giao dịch thật và có thể được tính vào doanh thu. Dùng giỏ trống, không có ghi chú. Sau khi xác nhận, sản phẩm cọc được tạm hiển thị trên Sapo với tồn kho 1 và có thể xuất hiện trong danh mục. Thời hạn thử là 5 phút kể từ lúc hệ thống bắt đầu chuẩn bị sản phẩm. Giữ nguyên mã ghi chú và kiểm tra đúng tài khoản nhận của cửa hàng, tổng 20.000đ, không phí vận chuyển, không ưu đãi. Chọn **Chuyển khoản QR tự động** rồi tự đặt đơn và quét QR một lần.

Quay lại mục **Thanh toán** để xem kết quả. Máy chủ tìm đơn theo ghi chú, kiểm tra giao dịch và tự yêu cầu ẩn sản phẩm khi hoàn tất hoặc hết giờ. Nếu báo lỗi, hết hạn, chưa thấy kết quả hoặc chưa ẩn được sản phẩm, kiểm tra đơn, tiền nhận và trạng thái sản phẩm ngay trong Sapo trước khi thử lại. Không chuyển lại khi chưa xác minh. Khoản thử tách khỏi ví, không tự hoàn ngân hàng và không mở thu cọc công khai. Chỉ bản ghi thử giữ mã đơn, mã giao dịch và dấu vân tay của biên nhận để tránh sử dụng lại.

Nếu danh sách đơn chưa có ghi chú, máy chủ tìm trong các đơn web đã thanh toán và đọc chi tiết để ghép đúng mã. Sau khi hết hạn và ẩn sản phẩm, máy chủ tiếp tục tìm đơn thử bị bỏ sót trong 30 phút. Chỉ đơn được tạo và thanh toán trong 5 phút ban đầu mới có thể được xác nhận. Việc kiểm tra lại không gia hạn thanh toán, không tạo đơn và không thay đổi số dư.

### Phiên thử cọc công khai

Tài khoản quản lý vào **Thanh toán → Mở phiên thử công khai**. Chỉ có thể mở một lần trong 30 phút. Phiên này tách khỏi các thẻ đang lưu nháp. Khách và chủ cửa hàng đều có thể kích hoạt ví và chọn **Thử cọc 20.000₫**. Mỗi tài khoản cọc một lần, bằng ví hoặc QR Sapo. Trong phiên thử, hệ thống chặn trả giá, không chọn người thắng và không phát sinh nghĩa vụ mua thẻ.

Khi hết giờ hoặc quản lý hủy phiên, máy chủ hoàn toàn bộ cọc đã xác nhận về ví SCM. Người tham gia có thể yêu cầu rút tiền. Biên nhận đến sau khi đóng phiên mà ghi nhận đã trả đúng hạn được đối chiếu và hoàn ngay khi phát hiện. Giao dịch sai, trùng hoặc trả quá hạn cần kiểm tra trong **Thanh toán**. Đơn kiểm tra riêng của chủ cửa hàng trước đây không được ghi thành tiền cọc của phiên công khai.

### Trước khi nhận cọc của khách

1. Xác nhận đúng biến thể `SCM-AUCTION-HOLD-20000` giá 20.000đ. Loại khỏi mã giảm giá, phí vận chuyển và nhóm bán thông thường. Trên SCM, sản phẩm mặc định ẩn, tồn kho 0. Chỉ khi người tham gia có yêu cầu hợp lệ bấm đến bước thanh toán, máy chủ mới tạm hiển thị sản phẩm cọc. Sản phẩm có thể xuất hiện trên cửa hàng trong lúc đó. Khi hết yêu cầu, máy chủ ẩn sản phẩm và đưa tồn kho về 0. Đơn mua trực tiếp không có mã hợp lệ không được ghi có. Kiểm tra riêng các đơn như vậy trên Sapo.
2. Kiểm tra trên môi trường kiểm thử được phép. Giỏ phải trống và chỉ được chứa đúng một biến thể. Ghi chú đơn phải giữ nguyên mã yêu cầu do máy chủ tạo. Nếu giỏ hoặc ghi chú không khớp, dừng trước thanh toán. Không tự động xóa giỏ khách.
3. Đối chiếu mã khách, mã phiên qua yêu cầu đã lưu, SKU, biến thể, số tiền, kênh web, trạng thái đã trả và giao dịch thu tiền thành công bằng QR. Chỉ dùng giá trị `SCM_QR_GATEWAY` đã xác nhận từ Sapo và `SCM_HOLD_VARIANT` của SCM. Kiểm tra kênh thanh toán tự động có phân biệt được với xác nhận thủ công trước khi bật. Không tin ảnh chụp hoặc tín hiệu từ trình duyệt.
4. Giao dịch QR chỉ giữ cọc. Khách xem lại mức mới rồi mới quyết định trả giá. Hết 5 phút, sai số tiền, trùng đơn hoặc sai người đều cần đối soát. Việc hết hạn trên trang đấu giá không hủy mã của ngân hàng. Đối soát riêng các khoản đến muộn, đảo giao dịch và hoàn ngân hàng sau khi đã ghi cọc. Việc quét đơn đang chờ giới hạn 500 đơn gần nhất, không thay thế đối soát cuối ngày.
5. Cấu hình `SCM_SETTLEMENT_CHECK=passed` và `SCM_AUCTION_ENABLE=verified` chỉ khi đã kiểm thử đầy đủ. Hai cờ là xác nhận vận hành của chủ cửa hàng, không phải bằng chứng thanh toán. Nên thử một phiên giới hạn trước khi đưa ra công chúng. Chưa có tính năng tự chuyển tiền ngân hàng.

## Lệnh dành cho người quản lý

Các lệnh bảo trì dưới đây chạy trong phiên quản trị riêng của máy chủ. Thời gian theo giờ Việt Nam, số tiền tính bằng đồng. Không dùng nhật ký công khai để xuất danh sách khách.

- `python scm_ops.py schedule MA_PHIEN "Tên thẻ" URL_ANH YYYY-MM-DDTHH:MM YYYY-MM-DDTHH:MM GIA_DAU BUOC_GIA` tạo phiên sau khi đã kiểm tra nguồn hàng và giờ mở. Ảnh phải thuộc SCM hoặc CDN Sapo. Bản này dùng giá khởi điểm từ 1.000.000đ cho mức cọc 20.000đ. Xác nhận điều kiện áp dụng khoản 2 và 3 Điều 199 Luật Thương mại cũng như các yêu cầu tổ chức đấu giá trước khi bán.
- `python scm_ops.py cancel MA_PHIEN SO_LUOT_HIEN_TAI` hủy phiên đang mở, trả cọc về sổ của người tham gia. Nếu số lượt đã thay đổi, kiểm tra lại trước khi quyết định.
- `python scm_ops.py review` kiểm tra khoản cần xử lý, phần người thắng chưa thanh toán và yêu cầu rút. Chỉ dùng trong môi trường quản trị kín.
- Khi có người thắng, hệ thống tự khấu trừ cọc và chờ thanh toán. Chuẩn bị biến thể thanh toán đúng số còn lại với SKU `SCMA-WIN-MA_PHIEN` viết hoa, sau đó dùng `python scm_ops.py invoice MA_PHIEN ID_SAN_PHAM`. Chỉ khách thắng được khớp giao dịch. Kiểm tra lại trước khi giao thẻ.
- Trước khi chi, xác minh danh tính khách và thông tin nhận tiền qua kênh riêng của cửa hàng. Lệnh `python scm_ops.py approved MA_YEU_CAU SO_TIEN` khóa yêu cầu để xử lý. Lệnh `python scm_ops.py rejected MA_YEU_CAU SO_TIEN` trả lại số dư chưa chi. Chỉ ghi `python scm_ops.py sent MA_YEU_CAU SO_TIEN MA_GIAO_DICH` sau khi đã chuyển thành công và có mã đối chiếu. Không đưa thông tin tài khoản ngân hàng vào lệnh.

## Kiểm thử không thu tiền

Chạy `python -m unittest test_scm_identity test_scm_ledger test_scm_ops test_scm_storage`, `python test_auction_release.py` và `node --test auction/tests/sapo.test.mjs`. Các bài thử dùng hồ sơ giả lập hoặc cơ sở dữ liệu tạm. Kết quả đạt không thay cho xác nhận ngân hàng thật.

</details>

### Chia sẻ phiên công khai

- Nút **Chia sẻ** ở cả dạng lưới và danh sách mở đường dẫn cố định của phiên. Người nhận có thể đăng nhập rồi quay lại đúng phiên. Khi phiên ngừng hiển thị công khai, đường dẫn đưa ra lựa chọn xem phiên khác.
- Mỗi mã chia sẻ được lưu riêng trong SQLite. Trang `/dau-gia?page=N` dùng dải 10001–99999999, tách biệt với các trang ký xác thực đăng nhập. Chỉ phiên được xem công khai mới có ảnh xem trước. Trang chung dùng ảnh thương hiệu SCM.
- Thiết lập Open Graph nằm trong nhánh riêng của bố cục Sapo. Khi sửa, kiểm tra cả trang chung và trang của một phiên bằng yêu cầu ẩn danh. Ảnh xem trước có thể được mạng xã hội lưu tạm.
- Thông tin thanh toán và nhận hàng của người thắng nằm trong mục **Đã thắng** và giỏ riêng. Mức tối đa chỉ hiển thị cho chính người đặt khi mở hộp thoại đặt giá.

### Chi tiết sản phẩm trong từng phiên

- Bấm vào ảnh, tên hoặc vùng trống của thẻ phiên công khai để mở đúng đường dẫn chia sẻ. Các thao tác đặt giá, xem lịch sử, xem nhanh và chia sẻ vẫn tách riêng.
- Trong **Quản lý phiên → Tạo phiên đấu giá → Quy cách sản phẩm**, nhập số box, số pack mỗi box và số thẻ mỗi pack. Nếu chỉ bán pack, bỏ trống số box rồi nhập tổng số pack. Trang chi tiết tính tổng khi đã biết số pack và số thẻ mỗi pack.
- Với thẻ lẻ hoặc phụ kiện, chỉ cần điền những trường phù hợp. Phần thông tin bổ sung hiển thị công khai. Giữ trống những thông số chưa xác định. Phiên đăng lại dùng quy cách của phiên cũ làm dữ liệu khởi tạo.

### Cấp quyền cho đối tác Thẻ lẻ và Supplies

Mỗi đối tác đăng nhập bằng tài khoản khách hàng SCM của mình tại [trang đối tác](https://scmhobbystore.com/dau-gia?doi-tac=1). Chọn **Tạo mã ghép nối** và gửi riêng mã 12 ký tự cho chủ cửa hàng. Mã hết hạn sau 10 phút, chỉ dùng được một lần. Tạo mã mới sẽ thay thế mã cũ.

Chủ cửa hàng mở **Quản lý phiên → Quản lý đối tác**, nhập mã, chọn **Kiểm tra mã**, đối chiếu tài khoản, chọn **Thẻ lẻ** hoặc **Supplies** và đặt tên kho dễ phân biệt. Chọn **Duyệt tài khoản** rồi **Xác nhận cấp quyền**. Mỗi tài khoản thuộc một nhóm hàng cố định. Có thể duyệt nhiều kho Thẻ lẻ và một kho Supplies hoạt động cùng lúc. Khi thu hồi quyền, chủ cửa hàng cần tiếp nhận các đơn còn lại và rà soát tin đang bán của kho đó. Đơn và tin cũ vẫn gắn với kho ban đầu.

- **Sản phẩm** dùng để đăng bán sẵn qua Sapo. Chọn danh mục, nhập giá, cân nặng, số lượng và ảnh thực tế. Thẻ lẻ được đưa vào Single Cards cùng danh mục đã chọn. Hai kho có thể bán thẻ cùng tên, mỗi kho có mã hàng riêng.
- **Đấu giá** cho phép mở ngay hoặc lên lịch theo giờ Việt Nam. Đối tác chỉ đăng trong nhóm được cấp và không được trả giá cho phiên của mình. Mỗi thẻ hoặc lô thẻ cần một mã kho riêng, dùng lại đúng mã này khi đổi hình thức bán. Mã chỉ dùng trong nội bộ kho. SCM bỏ qua hoa thường và các dấu phân cách khi kiểm tra trùng. Các tin bán sẵn đã đăng, phiên đang mở, đang chờ thanh toán hoặc đã bán đều khóa mã. Phiên hủy hoặc không có người đặt sẽ giải phóng mã. Với người thắng quá hạn, hãy dùng quy trình xác nhận chưa thanh toán và đăng lại. Không tạo mã mới cho cùng thẻ. Gỡ sản phẩm trực tiếp trên Sapo sẽ không tự giải phóng mã. Các mặt hàng đăng ngoài cổng đối tác cần được kiểm tra thủ công.
- **Đơn hàng** chỉ hiện phần hàng của kho bạn. Khi đơn hiện **Đã thanh toán**, làm ngay theo nơi gửi và hạn gửi trên đơn. Đối chiếu mặt hàng và số lượng, ghi mã đơn lên từng túi. Đóng gói xong, chọn **Đã đóng gói** rồi **Xác nhận**.

### Hướng dẫn giao hàng cho đối tác

Hạn gửi tính từ khi xác nhận thanh toán đến khi bàn giao kiện cho hãng vận chuyển. Xem giờ cụ thể trên từng đơn theo giờ Việt Nam.

1. **Giao thẳng cho khách** trong **24 giờ**. Sau khi đóng gói, chọn **Xem địa chỉ giao hàng**. Chỉ dùng thông tin người nhận để tạo vận đơn này. Gửi dưới tên SCM Hobby Store, không thu hộ. Khi đã bàn giao kiện cho hãng, nhập **Đơn vị vận chuyển** và **Mã vận đơn**, chọn **Xác nhận đã gửi khách** rồi **Đã bàn giao**. SCM kiểm tra vận đơn và xác nhận giao thành công trước khi đối soát.
2. **Giao về SCM** trong **48 giờ**. Có thể gộp nhiều đơn vào một kiện, tách túi và ghi rõ từng mã đơn. Gửi theo hạn sớm nhất trong kiện. Sau khi bàn giao cho hãng, chọn **Đã gửi về SCM** rồi **Xác nhận** riêng từng đơn. SCM kiểm hàng và xác nhận nhập kho trước khi đối soát.

Đối tác trả toàn bộ phí gửi theo cả hai hướng. SCM hỗ trợ khách hàng. Nếu đơn chờ thanh toán, bị hủy hoặc cần kiểm tra, tạm dừng gửi. Nếu đã bàn giao nhưng chưa lưu được, báo SCM kiểm tra để tránh gửi trùng.

### Đăng hộ và gán đối tác

- Mở [Quản lý đấu giá](https://scmhobbystore.com/dau-gia?quan-tri=1), lưu bản nháp đúng nhóm hàng, chọn **Gán đối tác** rồi chọn 1–50 bản nháp cùng nhóm. Với Thẻ lẻ, điền mã kho của từng thẻ. Đối chiếu tên, mã tài khoản, danh sách rồi **Xác nhận gán**. Sau khi gán, chủ hàng được cố định. Mở hoặc lên lịch phiên là thao tác riêng. Không chuyển các phiên đã công khai, đã có chủ hoặc đăng lại.
- Với sản phẩm bán sẵn, tại **Quản lý đối tác**, chọn **Đăng sản phẩm hộ** dưới tên chủ hàng. Kiểm tra lại tên kho trên màn hình xác nhận. Đối tác vẫn có thể tự đăng hàng của mình. Sản phẩm SCM cũ không tự đổi chủ.
- Nội dung, ảnh và tiêu đề do người đăng nhập sẽ hiển thị cho khách. Không chèn tên kho riêng, số điện thoại hoặc hướng dẫn liên hệ ngoài SCM.

### Công việc tại kho SCM

- Chủ cửa hàng mở [Nhập kho & giao hàng](https://scmhobbystore.com/dau-gia?doi-tac=1&stack=intake). Đơn giao ngay chỉ có hàng của một kho đối tác đủ điều kiện được giao thẳng. Đơn Keep Stack và đơn có hàng từ nhiều nguồn được chuyển về SCM. Cổng đối tác chỉ hiện nơi gửi được chỉ định, ẩn lý do phân tuyến và lựa chọn của khách.
- Bảng ưu tiên đơn quá hạn bàn giao cho hãng vận chuyển, tính từ lúc xác nhận thanh toán. Hạn giao thẳng là 24 giờ, hạn chuyển về SCM là 48 giờ. Đơn quá hạn vẫn có thể gửi và không tự hủy. Sau khi đối tác ghi nhận bàn giao, bảng chuyển sang bước kiểm tra vận đơn hoặc chờ nhập kho.
- **Đơn giao thẳng** do đối tác tạo vận đơn. Mở **Kiểm tra vận đơn**, tra cứu tại hãng vận chuyển rồi chọn **Xác nhận giao thành công** khi đã xác minh khách nhận đủ hàng. Nếu đang vận chuyển, phát thất bại, hoàn về hoặc có khiếu nại, chưa xác nhận và liên hệ đối tác để kiểm tra. Không nhập kho hoặc tạo vận đơn thứ hai cho đơn giao thẳng.
- Với hàng chuyển về SCM, mỗi đối tác có một phần hàng cần nhận. Chọn **Kiểm hàng nhập kho**. Kiểm thực tế từng món và số lượng, tích xác nhận rồi chọn **Xác nhận nhập kho**. Chưa đủ hàng hoặc có lỗi thì để nguyên trạng thái chờ và xử lý riêng với đối tác. Không giao hoặc ghi nhận chi tiền khi chưa kiểm xong.
- Với đơn **Giao ngay** từ nhiều kho, chỉ gửi chung một kiện sau khi nhận đủ hàng. Đối chiếu toàn bộ dòng hàng gồm cả phần của SCM với đơn gốc. Tạo vận đơn trên Sapo. Sau khi bàn giao, nhập mã vận đơn rồi chọn **Ghi nhận đã gửi khách**. Thao tác ghi sổ nội bộ không tạo vận đơn mới. Đơn giao ngay thuần SCM vẫn xử lý trên Sapo.

### Theo dõi kho, chi phí và thanh toán

- Trong [Quản lý đối tác](https://scmhobbystore.com/dau-gia?doi-tac=1), chỉ chủ cửa hàng thấy **Tổng quan vận hành**. Bảng đếm kho hoạt động, các phiên niêm yết công khai, số tài khoản và số lần đặt mức tối đa hợp lệ trong 24 giờ gần nhất. Số người đặt giá khác với số người đang xem trực tuyến. Dung lượng trống bao gồm cả phần dự phòng cho dữ liệu và sao lưu.
- Chọn **Doanh thu & hoa hồng** tại đúng kho, nhập từ 0 đến 100%, có thể nhập hai số thập phân. **Chưa đặt** khác với **0%**. Không có tỷ lệ mặc định. Chọn áp dụng cho đơn chưa có tỷ lệ nếu muốn tính cả đơn đã thu tiền trước khi thỏa thuận. Khi thay đổi tỷ lệ, các đơn đã được tính giữ nguyên tỷ lệ cũ.
- Kho xem **Doanh thu** của mình. SCM đối chiếu tiền hàng sau giảm giá của riêng kho, loại phí giao hàng rồi làm tròn hoa hồng đến đồng trên từng đơn. Đơn chờ khách thanh toán chưa tính doanh thu. Đơn thiếu chứng từ, giảm giá chưa phân bổ rõ hoặc hoàn tiền cần kiểm tra. Chọn **Đối chiếu Sapo** để đọc lại đơn. Các khoản cần kiểm tra, kể cả hoàn tiền sau khi đã chi, phải xử lý riêng và lịch sử chi vẫn còn.
- SCM phải xác nhận giao thành công với đơn giao thẳng hoặc kiểm nhận đủ phần hàng của đối tác với đơn chuyển về kho tổng. Sau bước này, khoản đã có tỷ lệ hoa hồng và thanh toán hợp lệ mới chuyển sang **Cần trả đối tác**. Chủ cửa hàng chuyển tiền bên ngoài, sau đó nhập mã đối soát duy nhất và chọn **Ghi nhận đã trả**. Không hoàn phí giao thẳng hoặc phí trung chuyển cho đối tác. Không tự động chuyển tiền.

### Keep Stack tập trung

- Khách mở [Ship hàng Keep Stack](https://scmhobbystore.com/dau-gia?kho=1) từ tài khoản của mình. SCM hiển thị hàng đã xác nhận thanh toán theo tài khoản đặt đơn. Trên trang này không có tên đối tác, điểm của người bán hoặc lựa chọn kho.
- Khách có thể yêu cầu giao khi SCM đang gom hàng, chọn tối đa 40 mục trong trang hiện tại và thanh toán một lần 20.000đ cho một kiện. SCM chỉ nhận xử lý, xem địa chỉ và gửi khi có xác nhận trả phí và đủ hàng trong cả kiện. Liên hệ SCM nếu phí đã chuyển mà chưa được xác nhận.
- Quản lý mở [Keep Stack SCM](https://scmhobbystore.com/dau-gia?doi-tac=1&stack=scm). Với đơn cũ SCM chưa có trong danh sách, dùng **Đồng bộ đơn** bằng ID Sapo. Chỉ xác nhận bàn giao sau khi giao đúng người hoặc cập nhật mã vận đơn sau khi bàn giao cho hãng. Nhận trực tiếp tại SCM miễn phí.
