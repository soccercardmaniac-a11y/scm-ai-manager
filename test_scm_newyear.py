"""No Sapo writes or live spins. Real isolated SQLite transactions."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import secrets

import scm_newyear as ny
from scm_bank import GATEWAY
from scm_identity import Stop
from scm_ledger import Ledger


def iso(when):
    return datetime.fromtimestamp(when, timezone.utc).isoformat()


def order(cid='42', **params):
    row = dict(id=5, source_name='web', currency='VND', customer={'id':int(cid)},
               financial_status='paid', test=False, cancelled_on=None, refunds=[],gateway=GATEWAY,
               total_price=35000, created_on=iso(ny.START-600), paid_on=iso(ny.START-301),
               line_items=[dict(sku='SCM-M4-0218', price=35000, quantity=1, requires_shipping=True)])
    row.update(params)
    return row


def payment(o, **kw):
    data = dict(order_id=o['id'],id=103,amount=o['total_price'],currency='VND',
                created_on=o.get('paid_on') or o['created_on'],status='success',kind='sale',
                user_id=None, source_name='web',gateway=GATEWAY,
                receipt=dict(bank_code='TEST',payment_type='vietqr',reference='test-paid',
                             order_id=str(o['id'])))
    data.update(kw)
    return data


class Sapo:
    def __init__(self):
        self.users = {}
        self.orders = []
        self.reads = []
        self.empty_filter = False
        self.unavailable = False

    def client(self):
        return nullcontext(None)

    def read(self, client, path, **kw):
        self.reads.append(path)
        if self.unavailable:
            raise OSError('service down')
        if path.startswith('customers/'):
            cid = path.split('/')[1].split('.')[0]
            customer = dict(id=int(cid),state='enabled',created_on=iso(ny.START))
            customer.update(self.users.get(cid,{}))
            return dict(customer=customer)
        if path == 'orders.json':
            rows = self.orders
            if self.empty_filter and kw.get('customer_id'):
                return dict(orders=[])
            start = (kw['page']-1)*kw['limit']
            return dict(orders=rows[start:start+kw['limit']])
        if path.startswith('orders/'):
            oid = int(path.split('/')[1].split('.')[0])
            row = next(o for o in self.orders if o['id']==oid)
            full = getattr(self,'detail',row)
            if path.endswith('/transactions.json'):
                return dict(transactions=getattr(self,'receipts',[payment(full)]))
            return dict(order=full)
        raise AssertionError(path)


class NewYear(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name+'/test.db'
        self.now = ny.START+600
        self.db = Ledger(self.path,'test',clock=lambda:self.now)
        ny.init(self.db)
        self.api = Sapo()
        self.api.users['42'] = dict(created_on=iso(ny.START-86400))
        self.engine = SimpleNamespace(db=self.db,provider=self.api)

    def call(self,actor='42',op='status',*,on=True,manager=False,**kw):
        return ny.handle(self.engine,actor,dict(op=op,**kw),owner=manager,enabled=on)

    def spin(self,actor='42',rid=None,**kw):
        return self.call(actor,'spin',requestId=rid or secrets.token_hex(16),**kw)

    def test_server_clock_and_gate(self):
        self.assertEqual(iso(ny.START),'2027-01-02T08:00:00+00:00')
        self.assertEqual(iso(ny.END),'2027-01-02T17:00:00+00:00')
        self.assertEqual(ny.handle(self.engine,'42',dict(op='status'))['phase'],'disabled')
        with self.assertRaisesRegex(Stop,'disabled'):
            self.spin('51',on=False)
        for stamp, reason in [(ny.START-1,'upcoming'), (ny.END,'ended')]:
            self.now = stamp
            with self.assertRaisesRegex(Stop,reason):
                self.spin('51')
        self.assertFalse(self.api.reads)
        self.now = ny.START
        self.assertEqual(self.spin('51')['remaining'],0)
        self.now = ny.END-1
        self.assertNotIn('available',self.spin('52'))
        self.assertEqual(self.call('99',manager=True)['available'],198)
        self.now = ny.END
        self.assertEqual(len(self.call('51')['history']),1)

    def test_management_status_is_not_a_customer_purchase_check(self):
        self.api.unavailable = True
        status = self.call('99',manager=True)
        self.assertEqual((status['available'],status['remaining'],status['owner']), (200,0,True))
        self.assertEqual(status['inventory'], dict(capacity=200, opened=0, available=200,
                         prizes={key:dict(total=n,left=n) for key,n in ny.STOCK.items()}))
        self.assertFalse(self.api.reads)

    def test_owner_inventory_counts_opened_prizes_once_even_after_rejected_claim_or_retry(self):
        with patch.object(ny.secrets,'choice',side_effect=[1,3,5,19]):
            for uid in ('55','56','57','58'):
                token = secrets.token_hex(16)
                first = self.spin(uid, token)
                self.assertNotIn('inventory', first)
                self.assertEqual(first, self.spin(uid, token))
                self.assertNotIn('inventory', self.call(uid))
        snapshot = self.call('99',manager=True)
        counts = snapshot['inventory']
        self.assertEqual(counts, dict(capacity=200,opened=4,available=196,
                         prizes={k:dict(total=n,left=n-1) for k,n in ny.STOCK.items()}))
        self.assertEqual(snapshot['available'],counts['available'])
        self.assertEqual(self.call('99','winners',manager=True)['inventory'],counts)
        with self.assertRaisesRegex(Stop,'stack_only'):
            self.call('99','claim',manager=True,id=first['result']['id'])
        self.assertEqual(self.call('99',manager=True)['inventory'],counts)
        self.now = ny.END
        self.assertEqual(self.call('99',manager=True)['inventory'],counts)
        self.assertNotIn('inventory', self.call(None))
        self.assertNotIn('inventory', self.call('57'))

    def test_inventory_requires_verified_owner(self):
        with self.assertRaisesRegex(Stop, 'session'):
            self.call(None,manager=True)
        for args in (dict(inventory=True),dict(owner=True),dict(available=123)):
            with self.assertRaisesRegex(Stop, 'invalid'):
                self.call('55',**args)
        self.assertNotIn('inventory', self.call('55',on=False))
        self.assertNotIn('inventory', self.call(None,on=False))

    def test_only_manager_sees_inventory_and_no_forged_fields(self):
        self.assertNotIn('available',self.spin('51'))
        self.assertNotIn('available',self.call('51'))
        self.assertEqual(self.call('99',manager=True)['available'],199)
        guest = self.call(None)
        self.assertEqual((guest['remaining'],guest['limit'],guest['history']),(0,0,[]))
        self.assertFalse(guest['owner'])
        self.assertEqual(set(guest), {'now','start','end','enabled','phase','owner',
                                     'limit','remaining','history'})
        for actor in (None,'051',51,True,''):
            with self.assertRaisesRegex(Stop,'session'):
                self.spin(actor)
        for fields in (dict(cid='51'),dict(prize='box'),dict(slot=1),dict(limit=2),dict(owner=True),
                       dict(available=200),dict(enabled=True),dict(now=ny.START)):
            with self.assertRaisesRegex(Stop,'invalid'):
                self.spin('42',**fields)
        for token in (None,'','0'*31,'x'*32,123):
            with self.assertRaisesRegex(Stop,'invalid'):
                self.call('42','spin',requestId=token)
        for op in ('claim','winners'):
            with self.assertRaisesRegex(Stop,'forbidden'):
                self.call('42',op,**({'id':'a'*32} if op=='claim' else {}))
        self.assertTrue(self.call('99',manager=True)['owner'])

    def test_historical_merchandise_gets_two_total(self):
        self.api.orders = [order(closed_on=iso(ny.START-1)), order(id=6)]
        self.assertEqual(self.call()['limit'],2)
        first = self.spin()
        self.assertEqual((first['limit'],first['remaining']),(2,1))
        self.assertEqual(self.spin()['remaining'],0)
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin()
        self.assertEqual(len(self.call()['history']),2)
        self.assertFalse(self.call('51')['history'])

    def test_new_account_same_day_order_adds_only_one_turn(self):
        self.assertEqual(self.spin('51')['limit'],1)
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin('51')
        self.api.orders = [order('51',created_on=iso(ny.START+1),paid_on=iso(ny.START+2))]
        self.assertEqual(self.call('51')['remaining'],1)
        self.assertEqual(self.spin('51')['limit'],2)
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin('51')
        self.api.users['52'] = dict(created_on=iso(ny.START-1))
        self.assertEqual(self.call('52')['limit'],1)
        self.assertEqual(self.spin('52')['remaining'],0)
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin('52')

    def test_day_one_customer_needs_fresh_verification_for_second(self):
        self.api.orders = [order('51',created_on=iso(ny.START+2),paid_on=iso(self.now))]
        self.assertEqual(self.spin('51')['limit'],2)
        self.api.unavailable = True
        with self.assertRaisesRegex(Stop,'orders_unavailable'):
            self.spin('51')
        self.api.unavailable = False
        self.assertEqual(self.spin('51')['remaining'],0)
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin('51')

    def test_cancelled_refund_wrong_buyer_test_deposit_and_future_payment_excluded(self):
        for overrides in [dict(refunds=[{}]),dict(total_refunded=1),dict(test=True),
                          dict(source_name='pos'),dict(financial_status='pending'),
                          dict(customer_id=53),dict(customer={'id':86}),dict(currency='USD'),
                          dict(cancelled_on=iso(ny.START-1)),dict(total_price=0),
                          dict(line_items=[dict(quantity=1,requires_shipping=False)]),
                          dict(line_items=[dict(quantity=1,sku='SCM-HOLD',requires_shipping=True)]),
                          dict(paid_on=iso(self.now+1)),dict(paid_on='bad-time')]:
            with self.subTest(overrides=overrides):
                self.api.orders = [order(**overrides)]
                self.assertEqual(self.call()['limit'],1)
        self.api.users['42']['id'] = 75
        with self.assertRaisesRegex(Stop,'account'):
            self.spin()

    def test_legacy_filter_fallback_and_history_pages(self):
        self.api.empty_filter = True
        self.api.orders = [order('57',id=1000+i) for i in range(201)] + [order()]
        self.assertEqual(self.call()['limit'],2)
        self.assertEqual(self.api.reads.count('orders.json'),4)
        self.api.orders = [order(id=8), order(id=8)]
        self.api.orders[0]['customer']={'id':55}
        self.assertTrue(self.spin()['paymentPending'])
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin()

    def test_summary_missing_buyer_needs_positive_detail_match(self):
        self.api.orders = [order(customer={})]
        self.api.detail = order('77')
        self.assertEqual(self.call()['limit'],1)
        self.api.detail = order()
        self.assertEqual(self.call()['limit'],2)

    def test_lookup_receipt_through_spin_time(self):
        self.api.orders = [order(paid_on=None)]
        self.api.detail = order(paid_on=iso(ny.START-1))
        self.assertEqual(self.call()['limit'],2)
        self.api.detail = order(paid_on=None)
        receipt = payment(self.api.detail,created_on=iso(ny.START-1))
        self.api.receipts = [receipt]
        self.assertEqual(self.call()['limit'],2)
        for kw in (dict(created_on=iso(self.now+1)),dict(order_id=6),dict(status='pending'),
                   dict(kind='refund'),dict(amount=31000),dict(test=True)):
            self.api.receipts = [dict(receipt,**kw)]
            self.assertEqual(self.call()['limit'],1)

    def test_existing_account_upgrades_once_only_after_receipt(self):
        self.api.users['42']['created_on']=None
        self.api.orders = [order()]
        self.api.receipts = []
        self.assertEqual(self.call()['limit'],1)
        a = self.spin()
        self.assertEqual((a['limit'],a['remaining']),(1,0))
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin()
        self.api.receipts = [payment(self.api.orders[0])]
        self.assertEqual(self.call()['remaining'],1)
        second = self.spin()
        self.assertEqual(second['history'][0],a['result'])
        self.assertEqual((second['limit'],second['remaining']),(2,0))
        with self.assertRaisesRegex(Stop,'spent'):
            self.spin()

    def test_paid_timestamp_without_settled_merchandise_is_insufficient(self):
        self.api.orders=[order()]
        sale=payment(self.api.orders[0])
        for rows in ([],[dict(sale,status='pending')],[dict(sale,kind='authorization')],
                     [dict(sale,amount=1000)],[dict(sale,receipt={})],[dict(sale,user_id=11)],
                     [dict(sale,currency='USD')],[sale,dict(sale,kind='refund',id=200)],
                     [dict(sale,receipt=dict(sale['receipt'],order_id='7'))]):
            self.api.receipts=rows
            self.assertEqual(self.call()['limit'],1)
        self.api.receipts=[sale]
        for kw in (dict(subtotal_price=0),dict(total_discounts=35000),
                   dict(total_outstanding=10),dict(total_paid=0),
                   dict(line_items=[dict(price=0,quantity=1,requires_shipping=True)])):
            self.api.detail=order(**kw)
            self.assertEqual(self.call()['limit'],1)

    def test_refund_after_first_pack_preserves_history_but_not_bonus(self):
        self.api.orders=[order()]
        rid='1'*32
        a=self.spin(rid=rid)
        self.assertEqual(a['remaining'],1)
        for fields in (dict(refunds=[{'id':1}]),dict(cancelled_on=iso(self.now)),
                       dict(financial_status='refunded'),dict(total_refunded=1)):
            self.api.detail=order(**fields)
            self.assertEqual(self.call()['remaining'],0)
            with self.assertRaisesRegex(Stop,'spent'):
                self.spin()
            self.assertEqual(self.spin(rid=rid)['result'],a['result'])
        self.assertEqual(self.call('99',manager=True)['available'],199)

    def test_order_outage_keeps_one_base_pack_without_duplicate(self):
        self.api.orders=[order()]
        read=self.api.read
        def offline(client,path,**kw):
            if path.endswith('/transactions.json'):raise OSError('offline')
            return read(client,path,**kw)
        with patch.object(self.api,'read',side_effect=offline):
            self.assertTrue(self.call()['paymentPending'])
            self.assertEqual(self.spin()['remaining'],0)
            with self.assertRaisesRegex(Stop,'spent'):self.spin()
        self.assertEqual(self.call()['remaining'],1)
        self.assertEqual(self.spin()['remaining'],0)

    def test_split_payment_full_value_once(self):
        self.api.orders=[order()]
        sale=payment(self.api.orders[0])
        self.api.receipts=[dict(sale,amount=15000),
                           dict(sale,id=105,amount=20000,receipt=dict(sale['receipt'],reference='test-split'))]
        self.assertEqual(self.call()['limit'],2)
        self.api.receipts[1]['receipt']=sale['receipt']
        self.assertEqual(self.call()['limit'],1)
        self.api.receipts[1]['id']=sale['id']
        self.assertEqual(self.call()['limit'],1)

    def test_recheck_after_external_read_and_rollback(self):
        def crossed_midnight(*args):
            self.now = ny.END
            return 1
        with patch.object(ny,'_limit',side_effect=crossed_midnight):
            with self.assertRaisesRegex(Stop,'ended'):
                self.spin('55')
        self.now = ny.START+500
        self.api.unavailable = True
        with self.assertRaisesRegex(Stop,'orders_unavailable'):
            self.spin('55')
        self.api.unavailable = False
        with patch.object(ny,'_public',side_effect=ValueError):
            with self.assertRaises(ValueError):
                self.spin('55')
        self.assertEqual(self.call('99',manager=True)['available'],200)

    def test_replay_after_restart_sapo_failure_and_midnight(self):
        rid = 'e'*32
        first = self.spin('58',rid)['result']
        self.engine.db = Ledger(self.path,'test',clock=lambda:self.now)
        ny.init(self.engine.db)
        self.api.unavailable = True
        self.assertEqual(self.spin('58',rid)['result'],first)
        self.now = ny.END
        self.assertEqual(self.spin('58',rid)['result'],first)
        self.assertEqual(self.call('58')['history'],[first])
        self.assertEqual(self.call('99',manager=True)['available'],199)

    def test_concurrent_idempotence_per_account(self):
        self.api.orders = [order()]
        rid = 'a'*32
        with ThreadPoolExecutor(max_workers=8) as pool:
            receipts = list(pool.map(lambda _:self.spin('42',rid)['result']['id'], range(12)))
        self.assertEqual(len(set(receipts)),1)
        def other(i):
            try:
                return self.spin('42')['result']['id']
            except Stop as exc:
                return exc.reason
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(list(pool.map(other, range(10))).count('spent'),9)
        self.assertEqual(len(self.call()['history']),2)
        self.assertEqual(self.call('99',manager=True)['available'],198)

    def test_empty_preview_tables_keep_their_schema_but_do_not_block_new_prizes(self):
        with self.db.tx() as tx:
            tx.do("CREATE TABLE scma_ny2027_spin(id TEXT PRIMARY KEY,prize TEXT CHECK(prize='slab'))")
            tx.do("CREATE TABLE scma_ny2027_voucher(id TEXT REFERENCES scma_ny2027_spin(id))")
        self.engine.db = Ledger(self.path,'test',clock=lambda:self.now)
        with patch.object(ny.secrets,'choice',return_value=4):
            self.assertEqual(self.spin('51')['result']['prize'],'v50')
        with patch.object(ny.secrets,'choice',return_value=14):
            self.assertEqual(self.spin('52')['result']['prize'],'v30')
        with self.engine.db.tx() as tx:
            self.assertFalse(tx.one('SELECT * FROM scma_ny2027_spin'))
            self.assertEqual(tx.one("PRAGMA foreign_key_list(scma_ny2027_voucher_v2)")['table'],
                             'scma_ny2027_spin_v2')

    def test_day2_fresh_attempts_with_old_history_and_restart(self):
        with self.db.tx() as tx:
            for i in [1,2]:
                tx.do('INSERT INTO scma_ny2027_spin_v2 VALUES(?,?,?,?,?,?,?,?,NULL,NULL)',
                      i,str(i)*32,'42',str(i+2)*32,i,2,ny.DAY1_SLOTS[i-1],ny.DAY1_START+123)
            self.assertEqual(tx.one("PRAGMA foreign_key_list(scma_ny2027_voucher_d2)")['table'],
                             'scma_ny2027_spin_d2')
        self.assertFalse(self.call()['history'])
        self.assertEqual(self.call('99',manager=True)['available'],200)
        self.api.orders=[order()]
        self.assertEqual(self.call()['remaining'],2)
        with patch.object(ny.secrets,'choice',side_effect=[4,14]):
            result = self.spin(rid='c'*32)['result']
            self.assertEqual(result['prize'],'v50')
            self.engine.db = Ledger(self.path,'test',clock=lambda:self.now)
            self.assertEqual(self.spin(rid='c'*32)['result'],result)
            self.assertEqual(self.spin()['result']['prize'],'v30')
        self.assertEqual(self.call()['remaining'],0)
        with self.db.tx() as tx:
            self.assertEqual(len(tx.rows('SELECT id FROM scma_ny2027_spin_v2')),2)

    def test_prior_real_spins_prevent_a_second_pool(self):
        with self.db.tx() as tx:
            tx.do("CREATE TABLE scma_ny2027_spin(id TEXT PRIMARY KEY)")
            tx.do("INSERT INTO scma_ny2027_spin VALUES(?)", 'old-receipt')
        with self.assertRaisesRegex(Stop,'offline'):
            self.spin('51')
        self.assertFalse(self.api.reads)
        with self.db.tx() as tx:
            self.assertFalse(tx.one('SELECT * FROM scma_ny2027_spin_v2'))
            self.assertEqual(tx.one('SELECT id FROM scma_ny2027_spin')['id'],'old-receipt')

    def test_exact_inventory_concurrent_last_slot_and_claims(self):
        def attempt(n):
            try:
                return self.spin(str(1000+n))['result']['prize']
            except Stop as exc:
                return exc.reason
        with ThreadPoolExecutor(max_workers=8) as pool:
            counts = Counter(pool.map(attempt, range(212)))
        self.assertEqual(counts, dict(box=1,packs=2,v50=10,v30=200-1-2-10,soldout=12))
        self.assertEqual(self.call(None)['phase'],'soldout')
        self.assertNotIn('available',self.call(None))
        self.assertEqual(self.call('99',manager=True)['available'],0)
        inventory=self.call('99',manager=True)['inventory']
        self.assertEqual(inventory['opened'],inventory['capacity'])
        self.assertTrue(all(r['left']==0 for r in inventory['prizes'].values()))
        winners = self.call('91','winners',manager=True)['winners']
        self.assertEqual(len(set(r['id'] for r in winners)),200)
        self.assertEqual(len(set(r['cid'] for r in winners)),200)
        for code in ('box','v30'):
            item = next(r for r in winners if r['prize']==code)
            self.assertFalse(item['claimed'])
            for actor in ('91','92'):
                with self.assertRaisesRegex(Stop,'stack_only'):
                    self.call(actor,'claim',manager=True,id=item['id'])
            self.assertFalse(self.call(item['cid'])['history'][0]['claimed'])
            with self.db.tx() as tx:
                stored = tx.one('SELECT claimed_by FROM scma_ny2027_spin_d2 WHERE id=?',item['id'])
            self.assertIsNone(stored['claimed_by'])
        with self.assertRaisesRegex(Stop,'stack_only'):
            self.call('91','claim',manager=True,id='1'*32)
