"""Bilingual retail offer email. Links open the account, never a transaction."""
from datetime import datetime
from html import escape
import re
from unicodedata import normalize

from scm_identity import HOST
from scm_outbid_template import _CONTROL, _VN


_INBOX = {'incoming', 'buyer_counter', 'buyer_decline', 'buyer_accept', 'manual'}
_CLOSED = {'shop_decline', 'buyer_decline', 'expired', 'lapsed'}
_PAYMENT = {'shop_accept', 'accepted', 'ready', 'buyer_accept', 'manual'}


def _clean(value):
    return ' '.join(_CONTROL.sub(' ', normalize('NFC', value or '')).split())


def _photo(image):
    # Only the store's own public product files, with an optional numeric version.
    from scm_shipping_orders import _CDN
    if type(image) is not str or len(image) > 1024:
        return ''
    path, _, query = image.partition('?')
    if not path.startswith('https://') or not _CDN.fullmatch(path):
        return ''
    return path + ('?' + query if re.fullmatch(r'v=[0-9]{1,20}', query) else '')


def _copy(kind, manual, t):
    """Headline, explanatory copy, action and next step, from the recipient's side."""
    view = t('Xem đề nghị', 'View offer')
    history = t('Bạn có thể xem lại đề nghị này trong mục “Tất cả”.', 'You can find this offer under “All”.')
    check = t('Đăng nhập bằng tài khoản đã trả giá để xem chi tiết.',
              'Sign in with the account you used to make this offer.')
    if kind == 'created':
        return (t('Bạn đã gửi Offer', 'Your offer was sent'),
                t('SCM đã nhận được đề nghị của bạn. Bạn có thể theo dõi phản hồi trong mục Trả giá của tôi.',
                  'SCM received your offer. You can track the response in My offers.'),
                view, t('Đề nghị này chưa giữ hàng cho bạn.', 'This offer does not reserve the item.'))
    if kind in ('incoming', 'buyer_counter', 'shop_counter'):
        if kind == 'incoming':
            title = t('Bạn có Offer mới', 'You have a new offer')
        elif kind == 'buyer_counter':
            title = t('Khách gửi Counter Offer', 'The buyer sent a counteroffer')
        else:
            title = t('SCM gửi Counter Offer', 'SCM sent a counteroffer')
        choices = (t('Bạn có thể chấp nhận hoặc từ chối mức giá của SCM trước khi hết hạn.',
                     'You can accept or decline SCM’s price before the counteroffer expires.')
                   if kind == 'shop_counter' else
                   t('Bạn có thể chấp nhận, từ chối hoặc đề xuất giá khác trước khi hết hạn.',
                     'You can accept, decline or suggest another price before the offer expires.'))
        return (title, choices,
                t('Xem và phản hồi', 'Review and respond'),
                t('Bạn sẽ xác nhận lựa chọn trong tài khoản SCM.',
                  'Confirm your choice in your SCM account.'))
    if kind in ('shop_decline', 'buyer_decline'):
        title = (t('SCM đã từ chối Offer', 'SCM declined your offer') if kind == 'shop_decline'
                 else t('Khách đã từ chối Counter Offer', 'The buyer declined your counteroffer'))
        return (title, t('Hai bên chưa thống nhất được giá. Đề nghị này đã kết thúc.',
                         'No price was agreed. This offer is now closed.'), view, history)
    if kind in ('shop_accept', 'accepted', 'ready'):
        title = {'shop_accept': t('SCM đã chấp nhận Offer', 'SCM accepted your offer'),
                 'accepted': t('Bạn đã chấp nhận Counter Offer', 'You accepted the counteroffer'),
                 'ready': t('Mã ưu đãi đã sẵn sàng', 'Your discount code is ready')}[kind]
        if manual and kind != 'ready':
            return (title, t('SCM đang chuẩn bị mã ưu đãi cho mức giá đã chốt. Vui lòng chờ mã trước khi đặt hàng.',
                             'SCM is preparing your discount code. Please wait for it before ordering.'),
                    view, check)
        return (title, t('Thẻ đã có trong Giỏ hàng. Chọn “Thanh toán” để tự động áp giá chốt. Kiểm tra tổng tiền trước khi đặt hàng.',
                         'Your card is in your cart. Select “Checkout” to apply the agreed price automatically. Check the total before placing the order.'),
                t('Xem giá đã chốt', 'View agreed price'),
                t('Phí giao hàng tính riêng. Thanh toán QR trong 15 phút từ khi đặt đơn và trước khi giá hết hạn.',
                  'Shipping is extra. Pay by QR within 15 minutes of ordering and before the price expires.'))
    if kind == 'buyer_accept':
        lead = (t('SCM cần chuẩn bị mã ưu đãi để khách có thể thanh toán theo giá đã chốt.',
                  'SCM needs to prepare a discount code so the buyer can pay the agreed price.') if manual else
                t('Khách có 12 giờ kể từ khi chấp nhận để thanh toán theo giá đã chốt.',
                  'The buyer has 12 hours from acceptance to pay the agreed price.'))
        return (t('Khách đã chấp nhận Counter Offer', 'The buyer accepted your counteroffer'), lead,
                view, t('Kiểm tra trạng thái thanh toán trước khi giao hàng.',
                        'Check payment status before shipping.'))
    if kind == 'manual':
        return (t('Cần tạo mã cho Offer đã chốt', 'An accepted offer needs a code'),
                t('Tạo mã ưu đãi dùng một lần trên Sapo, sau đó nhập mã trong mục Quản lý trả giá.',
                  'Create a single-use code in Sapo, then enter it in Incoming offers.'),
                t('Quản lý trả giá', 'Manage offers'),
                t('Kiểm tra đúng khách hàng, phân loại và số tiền giảm trước khi xác nhận.',
                  'Verify the buyer, item option and discount before confirming.'))
    if kind == 'review':
        return (t('SCM đang kiểm tra giao dịch', 'SCM is reviewing your transaction'),
                t('Nếu bạn đã chuyển khoản, vui lòng không chuyển lại.',
                  'If you have already paid, please do not pay again.'), view, check)
    if kind == 'expired':
        return (t('Offer đã hết hạn', 'This offer has expired'),
                t('Đã hết thời hạn phản hồi. Mỗi tài khoản chỉ được trả giá một lần cho mỗi phân loại sản phẩm.',
                  'The response window has closed. Each account can make one offer per item option.'),
                view, history)
    if kind == 'lapsed':
        return (t('Hết hạn thanh toán theo giá đã chốt', 'Your agreed price has expired'),
                t('Vui lòng không chuyển khoản cho đề nghị này. Nếu đã thanh toán, hãy liên hệ SCM để kiểm tra.',
                  'Please do not pay for this offer. If you have already paid, contact SCM so we can check.'),
                view, history)
    raise ValueError('offer_mail_kind')


