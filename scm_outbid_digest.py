"""One transactional summary for a single bidder's still-open outbid items."""
from datetime import datetime
from html import escape
from unicodedata import normalize

from scm_identity import HOST
from scm_outbid_template import _CONTROL, _VN


def render(rows):
    """Accept public item fields only. Call after the per-recipient eligibility check."""
    import scm_auctions
    import scm_desk
    import scm_outbid

    if not 1 <= len(rows) <= 39:
        raise ValueError('mail_size')
    seen = set()
    for row in rows:
        share = row['share_id']
        if (type(share) is not int or not 0 < share < scm_desk.SHARE_LIMIT - scm_desk.SHARE_OFFSET
                or share in seen):
            raise ValueError('mail_link')
        seen.add(share)
        if type(row['price']) is not int or not 0 < row['price'] <= scm_auctions.LIMIT:
            raise ValueError('mail_price')
    if len(rows) == 1:
        return scm_outbid._render(rows[0])

    en = rows[0]['lang'] == 'en'
    locale = 'en' if en else 'vi'
    root = HOST + '/dau-gia?'
    suffix = '&lang=en' if en else ''
    prefs = root + 'thong-bao=1' + suffix
    subject = (f'You’ve been outbid on {len(rows)} items' if en else
               f'Bạn đã bị vượt giá ở {len(rows)} phiên đấu giá')
    lead = ('The auctions ending soonest are listed first. All times are in Vietnam time.' if en else
            'Phiên sắp kết thúc được xếp trước. Thời gian hiển thị theo giờ Việt Nam.')
    current = 'Current bid' if en else 'Giá hiện tại'
    minimum = 'Minimum next bid' if en else 'Giá tối thiểu tiếp theo'
    ends = 'Ends' if en else 'Kết thúc'
    limit = 'Bidding limit reached' if en else 'Đã chạm giới hạn đặt giá'
    hint = ('Prices may change. A bid is placed only when you confirm it on SCM.' if en else
            'Giá có thể thay đổi. SCM chỉ ghi nhận lượt đặt giá sau khi bạn xác nhận trên web.')
    reason = ('You received this email because you bid on these items at SCM Hobby Store.' if en else
              'Bạn nhận được email này vì đã tham gia các phiên đấu giá trên tại SCM Hobby Store.')
    manage = 'Manage email notifications' if en else 'Quản lý thông báo email'

    def money(amount):
        number = f'{amount:,}'
        return (number if en else number.replace(',', '.')) + '₫'

    plain = ['SCM Hobby Store', subject, lead, '']
    cards = []
    for row in sorted(rows, key=lambda r: (r['stop'], r['share_id'])):
        code = str(scm_desk.SHARE_OFFSET + row['share_id'])
        url = root + 'page=' + code + suffix
        image = scm_desk.SERVICE + '/share/' + code + '.jpg'
        name = ' '.join(_CONTROL.sub(' ', normalize('NFC', row['title'])).split())[:155].strip()
        name = name or ('SCM auction' if en else 'Phiên đấu giá SCM')
        end = datetime.fromtimestamp(row['stop'], _VN).strftime('%H:%M:%S · %d/%m/%Y')
        price = money(row['price'])
        next_price = row['price'] + scm_auctions.increment(row['price'])
        if next_price <= scm_auctions.LIMIT:
            action = 'Bid again' if en else 'Đặt giá lại'
            floor = minimum + '  ' + money(next_price)
        else:
            action = 'View auction' if en else 'Xem phiên đấu giá'
            floor = limit
        plain.extend([name, f'{ends}  {end}', f'{current}  {price}', floor, action, url, ''])
        cards.append(f"""<tr>
<td width="84" valign="top" style="padding:18px 10px 18px 0;border-top:1px solid #dae4ee">
<img src="{escape(image)}" alt="" width="84" style="display:block;width:100%;height:auto;border-radius:6px"></td>
<td style="padding:16px 0;border-top:1px solid #dae4ee;overflow-wrap:anywhere;word-wrap:break-word;color:#415571;font-size:14px;line-height:21px">
<strong style="color:#102443;font-size:16px">{escape(name)}</strong><br>
{ends} &nbsp;{end}<br>
{current} &nbsp;<b style="color:#075bc9;font-size:17px">{price}</b><br>
{floor}<br>
<a href="{escape(url)}" style="display:inline-block;margin-top:9px;padding:10px 18px;border-radius:24px;background:#085dcc;color:#fff;font-weight:bold;text-decoration:none">{action}</a>
</td></tr>""")
    plain.extend([hint, '', reason, manage, prefs])
    html = f"""<!doctype html><html lang="{locale}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{subject}</title></head>
<body style="margin:0;background:#f1f5fa;color:#102443;font-family:Arial,Helvetica,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#f1f5fa"><tr><td align="center" style="padding:16px 6px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#ffffff" style="max-width:580px;border-radius:16px">
<tr><td bgcolor="#09172c" style="padding:16px 18px;border-radius:16px 16px 0 0;border-bottom:3px solid #53e1ef;font-size:17px;font-weight:bold;color:#fff">
<span style="color:#58e6f0">SCM</span> Hobby Store</td></tr>
<tr><td style="padding:20px 16px 0">
<h1 style="margin:0;font-size:24px;line-height:31px">{subject}</h1>
<p style="margin:8px 0 18px;font-size:15px;line-height:22px;color:#415571">{lead}</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="table-layout:fixed">{''.join(cards)}</table></td></tr>
<tr><td style="border-top:1px solid #dae4ee;padding:16px;font-size:13px;color:#52627a;line-height:20px">
{hint}<br>{reason}<br><a href="{escape(prefs)}" style="color:#0853b7;display:inline-block;padding:8px 0">{manage}</a>
</td></tr></table></td></tr></table></body></html>"""
    return dict(subject=subject, text='\n'.join(plain), html=html)
