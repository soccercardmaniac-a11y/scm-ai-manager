"""Transactional receipts for confirmed buy-now payment timeouts only.

The retail scheduler owns order eligibility, cancellation verification and
durable idempotency. No customer lookup, storage or delivery during rendering.
"""
import re

import scm_contact
import scm_outbid
from scm_identity import HOST


_CONTACT = 'https://m.me/scmhobbystore'
_ACCOUNT = HOST + '/account'
_NUMBER = re.compile(r'#?([1-9][0-9]{0,18})')
_EVENT = re.compile(r'[a-zA-Z0-9_-]{1,128}')


def _address(value):
    address = scm_contact.normalized(value)
    # A masked recipient from an abbreviated order is not a destination.
    return address if address and '*' not in address else None


def _number(order):
    # The internal order ID is not the number on a customer's receipt.
    number = None
    for field in ('name', 'order_number'):
        raw = order.get(field)
        if raw in (None, ''):
            continue
        if type(raw) not in (int, str):
            return None
        match = _NUMBER.fullmatch(str(raw))
        if not match or (number and number != match[1]):
            return None
        number = match[1]
    return number


def prepare(order):
    """Return one normalized checkout address and a deterministic message."""
    if type(order) is not dict:
        return None
    to = _address(order.get('email'))
    number = _number(order)
    if not to or not number:
        return None
    headline = f'Đơn hàng #{number} đã được hủy'
    subject = f'SCM Hobby Store · Đơn #{number} đã hết hạn thanh toán'
    why = ('Sau 15 phút kể từ khi bạn đặt hàng, SCM vẫn chưa ghi nhận thanh toán '
           'nên đã tự động hủy đơn.')
    stop = 'Vui lòng không chuyển khoản cho đơn này.'
    help_text = (f'Nếu tài khoản ngân hàng đã bị trừ tiền, bạn đừng chuyển lại. '
                 f'Hãy nhắn cho SCM kèm mã đơn #{number} để cửa hàng kiểm tra giao dịch.')
    text = '\n'.join([
        'SCM Hobby Store', '', headline, why, stop, '', help_text,
        'Nhắn cho SCM', _CONTACT, '', 'Xem đơn hàng của bạn', _ACCOUNT,
    ])
    # The only variable customer-facing value is the validated decimal label.
    html = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{subject}</title></head>
<body style="margin:0;background:#f1f5fa;color:#102443;font:16px/1.5 Arial,Helvetica,sans-serif">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all">{stop}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#f1f5fa">
<tr><td align="center" style="padding:24px 10px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#ffffff" style="max-width:560px;border-radius:16px">
<tr><td bgcolor="#09172c" style="padding:16px 22px;color:#fff;font-size:17px;font-weight:bold;border-radius:16px 16px 0 0;border-bottom:3px solid #53e1ef">
<span style="color:#58e6f0;font-size:20px">SCM</span> Hobby Store</td></tr>
<tr><td style="padding:24px 22px">
<h1 style="font-size:24px;line-height:32px;color:#0b1e38;margin:0 0 12px">{headline}</h1>
<p style="margin:0 0 12px">{why}</p>
<p style="margin:0 0 20px"><strong>{stop}</strong></p>
<p style="margin:0 0 18px;color:#364962">{help_text}</p>
<a href="{_CONTACT}" style="display:inline-block;background:#085dcc;color:#fff;text-decoration:none;font-weight:bold;padding:12px 22px;border-radius:24px">Nhắn cho SCM</a>
</td></tr>
<tr><td style="padding:16px 22px;border-top:1px solid #e3ebf4;font-size:14px">
<a href="{_ACCOUNT}" style="color:#0853b7">Xem đơn hàng của bạn</a>
</td></tr></table></td></tr></table></body></html>"""
    return to, dict(subject=subject, text=text, html=html)


def provider():
    config = scm_outbid._config()
    return config[0] if config and config[0] in ('resend', 'gmail') else ''


def ready():
    return bool(scm_outbid.available())


def send(to, mail, event):
    """Use the existing sender only. Never fail over an uncertain submission."""
    if (not to or _address(to) != to or type(event) is not str or not _EVENT.fullmatch(event)
            or type(mail) is not dict or set(mail) != {'subject', 'text', 'html'}
            or not all(type(v) is str and v for v in mail.values())
            or '\n' in mail['subject'] or '\r' in mail['subject']):
        return 'failed'
    config = scm_outbid._config()
    if not config or config[0] not in ('resend', 'gmail'):
        return 'failed'
    if not ready():
        return 'retry'
    mode, sender, secret = config
    deliver = scm_outbid._resend if mode == 'resend' else scm_outbid._gmail
    try:
        outcome = deliver(sender, secret, to, mail, event)
    except Exception:
        # Gmail may already have accepted the message. Only Resend can
        # deduplicate a retry of the same payload by the same event key.
        return 'retry' if mode == 'resend' else 'unknown'
    return outcome if outcome in ('sent', 'failed', 'retry', 'unknown') else 'unknown'
