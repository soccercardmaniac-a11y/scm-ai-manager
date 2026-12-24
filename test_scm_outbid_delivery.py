"""In-process delivery tests using fake Sapo, a stub mail API and a simulated SMTP server."""
import json
import os
import smtplib
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch

import httpx
import scm_outbid as mail
import test_scm_auctions as fixtures
from test_scm_auctions import A,B,C,KEY,offer


class Delivery(TestCase):
    publish=fixtures.Auctions.publish
    submit=fixtures.Auctions.submit

    def setUp(self):
        self.enterContext(patch.dict(os.environ,SCM_OUTBID_RESEND_KEY='re_'+'x'*24,
            SCM_OUTBID_GMAIL_USER='',SCM_OUTBID_GMAIL_APP_PASSWORD=''))
        fixtures.Auctions.setUp(self)
        self.publish(opening=0)
        self.submit(A,dict(offer(123400,0),lang='en'))
        self.submit(B,dict(offer(292731,1),lang='vi'))
        provider=Mock()
        provider.client.return_value=__import__('contextlib').nullcontext()
        self.read=provider.read
        self.read.return_value=dict(customer=dict(id=int(A),email='former@example.org'))
        self.engine=SimpleNamespace(db=self.db,provider=provider)
        self.client=self.enterContext(patch('scm_outbid.httpx.Client')).return_value.__enter__.return_value
        self.post=self.client.post
        self.post.return_value=httpx.Response(200,json={'id':'server-accepted'})

    def run_once(self):
        return mail.process(self.engine)

    def test_transport_off_by_default_and_no_cross_provider_fallback(self):
        with patch.dict(os.environ,SCM_OUTBID_RESEND_KEY=''):
            self.assertFalse(mail.available())
            self.assertIsNone(self.run_once())
        with patch.dict(os.environ,SCM_OUTBID_GMAIL_USER='shop@gmail.com',SCM_OUTBID_GMAIL_APP_PASSWORD='a'*16):
            self.assertFalse(mail.available())
            self.assertIsNone(self.run_once())
        self.post.assert_not_called()
        self.read.assert_not_called()

    def test_sender_check_uses_simulator_no_customer_information_and_is_cached(self):
        cfg=mail._config()
        self.assertEqual(mail._check_sender(self.db,cfg),'accepted')
        self.assertEqual(mail._check_sender(self.db,cfg),'accepted')
        self.post.assert_called_once()
        payload=self.post.call_args.kwargs['json']
        self.assertEqual(payload['to'],['delivered@resend.dev'])
        self.assertEqual(payload['from'],'SCM Hobby Store <dau-gia@scmhobbystore.com>')
        self.assertNotIn('former@',str(payload))
        self.read.assert_not_called()
        with self.db.tx() as tx:
            self.assertNotIn(cfg[2],str(tx.one('SELECT * FROM scma_sender_check')))
        self.assertEqual(mail._check_sender(self.db,(*cfg[:2],cfg[2]+'1')),'accepted')
        self.assertEqual(self.post.call_count,2)

    def test_sender_rejected_cannot_be_cached_or_send_customer_messages(self):
        self.post.return_value=httpx.Response(403,json={'message':'not verified'})
        self.assertEqual(mail._check_sender(self.db,mail._config()),'failed')
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT * FROM scma_sender_check'))
        with patch.object(mail,'_sender_pending',True):
            self.assertFalse(mail.available())
            self.assertNotEqual(self.run_once(),'sent')
        self.post.assert_called_once()

    def test_uses_previous_leader_and_current_public_bid_only(self):
        self.submit(C,offer(161000,2))
        self.assertEqual(self.run_once(),'sent')
        self.assertIsNone(self.run_once())
        self.read.assert_called_once_with(None,'customers/'+A+'.json',fields='id,email,verified_email')
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.args,('https://api.resend.com/emails',))
        payload=self.post.call_args.kwargs['json']
        self.assertEqual(payload['to'],['former@example.org'])
        self.assertEqual(payload['from'],'SCM Hobby Store <dau-gia@scmhobbystore.com>')
        self.assertIn('You’ve been outbid',payload['subject'])
        for name in ('html','text'):
            body=payload[name]
            self.assertIn('171,000',body)
            self.assertIn('181,000',body)
            self.assertIn('https://scmhobbystore.com/dau-gia?page=10001',body)
            self.assertIn('thong-bao=1',body)
            self.assertNotRegex(body,r'123,?400|292,?731|former@|916030[123]|SCM-012345|re_xxxx')
        with self.db.tx() as tx:
            row=tx.one('SELECT * FROM scma_outbid')
            self.assertEqual(row['state'],'sent')
            self.assertNotRegex(json.dumps(row),'example.org|123400|292731|re_xxxx')

    def test_one_sender_per_event_across_retries(self):
        self.post.side_effect=[httpx.ReadTimeout('network'),httpx.Response(200,json={'id':'ok'})]
        self.assertEqual(self.run_once(),'pending')
        self.assertIsNone(self.run_once())
        self.t+=4
        self.assertEqual(self.run_once(),'sent')
        self.assertIsNone(self.run_once())
        self.assertEqual(self.post.call_args_list[0],self.post.call_args_list[1])
        self.assertRegex(self.post.call_args.kwargs['headers']['Idempotency-Key'],r'^scm-outbid-[0-9a-f]{64}$')

    def test_no_retarget_after_uncertain_submission(self):
        self.post.side_effect=httpx.ConnectError('unavailable')
        self.assertEqual(self.run_once(),'pending')
        self.t+=5
        self.read.return_value['customer']['email']='changed@example.net'
        self.assertEqual(self.run_once(),'skipped')
        self.post.assert_called_once()

    def test_skip_expired_or_stale_without_reading_address(self):
        self.t+=mail.TTL
        self.assertEqual(self.run_once(),'skipped')
        self.read.assert_not_called()
        self.post.assert_not_called()

    def test_closed_during_lookup(self):
        def close(*args,**kw):
            self.t=self.stop
            return dict(customer=dict(id=A,email='former@example.org'))
        self.read.side_effect=close
        self.assertEqual(self.run_once(),'skipped')
        self.post.assert_not_called()

    def test_cancelled_auction_is_silent(self):
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sale SET status='cancelled' WHERE lot=?",KEY)
        self.assertEqual(self.run_once(),'skipped')
        self.post.assert_not_called()
        self.read.assert_not_called()

    def test_new_leader_during_lookup_suppresses_the_old_message(self):
        def regain(*args,**kw):
            self.submit(A,offer(320000,2))
            return dict(customer=dict(id=A,email='former@example.org'))
        self.read.side_effect=regain
        self.assertEqual(self.run_once(),'skipped')
        self.post.assert_not_called()

    def test_unsubscribe_during_lookup(self):
        def unsubscribe(*args,**kw):
            mail.save(self.db,A,dict(enabled=False,lang='en'))
            return dict(customer=dict(id=A,email='former@example.org'))
        self.read.side_effect=unsubscribe
        self.assertEqual(self.run_once(),'skipped')
        self.post.assert_not_called()

    def test_skip_invalid_unverified_and_mismatched_contacts(self):
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_bid_email VALUES (?,?,?)',A,'saved@example.org',self.t)
        for customer in [dict(id=B,email='wrong@example.org'),dict(id=A,email='inject@host.test\r\nBcc:guest@example.org'),
                         dict(id=A),*(dict(id=A,email='unconfirmed@example.org',verified_email=flag)
                                      for flag in (False,'False','0',0,None,'n/a'))]:
            self.read.return_value=dict(customer=customer)
            self.assertIsNone(mail._recipient(self.engine,A))
        self.read.return_value=dict(customer=dict(id=A,email=''))
        self.assertEqual(self.run_once(),'skipped')
        self.post.assert_not_called()
        self.read.return_value=dict(customer=dict(id=A,email='sapo@example.org',verified_email=True))
        self.assertEqual(mail._recipient(self.engine,A),'sapo@example.org')

    def test_cache_miss_or_customer_api_outage_never_sends_to_a_different_address(self):
        self.read.side_effect=TimeoutError('no customer')
        for delay in [4,15,45]:
            self.assertEqual(self.run_once(),'pending')
            self.t+=delay
        self.assertEqual(self.run_once(),'failed')
        self.post.assert_not_called()

    def test_worker_lease_avoids_duplicate_or_late_submissions(self):
        job=mail._claim(self.db)
        self.assertIsNone(mail._claim(self.db))
        self.t+=mail.LEASE
        replacement=mail._claim(self.db)
        self.assertEqual(mail._deliver(self.engine,job,mail._config()),'skipped')
        self.post.assert_not_called()
        self.assertEqual(mail._deliver(self.engine,replacement,mail._config()),'sent')
        self.post.assert_called_once()

    def gmail(self):
        self.enterContext(patch.dict(os.environ,SCM_OUTBID_RESEND_KEY='',SCM_OUTBID_GMAIL_USER='store@gmail.com',
                                SCM_OUTBID_GMAIL_APP_PASSWORD='aaaa bbbb cccc dddd'))
        conn=self.enterContext(patch('smtplib.SMTP_SSL'))
        conn.return_value.send_message.return_value={}
        return conn

    def test_gmail_has_text_html_and_one_recipient(self):
        conn=self.gmail()
        self.assertEqual(self.run_once(),'sent')
        self.assertEqual(conn.call_args.args,('smtp.gmail.com',465))
        sent=conn.return_value.send_message.call_args
        self.assertEqual(sent.kwargs['to_addrs'],['former@example.org'])
        self.assertEqual(sent.kwargs['from_addr'],'store@gmail.com')
        self.assertEqual([p.get_content_type() for p in sent.args[0].iter_parts()],['text/plain','text/html'])
        self.assertFalse(sent.args[0]['Bcc'])
        self.assertFalse(sent.args[0]['Cc'])
        self.post.assert_not_called()

    def test_unknown_smtp_acceptance_never_retried(self):
        conn=self.gmail()
        conn.return_value.send_message.side_effect=smtplib.SMTPServerDisconnected('ack lost')
        self.assertEqual(self.run_once(),'unknown')
        self.t+=60
        self.assertIsNone(self.run_once())
        conn.return_value.send_message.assert_called_once()
