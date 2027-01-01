"""Offline Sapo contract checks; no customer data or real network."""
from copy import deepcopy
import unittest

import scm_offer_codes as codes
from scm_identity import ADMIN, Stop


CODE = 'SCMO' + 'BA73E6' * 4
NOW = 1798533180


class Response:
    def __init__(self, data, status=201):
        self.data, self.status_code = data, status

    def json(self):
        return deepcopy(self.data)


class Fake:
    def __init__(self):
        self.reads, self.writes = [], []
        self.rule, self.vouchers = None, []
        self.fail, self.attach = {}, False
        self.sample = [{'id': 42, 'title': 'PRIVATE'}]
        self.before, self.after = {}, {}
        self.code_changes = {}

    def post(self, url, *, json, follow_redirects):
        assert follow_redirects is False
        self.writes.append((url, deepcopy(json)))
        fail = self.fail.get(len(self.writes))
        if isinstance(fail, Exception):
            raise fail
        if fail:
            return Response({}, fail)
        if url == ADMIN + 'price_rules.json':
            self.rule = dict(json['price_rule'], id=42)
            if self.attach:
                self.vouchers = [self.voucher(CODE)]
                self.rule['code'] = CODE
            return Response({'price_rule': self.rule})
        assert url == ADMIN + 'price_rules/42/discount_codes.json'
        assert json == {'discount_code': {'code': CODE}}
        assert self.reads[-2:] == [('price_rules/42.json', {}), ('price_rules/42/discount_codes.json', {})]
        v = self.voucher(CODE)
        self.vouchers.append(v)
        return Response({'discount_code': v})

    @staticmethod
    def voucher(code):
        return dict(code=code, id=67, price_rule_id=42, usage_count=0)

    def read(self, c, path, **params):
        assert c is self
        self.reads.append((path, params))
        if path == 'price_rules.json':
            return {'price_rules': self.sample}
        if path == 'price_rules/42.json':
            rule = deepcopy(self.rule)
            rule['starts_at'] = rule.pop('starts_on')
            rule['ends_at'] = rule.pop('ends_on')
            rule['value'] += '.00'
            rule.update(self.after if len(self.writes) > 1 else self.before)
            return {'price_rule': rule}
        assert path == 'price_rules/42/discount_codes.json'
        return {'discount_codes': [dict(v, **self.code_changes) for v in self.vouchers]}


