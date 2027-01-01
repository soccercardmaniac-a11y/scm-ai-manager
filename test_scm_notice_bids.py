"""Offline notification projections using real bid, offer and grant transactions."""
import json
import unittest
import uuid
from unittest.mock import patch

import scm_auctions
import scm_notice_bids as notices
import scm_offers
import test_scm_desk as desk
import test_scm_ledger as ledger
import test_scm_offer_reviewers as grants
import test_scm_offers as offers


class Feed:
    def indexes(self):
        with self.db.tx() as tx:
            for sql in notices.SCHEMA.split(';'):
                if sql.strip():
                    tx.do(sql)

    def read(self, cid, since=0, owner=False):
        with self.db.tx() as tx:
            tx.do('PRAGMA query_only=ON')
            rows = notices.collect(tx, cid, since, self.t, owner=owner)
        self.assertEqual(len(rows), len({row['key'] for row in rows}))
        for row in rows:
            self.assertEqual(set(row), {'kind','key','at','title','body','target'})
            self.assertIn(row['kind'], ('bid','offer'))
            self.assertTrue(since <= row['at'] <= self.t)
        return rows

    def titles(self, *args, **kwargs):
        return [row['title'] for row in self.read(*args, **kwargs)]


class Bids(Feed, unittest.TestCase):
    write = desk.Desk.write

    def setUp(self):
        desk.Desk.setUp(self)
        self.indexes()
        self.db.live = self.db.bid_mode = True
        self.engine.provider = object()
        self.lot = self.write('save', **dict(self.fields, opening=10000))
        self.write('publishSale', id=self.lot, rev=1)
        self.t += 11

    def bid(self, cid, amount, version):
        entry = dict(price=amount, version=version, key=str(uuid.uuid4()), lot=self.lot)
        with self.db.tx() as tx, patch('scm_outbid.available', return_value=False):
            # A network retry should never produce a second placement.
            for _ in range(2):
                scm_auctions.place(tx, cid, entry, self.t)

    def test_proxy_ties_private_raises_and_true_outbid_without_email(self):
        self.bid('123', 90000, 0)
        self.bid('123', 120000, 1)
        self.bid('456', 120000, 1)
        self.assertEqual(self.titles('123'), ['Đã nâng giá tối đa', 'Đặt giá thành công'])
        self.assertEqual(self.titles('456'), ['Đã đặt giá nhưng chưa dẫn đầu'])
        self.t += 1
        self.bid('456', 178956, 2)
        self.assertEqual(self.titles('123', self.t), ['Bạn đã bị vượt giá'])
        row = self.read('123')[0]
        self.assertEqual(row['target'], '/dau-gia?page=10001')
        self.assertIn('130.000₫', row['body'])
        self.assertNotIn('178.956', row['body'])
        self.assertNotIn('456', row['body'])
        self.assertEqual(self.read('789'), [])
        self.assertEqual(self.read(None), [])
        self.assertEqual(self.read('123', self.t+1), [])

    def test_one_outcome_per_participant_expiry_only_for_winner(self):
        self.bid('123', 232000, 0)
        self.bid('456', 75000, 1)
        self.bid('456', 95000, 2)
        self.t = self.fields['stop']
        self.db.tick()
        winner = self.read('123', self.t)
        self.assertEqual(len(winner), 1)
        self.assertEqual(winner[0]['target'], '/cart#scm-wins')
        self.assertIn('100.000₫', winner[0]['body'])
        self.assertEqual(self.titles('456', self.t), ['Bạn không thắng phiên này'])
        self.t += scm_auctions.PAYMENT_SECONDS
        self.db.tick()
        self.assertEqual(self.titles('123', self.t), ['Đã hết hạn thanh toán phiên thắng'])
        self.assertEqual(self.read('123')[1]['key'], winner[0]['key'])
        self.assertEqual(self.read('456', self.t), [])
        self.assertEqual(self.read('456')[0]['target'], '/dau-gia')

    def test_cancel_timestamp_comes_from_owner_action(self):
        self.bid('123', 220000, 0)
        self.bid('456', 50000, 1)
        self.t += 30
        self.write('cancel', id=self.lot, participants=2, bids=2)
        for cid in ('123','456'):
            self.assertEqual(self.titles(cid, self.t), ['Phiên đấu giá đã hủy'])
            self.assertEqual(self.read(cid)[0]['target'], '/dau-gia')
        self.assertEqual(self.read('789'), [])

    def test_bulk_bid_same_second_preserves_distinct_lots(self):
        self.t -= 11
        second = self.write('save', **dict(self.fields, title='Thẻ B', opening=10000))
        self.write('publishSale', id=second, rev=1)
        self.t += 11
        entry = dict(op='offerBatch', key=str(uuid.uuid4()), terms='responsibility-v1',
                     price=200000, items=[dict(lot=k,version=0) for k in (self.lot,second)])
        with self.db.tx() as tx, patch('scm_outbid.available', return_value=False):
            for _ in range(2):
                scm_auctions.place_batch(tx, '123', entry, self.db.now)
        self.assertCountEqual([row['body'] for row in self.read('123')], ['Thẻ số 01','Thẻ B'])


