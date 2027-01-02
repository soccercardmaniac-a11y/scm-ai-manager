"""Exercise the SPX helper with a real local ledger, no Sapo/SPX side effects."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scm_identity import Stop
import test_scm_shipping as fixture
from test_scm_ledger import iso
import test_scm_ny_shipping as gifts
from test_scm_stack_ship import RECIPIENT

CODE='SPXVN0000000111'
LOCATION=dict(street='Số 1, Đường thử',ward='Phường Thử',district='',province='Hà Nội')


class GiftSapo(unittest.TestCase):
    act=fixture.Parcels.act
    add=fixture.Parcels.add
    send=fixture.Parcels.send
    spx=fixture.Parcels.spx
    redeem=fixture.Parcels.redeem
    award=gifts.GiftParcels.award

    def setUp(self):
        fixture.Parcels.setUp(self)
        with patch.dict(RECIPIENT,address=LOCATION['street']+', '+LOCATION['ward']):
            self.key=self.f.paid([self.award(5)])
        self.ids=['s'+self.key]
        self.preview=self.open()
        self.assertTrue(self.preview['giftSapo'])
        self.assertFalse(self.preview['anchorId'])
        self.created=None
        self.post=self.enterContext(patch.object(self.f.api,'post',side_effect=self.create))

    def open(self):
        return self.act('preview',ids=self.ids)

    def create(self,url,json):
        self.created=dict(json['order'],id='787',name='#787',created_on=iso(self.f.t),
                          cancelled_on=None,closed_on=None,shipping_lines=[],fulfillment_status=None,
                          fulfillments=[],refunds=[],total_price=0,total_discounts=0)
        self.created['line_items'][0]['id']=888
        self.f.api.orders.append(self.created)
        return SimpleNamespace(status_code=201,json=lambda:dict(order=self.created))

    def issue(self,action='quote',**fields):
        args=dict(ids=self.ids,grams=200)
        if action=='quote':args.update(location=LOCATION,confirmGift=True,confirmProvince=True)
        return self.spx(self.preview,action,**dict(args,**fields))

    def test_zero_cost_order_then_regular_quote_book_print_and_send(self):
        for bad in (dict(confirmGift=False),dict(confirmProvince=False),dict(grams=0),
                    dict(location=dict(LOCATION,ward='Phường khác')),dict(syncSapo=True)):
            with self.assertRaises(Stop):self.issue(**bad)
        self.post.assert_not_called()
        result=self.issue()
        self.assertEqual(result['anchorId'],'787')
        self.assertEqual(result['anchor'],'#787')
        self.assertNotEqual(result['anchorId'],self.f.fee_order['id'])
        self.assertEqual(self.created['shipping_address']['province'],'Hà Nội')
        self.assertEqual(self.created['line_items'][0]['price'],0)
        first=self.redeem(result['ticket'])
        self.assertEqual((first['order'],first['goods'],first['grams']),('787',0,200))
        with self.assertRaisesRegex(Stop,'ship_address'):
            self.issue(location=dict(LOCATION,province='Hải Phòng'))
        quote=self.redeem(self.spx(self.preview,ids=self.ids,grams=200,confirmGift=True)['ticket'])
        self.post.assert_called_once()
        self.assertFalse(self.open().get('direct'))
        with self.assertRaises(Stop):
            self.issue('book',quoteId=quote['quoteId'],total=16000,syncSapo=True)
        booking=self.issue('book',quoteId=quote['quoteId'],total=16000,syncSapo=False)
        arm=self.redeem(booking['ticket'],'book')['arm']
        with patch.dict(self.created['shipping_address'],phone='0900000001'):
            with self.assertRaises(Stop):self.redeem(arm,'arm')
        with patch.dict(self.f.fee_order,refunds=[{}]):
            with self.assertRaises(Stop):self.redeem(arm,'arm')
        self.assertTrue(self.redeem(arm,'arm')['armed'])
        with self.assertRaises(Stop):self.issue()
        self.assertTrue(self.open()['spxPending'])
        self.created.update(fulfillments=[dict(status='success',tracking_number=CODE,
                            tracking_company='SPX Express',order_id=787,line_items=[dict(id=888,quantity=1)])],
                            fulfillment_status='fulfilled')
        final=self.open()
        self.assertEqual(final['tracking'],CODE)
        label=self.redeem(self.issue('print')['ticket'],'print')
        self.assertEqual((label['tracking'],label['order']),(CODE,'787'))
        with self.assertRaises(Stop):self.send(final,self.ids,tracking=CODE+'1')
        self.assertTrue(self.send(final,self.ids,tracking=CODE)['saved'])
        self.assertTrue(self.send(final,self.ids,tracking=CODE)['saved'])
        self.f.check_group(self.key,'sent',1)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT destination FROM scma_gift_order')['destination'])
            self.assertFalse(tx.rows('SELECT * FROM scma_sapo_ship_sync'))
            self.assertFalse(tx.rows('SELECT * FROM scma_spx_direct'))
        self.post.assert_called_once()

    def test_release_cannot_duplicate_or_mix_the_gift_or_use_a_second_channel(self):
        self.issue()
        with self.assertRaises(Stop):self.send(self.preview,self.ids,tracking=CODE)
        with self.assertRaises(Stop):
            self.act('directSPX',action='register',confirm='register',ids=self.ids,
                     binding=self.preview['binding'],tracking=CODE)
        self.act('release',confirm='release',ids=self.ids,binding=self.preview['binding'])
        with self.assertRaises(Stop):self.act('preview',ids=['o601',*self.ids],manualStack=True)
        self.preview=self.open()
        self.assertTrue(self.preview['sapoEligible'])
        self.assertEqual(self.preview['anchorId'],'787')
        self.assertEqual(self.issue()['anchorId'],'787')
        self.post.assert_called_once()

    def test_recheck_only_after_ambiguous_post_and_missing_address(self):
        def lost(url,json):
            self.create(url,json)
            self.created['shipping_address'].pop('ward')
            raise TimeoutError()
        self.post.side_effect=lost
        with self.assertRaisesRegex(Stop,'gift_order_pending'):self.issue()
        pending=self.open()
        self.assertFalse(pending['sapoEligible'])
        self.assertIn('/orders/787',pending['sapoUrl'])
        with self.assertRaisesRegex(Stop,'ship_address'):self.issue()
        self.created['shipping_address']['ward']=LOCATION['ward']
        self.assertEqual(self.issue()['anchorId'],'787')
        self.post.assert_called_once()

    def test_refused_and_ambiguous_creation_have_different_retry_rules(self):
        self.post.side_effect=None
        self.post.return_value=SimpleNamespace(status_code=422,json=lambda:{'errors':{'address':'Invalid'}})
        with self.assertRaisesRegex(Stop,'gift_order_refused'):self.issue()
        self.post.side_effect=TimeoutError()
        for _ in range(2):
            with self.assertRaisesRegex(Stop,'gift_order_pending'):self.issue()
        self.assertEqual(self.post.call_count,2)

    def test_never_quote_changed_items_or_zero_value_unrelated_order(self):
        self.issue()
        for changes in (dict(total_price=1),dict(customer=dict(id=333)),dict(tags='',note=''),
                        dict(fulfillments=[dict(status='pending')]),dict(line_items=[]),dict(refunds=[{}])):
            with patch.dict(self.created,changes):
                with self.assertRaises(Stop):self.issue()
        self.post.assert_called_once()
