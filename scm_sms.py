"""Server-side eOTP VN adapter. See https://eotp.com.vn/docs/.

Configure six digits and a 300-second lifetime in the eOTP project. Those are
project settings, not send parameters. The caller reserves quota, deduplicates
locally and binds the accepted vendor ID to a single account and phone.
"""
import os
import re

import httpx


_BASE = 'https://eotp.com.vn/api/v1/otp/'
_CODE_LIFE = 300


def _config():
    if os.getenv('SCM_EOTP_ENABLED') != '1':
        return None
    limit = os.getenv('SCM_EOTP_DAILY_LIMIT', '')
    if not re.fullmatch('[1-9][0-9]{0,2}', limit) or int(limit) > 500:
        return None
    key = os.getenv('SCM_EOTP_API_KEY', '')
    secret = os.getenv('SCM_EOTP_SECRET_KEY', '')
    if not re.fullmatch('eo_live_[!-~]{16}', key) or not re.fullmatch('eo_sec_[!-~]{32}', secret):
        return None
    return key, secret, int(limit)


def ready() -> bool:
    """Only checks local configuration. Never probe a billable endpoint."""
    return _config() is not None


def daily_limit() -> int:
    config = _config()
    return config[-1] if config else 0


def _valid(phone, request_id):
    return (type(phone) is str and re.fullmatch('0[35789][0-9]{8}', phone)
            and type(request_id) is str and re.fullmatch('[0-9a-fA-F]{32}', request_id))


def _post(action, payload, trace=None):
    config = _config()
    if not config:
        return None
    headers = {'X-Api-Key': config[0], 'X-Api-Secret': config[1]}
    if trace:
        headers['X-Request-Id'] = trace
    try:
        # No redirects, environment proxies, or automatic retries. A timeout
        # can mean a provider already accepted the original billable request.
        timeout = httpx.Timeout(36 if action == 'send' else 8, connect=4)
        with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client:
            response = client.post(_BASE + action, headers=headers, json=payload)
            data = response.json()
        if (type(data) is not dict or data.get('sandbox', False) is not False
                or 'sandbox_code' in data or 'sandbox_result' in data
                or data.get('test_mode', False) is not False or data.get('esms_code') == 'test'):
            return None
        return response.status_code, data
    except Exception:
        # Never forward exception text, headers, codes, numbers or provider bodies.
        return None


def send(phone: str, request_id: str) -> dict | None:
    """Return the provider ID and usable lifetime on acceptance, never a delivery claim."""
    if not _valid(phone, request_id):
        return None
    reply = _post('send', dict(phone=phone, country_code='84', channel='sms', sandbox=False), request_id)
    if not reply:
        return None
    status, data = reply
    token = data.get('request_id')
    ttl = data.get('expires_in')
    # The documented synchronous example omits status and code_type.
    sent = data.get('sent_channels')
    if (status != 200 or data.get('ok') is not True or data.get('error')
            or data.get('phone_e164') != '+84'+phone[1:] or not _valid(phone, token)
            or data.get('channel', 'sms') != 'sms'
            or data.get('status', 'sent' if sent == ['sms'] else None) not in ('queued', 'sent')
            or sent not in (None, [], ['sms'])
            or data.get('code_type', 'digits') != 'digits' or data.get('otp_length', 6) != 6
            or type(ttl) is not int or not 60 <= ttl <= 900):
        return None
    return {'request_id': token, 'ttl': min(ttl, _CODE_LIFE)}


def verify(phone: str, request_id: str, code: str) -> bool | None:
    """Verify the server-stored live request. None means verification unavailable."""
    if not _valid(phone, request_id):
        return None
    if type(code) is not str or not re.fullmatch('[0-9]{6}', code):
        return False
    # eOTP checks the submitted phone against the request and returns 404 on
    # mismatch. Its normal success response contains only ok and verified.
    reply = _post('verify', dict(request_id=request_id, code=code, phone=phone, country_code='84'))
    if not reply:
        return None
    status, data = reply
    if data.get('ok') is False and (status, data.get('error')) in (
            (400, 'wrong_code'), (404, 'not_found'), (410, 'expired'), (429, 'too_many_attempts')):
        return False
    if status != 200 or data.get('ok') is not True or data.get('error'):
        return None
    if (data.get('request_id', request_id) != request_id
            or data.get('phone_e164', '+84'+phone[1:]) != '+84'+phone[1:]
            or data.get('phone', phone) not in (phone, '+84'+phone[1:])):
        return False
    return data['verified'] if type(data.get('verified')) is bool else None