def render(row):
    kind = row['kind']
    en = row.get('lang') == 'en'

    def t(vi, english):
        return english if en else vi

    def money(value):
        number = f'{value:,}'
        return (number if en else number.replace(',', '.')) + '₫'

    headline, lead, action, hint = _copy(kind, row.get('manual'), t)
    shop = kind in _INBOX
    url = HOST + '/account' + t('', '?lang=en') + ('#scm-offers-inbox' if shop else '#scm-offers')
    manage = t('Quản lý email trả giá', 'Manage offer emails')
    reason = (t('Bạn nhận được email này vì phụ trách xử lý trả giá tại SCM Hobby Store.',
                'You received this email because you manage this offer at SCM Hobby Store.') if shop else
              t('Bạn nhận được email này vì đã trả giá tại SCM Hobby Store.',
                'You received this email because you made an offer at SCM Hobby Store.'))
    title = _clean(row['title'])[:220] or t('Sản phẩm SCM', 'SCM product')
    option = _clean(row.get('option'))[:120]
    item = title + (' · ' + option if option else '')
    variant = (f'<div style="margin-top:3px;color:#52627a;font-size:14px;line-height:20px">{escape(option)}</div>'
               if option else '')
    subject = headline + ' · ' + item
    if len(subject) > 76:
        subject = subject[:75].rstrip() + '…'
    current = t('Giá đề nghị', 'Offer price')
    if kind in _PAYMENT or kind == 'lapsed':
        current = t('Giá đã chốt', 'Agreed price')
    elif kind in ('shop_counter', 'buyer_counter'):
        current = t('Giá đề xuất mới', 'New offer price')
    amount = money(row['price'])
    details = [(t('Giá niêm yết', 'List price'), money(row['listed']), '')]
    if kind in ('shop_counter', 'buyer_counter') and row.get('previous'):
        details.append((t('Giá trước đó', 'Previous offer'), money(row['previous']), ''))
    if kind not in ('shop_decline', 'buyer_decline', 'review'):
        deadline = t('Hạn phản hồi', 'Reply by')
        if kind in _PAYMENT:
            deadline = t('Hạn thanh toán', 'Pay by')
        elif kind in _CLOSED:
            deadline = t('Hết hạn lúc', 'Expired at')
        end = datetime.fromtimestamp(row['expires'], _VN).strftime('%H:%M · %d/%m/%Y')
        details.append((deadline, end, t('giờ Việt Nam', 'Vietnam time')))
    preview = f'{current} {amount} · {item}'
    text = '\n'.join(['SCM Hobby Store', '', headline, lead, '', item, f'{current}  {amount}',
                      *[f'{label}  {value}' + (f' ({zone})' if zone else '') for label, value, zone in details],
                      '', action, url, hint, '', reason, manage, url])
    photo = ''
    image = _photo(row.get('image'))
    if image:
        photo = f"""<td class="photo" width="108" valign="middle" style="width:108px;padding-right:18px">
<img src="{escape(image)}" alt="" width="108" style="display:block;width:100%;height:auto;max-height:165px;object-fit:contain;border:0;border-radius:6px">
</td>"""

    def display_zone(zone):
        if zone:
            return f'<br><span style="color:#52627a;font-size:13px;font-weight:normal">{zone}</span>'
        return ''

    rows = ''.join(f"""<tr>
<td style="padding:7px 6px 7px 0;font-size:14px;color:#52627a;line-height:20px">{label}</td>
<td align="right" style="padding:7px 0;font-size:15px;line-height:20px;color:#102443;font-weight:bold">{value}{display_zone(zone)}</td>
</tr>""" for label, value, zone in details)
    html = f"""<!doctype html>
<html lang="{t('vi', 'en')}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(subject)}</title>
<style>
@media only screen and (max-width:480px){{
  .outer{{padding:8px!important}} .inner{{padding:20px 16px!important}}
  .photo{{width:76px!important;padding-right:12px!important}}
  .headline{{font-size:25px!important;line-height:32px!important}}
  .amount{{font-size:22px!important;line-height:28px!important}}
}}
</style></head>
<body style="margin:0;padding:0;background:#f1f5fa;color:#102443;font-family:Arial,Helvetica,sans-serif">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all">{escape(preview)}</div>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" bgcolor="#f1f5fa">
<tr><td class="outer" align="center" style="padding:26px 12px">
<!--[if mso]><table role="presentation" width="560" align="center"><tr><td><![endif]-->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" bgcolor="#ffffff" style="max-width:560px;border-radius:16px">
<tr><td bgcolor="#09172c" style="padding:18px 20px;border-radius:16px 16px 0 0;border-bottom:3px solid #53e1ef">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"><tr>
<td style="font-size:16px;color:white;font-weight:bold"><span style="color:#58e6f0;font-size:19px">SCM</span> Hobby Store</td>
<td align="right" style="font-size:11px;letter-spacing:1px;color:#afc7e3;font-weight:bold">{t('TRẢ GIÁ', 'OFFERS')}</td>
</tr></table></td></tr>
<tr><td class="inner" style="padding:28px 30px 22px">
<h1 class="headline" style="margin:0 0 8px;font-size:30px;line-height:38px;color:#0b1e38">{headline}</h1>
<p style="margin:0 0 22px;font-size:16px;line-height:24px;color:#455b77;text-wrap:pretty">{lead}</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="table-layout:fixed">
<tr>{photo}<td valign="middle" style="word-wrap:break-word;overflow-wrap:anywhere">
<a href="{escape(url)}" style="text-decoration:none;color:#102443;font-size:17px;line-height:23px;font-weight:bold;text-wrap:balance">{escape(title)}</a>{variant}
<p style="margin:14px 0 3px;color:#52627a;font-size:14px;line-height:18px">{current}</p>
<strong class="amount" style="font-size:26px;color:#075bc9;line-height:32px;overflow-wrap:anywhere">{amount}</strong>
</td></tr></table>
<table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="border-top:1px solid #dce6f0;margin:18px 0 14px">
{rows}</table>
<table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0">
<tr><td bgcolor="#085dcc" align="center" style="border-radius:26px;mso-padding-alt:14px 22px">
<a href="{escape(url)}" style="display:block;padding:14px 12px;color:#ffffff;font-size:17px;line-height:22px;font-weight:bold;text-decoration:none;border-radius:26px">{action}</a>
</td></tr></table>
<p style="text-align:center;margin:14px 0 0;color:#52627a;font-size:13px;line-height:20px">{hint}</p>
</td></tr>
<tr><td align="center" style="border-top:1px solid #e3ebf4;padding:16px 24px 20px;font-size:13px;line-height:20px;color:#52627a">
{reason}<br><a href="{escape(url)}" style="color:#0853b7;text-decoration:underline;display:inline-block;padding:6px 0">{manage}</a>
</td></tr></table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table></body></html>"""
    return dict(subject=subject, html=html, text=text)
