"""SCM auction mail. Only public item details belong in a message."""
from datetime import datetime, timedelta, timezone
from html import escape
import re
from unicodedata import normalize


_VN = timezone(timedelta(hours=7))
_SCM = re.compile(r'https://(?:(?:www\.)?scmhobbystore\.com|scm-ai-manager\.onrender\.com)/[^\s\x00-\x1f\x7f<>"\\]*')
_CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]')


def render(*, title: str, price: int, minimum: int | None, stop: int, url: str,
           image: str | None, preferences: str, lang: str = 'vi', reminder: bool = False) -> dict:
    """Render HTML and plain text with the same links. Opening a URL never bids."""
    from scm_auctions import LIMIT
    if not all(_SCM.fullmatch(link) for link in (url, preferences)):
        raise ValueError('mail_link')
    en = lang == 'en'
    locale = 'en' if en else 'vi'
    title = ' '.join(_CONTROL.sub(' ', normalize('NFC', title)).split())[:155].strip()
    title = title or ('SCM auction' if en else 'Phiên đấu giá SCM')
    headline = 'You’ve been outbid' if en else 'Bạn đã bị vượt giá'
    if reminder:
        headline = 'Your auction ends soon' if en else 'Phiên bạn theo dõi sắp kết thúc'
    subject = headline + ' · ' + title
    if len(subject) > 76:
        subject = subject[:75].rstrip() + '…'
    auction = 'AUCTIONS' if en else 'ĐẤU GIÁ'
    current = 'Current bid' if en else 'Giá hiện tại'
    next_bid = 'Minimum next bid' if en else 'Giá tối thiểu'
    closing = 'Ends' if en else 'Kết thúc'
    zone = 'Vietnam time' if en else 'giờ Việt Nam'
    manage = 'Manage email notifications' if en else 'Quản lý thông báo email'
    reason = ('You received this email because you bid on this item at SCM Hobby Store.' if en else
              'Bạn nhận được email này vì đã đặt giá trong phiên đấu giá tại SCM Hobby Store.')
    action = 'Bid again' if en else 'Đặt giá lại'
    lead = ('Another bidder is in the lead. You can raise your maximum bid before the auction ends.' if en else
            'Người khác đang dẫn đầu. Bạn có thể nâng giá tối đa trước khi phiên kết thúc.')
    hint = ('Check the latest price on SCM. Your bid is placed only when you confirm it.' if en else
            'Giá có thể thay đổi. SCM chỉ ghi nhận lượt đặt giá sau khi bạn xác nhận.')
    can_bid = not reminder and minimum is not None and minimum <= LIMIT
    if reminder:
        action = 'View auction' if en else 'Xem phiên đấu giá'
        lead = ('The auction you saved is in its last 10 minutes.' if en else
                'Phiên đấu giá bạn đang theo dõi đã bước vào 10 phút cuối.')
        manage = 'Manage auction reminders' if en else 'Quản lý lời nhắc'
        reason = ('You requested this auction reminder on SCM Hobby Store.' if en else
                  'Bạn nhận được email này vì đã bật nhắc phiên tại SCM Hobby Store.')
    elif not can_bid:
        action = 'View auction' if en else 'Xem phiên đấu giá'
        lead = ('Another bidder is in the lead.' if en else 'Người khác đang dẫn đầu.')
        hint = ('This auction has reached the bidding limit.' if en else 'Phiên này đã đạt giới hạn đặt giá.')

    def money(n):
        number = f'{n:,}'
        return number + '₫' if en else number.replace(',', '.') + '₫'

    end = datetime.fromtimestamp(stop, _VN).strftime('%H:%M:%S · %d/%m/%Y')
    bid = money(price)
    preview = f'{current} {bid} · {closing} {end} ({zone})'
    text = '\n'.join([
        'SCM Hobby Store', '', headline, lead, '', title, f'{current}  {bid}',
        *([f'{next_bid}  {money(minimum)}'] if can_bid else []),
        f'{closing}  {end} ({zone})', '', action, url, hint, '', reason, manage, preferences,
    ])
    photo = ''
    if image and _SCM.fullmatch(image):
        photo = f"""<td class="photo" width="108" valign="middle" style="width:108px;padding-right:18px">
<img src="{escape(image)}" alt="" width="108" style="display:block;width:100%;height:auto;max-height:165px;object-fit:contain;border:0;border-radius:6px">
</td>"""

    def row(label, value):
        return f"""<tr>
<td style="padding:7px 6px 7px 0;font-size:14px;color:#52627a;line-height:20px">{label}</td>
<td align="right" style="padding:7px 0;font-size:15px;line-height:20px;color:#102443;font-weight:bold">{value}</td>
</tr>"""

    minimum_row = row(next_bid, money(minimum)) if can_bid else ''
    end_row = row(closing, end + f'<br><span style="color:#52627a;font-size:13px;font-weight:normal">{zone}</span>')
    html = f"""<!doctype html>
<html lang="{locale}"><head><meta charset="utf-8">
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
<div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all">{preview}</div>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" bgcolor="#f1f5fa">
<tr><td class="outer" align="center" style="padding:26px 12px">
<!--[if mso]><table role="presentation" width="560" align="center"><tr><td><![endif]-->
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" bgcolor="#ffffff" style="max-width:560px;border-radius:16px">
<tr><td bgcolor="#09172c" style="padding:18px 20px;border-radius:16px 16px 0 0;border-bottom:3px solid #53e1ef">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"><tr>
<td style="font-size:16px;color:white;font-weight:bold"><span style="color:#58e6f0;font-size:19px">SCM</span> Hobby Store</td>
<td align="right" style="font-size:11px;letter-spacing:1px;color:#afc7e3;font-weight:bold">{auction}</td>
</tr></table></td></tr>
<tr><td class="inner" style="padding:28px 30px 22px">
<h1 class="headline" style="margin:0 0 8px;font-size:30px;line-height:38px;color:#0b1e38">{headline}</h1>
<p style="margin:0 0 22px;font-size:16px;line-height:24px;color:#455b77;text-wrap:pretty">{lead}</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="table-layout:fixed">
<tr>{photo}<td valign="middle" style="word-wrap:break-word;overflow-wrap:anywhere">
<a href="{escape(url)}" style="text-decoration:none;color:#102443;font-size:17px;line-height:23px;font-weight:bold;text-wrap:balance">{escape(title)}</a>
<p style="margin:14px 0 3px;color:#52627a;font-size:14px;line-height:18px">{current}</p>
<strong class="amount" style="font-size:26px;color:#075bc9;line-height:32px;overflow-wrap:anywhere">{bid}</strong>
</td></tr></table>
<table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="border-top:1px solid #dce6f0;margin:18px 0 14px">
{minimum_row}{end_row}</table>
<table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0">
<tr><td bgcolor="#085dcc" align="center" style="border-radius:26px;mso-padding-alt:14px 22px">
<a href="{escape(url)}" style="display:block;padding:14px 12px;color:#ffffff;font-size:17px;line-height:22px;font-weight:bold;text-decoration:none;border-radius:26px">{action}</a>
</td></tr></table>
<p style="text-align:center;margin:14px 0 0;color:#52627a;font-size:13px;line-height:20px">{hint}</p>
</td></tr>
<tr><td align="center" style="border-top:1px solid #e3ebf4;padding:16px 24px 20px;font-size:13px;line-height:20px;color:#52627a">
{reason}<br><a href="{escape(preferences)}" style="color:#0853b7;text-decoration:underline;display:inline-block;padding:6px 0">{manage}</a>
</td></tr></table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table></body></html>"""
    return dict(subject=subject, html=html, text=text)
