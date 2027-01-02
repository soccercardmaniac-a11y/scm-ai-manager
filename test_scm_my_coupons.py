"""Local ledger and simulated Sapo reads only."""
from contextlib import nullcontext
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from scm_identity import Stop
from scm_ledger import Ledger
from scm_my_coupons import list_mine
from scm_newyear import START, END, DAY1_START, DAY1_END


class MyCoupons(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now = START + 600
        self.db = Ledger(folder.name + '/test.db', 'offline', clock=lambda: self.now)
        self.api = Mock()
        self.api.client.side_effect = lambda: nullcontext(None)
        self.app = SimpleNamespace(db=self.db, provider=self.api)

    def win(self, slot, cid='101', state='active', attempt=1):
        code = 'SCM27' + str(slot).zfill(18)
        prize = 'v30' if slot >= 14 else 'v50' if slot >= 4 else 'packs'
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_ny2027_spin_d2
                   (slot,id,cid,request_id,attempt,granted,prize,at) VALUES(?,?,?,?,?,2,?,?)""",
                  slot, 'reward'+str(slot), cid, 'req'+str(slot), attempt, prize, self.now)
            if state:
                tx.do("INSERT INTO scma_ny2027_voucher_d2 VALUES(?,?,?,?,?,?)",
                      'reward'+str(slot), code, state, self.now, END, str(slot))
        return code

    def usage(self, rule, code, count):
        return dict(discount_codes=[dict(id=rule+1000, code=code, usage_count=count, price_rule_id=rule)])

    def mine(self, cid='101'):
        return list_mine(self.app, cid)['items']

    def test_scope_and_no_writes(self):
        self.win(14, '999')
        self.win(2, '101', state=None)
        self.assertEqual(self.mine(), [])
        self.assertEqual(self.mine('202'), [])
        self.api.client.assert_not_called()
        for cid in ['', None, '101 OR 1', '0101', 101]:
            with self.assertRaises(Stop):
                self.mine(cid)
        code = self.win(15, attempt=2)
        self.api.read.return_value = self.usage(15, code, 0)
        expected = dict(state='active', code=code, amount=30000, source='ny2027', minimum=150000, combinable=False,
                        issued=self.now, expires=END)
        self.assertEqual(self.mine(), [expected])
        self.api.read.assert_called_once_with(None, 'price_rules/15/discount_codes.json')
        self.assertEqual(self.mine(), [expected])
        self.api.post.assert_not_called()

    def test_usage_and_expiry(self):
        first = self.win(21)
        second = self.win(22, attempt=2)
        self.api.read.side_effect = [self.usage(22, second, 1), self.usage(21, first, 0)]
        a, b = self.mine()
        self.assertEqual(a['code'], first)
        self.assertEqual(b['state'], 'used')
        self.assertNotIn('code', b)
        self.now = END
        self.assertEqual([r['state'] for r in self.mine()], ['expired', 'expired'])
        self.assertTrue(all('code' not in item for item in self.mine()))
        self.assertEqual(self.api.read.call_count, 2)

    def test_both_tiers_and_previous_day_history_stay_separate(self):
        archived='SCM27'+'AB'*9
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_ny2027_spin_v2
                  (slot,id,cid,request_id,attempt,granted,prize,at)
                  VALUES(14,'old','101','past',1,1,'v10',?)""", DAY1_START+1)
            tx.do("INSERT INTO scma_ny2027_voucher_v2 VALUES('old',?,'active',?,?,'88')",
                  archived, DAY1_START+1, DAY1_END)
        self.assertEqual(self.mine(),[dict(state='expired',source='ny2027',amount=10000,
                                         issued=DAY1_START+1,expires=DAY1_END)])
        self.api.client.assert_not_called()
        low = self.win(14)
        high = self.win(4, attempt=2)
        self.api.read.side_effect = [self.usage(4,high,0), self.usage(14,low,0)]
        items = self.mine()
        self.assertEqual([(r['amount'],r.get('minimum'),r.get('code')) for r in items],
                         [(50000,200000,high),(30000,150000,low),(10000,None,None)])
        self.assertNotIn(archived,str(items))
        self.assertEqual(self.mine('999'),[])
        self.assertEqual(self.api.read.call_count,2)
        self.now=END
        self.assertTrue(all(r['state']=='expired' and 'code' not in r for r in self.mine()))

    def test_pending_and_in_flight(self):
        self.win(14, state=None)
        hidden = self.win(15, state='issuing', attempt=2)
        self.assertEqual([r['state'] for r in self.mine()], ['pending', 'pending'])
        with self.db.tx() as tx:
            tx.do("UPDATE scma_ny2027_voucher_d2 SET state='review'")
        self.assertNotIn(hidden, str(self.mine()))
        self.api.client.assert_not_called()

    def test_offline_or_mismatched_provider_never_substitutes_codes(self):
        code = self.win(23)
        self.api.read.side_effect = [TimeoutError(), self.usage(23, 'someone-else', 0),
                                     self.usage(24, code, 0), self.usage(23, code, False)]
        for _ in range(4):
            result, = self.mine()
            self.assertEqual((result['code'], result['state']), (code, 'unknown'))
        self.app.provider = None
        self.assertEqual(self.mine()[0]['state'], 'unknown')

    def test_expiry_during_read(self):
        code = self.win(24)
        def read(client, path):
            self.now = END
            return self.usage(24, code, 0)
        self.api.read.side_effect = read
        item, = self.mine()
        self.assertEqual(item['state'], 'expired')
        self.assertNotIn('code', item)
