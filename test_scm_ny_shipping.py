"""Real SQLite custody and shipping with a local fake Sapo. Never contact a carrier."""
import unittest
from unittest.mock import patch

from scm_identity import Stop
import scm_newyear as ny
import scm_ny_stack as gifts
import scm_shipping as shipping
import test_scm_shipping as fixture


class GiftParcels(unittest.TestCase):
    setUp = fixture.Parcels.setUp
    act = fixture.Parcels.act
    add = fixture.Parcels.add
    send = fixture.Parcels.send

    def award(self, slot=2, cid=fixture.USER, attempt=1):
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_ny2027_spin_v2
                     (slot,id,cid,request_id,attempt,granted,prize,at)
                     VALUES(?,?,?,?,?,?,?,?)""",
                  slot, f'{slot:02x}'*16, cid, f'{slot+100:032x}', attempt, 2, ny.DAY1_SLOTS[slot-1], ny.DAY1_START+1)
            gifts.grant(tx, tx.one('SELECT * FROM scma_ny2027_spin_v2 WHERE slot=?', slot))
            return tx.one('SELECT token FROM scma_partner_stack WHERE oid=?', 'ny27-'+str(slot))['token']

    def test_pack_with_paid_shipping_and_no_store_order(self):
        token = self.award()
        ticket = self.f.paid([token])
        ids = ['s'+ticket]
        with patch.object(shipping, '_read', side_effect=AssertionError('No gift order on Sapo')):
            plan = self.act('preview', ids=ids)
            self.assertEqual(plan['recipient'], fixture.sample.RECIPIENT)
            self.assertEqual((plan['cod'], plan['shippingPaid'], plan['goodsValue']), (0, 20000, 0))
            self.assertEqual((plan['anchorId'], plan['sapoUrl'], plan['sapoOrderCount']), ('', '', 0))
            self.assertEqual((len(plan['lines']), plan['lines'][0]['quantity']), (1, 1))
            self.assertEqual(plan['lines'][0]['variant'], gifts.PRODUCTS['packs'][2])
            self.assertEqual(plan['giftCount'], 1)
            # A refund racing the handoff must stop dispatch, gift or not.
            self.f.fee_order['refunds'] = [{}]
            with self.assertRaisesRegex(Stop, 'review'):
                self.send(plan, ids)
            self.f.fee_order.pop('refunds')
            self.assertTrue(self.send(plan, ids)['saved'])
            self.assertTrue(self.send(plan, ids)['saved'])
        self.f.check_group(ticket, 'sent', 1)
        with self.db.tx() as tx:
            award = tx.one('SELECT claimed_at,claimed_by FROM scma_ny2027_spin_v2 WHERE slot=2')
            self.assertIsNotNone(award['claimed_at'])
            self.assertEqual(award['claimed_by'], fixture.STAFF)

    def test_real_order_and_gifts_keep_one_anchor_and_no_extra_charge(self):
        self.award(3)
        self.award(13, attempt=2)
        ids = ['o601', 'hny27-3', 'hny27-13']
        rows = self.act()['rows']
        self.assertTrue(set(ids[1:]) <= {r.get('stackId') for r in rows})
        with patch.object(shipping, '_read', wraps=shipping._read) as read:
            plan = self.act('preview', ids=ids)
            self.assertEqual((plan['giftCount'], plan['sapoOrderCount'], plan['anchorId']), (2, 1, '601'))
            self.assertEqual((plan['goodsValue'], plan['shippingPaid'], plan['cod']), (120000, 20000, 0))
            self.assertIsNone(plan['weightGrams'])
            self.assertEqual(len(plan['lines']), 3)
            self.assertCountEqual(plan['orders'], plan['lineOrders'])
            self.assertEqual(plan['binding'], self.act('preview', ids=ids)['binding'])
            with self.db.tx() as tx:
                self.assertEqual(shipping.sapo_sync._reserved(tx, plan['binding'], fixture.USER), {'601': None})
            self.assertTrue(self.send(plan, ids)['saved'])
            self.assertEqual({c.args[1] for c in read.call_args_list}, {'601'})
        with self.db.tx() as tx:
            self.assertEqual(len(tx.rows("SELECT * FROM scma_partner_stack WHERE oid LIKE 'ny27-%' AND state='collected'")), 2)
        with self.assertRaises(Stop):
            self.act('preview', ids=ids[1:])

    def test_grand_prize_has_no_retail_order_and_is_handed_off_once(self):
        self.award(1)
        self.add('608',cid='333')
        with self.assertRaisesRegex(Stop, 'different_customer'):
            self.act('preview',ids=['o608','hny27-1'])
        ids=['o601','hny27-1']
        self.assertIn('hny27-1',{r.get('stackId') for r in self.act()['rows']})
        with patch.object(shipping, '_read', wraps=shipping._read) as read:
            plan=self.act('preview',ids=ids)
            self.assertEqual((plan['giftCount'],plan['goodsValue'],plan['cod']),(1,120000,0))
            self.assertEqual(plan['anchorId'],'601')
            self.assertEqual(plan['lines'][-1]['variant'],'1 Box')
            self.assertTrue(self.send(plan,ids)['saved'])
            self.assertTrue(self.send(plan,ids)['saved'])
            self.assertEqual({c.args[1] for c in read.call_args_list},{'601'})
        gifts.reconcile(self.f.engine)
        self.assertEqual(gifts.summary(self.db,day=1),
                         dict(accounts=0,box=0,top=0,packs=0,delivered=1,review=0))
        with self.db.tx() as tx:
            self.assertEqual(tx.one("SELECT state FROM scma_partner_stack WHERE oid='ny27-1'")['state'],'collected')
            self.assertEqual(tx.one('SELECT claimed_by FROM scma_ny2027_spin_v2 WHERE slot=1')['claimed_by'],fixture.STAFF)

    def test_reserved_gift_cannot_switch_buyer_or_contents(self):
        self.award(2)
        self.award(5, cid='333')
        with self.assertRaisesRegex(Stop, 'different_customer'):
            self.act('preview', ids=['o601','hny27-5'])
        for bad in ('ony27-2','hny27-0','hny27-14','hny27-01','hny27-02','hny27-d2-4','hny27-d2-01','hny27-d2-0'):
            with self.assertRaisesRegex(Stop, 'invalid'):
                self.act('preview', ids=[bad])
        ids = ['o601','hny27-2']
        plan = self.act('preview', ids=ids)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_stack SET lines='[]' WHERE oid='ny27-2'")
        with self.assertRaises(Stop):
            self.send(plan, ids)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT sent FROM scma_pack WHERE id=?',plan['binding'])['sent'])

    def test_same_slot_from_both_days_can_share_one_parcel(self):
        self.award(2)
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_ny2027_spin_d2 VALUES(?,?,?,?,?,?,?,?,NULL,NULL)',
                  2, 'd'*32, fixture.USER,'e'*32,1,1,'packs',ny.START+11)
            gifts.grant(tx,tx.one('SELECT * FROM scma_ny2027_spin_d2'))
        ids=['o601','hny27-2','hny27-d2-2']
        self.assertTrue(set(ids[1:]) <= {r.get('stackId') for r in self.act()['rows']})
        plan=self.act('preview',ids=ids)
        self.assertEqual((plan['giftCount'],plan['shippingPaid'],plan['cod']),(2,20000,0))
        self.assertTrue(self.send(plan,ids)['saved'])
        self.assertTrue(self.send(plan,ids)['saved'])
        with self.db.tx() as tx:
            for table in ['scma_ny2027_spin_v2','scma_ny2027_spin_d2']:
                self.assertEqual(tx.one(f'SELECT claimed_by FROM {table}')['claimed_by'],fixture.STAFF)

    def test_held_gift_alone_has_no_address_for_dispatch(self):
        token = self.award(7)
        ids = ['hny27-7']
        plan = self.act('preview', ids=ids)
        self.assertTrue(plan['stackOnly'])
        self.assertIsNone(plan['recipient'])
        self.assertEqual(plan['addressIssue'], 'ship_address')
        with self.assertRaisesRegex(Stop, 'ship_address'):
            self.act('send', ids=ids, confirm='send', confirmStack=True,
                     binding=plan['binding'], carrier='SPX Express', tracking='SPX010003')
        self.act('release', ids=ids, confirm='release', binding=plan['binding'])
        self.assertTrue(any(r['id']==token and r['state']=='kept' for r in self.f.mine()))
