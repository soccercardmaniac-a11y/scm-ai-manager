"""Private, explicitly invoked eOTP sandbox check. See https://eotp.com.vn/docs/.

No production traffic, customer input, persistent state or live SMS settings.
A successful check consumes a sandbox request and does not prove SMS delivery.
"""
from contextlib import closing
from http.client import HTTPSConnection
import json
import os
import re


_HOST = 'eotp.com.vn'
_TEST_PHONE = '+84901888484'  # Documented eOTP test recipient.
_LIMIT = 16384


def _http_error(status, fallback):
    if status == 401:
        return 'auth_failed'
    if status == 429:
        return 'rate_limited'
    if status >= 500:
        return 'unavailable'
    return fallback


def probe() -> str:
    """Only 'sandbox_verified' means both sandbox checks passed."""
    key = os.getenv('SCM_EOTP_API_KEY', '')
    secret = os.getenv('SCM_EOTP_SECRET_KEY', '')
    if not key or not secret:
        return 'missing_credentials'
    if not re.fullmatch('eo_live_[!-~]{16}', key) or not re.fullmatch('eo_sec_[!-~]{32}', secret):
        return 'invalid_credentials'
    headers = {'Content-Type': 'application/json', 'X-Api-Key': key, 'X-Api-Secret': secret}
    try:
        # Direct TLS, no redirects, no retries. Keep the destination, channel,
        # sandbox guard and phone fixed even when live SMS is enabled elsewhere.
        with closing(HTTPSConnection(_HOST, timeout=5)) as client:
            client.set_debuglevel(0)
            body = json.dumps({'phone': _TEST_PHONE, 'channel': 'sms', 'sandbox': True})
            client.request('POST', '/api/v1/otp/send', body=body, headers=headers)
            response = client.getresponse()
            if response.status != 200:
                return _http_error(response.status, 'sandbox_rejected')
            raw = response.read(_LIMIT + 1)
            if len(raw) > _LIMIT:
                return 'unavailable'
            sent = json.loads(raw)
        if type(sent) is not dict or sent.get('ok') is not True or sent.get('error'):
            return 'sandbox_rejected'
        token, code = sent.get('request_id'), sent.get('sandbox_code')
        if (sent.get('sandbox') is not True or sent.get('test_mode', False) is not False
                or sent.get('esms_code') == 'test' or sent.get('phone_e164') != _TEST_PHONE
                or sent.get('channel', 'sms') != 'sms' or sent.get('sent_channels', ['sms']) != ['sms']
                or sent.get('status') != 'sent' or sent.get('code_type', 'digits') != 'digits'
                or sent.get('expires_in') != 300
                or any(sent.get(field, 0) != 0 for field in ('cost', 'cost_vnd', 'cost_usd_cents'))
                or type(token) is not str or not re.fullmatch('[0-9a-fA-F]{32}', token)
                or type(code) is not str or not re.fullmatch('[0-9]{6}', code)):
            return 'sandbox_mismatch'
        # Verification inherits sandbox behavior from the just-issued ID.
        # No external caller can select an ID, code, phone or project.
        with closing(HTTPSConnection(_HOST, timeout=5)) as client:
            client.set_debuglevel(0)
            body = json.dumps({'request_id': token, 'code': code, 'phone': _TEST_PHONE})
            client.request('POST', '/api/v1/otp/verify', body=body, headers=headers)
            response = client.getresponse()
            if response.status != 200:
                return _http_error(response.status, 'verify_failed')
            raw = response.read(_LIMIT + 1)
            if len(raw) > _LIMIT:
                return 'unavailable'
            checked = json.loads(raw)
        if (type(checked) is not dict or checked.get('ok') is not True or checked.get('verified') is not True
                or checked.get('error') or checked.get('sandbox', True) is not True
                or checked.get('test_mode', False) is not False or checked.get('esms_code') == 'test'
                or checked.get('request_id', token) != token or checked.get('phone_e164', _TEST_PHONE) != _TEST_PHONE
                or checked.get('phone', _TEST_PHONE) != _TEST_PHONE):
            return 'verify_failed'
        return 'sandbox_verified'
    except Exception:
        # No error body, response metadata, request content or exception text
        # may reach application logs, public health endpoints or persistent data.
        return 'unavailable'
