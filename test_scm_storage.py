from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import httpx
from unittest.mock import patch

from scm_identity import Stop
from scm_evidence import Sapo
from scm_ledger import Ledger, Engine, enabled
from scm_pgcheck import _exercise
from test_scm_ops import Gateway
from test_scm_ledger import T, GATE, emit


class Storage(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = str(Path(work.name)/'wallet.db')

    def test_scoped_flow_rollback(self):
        ledger = Ledger(self.path, '')
        with self.assertRaisesRegex(RuntimeError, 'rollback'):
            with ledger.tx() as tx:
                _exercise(tx)
                raise RuntimeError('rollback')
        self.assertTrue(ledger.validate())
        self.assertTrue(ledger.idle())
        with ledger.tx() as tx:
            for table in ('member','lot','hold','bid','event','intent','withdrawal','command'):
                self.assertEqual(tx.rows('SELECT * FROM scma_'+table), [])

    def test_block_trial_payments(self):
        flags = dict(SCM_AUCTION_TRIAL='1', SCM_SETTLEMENT_CHECK='passed', SCM_AUCTION_ENABLE='verified',
                     SCM_QR_GATEWAY=GATE, SCM_HOLD_VARIANT='123')
        with patch.dict('os.environ', flags, clear=True), patch('scm_ledger.db_path',return_value=self.path):
            self.assertFalse(enabled())
            report = {}
            engine = Engine('', '', report)
            self.assertTrue(report['trial'])
            self.assertFalse(report['money'])
            self.assertFalse(engine.db.live)
            self.assertEqual(report['audit'], 'balanced')
            with patch('scm_ledger.load_member',return_value=T):
                w=engine.handle('12',{'op':'open'})['wallet']
                self.assertEqual(w['free']+w['held']+w['wait'],0)
            second = Engine('', '', {})
            self.assertEqual(second.handle('12',{'op':'view'})['wallet'], w)
            for op in ('bid','pay','withdraw','revoke'):
                with self.assertRaisesRegex(Stop,'offline'):
                    second.handle('12',{'op':op})

    def test_storage_markers(self):
        with patch('scm_ledger.db_path',return_value=self.path),patch.dict('os.environ',{},clear=True):
            engine=Engine('', '', {})
            self.assertTrue(engine.ready())
            self.assertTrue(engine.db.idle())
            engine.db.schedule('lot','Storage check','https://scmhobbystore.com/test.webp',1,9999999999,1000000,10000)
            self.assertFalse(engine.db.idle())
            self.assertFalse(engine.public()['live'])

    def test_metadata_without_payment(self):
        api=Gateway()
        self.assertEqual(api.qr_compatibility(),'no_eligible_sample')
        _,_,o,rows=emit('EXAMPLE')
        api.orders=[o]
        api.payment=rows
        self.assertEqual(api.qr_compatibility(),'qr_name_only')
        rows[0]['payment_method_id']=7665769
        self.assertEqual(api.qr_compatibility(),'qr_method_observed')
        rows[0]['status']='pending'
        self.assertEqual(api.qr_compatibility(),'unconfirmed')
        rows[0]['status']='success'
        rows[0]['gateway']='manual'
        self.assertEqual(api.qr_compatibility(),'unconfirmed')

    def test_read_only_fallback(self):
        _,_,order,receipts=emit('EXAMPLE')
        seen=[]
        def respond(request):
            self.assertEqual(request.method,'GET')
            seen.append(request.url.path)
            if 'status' in request.url.params or 'fields' in request.url.params:
                return httpx.Response(422)
            if request.url.path.endswith('/orders.json'):
                return httpx.Response(200,json={'orders':[order]})
            return httpx.Response(200,json={'transactions':receipts})
        api=Sapo('','','')
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            self.assertEqual(api._find_orders(client,10,1,'id,note'),[{'id':'501','note':'EXAMPLE'}])
            self.assertEqual(api._payment_fields(client,'501')[0]['gateway'],GATE)
        self.assertEqual(len(seen),5)

    def test_no_read_fallback_on_denied(self):
        api=Sapo('','','')
        def respond(request):
            self.assertIn('status',request.url.params)
            return httpx.Response(403)
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            self.assertRaises(httpx.HTTPStatusError,api._find_orders,client,20,1,'id,note')
