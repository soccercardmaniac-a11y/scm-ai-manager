"""Offline outbid events on the real SQLite ledger and signed member routes."""
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

import scm_auctions as auctions
from scm_identity import Stop
from scm_ledger import Ledger
import test_scm_auctions as auction_tests
import test_scm_offerbatch as bulk
from test_scm_auctions import A, B, C, KEY, offer
from test_scm_phone import A as BUYER, B as RIVAL, NUMBER, OTHER, OWNER


def pending(db):
    with db.tx() as tx:
        return tx.rows("""SELECT lot,n,cid FROM scma_outbid
                          WHERE state='pending' ORDER BY lot,n""")


class LeaderEvents(unittest.TestCase):
    submit = auction_tests.Auctions.submit
    publish = auction_tests.Auctions.publish
    card = auction_tests.Auctions.card
    view = auction_tests.Auctions.view

    def setUp(self):
        self.mail = self.enterContext(patch('scm_outbid.available', return_value=True))
        auction_tests.Auctions.setUp(self)
        self.publish()

    def test_only_previous_leader_and_only_once_per_lead_change(self):
        self.submit(A, offer(100000, 0))
        self.submit(A, offer(180000, 1))  # Private increase, same public version.
        self.submit(B, offer(45000, 1))   # Automatically outbid on entry.
        self.submit(C, offer(180000, 2))  # Tie goes to the original leader.
        self.assertTrue(self.card(A)['leading'])
        self.assertEqual(pending(self.db), [])
        winning = offer(300000, 3)
        self.submit(C, winning)
        self.submit(C, winning)
        self.submit(B, offer(200000, 4))  # Defended by C's proxy.
        self.assertTrue(self.card(C)['leading'])
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=4, cid=A)])
        self.db = Ledger(self.db.path, '', clock=lambda: self.t)
        self.submit(C, winning)
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=4, cid=A)])

    def test_stale_competing_offers_and_parallel_retries_create_one_event(self):
        self.submit(A, offer(100000, 0))
        commands = {B:offer(180000, 1), C:offer(250000, 1)}
        def attempt(cid):
            try:
                self.submit(cid, commands[cid])
                return True
            except Stop as err:
                self.assertEqual(err.reason, 'price')
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(attempt, (B, C, B, C)))
        self.assertEqual(results[:2], results[2:])
        self.assertEqual(sum(results), 2)
        self.assertEqual(self.card()['bids'], 2)
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=2, cid=A)])

    def test_regaining_lead_supersedes_old_alert_even_after_losing_again(self):
        self.submit(A, offer(100000, 0))
        self.submit(B, offer(200000, 1))
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=2, cid=A)])
        self.submit(A, offer(300000, 2))
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=3, cid=B)])
        self.submit(B, offer(400000, 3))
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=4, cid=A)])

    def test_transaction_abort_loses_event_and_bid_together(self):
        self.submit(A, offer(100000, 0))
        command = offer(300000, 1)
        with self.assertRaisesRegex(RuntimeError, 'abort'):
            with self.db.tx() as tx:
                auctions.place(tx, B, command, self.t)
                self.assertIsNotNone(tx.one("SELECT 1 FROM scma_outbid WHERE state='pending'"))
                raise RuntimeError('abort')
        self.assertEqual(pending(self.db), [])
        self.assertTrue(self.card(A)['leading'])
        self.submit(B, command)
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=2, cid=A)])

    def test_inactive_delivery_never_queues_historical_alerts(self):
        self.mail.return_value = False
        self.submit(A, offer(100000, 0))
        command = offer(200000, 1)
        self.submit(B, command)
        self.mail.return_value = True
        self.submit(B, command)
        self.assertEqual(pending(self.db), [])
        self.submit(C, offer(300000, 2))
        self.assertEqual(pending(self.db), [dict(lot=KEY, n=3, cid=B)])


