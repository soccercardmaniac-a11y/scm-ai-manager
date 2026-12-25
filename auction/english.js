// English for the public auction UI. Form values, lot copy, photos and IDs stay intact.
const labels = {
 'Đấu giá':'Auctions',
 'Điều hướng đấu giá':'Auction navigation',
 'Quản lý phiên':'Manage auctions',
 'Tài khoản':'Account',
 'Đăng nhập':'Sign in',
 'Đăng nhập SCM':'Sign in to SCM',
 'Giỏ thắng đấu giá':'Auction cart',
 'Danh sách phiên':'Auction listings',
 'Thông tin liên hệ đấu giá':'Auction contact details',
 'Lọc phiên':'Filter auctions',
 'Cập nhật phiên':'Refresh auctions',
 'Cập nhật':'Refresh',
 'Đang tải các phiên đấu giá…':'Loading auctions…',
 'Hướng dẫn':'Help',
 'Cách tham gia':'How to bid',
 'Cập nhật thông tin':'Complete your profile',
 'Dù đăng nhập bằng cách nào, bạn cần có email và số điện thoại. Không cần đặt cọc.':'All bidders need an email address and a phone number, however they sign in. No deposit required.',
 'Đặt giá tối đa':'Place max bid',
 'Đặt giá tối đa (Max Bid)':'Set your maximum bid',
 'SCM giữ kín mức tối đa bạn đặt và tự tăng giá vừa đủ để dẫn đầu.':'SCM keeps your maximum private and bids just enough to keep you ahead.',
 'Đặt tối đa 100k, thắng với 75k?':'Bid up to 100k and win for 75k?',
 'Bạn đặt tối đa 100k. Người khác bid 30k, 50k rồi 70k. SCM tự nâng giá của bạn lên 75k, cao hơn một bước giá 5k. Nếu không ai bid thêm, bạn thắng với giá 75k. Nếu họ cũng đặt 100k, bạn thắng ở mức 100k vì đặt trước.':'You set a maximum of 100k. Someone else bids 30k, 50k, then 70k. SCM automatically bids 75k for you, one 5k increment higher. If no one bids again, you win for 75k. If they match your 100k, you win at 100k because you bid first.',
 'Xem bảng bước giá':'View bid increments',
 'Thanh toán trong 12 giờ từ lúc chốt':'Pay within 12 hours of closing',
 'SCM tự thêm món bạn thắng vào':'SCM automatically adds your win to your',
 'kèm ảnh, tên và giờ chốt. Bạn không thể xóa món đã thắng. Gộp tối đa 20 món bằng một mã QR trước hạn sớm nhất.':'with its photo, name and closing time. You can’t remove a win. Combine up to 20 wins in one QR payment before the earliest deadline.',
 'Nếu bạn không thanh toán đúng hạn, SCM sẽ':'If you miss the payment deadline, SCM will',
 'khóa vĩnh viễn quyền đấu giá':'permanently revoke your bidding privileges',
 'sau khi đối soát.':'after checking payment records.',
 'Giao hàng hoặc Keep Stack':'Shipping or Keep Stack',
 'Bạn có thể yêu cầu gửi ngay. SCM sẽ gửi khi đủ hàng. Chọn Keep Stack để gom thêm món miễn phí, không giới hạn thời gian.':'Request shipping now and SCM will send your order once all items are ready. Use Keep Stack to add more items with free storage and no time limit.',
 'Gom thẻ, gửi một lần. Không phải trả phí ship cho từng thẻ.':'Ship your cards together and save on individual shipping fees.',
 'Đóng':'Close',

 // Catalogue and listing details.
 'Tất cả':'All',
 'Đang mở':'Live',
 'Của tôi':'My bids',
 'Đã thắng':'Won',
 '← Tất cả phiên đấu giá':'← All auctions',
 'Xóa bộ lọc':'Clear filters',
 'Sắp xếp':'Sort by',
 'Sắp xếp mặc định':'Default order',
 'Kết thúc sớm nhất':'Ending soonest',
 'Mới mở nhất':'Newly listed',
 'Giá thấp đến cao':'Lowest price first',
 'Giá cao đến thấp':'Highest price first',
 'Nhiều lượt đặt nhất':'Most bids',
 'Loại sản phẩm':'Item type',
 'Thẻ lẻ':'Singles',
 'Khác':'Other',
 'Tìm theo tên phiên':'Search auction titles',
 'Khoảng giá':'Price range',
 'Không giới hạn':'No limit',
 'Từ (₫)':'Min (₫)',
 'Đến (₫)':'Max (₫)',
 'Áp dụng':'Apply',
 'Bỏ khoảng giá':'Clear price range',
 'Nhập số tiền bằng đồng, ví dụ 100.000.':'Enter a whole amount in VND, e.g. 100.000.',
 'Giá thấp nhất không được cao hơn giá cao nhất.':'The minimum price can’t exceed the maximum.',
 'Lọc theo giá đang hiển thị, bao gồm cả hai mốc.':'Filter by the displayed price. Both limits are included.',
 'Danh sách':'List view',
 'Lưới':'Grid view',
 'Sản phẩm đấu giá':'Auction item',
 'Xem chi tiết →':'View details →',
 'Phóng to':'Zoom in',
 '‹ Trước':'‹ Previous',
 'Sau ›':'Next ›',
 'Chia sẻ':'Share',
 'Liên kết phiên đấu giá':'Auction link',
 'Sao chép liên kết':'Copy link',
 'Đã sao chép liên kết.':'Link copied.',
 'Hãy sao chép đường dẫn đã chọn.':'Copy the selected link.',
 'Chia sẻ phiên đấu giá':'Share auction',
 'Chia sẻ qua ứng dụng':'Share via app',
 'Bạn có thể sao chép liên kết ở trên.':'You can copy the link above.',
 'Số lượng':'Quantity',
 'Mỗi box':'Per box',
 'Mỗi pack':'Per pack',
 'Đã chấm điểm':'Graded',
 'Tổng cộng':'Total',
 'Cấu hình sản phẩm':'What’s included',
 'Chi tiết sản phẩm':'Item details',
 'Chi tiết sản phẩm →':'Item details →',
 'Bạn đang thắng':'Winning',
 'Bạn đang thua':'You’ve been outbid',
 'Bạn đã thắng':'You won',
 'Bạn không thắng':'You didn’t win',
 'Tạm dừng':'Paused',
 'Phiên thử • Không bán':'Test auction • Not for sale',
 'Xem trước':'Preview',
 'Sắp mở':'Upcoming',
 'Đang cập nhật':'Updating',
 'Không có lượt đặt':'No bids',
 'Đang chốt':'Closing',
 'Đã kết thúc':'Ended',
 'Mở sau':'Starts in',
 'Còn':'Time left',
 'Đã hết giờ':'Ended',
 'Đã hết giờ đặt giá.':'Bidding has ended.',
 'Xem nhanh':'Quick view',
 'Giá khởi điểm':'Starting bid',
 'Giá hiện tại':'Current bid',
 'Giá chốt':'Final price',
 'Chưa có lượt đặt':'No bids yet',
 'Kết thúc':'Ends (GMT+7)',
 'Bước giá hiện tại':'Bid increment',
 'Đăng nhập để xem phiên của bạn':'Sign in to see your auctions',
 'Theo dõi mức giá tối đa, kết quả và thời hạn thanh toán.':'Track your maximum bids, results and payment deadlines.',
 'Không có phiên phù hợp':'No matching auctions',
 'Xem mọi mức giá và loại sản phẩm':'Show all prices and item types',
 'Bạn chưa tham gia phiên nào':'You haven’t placed any bids yet',
 'Bạn chưa thắng phiên nào':'You haven’t won any auctions yet',
 'Hiện chưa có phiên đang mở':'No live auctions right now',
 'Bạn có thể xem các phiên đang nhận giá và chọn món mình thích.':'Browse live auctions to find an item you’d like to bid on.',
 'Khi SCM mở phiên mới, sản phẩm sẽ tự hiện ở đây. Bạn có thể xem trước cách đặt giá tự động.':'New auctions will appear here automatically. In the meantime, see how automatic bidding works.',
 'Xem tất cả phiên':'View all auctions',
 'Đăng sản phẩm đấu giá':'List an item',
 'Tìm hiểu bước giá':'How bid increments work',
 'Phiên này không còn hiển thị':'This auction is no longer available',
 'Xem các phiên khác':'Browse other auctions',

 // Placing, reviewing and paying for bids.
 'Lịch sử trả giá':'Bid history',
 'Chưa có lượt trả giá nào.':'No bids yet.',
 'Giá công khai sau mỗi lượt gần đây. Mức tối đa của mỗi người được giữ kín.':'This shows the public price after each recent bid. Maximum bids stay private.',
 'Bước giá':'Bid increment',
 'Bảng bước giá':'Bid increments',
 'Lượt đầu tối thiểu bằng giá khởi điểm. Với phiên khởi điểm 0₫, lượt đầu từ 1.000₫. Các lượt cạnh tranh tiếp theo cần đạt giá hiện tại cộng một bước.':'The first bid must meet the starting price. If the auction starts at 0₫, the first bid must be at least 1.000₫. To challenge the leader, bid at least one increment above the current bid.',
 'Bạn có thể nhập mức tối đa cao hơn bất kỳ, tính theo đồng. Nếu đang dẫn đầu, bạn có thể nâng mức tối đa mà giá công khai vẫn giữ nguyên.':'You can enter any higher maximum in whole VND. If you’re winning, raising your maximum won’t change the public price.',
 'Chỉ xem lại. Khoản cọc cũ được hoàn khi phiên kết thúc.':'View only. Deposits were refundable at the end of this auction.',
 'Phiên thử chỉ để xem lại.':'This test auction is view only.',
 'Xem trước sản phẩm. Phiên chưa nhận giá.':'Preview only. Bidding hasn’t opened yet.',
 'Đã đạt mức giới hạn.':'The bid limit has been reached.',
 'Tạm dừng nhận giá.':'Bidding is paused.',
 'Đặt từ':'Minimum bid',
 'Đăng nhập để đặt giá':'Sign in to bid',
 'Bổ sung email để đặt giá':'Add an email to bid',
 'Bổ sung số để đặt giá':'Add a phone number to bid',
 'Kiểm tra thông tin':'Check contact details',
 'Xác minh để đặt giá':'Verify to bid',
 'Giảm một bước':'Decrease by one increment',
 'Tăng một bước':'Increase by one increment',
 'Giá tối đa của bạn (đồng)':'Your maximum bid (VND)',
 'Xem lại giá':'Review bid',
 'Nâng giới hạn khi đang dẫn đầu sẽ không tự tăng giá hiện tại.':'You’re winning. Raising your maximum won’t raise the current price.',
 'SCM đặt thay bạn ở mức thấp nhất cần thiết. Người khác không thấy giới hạn của bạn.':'SCM bids the lowest amount needed on your behalf. Your maximum stays private.',
 'Xác nhận đặt giá':'Confirm bid',
 'Xác nhận giá tối đa':'Confirm your maximum bid',
 'Kết thúc sau':'Ends in',
 'Mức tối đa của bạn':'Your maximum bid',
 'Nếu không thanh toán đúng hạn, tài khoản sẽ bị khóa quyền đấu giá vĩnh viễn sau khi SCM đối soát.':'If you miss the payment deadline, SCM will permanently revoke your bidding privileges after reviewing the transaction.',
 'Sửa giá':'Edit bid',
 'Nâng giá tối đa':'Raise your maximum bid',
 'Giới hạn đã đặt':'Previous maximum',
 'Bạn đã thắng! Món này đã có trong giỏ.':'You won! This item is now in your cart.',
 'Bạn đang dẫn đầu.':'You’re winning.',
 'Mức giá đã được ghi nhận. Hiện bạn chưa dẫn đầu.':'Your bid was recorded. You’ve been outbid.',
 'Đã hết hạn thanh toán':'Payment deadline passed',
 'Đã bàn giao vận chuyển':'Shipped',
 'Đã nhận hàng':'Collected',
 'Đã thanh toán · Keep Stack':'Paid · Keep Stack',
 'Đã thanh toán · Giao hàng':'Paid · Shipping',
 'Đã thanh toán':'Paid',
 'SCM đang đối soát':'Under review by SCM',
 'Chờ xác nhận thanh toán':'Awaiting payment confirmation',
 'Đang cập nhật kết quả':'Updating results',
 'Hạn gần nhất còn':'Next payment due in',
 'Mở giỏ →':'Open cart →',
 'Món bạn thắng':'Items you won',
 'Mở giỏ thắng đấu giá':'Open auction cart',
 'Xem tất cả món thắng':'View all wins',
 'SCM đang chuẩn bị đơn và sẽ gửi khi đủ hàng.':'SCM will ship your order when all items are ready.',
 'SCM đã gom đủ hàng, đang chuẩn bị gửi.':'SCM has all your items and is preparing your shipment.',
 'Ship hàng Keep Stack':'Ship my Keep Stack',
 'Xem yêu cầu gửi hàng':'View shipping request',
 'Nếu đã chuyển khoản, đừng chuyển lại. Kiểm tra trạng thái trong giỏ hàng.':'If you’ve already paid, don’t send another transfer. Check your payment status in the cart.',
 'Thời gian thanh toán còn':'Time left to pay',
 'Xem giao dịch trong giỏ':'View payment in cart',

 // Contact details, verification and legacy balances.
 'Email đã cập nhật':'Email saved',
 'Xác minh số điện thoại của khách':'Verify customer phone numbers',
 'Xem yêu cầu xác minh':'View verification requests',
 'Cần có email và số điện thoại trước khi đặt giá.':'Add your email and phone number before bidding.',
 'Đăng nhập để cập nhật':'Sign in to update',
 'Kiểm tra thông tin liên hệ':'Check your contact details',
 'Kiểm tra lại':'Check again',
 'Bổ sung email liên hệ':'Add a contact email',
 'Cập nhật email và số điện thoại trước khi đặt giá.':'Add your email and phone number before bidding.',
 'Thêm email':'Add email',
 'Đã đủ thông tin liên hệ':'Contact details complete',
 'Bổ sung số điện thoại':'Add your phone number',
 'Thêm số điện thoại':'Add phone number',
 'Xác minh số điện thoại':'Verify your phone number',
 'SCM đang gửi mã qua SMS.':'SCM is sending your code by text.',
 'SCM đã nhận yêu cầu. Nhân viên sẽ nhắn tin hoặc gọi cho bạn.':'SCM received your request. Our team will text or call you.',
 'Mã có hiệu lực 5 phút từ lúc cấp.':'Your code is valid for 5 minutes from issue.',
 'Nhập mã':'Enter code',
 'Xem yêu cầu':'View request',
 'Yêu cầu mã mới':'Request a new code',
 'Xác minh ngay':'Verify now',
 'Email liên hệ đấu giá':'Auction contact email',
 'Lưu và tiếp tục':'Save and continue',
 'Lưu email':'Save email',
 'ban@example.com':'you@example.com',
 'SCM chỉ lưu địa chỉ này để liên hệ về các phiên đấu giá. Email đăng nhập của bạn vẫn giữ nguyên.':'SCM only uses this email to contact you about auctions. Your sign-in email won’t change.',
 'Bổ sung email':'Add your email',
 'Sau khi lưu email, bạn cần hoàn tất thông tin số điện thoại.':'After saving your email, complete your phone details.',
 'Thêm email để hoàn tất thông tin đấu giá.':'Add your email to complete your auction profile.',
 'Kiểm tra trạng thái':'Check status',
 'Sửa số điện thoại':'Edit phone number',
 'Thông tin đấu giá':'Auction profile',
 'Quay lại đấu giá':'Back to auctions',
 'Đang chờ mã xác minh':'Waiting for your code',
 'Mã sẽ được gửi qua SMS. Trang này tự cập nhật khi mã được cấp.':'Your code will arrive by text. This page will update automatically once the code is issued.',
 'SCM đã nhận yêu cầu. Nhân viên cửa hàng sẽ gửi mã bằng SMS hoặc gọi điện cho bạn. Trang này tự chuyển sang bước nhập mã khi nhân viên cấp mã.':'SCM received your request. Our team will text or call you with a code. The code entry form will appear automatically.',
 'Yêu cầu còn hiệu lực':'Request expires in',
 'Mã dùng trong 5 phút kể từ lúc cấp. Chỉ nhập mã tại đây và không đọc mã cho người khác.':'Your code is valid for 5 minutes from issue. Only enter it here and never share it with anyone.',
 'Yêu cầu đã hết hạn':'Request expired',
 'Mã cũ không còn hiệu lực. Bạn có thể gửi yêu cầu mới.':'Your code has expired. You can request a new one.',
 'Mã xác minh 6 chữ số':'6-digit verification code',
 'Số điện thoại di động':'Mobile number',
 '0… hoặc +84…':'0… or +84…',
 'Chỉ nhập mã tại đây. Không chia sẻ mã với bất kỳ ai.':'Only enter your code here. Never share it with anyone.',
 'Vui lòng kiểm tra kỹ số điện thoại trước khi lưu.':'Check your phone number before saving.',
 'Khi gửi yêu cầu, bạn đồng ý cho SCM sử dụng số điện thoại này để xác minh tài khoản đấu giá.':'By submitting this request, you agree that SCM can use this phone number to verify your auction account.',
 'Xác nhận mã':'Verify code',
 'Lưu số điện thoại':'Save phone number',
 'Gửi yêu cầu xác minh':'Request verification',
 'Nhập đủ 6 chữ số.':'Enter all 6 digits.',
 'Nhập mã xác minh':'Enter your verification code',
 'Mã hết hạn sau':'Code expires in',
 'SCM dùng số này để liên hệ về phiên đấu giá. Bạn có thể đặt giá ngay sau khi lưu.':'SCM uses this number to contact you about auctions. You can bid as soon as you save it.',
 'SCM chuyển số điện thoại cho eOTP để gửi mã xác minh gồm 6 chữ số qua SMS.':'SCM shares your phone number with eOTP to send you a 6-digit verification code by text.',
 'Sau khi nhận yêu cầu, nhân viên SCM sẽ gửi mã gồm 6 chữ số qua SMS hoặc gọi điện cho bạn. Yêu cầu có hiệu lực trong 24 giờ.':'Our team will text or call you with a 6-digit code. Your request is valid for 24 hours.',
 'Quay lại yêu cầu trước':'Back to previous request',
 'Đang lưu email…':'Saving email…',
 'Đang kiểm tra mã…':'Checking code…',
 'Đang lưu số điện thoại…':'Saving phone number…',
 'Đang gửi yêu cầu…':'Submitting…',
 'Xác minh thành công':'Verification successful',
 'Đã kiểm tra. Yêu cầu vẫn đang chờ xử lý.':'Status checked. Your request is still pending.',
 'Đã cập nhật trạng thái.':'Status updated.',
 'Số dư cũ':'Previous balance',
 'Số tiền còn lại từ các phiên trước. Các phiên mới không dùng số dư này.':'This balance is from past auctions and can’t be used in new auctions.',
 'Có thể rút':'Available to withdraw',
 'Đang giữ':'On hold',
 'Chờ rút':'Pending withdrawal',
 'Lịch sử và yêu cầu rút':'History and withdrawal requests',
 'Yêu cầu rút tiền':'Request a withdrawal',
 'Đã ghi nhận':'Recorded',
 'Lịch sử số dư cũ':'Previous balance history',
 'Bạn chưa có giao dịch nào.':'No transactions yet.',
 'Số tiền rút':'Withdrawal amount',
 'Khả dụng':'Available',
 'Số tiền muốn rút (đồng)':'Withdrawal amount (VND)',
 'Khoản này sẽ được giữ lại đến khi SCM đối soát. SCM sẽ liên hệ trực tiếp để xác nhận thông tin nhận tiền.':'SCM will hold this amount while reviewing your request and contact you directly to confirm payout details.',
 'Gửi yêu cầu rút':'Submit withdrawal request',
 'Đã hủy yêu cầu rút.':'Withdrawal request canceled.',
 'Đã gửi yêu cầu rút.':'Withdrawal request submitted.',

 // Service responses and validation messages.
 'Quyền đấu giá của tài khoản đã bị khóa vĩnh viễn do không thanh toán đúng hạn. Liên hệ SCM nếu cần đối soát.':'Your bidding privileges have been permanently revoked for missing a payment deadline. Contact SCM to request a review.',
 'Điều kiện tham gia đã cập nhật. Hãy tải lại trang trước khi đặt giá.':'The bidding terms have changed. Reload the page before bidding.',
 'SCM đang đối soát phiên này. Vui lòng thử lại sau.':'SCM is reviewing this auction. Please try again later.',
 'Bổ sung email liên hệ trước khi đặt giá.':'Add a contact email before bidding.',
 'Nhập địa chỉ email hợp lệ, ví dụ ban@example.com.':'Enter a valid email address, e.g. you@example.com.',
 'SCM chưa kiểm tra được email của bạn. Vui lòng thử lại.':'SCM couldn’t check your email. Please try again.',
 'Hãy bổ sung số điện thoại trước khi đặt giá.':'Add your phone number before bidding.',
 'Chưa gửi được mã. Vui lòng thử lại sau.':'We couldn’t send the code. Please try again later.',
 'Nhập số di động Việt Nam bắt đầu bằng 0 hoặc +84.':'Enter a Vietnamese mobile number starting with 0 or +84.',
 'Yêu cầu đã hết hạn. Hãy gửi yêu cầu xác minh mới.':'Your request expired. Request a new verification code.',
 'Bạn đã nhập sai quá nhiều lần. Hãy yêu cầu mã mới.':'Too many incorrect attempts. Request a new code.',
 'Số điện thoại này đã được sử dụng. Hãy kiểm tra lại hoặc liên hệ SCM.':'This phone number is already in use. Check the number or contact SCM.',
 'Mã chưa đúng. Hãy nhập lại 6 số bạn đã nhận.':'Incorrect code. Re-enter the 6 digits you received.',
 'Chưa thể gửi mã mới. Hãy đợi một chút rồi kiểm tra trạng thái.':'A new code isn’t available yet. Wait a moment and check the status.',
 'Phiên đăng nhập đã hết. Vui lòng tải lại trang.':'Your session expired. Reload the page.',
 'Vui lòng đăng nhập lại để tiếp tục.':'Please sign in again to continue.',
 'SCM đang tạm dừng nhận giá.':'SCM has paused bidding.',
 'Bạn thao tác quá nhanh. Hãy đợi một phút.':'Too many requests. Wait a minute and try again.',
 'Số dư khả dụng không đủ.':'Insufficient available balance.',
 'Giá vừa thay đổi. Hãy xem lại giá mới trước khi xác nhận.':'The price just changed. Review the new bid before confirming.',
 'Phiên đã kết thúc hoặc chưa mở.':'This auction has ended or hasn’t started yet.',
 'Cửa hàng không được đặt giá.':'Store accounts can’t bid.',
 'Kiểm tra lại thông tin vừa nhập.':'Check the details you entered.',
 'Bạn đã có một yêu cầu chờ xử lý.':'You already have a pending request.',
 'Yêu cầu đã được xử lý. Hãy cập nhật để xem kết quả.':'Your request has been processed. Refresh to see the result.',
 'Hãy kiểm tra kết quả trước khi thử lại.':'Check the result before trying again.',
 'Vui lòng thử lại sau ít phút.':'Please try again in a few minutes.',
 'Giá gần nhất':'Last known bid',
 'Giá tối đa của bạn':'Your max bid',
 'Đang cập nhật các phiên đấu giá…':'Updating auctions…',
 'Chưa tải được phiên đấu giá':'Couldn’t load auctions',
 'Thử lại':'Try again',
 'Chưa xác nhận được thao tác. Hãy cập nhật để kiểm tra trước khi thử lại.':'We couldn’t confirm your request. Refresh to check the result before trying again.'
};
Object.assign(labels,{
 'Giá tham khảo':'Reference price',
 'Kho Supplies':'Supplies warehouse',
 'Phiên của bạn · Kho Supplies':'Your listing · Supplies warehouse',
 'Kho thẻ lẻ':'Singles inventory',
 'Phiên của bạn · Thẻ lẻ':'Your listing · Singles',
 'Giữ cọc':'Deposit held',
 'Hoàn cọc':'Deposit returned',
 'Trừ cọc vào giá thắng':'Deposit applied to winning bid',
 'Giữ tiền chờ rút':'Withdrawal on hold',
 'Đã chi tiền':'Withdrawal paid',
 'Hoàn tiền chờ rút':'Withdrawal returned',
 'Nạp ví qua QR Sapo':'Sapo QR top-up',
 'Nhận cọc QR':'QR deposit received',
 'Đã trả phần còn lại':'Remaining balance paid'
});