class VoucherTest(unittest.TestCase):
    def setUp(self):
        self.api = Fake()

    def issue(self, **override):
        p = dict(code=CODE, variant='321', discount=3000, now=NOW, expires=NOW+43200)
        p.update(override)
        return codes.issue(self.api, self.api, **p)

    def denied(self, reason='review', **override):
        with self.assertRaises(Stop) as exc:
            self.issue(**override)
        self.assertEqual(str(exc.exception), reason)

    def test_probe_bounded_and_no_leaks(self):
        for sample, expected in (([], True), (self.api.sample, True), (None, False),
                                 ([{}, {}], False), ([{'id': False}], False)):
            self.api.sample = sample
            self.assertIs(codes.probe(self.api, self.api), expected)
            self.assertEqual(self.api.reads[-1], ('price_rules.json', dict(limit=1)))
        self.assertFalse(self.api.writes)

    def test_valid_across_discount_and_independent_readbacks(self):
        self.assertEqual(self.issue(), '42')
        request = self.api.writes[0][1]['price_rule']
        self.assertEqual(request['value'], '-3000')
        self.assertEqual(request['entitled_variant_ids'], [321])
        self.assertEqual(request['allocation_method'], 'across')
        self.assertTrue(request['exclude_type'] and request['once_per_customer'])
        self.assertEqual(request['usage_limit'], 1)
        self.assertEqual(codes.instant(request['ends_on']), NOW + 43200)
        self.assertEqual((len(self.api.writes), len(self.api.reads)), (2, 4))

    def test_provider_linked_code_reused_once(self):
        self.api.attach = True
        self.assertEqual(self.issue(), '42')
        self.assertEqual(len(self.api.writes), 1)

    def test_nested_code_without_redundant_parent(self):
        for attach in (True,False):
            self.api=Fake()
            self.api.attach=attach
            self.api.before=self.api.after=dict(status='active',times_used=0,suggest_enabled=False,
                                                combines_with={'order_discounts':False})
            self.api.voucher=lambda code: dict(id=67,code=code,usage_count=0)
            self.assertEqual(self.issue(),'42')
            self.assertEqual(len(self.api.writes),1 if attach else 2)

    def test_readback_never_issues_when_missing(self):
        self.assertEqual(self.issue(),'42')
        self.api.vouchers=[]
        with self.assertRaises(Stop):
            codes.readback(self.api,self.api,rid='42',code=CODE,variant='321',
                           discount=3000,now=NOW,expires=NOW+43200)
        self.assertEqual(len(self.api.writes),2)

    def test_invalid_input_never_reaches_sapo(self):
        for bad in (dict(code='SMALL'), dict(code='abc$' * 12), dict(variant=True),
                    dict(variant='042'), dict(discount=-1), dict(discount=True),
                    dict(now=0), dict(expires=NOW), dict(expires=NOW+43201)):
            with self.subTest(bad=bad):
                self.denied(**bad)
        self.assertFalse(self.api.writes or self.api.reads)

    def test_unsafe_rule_prevents_code_post(self):
        for change in (dict(title='wrong'),dict(id=91),dict(target_selection='all'),
                       dict(target_type='shipping_line'),dict(entitled_variant_ids=[]),
                       dict(entitled_variant_ids=[321,322]),dict(entitled_variant_ids=[322]),
                       dict(entitled_product_ids=['531']),dict(entitled_collection_ids=[6]),
                       dict(value='-2999'),dict(value='-3000.5'),dict(value='3000'),
                       dict(value_type='percentage'),dict(allocation_method='each'),
                       dict(usage_limit=True),dict(usage_limit=None),dict(usage_limit=2),
                       dict(once_per_customer=False),dict(exclude_type=False),dict(exclude_type=None),
                       dict(customer_selection='prerequisite'),dict(prerequisite_saved_search_ids=[12]),
                       dict(starts_at=None),dict(ends_at=None),dict(ends_on='2029-01-01T00:00:00Z'),
                       dict(automatic=True),dict(combinable=True),dict(code=CODE),
                       dict(status='disabled'),dict(suggest_enabled=True),
                       dict(times_used=1),dict(times_used=False),dict(combines_with={'order_discounts':True})):
            with self.subTest(change=change):
                self.api = Fake()
                self.api.before = change
                self.denied()
                self.assertEqual(len(self.api.writes), 1)

    def test_changed_rule_and_changed_or_used_code_are_rejected(self):
        self.api.after = {'usage_limit': None}
        self.denied()
        self.assertEqual(len(self.api.writes), 2)
        for change in (dict(code=CODE+'X'),dict(price_rule_id='21'),dict(id=77),
                       dict(usage_count=1),dict(usage_count=None),dict(usage_count='0'),
                       dict(usage_count=False),dict(price_rule_id=None),dict(id=None)):
            with self.subTest(change=change):
                self.api = Fake()
                self.api.code_changes = change
                self.denied()
                self.assertEqual(len(self.api.writes), 2)

    def test_foreign_or_ambiguous_linked_code_never_replaced(self):
        for vouchers in ([Fake.voucher('OTHER')], [Fake.voucher(CODE)] * 2):
            self.api = Fake()
            self.api.vouchers = vouchers
            self.denied()
            self.assertEqual(len(self.api.writes), 1)

    def test_denial_vs_ambiguous_write_no_retry(self):
        for n in (1, 2):
            for error in (401, 403, 422, 429, 500, TimeoutError(CODE)):
                self.api = Fake()
                self.api.fail = {n: error}
                self.denied('manual' if error in (401, 403) or (n==1 and error==422) else 'review')
                self.assertEqual(len(self.api.writes), n)