class SignedOutbidPreferences(unittest.TestCase):
    post = bulk.Bulk.post
    customer = bulk.Bulk.customer
    publish = bulk.Bulk.publish
    submit = bulk.Bulk.submit
    apply = bulk.Bulk.apply

    def setUp(self):
        self.mail = self.enterContext(patch('scm_outbid.available', return_value=True))
        bulk.Bulk.setUp(self)

    def test_defaults_permissions_and_language(self):
        prefs = dict(enabled=True, available=True)
        self.assertNotIn('outbidMail', self.post(None, 'view'))
        self.assertNotIn('outbidMail', self.post(OWNER, 'view'))
        self.post(None, 'outbidMail', enabled=False, lang='en', status=401)
        self.post(OWNER, 'outbidMail', enabled=False, lang='en', status=403)
        self.assertEqual(self.post(BUYER, 'view')['outbidMail'], prefs)
        saved = self.post(BUYER, 'outbidMail', enabled=False, lang='en')
        self.assertTrue(saved['verified'])
        self.assertEqual(saved['outbidMail'], dict(enabled=False, available=True))
        live = self.post(BUYER, **self.offer, lang='en')
        self.assertEqual(live['outbidMail'], saved['outbidMail'])
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT enabled,lang FROM scma_mail_pref WHERE cid=?', BUYER),
                             dict(enabled=0, lang='en'))
        self.customer(RIVAL, email='rival@example.net', number=OTHER)
        self.assertEqual(self.post(RIVAL, 'view')['outbidMail'], prefs)
        self.post(RIVAL, **dict(offer(500000, 1, self.lot), op='offer', terms=bulk.TERMS))
        self.assertEqual(pending(self.db), [])
        self.mail.return_value = False
        self.assertEqual(self.post(BUYER, 'view')['outbidMail'], dict(enabled=False, available=False))

    def test_opt_out_suppresses_queued_jobs_and_opt_in_only_affects_future_events(self):
        self.post(BUYER, **self.offer)
        self.submit(RIVAL, offer(500000, 1, self.lot))
        self.assertEqual(pending(self.db), [dict(lot=self.lot, n=2, cid=BUYER)])
        self.post(BUYER, 'outbidMail', enabled=False, lang='vi')
        self.assertEqual(pending(self.db), [])
        self.post(BUYER, 'outbidMail', enabled=True, lang='vi')
        self.assertEqual(pending(self.db), [])
        self.submit(BUYER, offer(100000, 0, 'card'))
        self.submit(RIVAL, offer(200000, 1, 'card'))
        self.assertEqual(pending(self.db), [dict(lot='card', n=2, cid=BUYER)])

    def test_preference_request_cannot_point_to_another_account_or_address(self):
        for bad in (dict(cid=RIVAL), dict(email='rival@example.org'),
                    dict(enabled='false'), dict(enabled=0), dict(lang='unknown')):
            with self.subTest(fields=bad):
                data = dict(dict(enabled=False, lang='en'), **bad)
                self.post(BUYER, 'outbidMail', status=400, **data)
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT * FROM scma_mail_pref'), [])

    def test_signed_batch_queues_only_displaced_leaders_and_replay_is_silent(self):
        self.publish(lot='tie')
        self.publish(lot='stale')
        for key, price in [('card', 80000), ('tie', 120000), ('stale', 80000)]:
            self.submit(RIVAL, offer(price, 0, key))
        self.submit(C, offer(50000, 0, self.lot))
        request = dict(bulk.batch(('card', 1), ('tie', 1), ('stale', 0), (self.lot, 1)), lang='en')
        result = self.post(BUYER, **request)
        self.assertTrue(result['outbidMail']['enabled'])
        self.assertEqual([x['accepted'] for x in result['offerResults']], [True, True, False, True])
        again = self.post(BUYER, **request)
        self.assertEqual(again['offerResults'], result['offerResults'])
        self.assertEqual(pending(self.db), sorted([dict(lot='card', n=2, cid=RIVAL),
                                                  dict(lot=self.lot, n=2, cid=C)], key=lambda r:r['lot']))
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT lang FROM scma_mail_pref WHERE cid=?', BUYER), dict(lang='en'))

    def test_partial_batch_savepoint_rolls_back_outbid_too(self):
        for key in (self.lot, 'card'):
            self.submit(RIVAL, offer(70000, 0, key))
        original = auctions._apply_offer
        def reject_after_write(tx, cid, request, t):
            original(tx, cid, request, t)
            if request['lot'] == 'card':
                raise Stop('price')
        with patch.object(auctions, '_apply_offer', side_effect=reject_after_write):
            results = self.apply(bulk.batch((self.lot, 1), ('card', 1)))
        self.assertEqual(results[1]['error'], 'price')
        self.assertEqual(pending(self.db), [dict(lot=self.lot, n=2, cid=RIVAL)])