const units=(count,unit)=>count+' '+unit+(count==='1'?'':unit==='box'?'es':'s');
const dynamic=[
 [/^(\d+) thẻ đã chấm điểm$/,(_,n)=>units(n,'graded card')],
 [/^(\d+) ngày (\d{2}:\d{2}:\d{2})$/,(_,n,t)=>units(n,'day')+' '+t],
 [/^(\d+) phiên(?: · (.+))?$/,(_,n,range)=>units(n,'auction')+(range?' · '+translate(range):'')],
 [/^(\d+) lượt đặt$/,(_,n)=>units(n,'bid')],
 [/^(\d+) người$/,(_,n)=>units(n,'bidder')],
 [/^(\d+) món thắng đang chờ thanh toán$/,(_,n)=>units(n,'item')+' awaiting payment'],
 [/^Xem (\d+) ảnh$/,(_,n)=>'View '+units(n,'photo')],
 [/^Ảnh (\d+)$/,'Photo $1'],
 [/^([\d.]+) (thẻ|box|pack)$/,(_,n,u)=>units(n,u==='thẻ'?'card':u)],
 [/^(\d+) pack(\/box)? · (\d+) thẻ\/pack$/,(_,n,box,cards)=>units(n,'pack')+(box?' per box':'')+' · '+units(cards,'card')+' per pack'],
 [/^Bạn · ([\d\s:/.,]+)$/,'You · $1'],
 [/^Người tham gia · ([\d\s:/.,]+)$/,'Bidder · $1'],
 [/^Bắt đầu lúc ([\d\s:/.,]+)$/,'Starts at $1 (GMT+7)'],
 [/^Bàn giao lúc ([\d\s:/.,]+)$/,'Handed over at $1 (GMT+7)'],
 [/^Hạn đơn gộp ([\d\s:/.,]+) \(giờ Việt Nam\)$/,'Combined payment due by $1 (Vietnam time).'],
 [/^Thanh toán trong (12|24) giờ từ lúc thắng, trước ([\d\s:/.,]+) \(giờ Việt Nam\)$/,'Pay within $1 hours of winning, by $2 (Vietnam time).'],
 [/^Thanh toán ([\d.]+₫) trong giỏ$/,'Pay $1 in cart'],
 [/^Dưới ([\d.]+₫)$/,'Under $1'],
 [/^Từ ([\d.]+₫) đến dưới ([\d.]+₫)$/,'$1 to under $2'],
 [/^Từ ([\d.]+₫)$/,'From $1'],
 [/^Đến ([\d.]+₫)$/,'Up to $1'],
 [/^Từ ([\d.]+₫) · Bước giá hiện tại ([\d.]+₫)$/,'Minimum bid $1 · Bid increment $2'],
 [/^Nhập số tiền nguyên từ ([\d.]+₫) đến ([\d.]+₫)\.$/,'Enter a whole amount between $1 and $2.'],
 [/^SCM tự thêm món thắng vào giỏ\. Bạn không thể xóa món này và cam kết thanh toán giá chốt trong (12|24) giờ từ lúc thắng\. Phí giao hàng tính riêng\. Chọn Keep Stack để giữ thẻ miễn phí và gom gửi sau\.$/,'Your win goes straight to your cart and can’t be removed. You agree to pay the final price within $1 hours of winning. Shipping is separate. Select Keep Stack for free storage and combine shipping later.'],
 [/^Bạn đã bị vượt giá ở phiên ([\s\S]+)\.$/,'You’ve been outbid on $1.'],
 [/^Đã có số điện thoại (•••\d{3})?\. Thêm email để đặt giá\.$/,'Phone number $1 is on file. Add an email to bid.'],
 [/^(Email .+?) · Số điện thoại( •••\d{3})?( +đã xác minh\.)?$/,(_,email,num,verified)=>translate(email)+' · Phone'+(num||'')+(verified?' verified':'')],
 [/^(Email .+?)\. Thêm số di động để SCM liên hệ khi bạn thắng\.$/,(_,email)=>translate(email)+'. Add a mobile number so SCM can contact you if you win.'],
 [/^(Email .+?)\. Xác minh số điện thoại để đặt giá\.$/,(_,email)=>translate(email)+'. Verify your phone number to bid.'],
 [/^Số điện thoại (•••\d{3})?( đã xác minh)?\. Bạn đã đủ thông tin liên hệ\. Nếu cần thay đổi, hãy liên hệ SCM\.$/,(_,phone,verified)=>'Phone'+(phone?' '+phone:'')+(verified?' verified':' saved')+'. Your contact details are complete. Contact SCM to update them.'],
 [/^Nhập mã xác minh (•••\d{3})$/,'Enter the code for $1'],
 [/^Đang chờ mã xác minh (•••\d{3})$/,'Waiting for a code for $1'],
 [/^Số nhận mã(?: (•••\d{3}))?$/,'Send code to $1'],
 [/^Nhập mã trong SMS gửi tới (•••\d{3})?\. Mã có hiệu lực 5 phút kể từ lúc cấp\.$/,'Enter the code texted to $1. It’s valid for 5 minutes from issue.'],
 [/^Nhập mã SCM gửi qua SMS hoặc cuộc gọi tới (•••\d{3})?\. Mã có hiệu lực 5 phút kể từ lúc cấp\.$/,'Enter the code SCM sent to $1 by text or phone. It’s valid for 5 minutes from issue.'],
 [/^Hủy yêu cầu rút ([\d.]+₫)$/,'Cancel withdrawal of $1'],
 [/^([\d.]+₫) từ cọc$/,'$1 from deposit'],
 [/^([^·]+)( · (?:SCM-[A-Z\d]+ · )?[\d\s:/.,]+)$/,(_,name,suffix)=>(Object.hasOwn(labels,name)?labels[name]:name)+suffix]
];

