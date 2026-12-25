"""Owner review, durable bidder restrictions and isolated relists, all offline."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch
import uuid

import scm_auctions as sales
import scm_categories
import scm_desk as desk
import scm_ledger
import scm_nonpayment as policy
import scm_winpay as pay
from scm_identity import Stop
from test_scm_desk import KEY, OWNER, cmd, proof
from test_scm_ledger import iso
import test_scm_winpay as fixture


class Nonpayment(TestCase):
    call=fixture.Payment.call
    def won(self):return next(i for i in self.db.snapshot('222')['lots'] if i['id']==self.lot)
    start=fixture.Payment.start
    rows=fixture.Payment.rows

    def setUp(self):
        fixture.Payment.setUp(self)
        with self.db.tx() as tx:
            scm_categories.store(tx,self.lot,'supplies')
        self.deadline=self.won()['deadline']

    def tearDown(self):
        self.assertTrue(self.db.validate())

    def item(self,lot=None):
        return desk.detail(self.db,dict(id=lot or self.lot))['item']

    def action(self,op='confirmUnpaid',**change):
        data=cmd(op,id=self.lot,rev=2,customer='222',price=110000,deadline=self.deadline)
        if op!='recheckWinner':data['banApplies']=True
        if op in ('confirmUnpaid','banWinner'):data['checkedPayment']=True
        return {**data,**change}

    def execute(self,command):
        return desk.mutate(self.engine,OWNER,command)['id']

    def blocked(self):
        return self.db.snapshot('222')['auctionBanned']

    def prepared(self):
        self.execute(self.action())
        draft=self.execute(self.action('relist'))
        item=self.item(draft)
        args=dict(self.fields,id=draft,rev=item['rev'],photos=item['photos'],start=None,stop=self.t+900)
        self.execute(cmd('save',**args))
        return draft

    def test_manager_confirms_only_after_deadline_with_exact_details(self):
        self.t=self.deadline-1
        self.assertRaisesRegex(Stop,'changed',self.execute,self.action())
        self.t+=1
        row=self.item()
        self.assertTrue(row['canConfirmUnpaid'])
        self.assertEqual(row['unpaidEvidence'],'no_checkout')
        self.assertTrue(row['canRelist'] and row['canBanWinner'])
        self.assertFalse(self.blocked())
        for op in ('recheckWinner','confirmUnpaid','banWinner','relist'):
            self.assertRaisesRegex(Stop,'forbidden',desk.handle,KEY,self.engine,self.info,
                                   dict(self.action(op),proof=proof('222')))
        for field,value in [('checkedPayment',False),('checkedPayment',1),('confirm','relist'),
                 ('deadline',self.t+1),('rev',5),('customer','333'),('price',220000),
                 ('banApplies',False),('banApplies',1)]:
            with self.subTest(field=field):
                self.assertRaises(Stop,self.execute,self.action(**{field:value}))
        self.assertRaises(Stop,self.execute,self.action('relist'))
        self.assertFalse(self.blocked())
        command=self.action()
        self.assertEqual(desk.handle(KEY,self.engine,self.info,dict(command,proof=proof()))['id'],self.lot)
        self.assertEqual(self.execute(command),self.lot)
        self.assertTrue(self.blocked())
        self.assertRaisesRegex(Stop,'changed',self.execute,self.action())
        self.assertTrue(self.item()['canRelist'])
        self.assertTrue(self.item()['auctionBanned'])
        self.assertFalse(self.db.snapshot('333')['auctionBanned'])
        self.assertNotIn('auctionBanned',self.db.snapshot())
        other=scm_ledger.Ledger(self.db.path,self.db.gateway,clock=lambda:self.t)
        with other.tx() as tx:self.assertTrue(policy.blocked(tx,'222'))
        self.assertEqual(self.api.calls,0)

    def test_direct_relist_then_optional_ban_is_independent_and_audited(self):
        self.t=self.deadline
        req=self.action('relist',checkedPayment=True)
        draft=self.execute(req)
        self.assertEqual(self.execute(req),draft)
        item=self.item()
        self.assertTrue(item['canBanWinner'] and item['banApplies'])
        self.assertFalse(item['canRelist'] or item['auctionBanned'] or self.blocked())
        self.assertEqual(item['relistedAs'],draft)
        with self.db.tx() as tx:
            original=tx.one('SELECT * FROM scma_unpaid WHERE lot=?',self.lot)
            self.assertEqual(original['banned'],0)
        self.t+=20
        ban=self.action('banWinner')
        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(list(pool.map(self.execute,[ban]*3)),[self.lot]*3)
        self.assertTrue(self.blocked())
        self.assertFalse(self.item()['canBanWinner'] or self.item()['canRelist'])
        self.assertRaisesRegex(Stop,'changed',self.execute,self.action('banWinner'))
        other=scm_ledger.Ledger(self.db.path,self.db.gateway,clock=lambda:self.t)
        with other.tx() as tx:
            self.assertTrue(policy.blocked(tx,'222'))
            self.assertEqual(tx.one('SELECT * FROM scma_unpaid WHERE lot=?',self.lot),original)
            self.assertEqual(tx.rows("SELECT cid,subject,at FROM scma_staff_log WHERE action='banWinner'"),
                             [dict(cid=OWNER,subject=self.lot,at=self.t)])

    def test_explicit_ban_then_relist_both_require_correct_attestation(self):
        self.t=self.deadline
        for op in ('banWinner','relist'):
            for change in [dict(checkedPayment=False),dict(checkedPayment=1),dict(checkedPayment=None),
                           dict(checkedPayment=True,price=1),dict(checkedPayment=True,banApplies=False),
                           dict(checkedPayment=True,customer='333')]:
                self.assertRaises(Stop,self.execute,self.action(op,**change))
        self.assertFalse(self.blocked())
        self.assertIsNone(self.item()['unpaidConfirmedAt'])
        self.execute(self.action('banWinner'))
        self.assertTrue(self.blocked() and self.item()['canRelist'])
        self.assertFalse(self.item()['canBanWinner'] or self.item()['relistedAs'])
        self.assertRaisesRegex(Stop,'confirm',self.execute,self.action('relist',checkedPayment=False))
        draft=self.execute(self.action('relist',checkedPayment=True))
        self.assertEqual(self.item()['relistedAs'],draft)
        self.assertTrue(self.blocked())
        self.assertFalse(self.item()['canRelist'])

    def test_late_payment_between_direct_relist_and_ban_wins(self):
        order,rows=self.rows()
        self.api.orders=[]
        self.t=self.deadline
        pay.sweep(self.engine)
        draft=self.execute(self.action('relist',checkedPayment=True))
        self.api.orders=[order]
        self.assertRaisesRegex(Stop,'review',self.execute,self.action('banWinner'))
        self.assertFalse(self.blocked())
        self.assertEqual(self.won()['status'],'paid')
        self.assertTrue(self.item(draft)['relistConflict'])

    def test_late_receipt_overrides_an_independent_ban_record(self):
        order,rows=self.rows()
        self.api.orders=[]
        self.t=self.deadline
        pay.sweep(self.engine)
        draft=self.execute(self.action('relist',checkedPayment=True))
        self.execute(self.action('banWinner'))
        self.assertTrue(self.blocked())
        pay.record(self.db,self.lot,'501',order,rows)
        self.assertFalse(self.blocked())
        self.assertTrue(self.item(draft)['relistConflict'])
        self.assertFalse(self.item()['canBanWinner'] or self.item()['canRelist'])

    def test_relist_copies_only_product_and_preserves_original_result(self):
        self.t=self.deadline
        self.execute(self.action())
        original=self.item()
        req=self.action('relist')
        with ThreadPoolExecutor(max_workers=3) as pool:
            ids=list(pool.map(self.execute,[req]*3))
        self.assertEqual(len(set(ids)),1)
        new=ids[0]
        self.assertNotEqual(new,self.lot)
        self.assertRaisesRegex(Stop,'changed',self.execute,self.action('relist'))
        draft=self.item(new)
        self.assertEqual(draft['relistedFrom'],self.lot)
        self.assertEqual(self.item()['relistedAs'],new)
        self.assertFalse(self.item()['canRelist'])
        self.assertEqual((draft['phase'],draft['start'],draft['stop'],draft['bids'],draft['rev']),
                         ('draft',None,None,0,1))
        for field in ('opening','photos','title','description','category','categoryMode'):
            self.assertEqual(original[field],draft[field])
        self.assertEqual(draft['step'],sales.increment(original['opening']))
        self.assertNotIn('leader',draft)
        self.assertEqual(self.item()['bids'],2)
        self.assertEqual(self.item()['leader'],'222')
        self.assertEqual(self.won()['status'],'expired')
        self.assertRaises(Stop,desk.photo_bytes,self.db,new,draft['photos'][0],True)
        with self.db.tx() as tx:
            for table in ('scma_sale','scma_sale_bid','scma_sale_offer','scma_winpay'):
                self.assertIsNone(tx.one('SELECT 1 FROM '+table+' WHERE lot=?',new))

    def test_ban_prevents_new_offers_only(self):
        self.t=self.deadline
        draft=self.prepared()
        self.execute(cmd('publishNow',id=draft,rev=2))
        bid=dict(op='offer',key=str(uuid.uuid4()),terms=policy.TERMS,price=1500000,version=0,lot=draft)
        self.assertRaisesRegex(Stop,'auction_banned',self.call,'222',bid)
        self.assertRaisesRegex(Stop,'terms',self.call,'333',dict(bid,terms=''))
        self.call('333',bid)
        self.assertEqual(self.item(draft)['leader'],'333')
        self.assertEqual(self.won()['status'],'expired')

    def test_no_retroactive_penalty_or_retroactive_acceptance_by_retry(self):
        draft=self.execute(cmd('save',**dict(self.fields,start=None,stop=self.t+30)))
        self.execute(cmd('publishNow',id=draft,rev=1))
        bid=dict(key=str(uuid.uuid4()),price=2000000,version=0,lot=draft)
        with self.db.tx() as tx:
            sales.place(tx,'222',bid,self.t)
            sales.place(tx,'222',dict(bid,terms=policy.TERMS),self.t)
        self.lot=draft
        self.t+=30+43200
        self.assertFalse(self.item()['banApplies'])
        self.assertFalse(self.item()['canBanWinner'])
        self.assertTrue(self.item()['canRelist'])
        args=dict(banApplies=False,deadline=self.t,price=self.fields['opening'])
        self.assertRaisesRegex(Stop,'changed',self.execute,self.action('banWinner',**args))
        self.assertRaises(Stop,self.execute,self.action(**dict(args,banApplies=True)))
        self.execute(self.action(**args))
        self.execute(self.action('relist',**args))
        self.assertFalse(self.blocked())

    def test_unfinished_or_ambiguous_checkout_cannot_be_penalized(self):
        order,rows=self.rows()
        order.update(financial_status='pending',paid_on=None)
        self.api.rows=[]
        self.t=self.deadline
        self.assertTrue(self.item()['waitReconciliation'])
        self.assertFalse(self.item()['canBanWinner'] or self.item()['canRelist'])
        for op in ('banWinner','relist'):
            self.assertRaisesRegex(Stop,'review',self.execute,self.action(op,checkedPayment=True))
        self.assertRaisesRegex(Stop,'review',self.execute,self.action())
        self.execute(self.action('recheckWinner'))
        self.assertEqual(self.item()['checkoutStatus'],'review')
        self.assertRaisesRegex(Stop,'review',self.execute,self.action())
        self.assertFalse(self.blocked())
        order.update(cancelled_on=iso(self.t),financial_status='voided')
        self.execute(self.action('recheckWinner'))
        self.assertEqual(self.item()['unpaidEvidence'],'closed_checkout')
        self.execute(self.action())
        self.assertTrue(self.blocked())
        self.api.rows=rows
        self.assertRaisesRegex(Stop,'review',self.execute,self.action('relist'))
        self.assertFalse(self.blocked())

    def test_abandoned_checkout_rechecked_for_delayed_paid_order_before_confirmation(self):
        order,rows=self.rows()
        self.api.orders=[]
        self.t=self.deadline
        pay.sweep(self.engine)
        self.assertTrue(self.item()['canConfirmUnpaid'])
        self.api.orders=[order]
        self.assertRaisesRegex(Stop,'review',self.execute,self.action())
        self.assertEqual(self.won()['status'],'paid')
        self.assertFalse(self.blocked())
        self.assertRaises(Stop,self.execute,self.action('relist'))

    def test_late_receipt_invalidates_ban_and_prevents_resale(self):
        order,rows=self.rows()
        self.api.orders=[]
        self.t=self.deadline
        pay.sweep(self.engine)
        draft=self.prepared()
        self.assertTrue(self.blocked())
        self.api.orders=[order]
        self.assertRaisesRegex(Stop,'review',self.execute,cmd('publishNow',id=draft,rev=2))
        self.assertTrue(self.item(draft)['relistConflict'])
        self.assertEqual(self.item(draft)['phase'],'draft')
        self.assertFalse(self.blocked())
        self.assertEqual(self.won()['status'],'paid')
        self.assertRaisesRegex(Stop,'review',self.execute,cmd('publishNow',id=draft,rev=2))

    def test_late_receipt_prevents_followup_offers_and_checkout(self):
        order,rows=self.rows()
        self.api.orders=[]
        self.t=self.deadline
        pay.sweep(self.engine)
        draft=self.prepared()
        self.execute(cmd('publishNow',id=draft,rev=2))
        bid=dict(op='offer',key=str(uuid.uuid4()),terms=policy.TERMS,price=1500000,version=0,lot=draft)
        self.call('333',bid)
        pay.record(self.db,self.lot,'501',order,rows)
        self.assertFalse(self.blocked())
        listing=next(i for i in self.db.snapshot()['lots'] if i['id']==draft)
        self.assertTrue(listing['paused'] and listing['readOnly'])
        self.assertNotIn('leader',listing)
        self.assertRaisesRegex(Stop,'review',self.call,'222',dict(bid,key=str(uuid.uuid4()),version=1))
        self.t+=900
        self.assertRaisesRegex(Stop,'review',self.call,'333',dict(op='winCheckout',lot=draft))
        self.assertEqual(self.api.calls,1)

    def test_unavailable_incomplete_or_ambiguous_order_reads_fail_closed(self):
        self.start()
        self.t=self.deadline
        pay.sweep(self.engine)
        with patch.object(self.api,'read',side_effect=TimeoutError):
            self.assertRaises(TimeoutError,self.execute,self.action())
        for orders in ([{'id':None}], [dict(id=5,line_items=[{}])],
                       [dict(id=i,line_items=[dict(sku='another')]) for i in range(1,101)]):
            self.api.orders=orders
            self.assertRaisesRegex(Stop,'review',self.execute,self.action())
        self.assertFalse(self.blocked())
