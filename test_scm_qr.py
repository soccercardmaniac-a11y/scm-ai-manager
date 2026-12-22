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
        self.rows[0].update(authorization='DO_NOT_EXPORT',user_id=None,
                            receipt={'transactionId':'DO_NOT_EXPORT','unfamiliar':'DO_NOT_EXPORT'})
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
