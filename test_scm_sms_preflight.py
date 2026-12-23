"""The standalone eOTP preflight has no network access in these tests."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import unittest
from unittest.mock import Mock, patch

import scm_sms_preflight as check


KEY = 'eo_live_'+'k'*16
SECRET = 'eo_sec_'+'s'*32
PHONE = '+84901888484'
TOKEN = '0123456789abcdef'*2
CODE = '041322'
SENT = dict(ok=True, request_id=TOKEN, status='sent', channel='sms', sent_channels=['sms'],
            expires_in=300, code_type='digits', phone_e164=PHONE, cost=0, currency='VND',
            sandbox=True, sandbox_code=CODE)
VERIFIED = dict(ok=True, verified=True)


class Probe(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,
            {'SCM_EOTP_API_KEY': KEY, 'SCM_EOTP_SECRET_KEY': SECRET}, clear=True))
        self.connect = self.enterContext(patch.object(check, 'HTTPSConnection'))
        self.send, self.verify = Mock(), Mock()

    def run_check(self, start=SENT, end=VERIFIED, send_status=200, verify_status=200):
        self.connect.reset_mock()
        self.send.reset_mock()
        self.verify.reset_mock()
        self.connect.side_effect = [self.send, self.verify]
        for client, status, data in [(self.send, send_status, start), (self.verify, verify_status, end)]:
            response = client.getresponse.return_value
            response.status = status
            response.read.return_value = data if type(data) is bytes else json.dumps(data).encode()
        return check.probe()

    def test_send_and_verify_are_bound_to_the_sandbox_only(self):
        for enabled in [None, '1']:
            if enabled:
                os.environ.update(SCM_EOTP_ENABLED=enabled, SCM_EOTP_DAILY_LIMIT='1')
            self.assertEqual(self.run_check(), 'sandbox_verified')
            self.assertEqual(self.connect.call_count, 2)
            for call in self.connect.call_args_list:
                self.assertEqual(call.args, ('eotp.com.vn',))
                self.assertTrue(0 < call.kwargs['timeout'] <= 5)
            for client, operation, expected in [
                (self.send, 'send', dict(phone=PHONE, channel='sms', sandbox=True)),
                (self.verify, 'verify', dict(request_id=TOKEN, code=CODE, phone=PHONE)),
            ]:
                client.set_debuglevel.assert_called_once_with(0)
                client.close.assert_called_once()
                client.request.assert_called_once()
                args, kwargs = client.request.call_args
                self.assertEqual(args, ('POST', '/api/v1/otp/'+operation))
                self.assertEqual(kwargs['headers'], {'Content-Type': 'application/json',
                                                   'X-Api-Key': KEY, 'X-Api-Secret': SECRET})
                self.assertEqual(json.loads(kwargs['body']), expected)
                if operation == 'send':
                    self.assertIs(json.loads(kwargs['body'])['sandbox'], True)

    def test_missing_or_invalid_keys_never_connect(self):
        for name in ['SCM_EOTP_API_KEY', 'SCM_EOTP_SECRET_KEY']:
            with patch.dict(os.environ):
                del os.environ[name]
                self.assertEqual(check.probe(), 'missing_credentials')
            with patch.dict(os.environ, {name: 'incorrect'}):
                self.assertEqual(check.probe(), 'invalid_credentials')
        self.connect.assert_not_called()

    def test_never_verify_a_live_or_incompatible_request(self):
        for changes in [
            dict(sandbox=False), dict(sandbox=1), dict(sandbox='true'), dict(test_mode=True),
            dict(esms_code='test'), dict(status='failed'), dict(cost=1), dict(cost_vnd=1),
            dict(channel='zalo'), dict(sent_channels=['voice']), dict(phone_e164='+84912345678'),
            dict(expires_in=900), dict(code_type='alnum'), dict(request_id='bad'),
            dict(sandbox_code='1234'), dict(sandbox_code='12345６'), dict(sandbox_code=123456),
        ]:
            self.assertEqual(self.run_check(dict(SENT, **changes)), 'sandbox_mismatch')
            self.assertEqual(self.connect.call_count, 1)
        for field in ('phone_e164', 'sandbox', 'sandbox_code', 'request_id'):
            body = dict(SENT)
            del body[field]
            self.assertEqual(self.run_check(body), 'sandbox_mismatch')
            self.verify.request.assert_not_called()
        self.assertEqual(self.run_check({'ok': False}), 'sandbox_rejected')

    def test_strict_verified_response_only(self):
        for changes in [dict(verified=False),dict(ok=False),dict(verified=1),dict(ok='true'),
                        dict(error='expired'),dict(phone_e164='+84912345678'),dict(request_id='a'*32),
                        dict(sandbox=False),dict(test_mode=True)]:
            self.assertEqual(self.run_check(end=dict(VERIFIED, **changes)), 'verify_failed')
        self.assertEqual(self.run_check(end={'ok': True}), 'verify_failed')

    def test_no_redirects_or_retries_and_bounded_responses(self):
        for status, expected in [(307, 'sandbox_rejected'), (401, 'auth_failed'), (403, 'sandbox_rejected'),
                                 (429, 'rate_limited'), (503, 'unavailable')]:
            self.assertEqual(self.run_check(send_status=status), expected)
            self.assertEqual(self.connect.call_count, 1)
            self.assertEqual(self.run_check(verify_status=status),
                             'verify_failed' if expected == 'sandbox_rejected' else expected)
            self.assertEqual(self.connect.call_count, 2)
        for body in (b'not-json', b'x'*17000):
            self.assertEqual(self.run_check(start=body), 'unavailable')
            self.assertEqual(self.run_check(end=body), 'unavailable')

    def test_exceptions_and_sensitive_responses_are_silent(self):
        message = ' '.join([CODE, TOKEN, PHONE, KEY, SECRET])
        captured = StringIO()
        with self.assertNoLogs(level='DEBUG'), redirect_stdout(captured), redirect_stderr(captured):
            self.assertEqual(self.run_check(start={'ok': False,'error': message}), 'sandbox_rejected')
            self.assertEqual(self.run_check(end={'ok': False,'error': message}), 'verify_failed')
            self.verify.getresponse.side_effect = TimeoutError(message)
            self.assertEqual(self.run_check(), 'unavailable')
            self.assertEqual(self.connect.call_count, 2)
            self.send.getresponse.side_effect = OSError(message)
            self.assertEqual(self.run_check(), 'unavailable')
            self.assertEqual(self.connect.call_count, 1)
        self.assertEqual(captured.getvalue(), '')
