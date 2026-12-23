"""Offline member/contact and bidding contract on the real HTTP routes."""
import json
import unittest
from unittest.mock import Mock

import scm_contact as contact
from scm_ledger import Ledger
import test_scm_phone as phone
from test_scm_phone import A, B, NUMBER, OTHER, OWNER


class BidderContacts(unittest.TestCase):
    setUp = phone.PhoneHTTP.setUp
    post = phone.PhoneHTTP.post

    def verified(self, cid=A):
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_phone VALUES (?,?,?)', cid, NUMBER if cid == A else OTHER, self.t)

    def customer(self, cid=A, email=None):
        read = self.engine.provider.read = Mock(return_value=dict(customer=dict(id=int(cid), email=email)))
        return read

    def test_valid_sapo_email_and_verified_phone(self):
        read = self.customer(email='person+new@EXAMPLE.NET')
        self.assertNotIn('email', self.post(None, 'view'))
        self.assertNotIn('email', self.post(OWNER, 'view'))
        read.assert_not_called()
        own = self.post(A, 'view')['email']
        self.assertEqual((own['present'], own['source']), (True, 'sapo'))
        self.assertNotIn('person+', json.dumps(own))
        read.assert_called_once_with(self.engine.provider, 'customers/'+A+'.json', fields='id,email')
        self.assertEqual(self.post(A, 'emailSave', email='other@example.net')['email'], own)
        self.assertEqual(self.post(A, status=403, phoneVerified=True, **self.offer)['error'], 'phone_required')
        self.verified()
        reply = self.post(A, **self.offer)
        self.assertEqual(reply['email'], own)
        self.assertTrue(reply['lots'][0]['leading'])
        read.assert_called_once()
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT * FROM scma_bid_email'))

    def test_social_login_missing_email_requires_authenticated_save(self):
        self.customer(email='')
        self.verified()
        forged = dict(email='claimed@example.net', emailVerified=True, login='facebook', phone=NUMBER, cid=B)
        self.assertEqual(self.post(A, 'view', **forged)['email']['source'], 'missing')
        self.assertEqual(self.post(A, status=403, **self.offer, **forged)['error'], 'email_required')
        self.post(None, 'emailSave', status=401, **forged)
        self.post(OWNER, 'emailSave', status=403, **forged)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT * FROM scma_sale_offer'))
            self.assertIsNone(tx.one('SELECT * FROM scma_bid_email'))
        with self.assertLogs(level='INFO') as logs:
            saved = self.post(A, 'emailSave', **forged)['email']
            self.assertEqual((saved['present'], saved['source']), (True, 'auction'))
            second = self.post(A, 'emailSave', email='different@example.net')['email']
            self.assertEqual(saved, second)
            self.assertEqual(saved, self.post(A, 'view')['email'])
            reply = self.post(A, **self.offer)
            self.assertTrue(reply['lots'][0]['leading'])
        self.assertNotIn(forged['email'], json.dumps([saved, self.info, logs.output, reply]))
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT cid,email FROM scma_bid_email'), [dict(cid=A,email=forged['email'])])
        self.customer(cid=B)
        self.assertFalse(self.post(B,'view')['email']['present'])
        self.customer(email=None)
        self.engine.db = Ledger(self.db.path, '', clock=lambda: self.t)
        self.assertEqual(contact.status(self.engine,A),saved)

    def test_validation_and_fallback_contact_for_owner_only(self):
        self.customer(email='not-an-address')
        for bad in [None, False, [], 'me@example.net\n', 'a+b@x', 'bad@@a.com', 'bad@-a.net',
                    'bad..dots@example.com', '@example.net', 'X<y>@example.com', 'a'*65+'@example.org']:
            self.assertEqual(self.post(A, 'emailSave', status=400, email=bad)['error'], 'email_invalid')
        self.verified()
        self.post(A, 'emailSave', email='User+lot@MAIL.EXAMPLE.NET')
        with self.db.tx() as tx:
            result = dict(phone=OTHER,email='invalid')
            contact.owner_contact(tx, A, result)
            self.assertEqual((result['email'], result['emailSource']), ('User+lot@mail.example.net','auction'))
            self.assertEqual((result['sapoPhone'], result['verifiedPhone'],result['phone']), (OTHER, NUMBER, NUMBER))
            result = dict(email='new@example.org')
            contact.owner_contact(tx, A, result)
            self.assertEqual((result['emailSource'],result['email']),('sapo','new@example.org'))

    def test_mismatched_identity_and_failed_lookup_do_not_allow_a_bid(self):
        self.verified()
        read=self.customer(cid=B, email='private@example.com')
        self.assertEqual(self.post(A,'view')['email']['source'],'unavailable')
        self.assertEqual(self.post(A,'emailSave',status=503,email='user@example.com')['error'],'email_unavailable')
        self.t += 6
        read.side_effect = TimeoutError('internal only')
        self.assertFalse(self.post(A,'view')['email']['present'])
        self.assertEqual(self.post(A, status=503, **self.offer)['error'],'email_unavailable')
        self.t += 6
        self.customer(email='now@example.net')
        self.assertTrue(self.post(A,'view')['email']['present'])
        self.t += 46
        self.customer(email=None)
        self.assertEqual(self.post(A, status=403, **self.offer)['error'],'email_required')
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT 1 FROM scma_sale_offer'))

    def test_poll_and_concurrent_offer_share_one_sapo_lookup(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        entered,release=Event(),Event()
        def respond(*a,**kw):
            entered.set()
            release.wait(2)
            return dict(customer=dict(id=A,email="one@example.org"))
        lookup=self.customer()
        lookup.side_effect=respond
        with ThreadPoolExecutor(max_workers=2) as pool:
            view=pool.submit(contact.status,self.engine,A)
            self.assertTrue(entered.wait(2))
            offer=pool.submit(contact.required,self.engine,A)
            release.set()
            self.assertTrue(offer.result()['present'])
            self.assertEqual(offer.result(),view.result())
        lookup.assert_called_once()
