# Vận hành đấu giá SCM

Khách vào [Đấu giá thẻ](https://scmhobbystore.com/dau-gia) bằng tài khoản cửa hàng. Mục tập trả giá dùng số liệu riêng. Không nhập số dư thử vào sổ thật.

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

1. Xác nhận đúng biến thể `SCM-AUCTION-HOLD-20000` giá 20.000đ. Loại khỏi mã giảm giá, phí vận chuyển và nhóm bán thông thường. Bản chuẩn bị có tồn kho 0 và chưa xuất bản. Không mở nếu khách có thể tự mua ngoài phiên mà không được cảnh báo.
2. Kiểm tra trên môi trường kiểm thử được phép. Giỏ phải trống và chỉ được chứa đúng một biến thể. Ghi chú đơn phải giữ nguyên mã yêu cầu do máy chủ tạo. Nếu giỏ hoặc ghi chú không khớp, dừng trước thanh toán. Không tự động xóa giỏ khách.
3. Đối chiếu mã khách, mã phiên qua yêu cầu đã lưu, SKU, biến thể, số tiền, kênh web, trạng thái đã trả và giao dịch thu tiền thành công bằng QR. Chỉ dùng giá trị `SCM_QR_GATEWAY` đã xác nhận từ Sapo và `SCM_HOLD_VARIANT` của SCM. Kiểm tra kênh thanh toán tự động có phân biệt được với xác nhận thủ công trước khi bật. Không tin ảnh chụp hoặc tín hiệu từ trình duyệt.
4. Giao dịch QR chỉ giữ cọc. Khách xem lại mức mới rồi mới quyết định trả giá. Hết 5 phút, sai số tiền, trùng đơn hoặc sai người đều cần đối soát. Việc hết hạn trên trang đấu giá không hủy mã của ngân hàng. Đối soát riêng các khoản đến muộn, đảo giao dịch và hoàn ngân hàng sau khi đã ghi cọc. Việc quét đơn đang chờ giới hạn 500 đơn gần nhất, không thay thế đối soát cuối ngày.
5. Cấu hình `SCM_SETTLEMENT_CHECK=passed` và `SCM_AUCTION_ENABLE=verified` chỉ khi đã kiểm thử đầy đủ. Hai cờ là xác nhận vận hành của chủ cửa hàng, không phải bằng chứng thanh toán. Nên thử một phiên giới hạn trước khi đưa ra công chúng. Chưa có tính năng tự chuyển tiền ngân hàng.

## Lệnh dành cho người quản lý

Các thao tác dưới đây chạy trong phiên quản trị riêng của máy chủ. Không có API công khai cho các lệnh này. Thời gian theo giờ Việt Nam, số tiền tính bằng đồng. Không dùng nhật ký công khai để xuất danh sách khách.

- `python scm_ops.py schedule MA_PHIEN "Tên thẻ" URL_ANH YYYY-MM-DDTHH:MM YYYY-MM-DDTHH:MM GIA_DAU BUOC_GIA` tạo phiên sau khi đã kiểm tra nguồn hàng và giờ mở. Ảnh phải thuộc SCM hoặc CDN Sapo. Bản này dùng giá khởi điểm từ 1.000.000đ cho mức cọc 20.000đ. Xác nhận điều kiện áp dụng khoản 2 và 3 Điều 199 Luật Thương mại cũng như các yêu cầu tổ chức đấu giá trước khi bán.
- `python scm_ops.py cancel MA_PHIEN SO_LUOT_HIEN_TAI` hủy phiên đang mở, trả cọc về sổ của người tham gia. Nếu số lượt đã thay đổi, kiểm tra lại trước khi quyết định.
- `python scm_ops.py review` kiểm tra khoản cần xử lý, phần người thắng chưa thanh toán và yêu cầu rút. Chỉ dùng trong môi trường quản trị kín.
- Khi có người thắng, hệ thống tự khấu trừ cọc và chờ thanh toán. Chuẩn bị biến thể thanh toán đúng số còn lại với SKU `SCMA-WIN-MA_PHIEN` viết hoa, sau đó dùng `python scm_ops.py invoice MA_PHIEN ID_SAN_PHAM`. Chỉ khách thắng được khớp giao dịch. Kiểm tra lại trước khi giao thẻ.
- Trước khi chi, xác minh danh tính khách và thông tin nhận tiền qua kênh riêng của cửa hàng. Lệnh `python scm_ops.py approved MA_YEU_CAU SO_TIEN` khóa yêu cầu để xử lý. Lệnh `python scm_ops.py rejected MA_YEU_CAU SO_TIEN` trả lại số dư chưa chi. Chỉ ghi `python scm_ops.py sent MA_YEU_CAU SO_TIEN MA_GIAO_DICH` sau khi đã chuyển thành công và có mã đối chiếu. Không đưa thông tin tài khoản ngân hàng vào lệnh.

## Kiểm thử không thu tiền

Chạy `python -m unittest test_scm_identity test_scm_ledger test_scm_ops test_scm_storage`, `python test_auction_release.py` và `node --test auction/tests/sapo.test.mjs`. Các bài thử dùng hồ sơ giả lập hoặc cơ sở dữ liệu tạm. Kết quả đạt không thay cho xác nhận ngân hàng thật.
