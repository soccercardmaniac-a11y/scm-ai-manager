import unittest
from unittest.mock import patch
import httpx
import logging

# Importing the app suppresses HTTP request logs in production. Preserve the
# surrounding test runner's logger level for the separate log privacy tests.
_http_log = logging.getLogger('httpx')
_previous_level = _http_log.level
try:
    import server
finally:
    _http_log.setLevel(_previous_level)


class SapoReads(unittest.TestCase):
    def check(self, responses, fail=False):
        seen=[]
        def respond(request):
            self.assertEqual(request.method, 'GET')
            seen.append(request.url.path)
            return responses[len(seen)-1]
        with patch.object(server.time,'sleep') as delay, httpx.Client(transport=httpx.MockTransport(respond)) as client:
            if fail:
                with self.assertRaises(server.JobError):
                    server.api(client,'GET','themes/1/assets.json')
            else:
                self.assertEqual(server.api(client,'GET','themes/1/assets.json'), {'ok':True})
        self.assertEqual(len(seen),len(responses))
        return [c.args[0] for c in delay.call_args_list]

    def test_retry_only_quota_response(self):
        waits=self.check([httpx.Response(429,headers={'Retry-After':'7'}),httpx.Response(200,json={'ok':True})])
        self.assertGreaterEqual(waits[1],7)
        self.check([httpx.Response(429,headers={'Retry-After':'130'})],True)
        self.check([httpx.Response(500)],True)
        with self.assertRaises(server.JobError):
            server.api(None,'POST','themes/1/assets.json')

    def test_retries_bounded(self):
        waits=self.check([httpx.Response(429) for _ in range(4)],True)
        self.assertEqual(waits[1:],[3,6,12])