class Deposits(Feed, unittest.TestCase):
    setUp = ledger.TestLedger.setUp
    cmd = ledger.TestLedger.cmd
    post = ledger.TestLedger.post
    deposit = ledger.TestLedger.deposit

    def test_legacy_receipt_and_hold_are_one_event(self):
        self.deposit()
        self.assertEqual(self.titles('11'), ['Đã giữ cọc'])
        self.t += 3600
        self.db.tick()
        self.assertEqual(self.titles('11'), ['Đã hoàn cọc vào ví SCM','Đã giữ cọc'])
        self.assertEqual(self.read('22'), [])


class Offers(Feed, unittest.TestCase):
    call = offers.Offers.call
    new = offers.Offers.new
    warehouse = grants.Reviewers.warehouse
    permission = grants.Reviewers.permission

    def setUp(self):
        grants.Reviewers.setUp(self)
        self.indexes()

    def test_offer_revision_actor_price_and_hidden_coupon(self):
        first = self.new()
        counter = self.call(desk.OWNER, 'counter', first, price=31000)['offer']
        # Older conversations allowed another buyer bid. Keep their history
        # visible without reopening that action in the current controller.
        with self.db.tx() as tx:
            tx.do("UPDATE scma_buy_offer SET state='pending',side='buyer',price=29000,rev=rev+1 WHERE id=?",counter['id'])
            last = scm_offers._event(tx,self.actor,'counter',counter['id'])
        self.call(desk.OWNER, 'accept', last)
        notices_for_me = self.read(self.actor)
        self.assertEqual(self.titles(self.actor), [
            'Shop đã chấp nhận đề nghị', 'Bạn đã đề xuất giá mới',
            'Shop đề xuất giá mới', 'Đã gửi đề nghị trả giá'])
        for row, price in zip(notices_for_me, ('29.000','29.000','31.000','27.000')):
            self.assertIn(price, row['body'])
            self.assertEqual(row['target'], '/account#scm-offers')
        self.assertNotIn('SCMO', json.dumps(notices_for_me))
        self.assertEqual(self.read(self.alt), [])
        self.assertEqual(self.read(desk.OWNER,owner=True), [])

    def test_resolved_code_does_not_still_say_under_review(self):
        offer=self.call(desk.OWNER,'accept',self.new())['offer']
        with self.db.tx() as tx:
            tx.do("UPDATE scma_buy_offer SET state='review',issue='review',rev=rev+1 WHERE id=?",offer['id'])
            scm_offers._event(tx,self.actor,'issue_review',offer['id'])
        self.assertIn('Shop đang kiểm tra mã ưu đãi',self.titles(self.actor))
        with self.db.tx() as tx:
            tx.do("UPDATE scma_buy_offer SET state='accepted',issue='ready',rev=rev+1 WHERE id=?",offer['id'])
            scm_offers._event(tx,'sapo','issue_ready',offer['id'])
        self.assertEqual(self.titles(self.actor),['Shop đã chấp nhận đề nghị','Đã gửi đề nghị trả giá'])

    def test_decline_differentiates_sides(self):
        self.call(desk.OWNER, 'decline', self.new())
        self.assertEqual(self.titles(self.actor)[0], 'Shop đã từ chối đề nghị')
        self.t += 1
        counter = self.call(desk.OWNER, 'counter', self.new(self.alt), price=33000)['offer']
        self.call(self.alt, 'decline', counter)
        self.assertEqual(self.titles(self.alt)[0], 'Bạn đã từ chối giá của shop')

    def test_historical_withdrawal_remains_visible(self):
        oid = self.new()['id']
        with self.db.tx() as tx:
            tx.do("UPDATE scma_buy_offer SET state='withdrawn',rev=rev+1 WHERE id=?", oid)
            scm_offers._event(tx, self.actor, 'withdraw', oid)
        self.assertEqual(self.titles(self.actor)[0], 'Bạn đã rút đề nghị')

    def test_expiration_before_and_after_lazy_cleanup(self):
        self.new()
        self.t += scm_offers.DAY
        original = self.read(self.actor, self.t)
        self.assertEqual(self.titles(self.actor, self.t), ['Đề nghị trả giá đã hết hạn'])
        self.assertEqual(self.read(desk.OWNER, owner=True), [])
        self.call(self.actor, 'mine')
        self.assertEqual(self.read(self.actor, self.t), original)
        self.call(desk.OWNER, 'accept', self.new(self.alt))
        self.t += scm_offers.PAY_WINDOW
        self.assertEqual(self.titles(self.alt, self.t), ['Mức giá đã chốt hết hiệu lực'])

    def test_inbox_rechecks_exact_active_warehouse_and_revocation(self):
        self.new()
        self.call(self.actor,'create',product='93',variant='89',price=21000)
        self.assertEqual(self.read(grants.SINGLE), [])
        self.assertEqual(self.read(desk.OWNER), [])
        self.assertEqual(len(self.read(desk.OWNER, owner=True)), 2)
        version = self.permission()['reviewVersion']
        incoming = self.read(grants.SINGLE)
        self.assertEqual(len(incoming), 1)
        self.assertEqual(incoming[0]['target'], '/account#scm-offers-inbox')
        self.assertIn('Slab A', incoming[0]['body'])
        self.assertNotIn(self.actor, incoming[0]['body'])
        self.assertEqual(self.read(grants.SUPPLIES), [])
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_product SET stage='uploading' WHERE pid='92'")
        self.assertEqual(self.read(grants.SINGLE), [])
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_product SET stage='published' WHERE pid='92'")
        self.permission(enabled=False, version=version)
        self.assertEqual(self.read(grants.SINGLE), [])
