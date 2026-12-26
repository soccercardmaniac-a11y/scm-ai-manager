"""Offline checks. Never connect to Sapo, Resend, or SMTP."""
from unittest import TestCase
from unittest.mock import patch

import scm_outbid
import scm_retail_mail as retail


ORDER = dict(name='#1208', order_number=1208, id=99887766,
             email='  Test+shop@EXAMPLE.ORG ', contact_email='other@example.org',
             customer=dict(email='buyer@example.org', first_name='PrivateName'),
             shipping_address=dict(address1='PrivateAddress'),
             note='PrivateNote', line_items=[dict(title='PrivateItem')])
EVENT = 'scm-retail-timeout-' + 'a' * 64


class ReceiptMail(TestCase):
    def setUp(self):
        self.config = self.enterContext(patch.object(
            scm_outbid, '_config', return_value=('resend', 'from@example.org', 'fixture')))
        self.enterContext(patch.object(scm_outbid, '_sender_pending', False))
        self.resend = self.enterContext(patch.object(scm_outbid, '_resend', return_value='sent'))
        self.gmail = self.enterContext(patch.object(scm_outbid, '_gmail', return_value='sent'))

    def test_deterministic_message_uses_only_public_order_number(self):
        to, mail = retail.prepare(ORDER)
        self.assertEqual(to, 'Test+shop@example.org')
        self.assertEqual(mail, retail.prepare(dict(name='1208', email=to))[1])
        self.assertEqual(mail, retail.prepare(dict(order_number='1208', email=to))[1])
        self.assertIn('hết hạn thanh toán', mail['subject'])
        for part in mail.values():
            self.assertIn('#1208', part)
            self.assertIn('SCM Hobby Store', part)
            self.assertNotRegex(part, r'99887766|Private|example\.org|đấu giá|dau-gia|OTP')
        for body in (mail['text'], mail['html']):
            for line in ('15 phút kể từ khi bạn đặt hàng', 'không chuyển khoản', 'đã bị trừ tiền',
                         'đừng chuyển lại', 'nhắn cho SCM kèm mã đơn #1208',
                         'https://m.me/scmhobbystore', 'https://scmhobbystore.com/account'):
                self.assertIn(line, body)
        self.resend.assert_not_called()
        self.gmail.assert_not_called()

    def test_no_contact_or_profile_fallback_for_incomplete_checkout_email(self):
        for address in (None, '', 'bad', 'm***@example.org', 'm•••@example.org',
                        'a@test.com\r\nBcc:a@test.com', 'a@test.com,b@test.com', ['a@test.com']):
            self.assertIsNone(retail.prepare(dict(ORDER, email=address)))
        self.assertIsNone(retail.prepare({k: v for k, v in ORDER.items() if k != 'email'}))

    def test_no_internal_id_or_free_form_text_as_reference(self):
        for bad in ('##1208', '1208\nBcc: x', '１２', '0', -1, 0, '1' * 20, True, '<img src=a>', []):
            self.assertIsNone(retail.prepare(dict(ORDER, name=bad, order_number=None)))
        self.assertIsNone(retail.prepare(dict(ORDER, order_number=1209)))
        self.assertIsNone(retail.prepare(dict(ORDER, name=None, order_number=None)))
        self.assertIsNone(retail.prepare(None))

    def test_resend_reuses_same_key_and_never_fails_over(self):
        to, mail = retail.prepare(ORDER)
        self.assertTrue(retail.ready())
        self.assertEqual(retail.provider(), 'resend')
        self.resend.side_effect = [TimeoutError(), 'sent', 'retry', 'failed']
        for expected in ('retry', 'sent', 'retry', 'failed'):
            self.assertEqual(retail.send(to, mail, EVENT), expected)
            self.resend.assert_called_with('from@example.org', 'fixture', to, mail, EVENT)
        self.gmail.assert_not_called()

    def test_gmail_ambiguous_acknowledgement_stays_unknown(self):
        self.config.return_value = ('gmail', 'sender@example.org', 'fake')
        self.assertEqual(retail.provider(), 'gmail')
        self.gmail.side_effect = [TimeoutError(), 'unknown', 'retry', 'sent']
        to, mail = retail.prepare(ORDER)
        for expected in ('unknown', 'unknown', 'retry', 'sent'):
            self.assertEqual(retail.send(to, mail, EVENT), expected)
            self.gmail.assert_called_with('sender@example.org', 'fake', to, mail, EVENT)
        self.resend.assert_not_called()

    def test_unready_sender_or_invalid_headers_never_submit(self):
        to, mail = retail.prepare(ORDER)
        with patch.object(scm_outbid, '_sender_pending', True):
            self.assertFalse(retail.ready())
            self.assertEqual(retail.send(to, mail, EVENT), 'retry')
        for case in [(to, dict(mail, bcc='other@example.org'), EVENT),
                     (to, dict(mail, subject='m\nBcc:other@example.org'), EVENT),
                     (to, mail, 'id\r\nbcc'), (None, mail, EVENT), ('a@b.com,other@test.org', mail, EVENT)]:
            self.assertEqual(retail.send(*case), 'failed')
        self.config.return_value = None
        self.assertFalse(retail.ready())
        self.assertEqual(retail.provider(), '')
        self.assertEqual(retail.send(to, mail, EVENT), 'failed')
        self.resend.assert_not_called()
        self.gmail.assert_not_called()
