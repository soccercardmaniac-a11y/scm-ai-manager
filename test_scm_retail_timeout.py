"""End-to-end retail expiry against SQLite, an in-memory Sapo and a stub mailer."""
from contextlib import nullcontext
from copy import deepcopy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scm_bank import GATEWAY, METHOD
from scm_identity import ADMIN
from scm_ledger import Ledger
import scm_retail_mail as mail
import scm_retail_timeout as expiry
from test_scm_ledger import iso,T


class Feed:
    gateway=GATEWAY

    def __init__(self,db):
        self.db=db
        self.orders,self.rows,self.posts,self.events={},{},[],[]
        self.after_list=None
        self.mode='ok'

    def client(self):return nullcontext(self)

    def add(self,**changes):
        oid=8001+len(self.orders)
        number=oid-6000
        stamp=iso(self.db.now())
        o=dict(id=oid,name='#'+str(number),order_number=number,source_name='web',test=False,
               currency='VND',created_on=stamp,modified_on=stamp,closed_on=None,cancelled_on=None,
               paid_on=None,financial_status='pending',gateway=GATEWAY,payment_method_id=int(METHOD),
               email='sale@example.org',customer=dict(id=111),note=None,total_price=90000,
               total_discounts=0,discount_codes=[],fulfillment_status=None,fulfillments=[],refunds=[],
               shipping_lines=[dict(title='Giao hàng tận nơi',price=20000)],
               line_items=[dict(id=19,product_id=92,variant_id=88,title='Toploader',quantity=2,
                                sku='BOX',requires_shipping=True,price=35000,fulfillment_status=None)])
        o.update(changes)
        self.orders[str(oid)]=o
        return o

    def read(self,c,path,**options):
        self.events.append(path)
        if path=='orders.json':
            items=deepcopy(list(self.orders.values())[::-1])
            if self.after_list:
                self.after_list()
                self.after_list=None
            return dict(orders=items if options.get('page',1)==1 else [])
        oid=path.split('/')[1].split('.')[0]
        if path=='orders/'+oid+'.json':return dict(order=deepcopy(self.orders[oid]))
        if path=='orders/'+oid+'/transactions.json':return dict(transactions=deepcopy(self.rows.get(oid,[])))
        raise AssertionError(path)

    def post(self,url,json,**options):
        self.posts.append((url,deepcopy(json),self.db.now()))
        self.events.append('post')
        if self.mode=='timeout':raise TimeoutError()
        o=self.orders[url.split('/')[-2]]
        stamp=iso(self.db.now())
        cancelled=dict(o,cancelled_on=stamp,closed_on=stamp,modified_on=stamp,
                       financial_status='voided',cancel_reason='other')
        if self.mode=='ok':o.update(cancelled)
        return SimpleNamespace(status_code=200,raise_for_status=lambda:None,
                               json=lambda:dict(order=deepcopy(cancelled)))


