"""All gift checks use a temporary shop ledger and fake customer records."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch

import scm_newyear as ny
import scm_ny_stack as gifts
import scm_partner_stack as stack
import scm_stack_ship as ship
from scm_identity import Stop
import test_scm_ny_campaign as sample
import test_scm_stack_ship as shipping


class NewYearStack(TestCase):
    setUp = sample.Campaign.setUp
    random = sample.Campaign.random
    call = sample.Campaign.call
    proof = sample.Campaign.proof
    secret = sample.Campaign.secret

    def backfill(self):
        self.app.info={}
        gifts.reconcile(self.app)
        return self.app.info['gift_stack']

    def legacy(self,slot,cid,attempt=1,claimed=False,day=1):
        with self.app.db.tx() as tx:
            table = {1:'scma_ny2027_spin_v2', 2:'scma_ny2027_spin_d2'}[day]
            at = ny.DAY1_START+100 if day==1 else self.now
            slots = ny.DAY1_SLOTS if day==1 else ny.SLOTS
            tx.do(f"""INSERT INTO {table}
                 (slot,id,cid,request_id,attempt,granted,prize,at,claimed_at,claimed_by)
                 VALUES(?,?,?,?,?,2,?,?,?,?)""", slot,f'{slot:032x}',cid,f'{100+slot:032x}',attempt,
                 slots[slot-1],at,at if claimed else None,'999' if claimed else None)

    def mine(self,user='421234'):
        return stack.handle(self.app,user,False,dict(op='myStack'))['rows']

    def pickup(self,op,token,user='421234',manager=False):
        return stack.handle(self.app,user,manager,dict(op=op,id=token,confirm=op))

    def test_live_atomic_and_lost_response(self):
        with patch.object(ny.secrets,'choice',return_value=2):
            received=self.call('spin',requestId='b'*32)['result']
            self.assertEqual(received,self.call('spin',requestId='b'*32)['result'])
        self.assertTrue(received['stacked'])
        self.assertFalse(received['claimed'])
        self.assertEqual(self.call()['history'],[received])
        self.assertEqual(len(self.mine()),1)
        self.assertEqual(self.mine()[0]['lines'],[dict(name='SCM SLABAY BOX 2025/26',
                                                    variant='Bóng đá - 1 Pack',quantity=1)])
        self.assertEqual(gifts.PRODUCTS['packs'][0],'SCM-SLABAY-FB-PACK')
        self.assertEqual(self.mine('421235'),[])
        with patch.object(sample.auth,'is_manager',return_value=True):
            self.assertTrue(self.call('winners',user='111')['winners'][0]['stacked'])
            with self.assertRaisesRegex(Stop,'stack_only'):
                self.call('claim',user='111',id=received['id'])

    def test_grand_prize_credit_is_account_bound_and_replay_safe(self):
        with patch.object(ny.secrets,'choice',return_value=1):
            result=self.call('spin',requestId='a'*32)['result']
            self.assertEqual(self.call('spin',requestId='a'*32)['result'],result)
        self.assertEqual(result['prize'],'box')
        self.assertTrue(result['stacked'])
        self.assertFalse(result['claimed'])
        self.assertNotIn('code', result)
        self.assertEqual(len(self.mine()),1)
        self.assertEqual(self.mine()[0]['lines'],[dict(name='DAKA Barça Top Audience',
                                                    variant='1 Box',quantity=1)])
        self.assertEqual(self.mine('421235'),[])
        with patch.object(sample.auth,'is_manager',return_value=True):
            with self.assertRaisesRegex(Stop,'stack_only'):
                self.call('claim',user='111',id=result['id'])
        self.assertEqual(self.backfill(),'verified')
        self.assertEqual(len(self.mine()),1)
        self.assertFalse(self.p.writes)

    def test_legacy_grand_prize_already_handed_over_is_never_credited(self):
        self.legacy(1,'421234',claimed=True)
        for _ in range(2):
            self.assertEqual(self.backfill(),'verified')
            self.assertEqual(self.mine(),[])
        self.assertEqual(gifts.summary(self.app.db,day=1),
                         dict(accounts=0,box=0,top=0,packs=0,review=0,delivered=1))

    def test_existing_gifts_repeated_backfill_and_two_awards_same_customer(self):
        self.legacy(2,'421234')
        self.legacy(13,'421234',attempt=2)
        self.legacy(5,'421235',claimed=True)
        self.legacy(1,'421236')
        self.legacy(15,'421237')
        self.app.info={}
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(gifts.reconcile,[self.app]*5))
        self.assertEqual(self.app.info['gift_stack'],'verified')
        rows=self.mine()
        self.assertEqual(len(rows),2)
        self.assertTrue(all(row['ready'] and row['state']=='kept' for row in rows))
        self.assertCountEqual([row['lines'][0]['variant'] for row in rows],['Bóng đá - 1 Pack','1 bịch · 25 cái'])
        self.assertEqual(len(self.mine('421236')),1)
        self.assertEqual(self.mine('421236')[0]['lines'][0]['variant'],'1 Box')
        self.assertEqual(gifts.summary(self.app.db,day=1),
                         dict(accounts=2,box=1,top=1,packs=1,review=0,delivered=1))
        for user in ('421235','421237'):
            self.assertEqual(self.mine(user),[])
        with self.app.db.tx() as tx:
            self.assertEqual(len(tx.rows('SELECT * FROM scma_stack_event')),3)
            self.assertEqual(len(tx.rows('SELECT * FROM scma_ny2027_spin_v2')),5)
            self.assertFalse(tx.rows('SELECT * FROM scma_ny2027_voucher_v2'))
        self.assertEqual(self.call()['history'],[])
        self.assertEqual(self.call()['remaining'],2)

    def test_pickup_requires_correct_recipient_and_only_claims_once(self):
        self.legacy(7,'421234')
        self.assertEqual(self.backfill(),'verified')
        token=self.mine()[0]['id']
        with patch.object(stack,'_read',side_effect=AssertionError('not a Sapo order')):
            with self.assertRaises(Stop):
                self.pickup('requestPickup',token,'421235')
            self.pickup('requestPickup',token)
            self.assertEqual(self.backfill(),'verified')
            self.assertEqual(self.mine()[0]['state'],'requested')
            self.pickup('cancelPickup',self.mine()[0]['id'])
            self.pickup('requestPickup',self.mine()[0]['id'])
            token=self.mine()[0]['id']
            with self.assertRaises(Stop):
                self.pickup('releaseStack',token)
            self.pickup('releaseStack',token,'111',True)
            with self.assertRaises(Stop):
                self.pickup('releaseStack',token,'111',True)
        self.assertEqual(self.backfill(),'verified')
        self.assertEqual(self.call()['history'],[])
        self.assertEqual(self.mine()[0]['state'],'collected')
        with self.app.db.tx() as tx:
            self.assertEqual(tx.one('SELECT claimed_by FROM scma_ny2027_spin_v2')['claimed_by'],'111')

    def test_two_days_same_slot_same_customer_are_independent(self):
        self.legacy(2,'421234')
        self.assertEqual(self.backfill(),'verified')
        with patch.object(ny.secrets,'choice',return_value=2):
            won=self.call('spin',requestId='f'*32)['result']
        self.assertTrue(won['stacked'])
        self.assertEqual(self.backfill(),'verified')
        self.assertEqual(len(self.mine()),2)
        with self.app.db.tx() as tx:
            rows=tx.rows("SELECT * FROM scma_partner_stack ORDER BY created")
            self.assertEqual([r['oid'] for r in rows],['ny27-2','ny27-d2-2'])
            self.assertNotEqual(rows[0]['fingerprint'],rows[1]['fingerprint'])
            for r in rows:gifts.verify(tx,r)
        self.pickup('requestPickup',rows[1]['token'])
        requested = next(r for r in self.mine() if r['state']=='requested')
        self.pickup('releaseStack',requested['id'],'111',True)
        self.assertTrue(self.call()['history'][0]['claimed'])
        self.assertEqual(gifts.summary(self.app.db)['delivered'],1)
        self.assertEqual(gifts.summary(self.app.db,day=1)['packs'],1)
        self.assertEqual(self.backfill(),'verified')
        with self.app.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT claimed_by FROM scma_ny2027_spin_v2')['claimed_by'])
            self.assertEqual(tx.one('SELECT claimed_by FROM scma_ny2027_spin_d2')['claimed_by'],'111')

    def test_wrong_customer_or_line_never_rebound(self):
        self.legacy(3,'421234')
        self.assertEqual(self.backfill(),'verified')
        with self.app.db.tx() as tx:
            tx.do("UPDATE scma_partner_stack SET customer='421235'")
            row=tx.one('SELECT * FROM scma_partner_stack')
            with self.assertRaises(Stop):
                ship._verify(tx,[row],{},self.now)
        self.assertEqual(self.backfill(),'review')
        with self.assertRaises(Stop):
            self.pickup('requestPickup',row['token'],'421235')

    def test_manager_only_receipt_groups(self):
        self.legacy(2,'421234',day=2)
        self.legacy(1,'421234',attempt=2,day=2)
        for i in range(4,30):self.legacy(i,str(i+200),day=2)
        self.assertEqual(self.backfill(),'verified')
        self.assertNotIn('inventory',self.call())
        with self.assertRaises(Stop): self.call('winners',group='gifts')
        with patch.object(sample.auth,'is_manager',return_value=True):
            view=self.call('winners',user='111',group='gifts')
            self.assertEqual(view['inventory']['custody'],dict(accounts=1,box=1,packs=1,review=0,delivered=0))
            self.assertEqual(len(view['winners']),2)
            self.assertTrue(all(x['stacked'] and 'code' not in x for x in view['winners']))
            first=self.call('winners',user='111',group=0)
            last=self.call('winners',user='111',group=1)
            self.assertTrue(first['more'])
            self.assertFalse(last['more'])
            self.assertEqual(len({x['id'] for x in first['winners']+last['winners']}),26)
            for field in (True,-1,10,'all'):
                with self.assertRaises(Stop):self.call('winners',user='111',group=field)

    def test_failure_never_commits_partial_spin(self):
        with patch.object(ny.secrets,'choice',return_value=3), patch.object(stack,'_insert',side_effect=Stop('fail')):
            with self.assertRaises(Stop):
                self.call('spin',requestId='b'*32)
        self.assertFalse(self.mine())
        self.assertEqual(self.call()['history'],[])


class GiftTransport(TestCase):
    def test_standalone_fee_only_shipment(self):
        f=shipping.Shipping()
        f.setUp()
        self.addCleanup(f.doCleanups)
        with f.db.tx() as tx:
            tx.do("""INSERT INTO scma_ny2027_spin_v2(slot,id,cid,request_id,attempt,granted,prize,at)
                VALUES (3,?,?,?,1,1,'packs',?)""",'d'*32,shipping.CUSTOMER,'e'*32,ny.DAY1_START+20)
            gifts.grant(tx,tx.one('SELECT * FROM scma_ny2027_spin_v2'))
            token=tx.one("SELECT token FROM scma_partner_stack WHERE oid='ny27-3'")['token']
        with patch.object(stack,'_read',side_effect=AssertionError('gift receipt is local')):
            ticket=f.paid([token])
            f.action(shipping.OWNER,'acceptShip',id=ticket)
            f.send_parcel(ticket)
        with f.db.tx() as tx:
            self.assertIsNotNone(tx.one('SELECT claimed_at FROM scma_ny2027_spin_v2')['claimed_at'])
