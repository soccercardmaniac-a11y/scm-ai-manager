"""eOTP VN transport tests. All HTTP requests go to an in-memory mock."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

import scm_sms as sms


ENV = dict(SCM_EOTP_ENABLED='1', SCM_EOTP_DAILY_LIMIT='12',
           SCM_EOTP_API_KEY='eo_live_'+'a'*16, SCM_EOTP_SECRET_KEY='eo_sec_'+'s'*32)
LOCAL_ID, VENDOR_ID = 'ab'*16, 'cd'*16
PHONE, CODE = '0900123456', '041322'
QUEUED = dict(ok=True, request_id=VENDOR_ID, status='queued',
              expires_in=300, code_type='digits', phone_e164='+84900123456')
VERIFIED = dict(ok=True, verified=True)
CLIENT = httpx.Client


class Transport(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ENV, clear=True))
        self.requests = []
        self.status, self.body, self.error = 200, QUEUED, None
        self.client = self.enterContext(patch.object(sms.httpx, 'Client', side_effect=self.make_client))

    def make_client(self, **kwargs):
        return CLIENT(transport=httpx.MockTransport(self.respond), **kwargs)

    def respond(self, request):
        self.requests.append(request)
        if self.error:
            raise self.error
        if self.status == 307:
            return httpx.Response(self.status, headers={'Location': 'https://example.invalid/'})
        if isinstance(self.body, bytes):
            return httpx.Response(self.status, content=self.body)
        return httpx.Response(self.status, json=self.body)

    def assert_disabled(self):
        self.assertFalse(sms.ready())
        self.assertEqual(sms.daily_limit(), 0)
        self.assertIsNone(sms.send(PHONE, LOCAL_ID))
        self.assertIsNone(sms.verify(PHONE, VENDOR_ID, CODE))
        self.client.assert_not_called()

    def test_explicit_enable_and_valid_credentials_and_budget(self):
        for key in ENV:
            with self.subTest(missing=key), patch.dict(os.environ):
                os.environ.pop(key)
                self.assert_disabled()
        for name, values in [
            ('SCM_EOTP_ENABLED', ['true', '0', 'yes', ' 1']),
            ('SCM_EOTP_DAILY_LIMIT', ['0', '501', '1000', '-1', '1.5', ' 1', '2\n', '０１', 'x']),
            ('SCM_EOTP_API_KEY', ['eo_test_'+'a'*16, 'eo_live_'+'b'*32, 'eo_live_'+'c'*15+'\n']),
            ('SCM_EOTP_SECRET_KEY', ['x'*32, 'eo_sec_'+'a'*31, 'eo_sec_'+' '*32]),
        ]:
            for value in values:
                with patch.dict(os.environ, {name: value}):
                    self.assert_disabled()
        for limit in [1, 12, 500]:
            with patch.dict(os.environ, SCM_EOTP_DAILY_LIMIT=str(limit)):
                self.assertTrue(sms.ready())
                self.assertEqual(sms.daily_limit(), limit)
        self.client.assert_not_called()

    def test_local_phone_single_request_and_six_ascii_digits(self):
        for number in ['0123456789', '+84900123456', '0900123456,0900123457', '090012345６', '', None, 123]:
            self.assertIsNone(sms.send(number, LOCAL_ID))
            self.assertIsNone(sms.verify(number, VENDOR_ID, CODE))
        for token in ['a'*31, 'a'*33, 'g'*32, 'a'*32+'\n', 1, None]:
            self.assertIsNone(sms.send(PHONE, token))
            self.assertIsNone(sms.verify(PHONE, token, CODE))
        for code in ['12345', '1234567', '12345０', '000001\n', 123456, None]:
            self.assertIs(sms.verify(PHONE, VENDOR_ID, code), False)
        self.client.assert_not_called()

    def check_request(self, action, content):
        req = self.requests[-1]
        self.assertEqual(req.method, 'POST')
        self.assertEqual(str(req.url), 'https://eotp.com.vn/api/v1/otp/'+action)
        self.assertEqual(req.headers['Content-Type'], 'application/json')
        self.assertEqual(req.headers['X-Api-Key'], ENV['SCM_EOTP_API_KEY'])
        self.assertEqual(req.headers['X-Api-Secret'], ENV['SCM_EOTP_SECRET_KEY'])
        self.assertEqual(json.loads(req.content), content)
        options = self.client.call_args.kwargs
        self.assertIs(options['trust_env'], False)
        self.assertIs(options['follow_redirects'], False)
        self.assertGreater(options['timeout'].connect, 0)

    def test_send_queued_and_synchronous_sms_only(self):
        accepted = dict(request_id=VENDOR_ID, ttl=300)
        self.assertEqual(sms.send(PHONE, LOCAL_ID), accepted)
        self.check_request('send', dict(phone=PHONE, country_code='84', channel='sms', sandbox=False))
        self.assertEqual(self.requests[-1].headers['X-Request-Id'], LOCAL_ID)
        self.assertGreaterEqual(self.client.call_args.kwargs['timeout'].read, 35)
        self.body = dict(QUEUED, channel='sms', sent_channels=['sms'])
        self.body.pop('status')
        self.body.pop('code_type')
        self.assertEqual(sms.send(PHONE, LOCAL_ID), accepted)
        self.body.update(status='sent', expires_in=900)
        self.assertEqual(sms.send(PHONE, LOCAL_ID), accepted)
        self.body.update(expires_in=90)
        self.assertEqual(sms.send(PHONE, LOCAL_ID), dict(request_id=VENDOR_ID, ttl=90))

    def test_no_sandbox_or_project_test_mode(self):
        for flags in [dict(sandbox=True), dict(sandbox_code=CODE), dict(test_mode=True),
                      dict(esms_code='test'), dict(sandbox_result='delivered'), dict(sandbox='false')]:
            self.body = dict(QUEUED, **flags)
            self.assertIsNone(sms.send(PHONE, LOCAL_ID))
            self.body = dict(VERIFIED, **flags)
            self.assertIsNone(sms.verify(PHONE, VENDOR_ID, CODE))

    def test_do_not_return_untrusted_send_ids_or_phone_mismatches(self):
        for bad in [dict(ok=1), dict(status='failed'), dict(code_type='alnum'), dict(otp_length=4),
                    dict(channel='zalo'), dict(sent_channels=['voice']), dict(request_id='bogus'),
                    dict(phone_e164='+84822223333'), dict(phone_e164=None), dict(expires_in=1),
                    dict(expires_in='300'), dict(expires_in=901), dict(error='send_failed')]:
            self.body = dict(QUEUED, **bad)
            self.assertIsNone(sms.send(PHONE, LOCAL_ID))

    def test_verify_success_requires_bound_phone_and_vendor_id(self):
        self.body = VERIFIED
        self.assertIs(sms.verify(PHONE, VENDOR_ID, CODE), True)
        self.check_request('verify', dict(request_id=VENDOR_ID, code=CODE, phone=PHONE, country_code='84'))
        self.body = dict(VERIFIED, phone_e164=QUEUED['phone_e164'], request_id=VENDOR_ID)
        self.assertIs(sms.verify(PHONE, VENDOR_ID, CODE), True)
        for change in [dict(phone_e164='+84822223333'), dict(phone='0833333333'), dict(request_id=LOCAL_ID),
                       dict(verified=False), dict(verified='true'), dict(ok=1), dict(verified=1)]:
            self.body = dict(VERIFIED, **change)
            self.assertIsNot(sms.verify(PHONE, VENDOR_ID, CODE), True)

    def test_rejected_codes_and_expired_requests_are_not_service_errors(self):
        for status, error in [(400, 'wrong_code'), (404, 'not_found'), (410, 'expired'),
                              (429, 'too_many_attempts')]:
            self.status, self.body = status, dict(ok=False, error=error)
            self.assertIs(sms.verify(PHONE, VENDOR_ID, CODE), False)
        for status, error in [(401, 'invalid_api_key'), (403, 'project_not_active'),
                              (429, 'rate_limited'), (503, 'unavailable')]:
            self.status, self.body = status, dict(ok=False, error=error)
            self.assertIsNone(sms.verify(PHONE, VENDOR_ID, CODE))

    def test_ambiguous_failures_no_retries_or_payload_in_logs(self):
        private = [PHONE, CODE, ENV['SCM_EOTP_API_KEY'], ENV['SCM_EOTP_SECRET_KEY'], 'private-error']
        message = ' '.join(private)
        with self.assertLogs(level='INFO') as logs:
            for status, body, error in [(200, b'not-json', None), (200, [], None),
                                        (400, dict(ok=False, message=message), None),
                                        (307, VERIFIED, None), (500, VERIFIED, None),
                                        (200, None, httpx.ReadTimeout(message)),
                                        (200, None, RuntimeError(message))]:
                self.requests.clear()
                self.status, self.body, self.error = status, body, error
                self.assertIsNone(sms.send(PHONE, LOCAL_ID))
                self.assertIsNone(sms.verify(PHONE, VENDOR_ID, CODE))
                self.assertEqual(len(self.requests), 2)
        for value in private:
            self.assertNotIn(value, str(logs.output))
