"""Offline no-deposit proxy bidding, privacy, races, and settlement checks."""
from concurrent.futures import ThreadPoolExecutor
import json
import tempfile
import unittest
import uuid

import scm_auctions as sales
from scm_identity import Stop
from scm_ledger import Ledger


KEY = 'SCM-0123456789AB'
A, B, C = '9160301', '9160302', '9160303'


def offer(price, version, lot=KEY):
    return dict(price=price, version=version, lot=lot, key=str(uuid.uuid4()))


class Auctions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.t = 1_800_000_000
        self.stop = self.t + 600
        self.db = Ledger(folder.name + '/auction', '', clock=lambda: self.t)
        with self.db.tx() as tx:
            for sql in sales.SCHEMA.split(';'):
                if sql.strip():
                    tx.do(sql)

    def publish(self, opening=5001, start=None, photos=('a' * 64,), lot=KEY):
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_item
                     (id,title,description,photos,start,stop,opening,step,phase,rev,updated)
                     VALUES(?,?,?,?,?,?,?,?,'draft',1,?)""",
                  lot, 'DAKA', 'Một hộp', json.dumps(photos), self.t if start is None else start,
                  self.stop, opening, sales.increment(opening), self.t)
            item = tx.one('SELECT * FROM scma_item WHERE id=?', lot)
            self.assertEqual(sales.publish(tx, item, self.t), lot)
            tx.do("UPDATE scma_item SET phase='listed' WHERE id=?", lot)

    def submit(self, cid, request):
        with self.db.tx() as tx:
            sales.place(tx, cid, request, self.t)

    def view(self, cid=None):
        with self.db.tx() as tx:
            return sales.public(tx, cid, self.t)

    def card(self, cid=None):
        rows = self.view(cid)
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_zero_start(self):
        self.publish(opening=0)
        card=self.card()
        self.assertEqual((card['opening'],card['price'],card['next']),(0,0,1000))
        for low in (0,999):
            with self.assertRaises(Stop): self.submit(A,offer(low,0))
        self.submit(A,offer(50000,0))
        self.assertEqual(self.card()['price'],1000)
        self.assertEqual(self.card()['next'],2000)
        self.t=self.stop
        self.assertEqual(self.card(A)['due'],1000)
        self.assertEqual(self.card(A)['deadline'],self.stop+43200)

    def test_increments(self):
        expected = [(1, 1000), (20000, 5000), (100000, 10000), (500000, 20000),
                    (2000000, 50000), (5000000, 100000), (10000000, 200000),
                    (20000000, 500000), (50000000, 1000000), (100000000, 2000000)]
        for i, (price, step) in enumerate(expected):
            self.assertEqual(sales.increment(price), step)
            if i:
                self.assertEqual(sales.increment(price - 1), expected[i-1][1])

    def test_private_ceiling_and_anonymous_price_history(self):
        self.publish()
        self.assertEqual(self.card()['next'], 5001)
        self.submit(A, offer(170000, 0))
        original = self.card()
        self.assertEqual((original['price'], original['deposit'], original['next']), (5001, 0, 6001))
        self.submit(A, offer(170001, 1))
        self.assertEqual(self.card(), original)
        self.assertEqual(self.card(A)['myMax'], 170001)
        self.assertEqual(self.card(A)['next'], 170002)
        self.assertEqual(self.card(A)['bids'], 1)
        self.submit(B, offer(19999, 1))
        view = self.card(B)
        self.assertEqual((view['price'], view['step'], view['next']), (20999, 5000, 25999))
        self.assertEqual(view['myMax'], 19999)
        self.assertFalse(view['leading'])
        self.assertTrue(self.card(A)['recentBids'][0]['mine'])
        self.assertFalse(view['recentBids'][0]['mine'])
        with self.assertRaises(Stop):
            self.submit(B, offer(25998, 2))
        self.submit(B, offer(100000, 2))
        visible = self.card()
        self.assertEqual((visible['price'], visible['bids']), (110000, 3))
        self.assertNotIn('participants', visible)
        self.assertNotIn('participants', self.card(B))
        self.assertNotIn('myMax', visible)
        for secret in (A, B, '170001', '19999', '100000'):
            self.assertNotIn(secret, json.dumps(visible))
        with self.db.tx() as tx:
            report = sales.admin(tx, self.t)[KEY]
            self.assertEqual(report['participants'], 2)
            self.assertEqual(report['leader'], A)
            log = sales.history(tx, KEY)
            self.assertEqual([x['price'] for x in log], [110000, 20999, 5001])
            self.assertNotIn('170001', json.dumps([log, report]))
            for table in ('scma_member', 'scma_hold', 'scma_intent', 'scma_lot', 'scma_event'):
                self.assertIsNone(tx.one('SELECT * FROM ' + table))
        self.submit(C, offer(170001, 3))
        self.assertTrue(self.card(A)['leading'])
        self.assertEqual(self.card()['price'], 170001)
        self.submit(C, offer(180001, 4))
        self.assertTrue(self.card(C)['leading'])
        self.assertEqual(self.card()['price'], 180001)

    def test_never_crosses_a_maximum_or_bids_against_own_history(self):
        self.publish(opening=1)
        self.submit(A, offer(20000, 0))
        self.submit(A, offer(80000, 1))
        self.submit(B, offer(79123, 1))
        self.assertEqual(self.card()['price'], 80000)
        self.submit(B, offer(100000, 2))
        self.assertEqual(self.card()['price'], 85000)
        self.submit(A, offer(300000, 3))
        self.assertEqual(self.card()['price'], 110000)
        self.assertNotIn('participants', self.card())
        self.assertEqual(self.card()['bids'], 4)

    def test_invalid_start_end_and_requests(self):
        for args in (dict(opening=-1), dict(opening=sales.LIMIT + 1), dict(photos=[]),
                     dict(photos=['x']), dict(start=self.t-1), dict(start=self.stop)):
            with self.assertRaises(Stop):
                self.publish(**args)
        self.publish(start=self.t + 10)
        self.assertEqual(self.card()['status'], 'upcoming')
        with self.assertRaises(Stop):
            self.submit(A, offer(9000, 0))
        self.t += 10
        for cid in (None, '', '0', '123x', 123):
            with self.assertRaises(Stop):
                self.submit(cid, offer(9000, 0))
        for bad in (offer(5000, 0), offer(True, 0), offer(7000.0, 0), offer(7000, False),
                    offer(sales.LIMIT+1, 0), offer(7000, 1), dict(offer(7000, 0), key='bad'), None):
            with self.assertRaises(Stop):
                self.submit(A, bad)
        request = offer(9000, 0)
        self.submit(A, request)
        for bad in (offer(9000, 1), offer(8000, 1), offer(9500, 0), dict(request, price=9500),
                    dict(request, version=1), dict(request, lot='another')):
            with self.assertRaises(Stop):
                self.submit(A, bad)
        self.t = self.stop
        self.submit(A, request)
        with self.assertRaises(Stop):
            self.submit(B, offer(10000, 1))
        self.assertEqual(self.card()['price'], 5001)

    def test_concurrent_replay_and_matching_versions(self):
        self.publish()
        def submit(pair):
            try:
                self.submit(*pair)
                return 'ok'
            except Stop as exc:
                return exc.reason

        with ThreadPoolExecutor(max_workers=4) as pool:
            same = (A, offer(20000, 0))
            self.assertEqual(list(pool.map(submit, [same]*4)), ['ok']*4)
            self.assertCountEqual(list(pool.map(submit, [(B, offer(50000, 1)), (C, offer(60000, 1))])),
                                  ['ok', 'price'])
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT COUNT(*) AS n FROM scma_sale_offer')['n'], 2)
        self.assertEqual(self.card()['bids'], 2)
        self.assertEqual(self.card()['price'], 25000)

    def test_cancel_checks_current_version_and_stays_closed(self):
        self.publish()
        self.submit(A, offer(5001, 0))
        for counts in ((0, 0), (1, 0), (True, 1)):
            with self.assertRaises(Stop), self.db.tx() as tx:
                sales.cancel(tx, KEY, *counts, self.t)
        with self.db.tx() as tx:
            sales.cancel(tx, KEY, 1, 1, self.t)
        with self.assertRaises(Stop):
            self.submit(B, offer(9000, 1))
        self.t = self.stop + 1
        self.assertFalse(self.view(A))
        with self.db.tx() as tx:
            self.assertEqual(sales.admin(tx, self.t)[KEY]['status'], 'cancelled')

    def test_empty(self):
        self.publish()
        self.t = self.stop
        self.assertEqual(self.card()['status'], 'empty')
        self.assertNotIn('winner', self.card(A))

    def test_public_boundary_and_later_winner_receipt_without_old_photos(self):
        self.publish()
        self.submit(A, offer(9900,0))
        self.publish(lot='SCM-EMPTY')
        self.t=self.stop+sales.PAYMENT_SECONDS-1
        self.assertEqual(len(self.view()),2)
        self.t+=1
        self.assertEqual(self.card()['id'],'SCM-EMPTY')
        self.assertEqual(self.card(B)['id'],'SCM-EMPTY')
        self.assertEqual(len(self.view(A)),2)
        self.t=self.stop+sales.DAY-1
        self.assertEqual(self.card()['status'],'empty')
        self.t+=1
        self.assertFalse(self.view())
        self.t+=90*sales.DAY
        with self.db.tx() as tx:
            tx.do("UPDATE scma_item SET photos='[]'")
            tx.do("UPDATE scma_sale SET status='paid' WHERE lot=?",KEY)
            self.assertEqual(sales.admin(tx,self.t)[KEY]['status'],'paid')
            self.assertEqual(len(sales.history(tx,KEY)),1)
        self.assertFalse(self.view(B))
        paid=self.card(A)
        self.assertEqual((paid['image'],paid['paid'],paid['winner'],paid['due']),(None,True,True,5001))

    def test_winner_only_full_price_due_then_expiry_without_reassignment(self):
        self.publish()
        self.submit(A, offer(5001, 0))
        self.submit(B, offer(10001, 1))
        self.t = self.stop
        self.assertNotIn('winner', self.card(A))
        self.assertNotIn('deadline', self.card(A))
        self.assertNotIn('due', self.card())
        win = self.card(B)
        self.assertEqual(win['paymentHours'], 12)
        self.assertEqual((win['status'], win['winner'], win['due'], win['deadline']),
                         ('won', True, 6001, self.stop + 43200))
        self.t = win['deadline']-1
        self.assertEqual(self.card(B)['status'], 'won')
        self.t += 1
        self.assertEqual(self.card(B)['status'], 'expired')
        self.assertFalse(self.view(A))
        with self.db.tx() as tx:
            self.assertEqual(sales.admin(tx, self.t)[KEY]['leader'], B)

    def test_restart_does_not_reset_deadline(self):
        self.publish()
        self.submit(A, offer(50001, 0))
        self.t = self.stop + 99999
        self.db = Ledger(self.db.path, '', clock=lambda: self.t)
        self.assertEqual(self.card(A)['status'], 'expired')
        self.assertEqual(self.card(A)['deadline'], self.stop + 43200)

    def test_paid_result_private_and_persistent_for_keep_stack(self):
        self.publish()
        self.submit(A, offer(9000, 0))
        self.t = self.stop + 1
        with self.db.tx() as tx:
            sales.advance(tx, self.t)
            tx.do("UPDATE scma_sale SET status='paid' WHERE lot=? AND status='won'", KEY)
        self.assertEqual(self.card(B)['status'], 'won')
        self.assertNotIn('paid', self.card(B))
        self.t += 365 * 86400
        self.assertFalse(self.view(B))
        self.assertTrue(self.card(A)['paid'])
        self.assertEqual(self.card(A)['status'], 'paid')
        self.assertEqual(self.card(A)['due'], 5001)


if __name__ == '__main__':
    unittest.main()