class RetailTimeout(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now=T
        self.db=Ledger(tmp.name+'/db',GATEWAY,clock=lambda:self.now)
        self.db.live=self.db.bid_mode=True
        self.feed=Feed(self.db)
        self.engine=SimpleNamespace(db=self.db,ready=lambda:True,provider=self.feed,
            info=dict(scheduler='ready',audit='balanced',backup='verified'))
        self.enterContext(patch.object(mail,'ready',return_value=True))
        self.enterContext(patch.object(mail,'provider',return_value='resend'))
        self.sent=self.enterContext(patch.object(mail,'send',side_effect=self.notify))
        self.feed.add(created_on=iso(T-1))  # Pre-activation, even if it expires later.
        expiry.sweep(self.engine)
        self.now+=20

    def notify(self,*args,**kwargs):
        self.feed.events.append('mail')
        return 'sent'

    def tick(self,count=4):
        for _ in range(count):
            expiry.sweep(self.engine)
            self.now+=30

    def test_buy_now_only_after_15_minutes_read_back_then_one_email(self):
        self.feed.add()
        self.now+=899
        expiry.sweep(self.engine)
        self.assertEqual(self.feed.posts,[])
        self.sent.assert_not_called()
        self.now+=1
        self.tick(8)
        self.assertEqual(len(self.feed.posts),1)
        url,payload,at=self.feed.posts[0]
        self.assertEqual(url,ADMIN+'orders/8002/cancel.json')
        self.assertGreaterEqual(at,T+20+900)
        self.assertEqual(payload,dict(order_cancel=dict(reason='other',restock=True,email=False)))
        self.sent.assert_called_once()
        self.assertIn('sale@example.org',str(self.sent.call_args))
        self.assertIn('#2002',str(self.sent.call_args))
        calls=self.feed.events
        self.assertIn('orders/8002.json',calls[calls.index('post')+1:calls.index('mail')])
        self.assertIn('orders/8002/transactions.json',calls[:calls.index('post')])

    def test_real_retail_stack_order_with_discount_also_expires(self):
        self.feed.add(shipping_lines=[dict(title='Keep Stack tại cửa hàng',price=0)],
                      total_discounts=5000,total_price=65000,discount_codes=[dict(code='NEW5',amount=5000)])
        self.now+=900
        self.tick()
        self.assertEqual([p[0] for p in self.feed.posts],[ADMIN+'orders/8002/cancel.json'])
        self.sent.assert_called_once()

    def test_old_paid_non_qr_partial_auction_mixed_and_uncertain_never_cancel(self):
        self.feed.add(financial_status='paid',paid_on=iso(self.now))
        self.feed.add(paid_on=iso(self.now))
        self.feed.add(gateway='COD')
        self.feed.add(financial_status='partially_paid')
        mixed=self.feed.add()
        mixed['line_items'].append(dict(mixed['line_items'][0],id=21,product_id=73,
                                        variant_id=75,sku='SCM-WIN-'+'A'*24))
        mixed['total_price']+=70000
        for kind,status in [('authorization','success'),('sale','success'),('capture','pending'),
                            ('sale','failure'),('capture','error'),('void','success')]:
            oid=self.feed.add()['id']
            self.feed.rows[str(oid)]=[dict(id=10,order_id=oid,gateway=GATEWAY,kind=kind,status=status,
                                         amount=90000,currency='VND',created_on=iso(self.now))]
        self.now+=900
        self.tick(8)
        self.assertEqual(self.feed.posts,[])
        self.sent.assert_not_called()

    def test_only_matching_successful_void_may_appear_after_cancel(self):
        order=self.feed.add()
        void=dict(id=29,order_id=order['id'],kind='void',status='success')
        self.assertFalse(expiry._no_funds(order,[void]))
        order.update(financial_status='voided',cancelled_on=iso(self.now))
        self.assertTrue(expiry._no_funds(order,[void],after=True))
        for rows in [[dict(void,order_id=222)],[dict(void,kind='sale')],[dict(void,status='failure')],
                     [dict(void,status='pending')],[dict(void,test=True)],[void,dict(void,id=30)]]:
            self.assertFalse(expiry._no_funds(order,rows,after=True))

    def test_stale_list_cannot_cancel_newly_paid_order(self):
        o=self.feed.add()
        self.now+=900
        self.feed.after_list=lambda:o.update(financial_status='paid',paid_on=iso(self.now))
        self.tick()
        self.assertEqual(o['financial_status'],'paid')
        self.assertEqual(self.feed.posts,[])
        self.sent.assert_not_called()

    def test_outstanding_if_present_must_be_full_and_other_paid_fields_zero(self):
        self.feed.add(total_outstanding='90000.00',total_paid='0.0')
        for change in [dict(total_outstanding=0),dict(total_outstanding=80000),
                       dict(total_outstanding=''),dict(paid_amount=1000),
                       dict(total_received=1),dict(total_refunded=1),dict(total_paid='1.00')]:
            self.feed.add(**change)
        self.now+=900
        self.tick(8)
        self.assertEqual([p[0] for p in self.feed.posts],[ADMIN+'orders/8002/cancel.json'])
        self.sent.assert_called_once()

    def test_sale_appears_during_second_transaction_check(self):
        self.feed.add()
        read=self.feed.read
        path='orders/8002/transactions.json'
        def late_sale(client,key,**options):
            if key==path and path in self.feed.events:
                self.feed.rows['8002']=[dict(id=91,order_id=8002,kind='sale',status='success',
                                             currency='VND',amount=90000,gateway=GATEWAY)]
            return read(client,key,**options)
        self.now+=900
        with patch.object(self.feed,'read',side_effect=late_sale):self.tick()
        self.assertIn('8002',self.feed.rows)
        self.assertEqual(self.feed.posts,[])
        self.sent.assert_not_called()

    def test_timeout_never_posts_again_or_emails_unproven_cancellation(self):
        self.feed.mode='timeout'
        self.feed.add()
        self.now+=900
        self.tick()
        self.now+=1200
        self.tick()
        self.assertEqual(len(self.feed.posts),1)
        self.sent.assert_not_called()

    def test_success_response_without_independent_confirmation_is_not_proof(self):
        self.feed.mode='stale'
        self.feed.add()
        self.now+=900
        self.tick(8)
        self.assertEqual(len(self.feed.posts),1)
        self.sent.assert_not_called()

    def test_resend_retries_the_same_message_with_one_key_and_rechecks_funds(self):
        self.sent.side_effect=['retry','sent']
        self.feed.add()
        self.now+=900
        self.tick(5)
        self.assertEqual(len(self.feed.posts),1)
        self.assertEqual(self.sent.call_count,2)
        self.assertEqual(*self.sent.call_args_list)
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT state FROM scma_retail_expiry')['state'],'sent')

    def test_late_payment_blocks_the_pending_email_retry(self):
        self.feed.add()
        self.now+=900
        self.sent.side_effect=['retry','sent']
        self.tick(1)
        self.feed.rows['8002']=[dict(id=21,order_id=8002,kind='sale',status='success')]
        self.tick()
        self.sent.assert_called_once()
        self.assertTrue(self.engine.info['retail_timeout']['needs_review'])

    def test_persistent_cutover_and_ordinary_query_budget(self):
        self.now+=3600
        full_page=[self.feed.add(created_on=iso(T+20),financial_status='paid') for _ in range(100)]
        with patch.object(self.feed,'read',side_effect=lambda *a,**kw:
            dict(orders=full_page if kw['page']==1 else [])) as read:
            self.tick(3)
            self.assertEqual([f.kwargs['page'] for f in read.call_args_list],[1,2,1,1])
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT started FROM scma_retail_policy')['started'],T+1)
