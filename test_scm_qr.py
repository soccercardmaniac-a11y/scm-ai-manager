import json
import unittest
from scm_identity import Stop
from scm_qr import sample
from test_scm_ops import Gateway
from test_scm_ledger import emit

class TestCheck(unittest.TestCase):
    def setUp(self):
        self.api=Gateway()
        _,_,order,self.rows=emit('DO_NOT_EXPORT')
        self.order=dict(order,name='#123456',order_number=123456)
        self.api.orders=[self.order]
        self.rows[0].update(authorization='DO_NOT_EXPORT',user_id=None)
        self.rows[0]['receipt'].update(transactionId='DO_NOT_EXPORT',unfamiliar='DO_NOT_EXPORT')
        self.api.payment=self.rows

    def test_shape_and_lookup(self):
        d=sample(self.api)
        self.assertEqual(d['result'],'observed')
        self.assertNotIn('DO_NOT_EXPORT',json.dumps(d))
        self.assertNotIn('123456',json.dumps(d))
        self.assertNotIn('unfamiliar',json.dumps(d))
        self.assertIn('transaction_id',d['signals'][0]['receipt_fields'])
        self.assertEqual(sample(self.api,'#123456',True)['status'],'matched')
        self.assertEqual(sample(self.api,'123457',True)['result'],'not_found')
        with self.assertRaises(Stop):sample(self.api,'#123456',False)
        with self.assertRaises(Stop):sample(self.api,'../abc',True)

    def test_pending_or_invalid(self):
        self.order['financial_status']='pending'
        self.assertEqual(sample(self.api)['result'],'no_paid_web')
        self.order['financial_status']='paid'
        self.rows[0]['amount']=300
        self.assertEqual(sample(self.api,'',True)['status'],'review')
        self.rows[0]['kind']='authorization'
        self.assertEqual(sample(self.api)['result'],'no_qr')
        self.rows[0]['kind']='sale'
        self.rows.append({'kind':'refund'})
        self.assertEqual(sample(self.api)['result'],'no_qr')

    def test_processor_tag_not_sufficient(self):
        self.rows[0]['receipt']['payment_type']='MBBANK'
        self.assertEqual(sample(self.api,'',True)['status'],'matched')
        self.rows[0]['user_id']=100
        self.assertEqual(sample(self.api,'',True)['status'],'review')
        self.rows[0]['user_id']=None
        self.rows[0]['receipt']['payment_type']='MBBANK manual'
        self.assertEqual(sample(self.api,'',True)['status'],'review')
        self.rows[0]['receipt']['payment_type']='MBBANK'
        self.rows[0]['receipt']['order_id']='22'
        self.assertEqual(sample(self.api,'',True)['status'],'review')

    def test_prefer_matching_receipt(self):
        class Recent(Gateway):
            def read(self,c,path,**kwargs):
                if path=='orders.json':return {'orders':self.orders}
                if path=='orders/502.json':return {'order':self.orders[1]}
                if path=='orders/502/transactions.json':return {'transactions':self.next}
                return super().read(c,path,**kwargs)
        api=Recent()
        _,_,second,api.next=emit('EXAMPLE',order='502',tx='702')
        api.orders=[self.order,second]
        api.payment=self.rows
        self.rows[0]['user_id']=1
        result=sample(api,'',True)
        self.assertEqual(result['order'],'502')
        self.assertTrue(result['signals'][0]['verified'])
        self.assertEqual(sample(api,'#123456',True)['status'],'review')

import os
import tempfile
import uuid
from types import SimpleNamespace as NS
from unittest.mock import patch
from scm_qr_trial import start,poll,summary,VARIANT,PRODUCT
from scm_hold import proposed
from scm_identity import ADMIN,account_ref
from scm_desk import handle
from scm_ledger import Ledger
from test_scm_ledger import T,GATE,iso
from test_scm_desk import proof,KEY