export function translate(text){
 if(typeof text!=='string')return text;
 const key=text.trim();
 if(!key||/^[\d\s₫.,:\/+–−-]+$/.test(key))return text;
 let result=Object.hasOwn(labels,key)?labels[key]:key;
 if(result===key){
  for(const [pattern,replacement] of dynamic){
   if(pattern.test(key)){result=key.replace(pattern,replacement);break}
  }
 }
 // Keep significant whitespace next to inline elements, including the timer.
 return result===key?text:text.slice(0,text.indexOf(key))+result+text.slice(text.indexOf(key)+key.length)
}

const skip='[data-sl-raw],style,script,template,textarea,[contenteditable],.sl-details>h2,.sl-open';
// A heading in a bid/share dialog or a photo viewer can be a seller's exact title,
// even when that title happens to match a system message word for word.
function sellerText(el){
 if(el.id==='sl-dialog-title')return !!el.closest('dialog')?.querySelector('#sl-body>img');
 if(el.parentElement?.id!=='sl-body')return false;
 const heading=el.closest('dialog')?.querySelector('#sl-dialog-title')?.textContent;
 if(el.tagName==='H3')return translate(heading)!==labels['Đang chờ mã xác minh'];
 return el.tagName==='P'&&!el.previousElementSibling&&translate(heading)===labels['Lịch sử trả giá']
}
function updateAttribute(el,attr){
 const old=el.getAttribute(attr);
 if(!old)return;
 let next;
 if(attr==='alt'){
  if(!el.matches('.sl-thumb img'))return;
  next=translate(old);
 }else if(attr==='aria-label'&&el.classList.contains('sl-photo')){
  // Translate just the fixed command. The rest is the original product name.
  next=old.replace(/^Xem chi tiết /,'View details for ').replace(/^Xem ảnh lớn của /,'Enlarge photo of ');
 }else next=translate(old);
 if(next!==old)el.setAttribute(attr,next)
}
const attrs=['aria-label','title','placeholder','alt'];
function walk(node){
 if(node.nodeType===3){
  const el=node.parentElement;
  if(!el||sellerText(el))return;
  const value=translate(node.data);
  if(value===node.data)return;
  // The native option value otherwise defaults to its displayed text.
  if(el.tagName==='OPTION'&&!el.hasAttribute('value'))el.value=el.value;
  node.data=value;
  return
 }
 if(node.nodeType!==1||node.matches(skip))return;
 for(const attr of attrs)if(node.hasAttribute(attr))updateAttribute(node,attr);
 for(let child=node.firstChild;child;child=child.nextSibling)walk(child)
}

export function start(root){
 const scope=root.querySelector('.sl-wrap')||root;
 root.lang='en';
 walk(scope);
 const observer=new MutationObserver(records=>{
  for(const {type,target,addedNodes,attributeName} of records){
   if(!scope.contains(target))continue;
   const el=target.nodeType===1?target:target.parentElement;
   if(!el||el.closest(skip))continue;
   if(type==='attributes')updateAttribute(target,attributeName);
   else if(type==='characterData')walk(target);
   else for(const child of addedNodes)if(child.parentNode===target)walk(child)
  }
 });
 observer.observe(scope,{childList:true,subtree:true,attributes:true,attributeFilter:attrs});
 return ()=>observer.disconnect()
}