class Sandbox(Gateway):
    def __init__(self):
        super().__init__()
        self.deposit=dict(proposed(),id=int(PRODUCT))
        self.v=self.deposit['variants'][0]
        self.v.update(id=int(VARIANT))
        self.writes=[]
    def put(self,path,json):
        assert path==ADMIN+'products/'+PRODUCT+'.json'
        patch=json['product']
        assert patch['id']==int(PRODUCT)
        self.writes.append(patch)
        if 'variants' in patch:
            assert patch['variants'][0]['id']==int(VARIANT)
            self.v['inventory_quantity']=patch['variants'][0]['inventory_quantity']
        else:self.deposit['published_on']=patch['published_on']
        return NS(raise_for_status=lambda:None)

class TestOwnerTrial(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.t=T
        self.db=Ledger(d.name+'/ledger','',clock=lambda:self.t)
        self.api=Sandbox()
        self.info=dict(audit='balanced',backup='verified',scheduler='ready',qr_metadata='verified_retail_receipt')
        self.engine=NS(db=self.db,provider=self.api,info=self.info,ready=lambda:True)
        self.data=dict(key=str(uuid.uuid4()),amount=20000,confirm='testQr',op='testQr')
        env=patch.dict(os.environ,SCM_AUCTION_TRIAL='0',SCM_AUCTION_OWNER_REF=account_ref(KEY,'11'))
        env.start()
        self.addCleanup(env.stop)
    def status(self):
        with self.db.tx() as tx:return summary(tx,self.t)
    def tearDown(self):
        self.assertTrue(self.db.validate())
        with self.db.tx() as tx:
            for table in ('scma_event','scma_hold','scma_bank','scma_lot','scma_intent','scma_bid'):
                self.assertFalse(tx.one('SELECT 1 FROM '+table))
        self.assertFalse(self.db.live)
    def order(self,who='11'):
        trial=start(self.engine,'11',self.data)
        _,_,o,self.api.payment=emit(trial['code'],customer=who)
        o['line_items'][0]['variant_id']=int(VARIANT)
        self.api.payment[0]['receipt']['payment_type']='MBBANK'
        self.api.orders=[o]
        self.t+=4
        return o
    def test_no_implicit_publication(self):
        self.assertIsNone(handle(KEY,self.engine,self.info,dict(proof=proof('11'),op='overview'))['qrTest'])
        for cid in ('12','13'):
            self.assertRaises(Stop,handle,KEY,self.engine,self.info,dict(self.data,proof=proof(cid)))
        poll(self.engine)
        self.assertRaises(Stop,start,self.engine,'11',dict(self.data,confirm=''))
        self.assertRaises(Stop,start,self.engine,'11',dict(self.data,amount=1))
        self.info['qr_metadata']='observed'
        self.assertRaises(Stop,start,self.engine,'11',self.data)
        self.assertFalse(self.api.writes)
    def test_timed_cleanup(self):
        first=handle(KEY,self.engine,self.info,dict(self.data,proof=proof('11')))
        self.assertEqual(first['status'],'ready')
        self.assertEqual(first,start(self.engine,'11',self.data))
        self.assertEqual(len(self.api.writes),2)
        self.assertTrue(self.api.deposit['published_on'])
        self.assertEqual(self.api.v['inventory_quantity'],1)
        self.assertRaises(Stop,start,self.engine,'11',dict(self.data,key=str(uuid.uuid4())))
        self.t+=300
        poll(self.engine)
        self.assertEqual(self.status()['status'],'expired')
        self.assertFalse(self.api.deposit['published_on'])
        self.assertEqual(self.api.v['inventory_quantity'],0)
        self.assertFalse(self.status()['cleanup'])
    def test_no_credit_on_valid_order(self):
        order=self.order()
        order['financial_status']='pending'
        self.api.payment[0]['status']='pending'
        poll(self.engine)
        self.assertEqual(self.status()['status'],'waiting')
        self.assertNotIn('code',self.status())
        order['financial_status']='paid'
        self.api.payment[0]['status']='success'
        self.api.v['inventory_quantity']=0
        poll(self.engine)
        self.assertEqual(self.status()['status'],'verified')
        self.assertFalse(self.status()['cleanup'])
        self.assertFalse(self.api.deposit['published_on'])
        self.assertRaises(Stop,start,self.engine,'11',dict(self.data,key=str(uuid.uuid4())))
        poll(self.engine)
        with self.db.tx() as tx:
            self.assertEqual(len(tx.one('SELECT reference_hash FROM scma_qr_test')['reference_hash']),64)
    def test_other_customer_not_accepted(self):
        self.order('12')
        poll(self.engine)
        self.assertEqual(self.status()['status'],'review')
        self.assertFalse(self.api.deposit['published_on'])
    def test_manual_paid_not_accepted(self):
        self.order()
        self.api.payment[0]['user_id']=1212
        poll(self.engine)
        self.assertEqual(self.status()['status'],'review')
    def test_late_payment(self):
        o=self.order()
        o['financial_status']='pending'
        self.api.payment[0]['status']='pending'
        poll(self.engine)
        self.t+=301
        o['financial_status']='paid'
        self.api.payment[0]['status']='success'
        poll(self.engine)
        self.assertEqual(self.status()['status'],'review')
        self.assertFalse(self.api.deposit['published_on'])
    def test_product_drift_blocks_setup(self):
        self.api.v['price']=30000
        self.assertRaises(Stop,start,self.engine,'11',self.data)
        self.assertFalse(self.api.writes)
    def test_delayed_web_listing_after_cleanup(self):
        order=self.order()
        order['note']='\r\n'+order['note']+'  '
        self.t+=301
        poll(self.engine)
        self.assertEqual(self.status()['status'],'expired')
        before=list(self.api.writes)
        with patch.object(self.api,'_find_orders',return_value=[]):
            poll(self.engine,retry=False)
            self.assertEqual(self.status()['status'],'expired')
            poll(self.engine)
        self.assertEqual(self.status()['status'],'verified')
        self.assertFalse(self.status()['cleanup'])
        self.assertTrue(self.info['qr_trial_checks']['paid_list_match'])
        self.assertTrue(all(type(v) is bool for v in self.info['qr_trial_checks'].values()))
        self.assertNotIn(order['note'].strip(),json.dumps(self.info))
        poll(self.engine)
        self.assertEqual(self.api.writes,before)
    def test_missing_note_on_both_lists(self):
        o=self.order()
        read=self.api.read
        def projected(c,path,**args):
            if path=='orders.json':return {'orders':[dict(o,note=None)]}
            return read(c,path,**args)
        with patch.object(self.api,'read',side_effect=projected):
            poll(self.engine)
        self.assertEqual(self.status()['status'],'verified')
        self.assertTrue(self.info['qr_trial_checks']['detail_match'])
    def test_after_deadline_not_credited(self):
        o=self.order()
        self.t+=301
        poll(self.engine)
        o['paid_on']=iso(T+300)
        poll(self.engine)
        self.assertEqual(self.status()['status'],'review')
        self.assertFalse(self.info['qr_trial_checks']['paid'])
    def test_no_acceptance_by_amount_or_substring(self):
        o=self.order()
        o['note']='x'+o['note']
        poll(self.engine)
        self.assertEqual(self.status()['status'],'ready')
        self.t+=2101
        poll(self.engine)
        o['note']=o['note'][1:]
        poll(self.engine)
        self.assertEqual(self.status()['status'],'expired')
    def test_ambiguous_orders_not_accepted(self):
        o=self.order()
        self.api.orders.append(dict(o,id=502))
        poll(self.engine)
        self.assertEqual(self.status()['status'],'review')
    def test_retry_after_cleanup_connection_failure(self):
        self.order()
        with patch('scm_qr_trial.hide',side_effect=OSError()):
            poll(self.engine)
        self.assertTrue(self.status()['cleanup'])
        poll(self.engine)
        self.assertFalse(self.status()['cleanup'])
        self.assertFalse(self.api.deposit['published_on'])
