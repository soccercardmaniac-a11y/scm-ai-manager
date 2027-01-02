"""Paid Keep Stack gifts. Real parcel, ledger and SPX client, local test transports."""
import json
import os
import unittest
from unittest.mock import patch

import httpx
from scm_identity import Stop
import scm_shipping as shipping
import scm_spx_client as client
import scm_spx_direct as direct
import test_scm_ny_shipping as gifts
import test_scm_spx_direct as carrier
from test_scm_sapo_ship_sync import CODE
from test_scm_shipping import KEY
from test_scm_stack_ship import RECIPIENT


class PaidGiftSPX(unittest.TestCase):
    act = gifts.GiftParcels.act
    add = gifts.GiftParcels.add
    award = gifts.GiftParcels.award
    send = gifts.GiftParcels.send
    provider = carrier.Direct.provider

    def setUp(self):
        gifts.GiftParcels.setUp(self)
        self.requests, self.creates = [], []
        self.uncertain = self.refused = self.stale = False
        self.enterContext(patch.dict(os.environ, dict(carrier.ENV, SCM_SPX_MODE='live',
                                                     SCM_SPX_SENDER=json.dumps(carrier.SENDER))))
        self.ctx = client.Client(transport=httpx.MockTransport(self.provider))
        self.enterContext(patch.object(client, 'Client', return_value=self.ctx))

    def paid(self, *, incomplete=False):
        location = dict(carrier.DEST, street='Số 1, Đường Thử') if incomplete else carrier.DEST
        address = ', '.join(location[k] for k in ('street', 'ward'))
        if not incomplete:
            address += ', ' + location['province']
        with patch.dict(RECIPIENT, address=address):
            self.ticket = self.f.paid([self.award(5)])
        self.ids = ['s'+self.ticket]
        self.preview = self.act('preview', ids=self.ids)
        self.pack = self.preview['binding']
        self.form = dict(grams=200, recipient=self.preview['recipient'], location=location)

    def spx(self, action, **data):
        return self.act('directSPX', ids=self.ids, binding=self.pack, action=action, confirm=action, **data)

    def quote(self, **extra):
        quote = self.spx('quote', **self.form, **extra)
        best = quote['offers'][0]
        self.assertEqual((best['id'], best['total']), ('FLAT16', 16000))
        self.assertFalse(self.creates)
        return dict(self.form, **extra, quoteId=quote['quoteId'], pickupId=quote['pickup'][0]['id'],
                    offerId=best['id'], total=best['total'])

    def test_toploader_paid_draft_book_then_handoff_once_without_sapo_fulfillment(self):
        with patch.object(shipping, '_read', side_effect=AssertionError('No physical Sapo order')), \
             patch.object(shipping.sapo_sync, 'enqueue') as enqueue:
            self.paid()
            plan = self.preview
            self.assertTrue(plan['giftOnlyPaid'])
            self.assertEqual((plan['anchorId'], plan['sapoUrl'], plan['sapoEligible']), ('', '', False))
            self.assertEqual((plan['goodsValue'], plan['cod'], plan['shippingPaid']), (0, 0, 20000))
            self.assertEqual((plan['orders'], plan['lines'][0]['quantity']), (['Lì xì SCM · 05'], 1))
            self.assertTrue(plan['direct']['enabled'])
            self.assertIsNone(plan['weightGrams'])
            self.assertFalse(self.requests)
            with self.assertRaises(Stop):
                self.act('spxTicket', ids=self.ids, binding=self.pack, action='quote', confirm='quote',
                         grams=200, channel='direct')
            booking = self.quote()
            for _ in range(2):
                result = self.spx('book', **booking)
                self.assertEqual(result['tracking'], CODE)
                self.assertNotIn('sync', result)
            self.assertEqual(len(self.creates), 1)
            payload = self.creates[0]
            self.assertEqual(payload['fulfillment_info']['cod_collection'], 0)
            self.assertEqual(payload['fulfillment_info']['voucher_code'], 'FLAT16')
            self.assertEqual(payload['parcel_info'].get('express_insured_value', 0), 0)
            self.assertEqual(payload['parcel_info']['parcel_item_name'], 'SCM Toploader 35PT')
            self.assertEqual(payload['parcel_info']['parcel_item_quantity'], 1)
            self.assertTrue(self.spx('label')['labelUrl'].endswith('.pdf'))
            booked = self.act('preview', ids=self.ids)
            self.assertEqual((booked['binding'], booked['tracking']), (self.pack, CODE))
            with self.assertRaises(Stop):
                self.spx('sync')
            with self.assertRaises(Stop):
                self.act('send', ids=self.ids, binding=self.pack, confirm='send',
                         carrier=direct.FIRM, tracking=CODE, syncSapo=True)
            with self.db.tx() as tx:
                self.assertIsNone(tx.one('SELECT claimed_at FROM scma_ny2027_spin_v2')['claimed_at'])
            for _ in range(2):
                self.assertTrue(self.send(booked, self.ids, tracking=CODE)['saved'])
            enqueue.assert_not_called()
        self.f.check_group(self.ticket, 'sent', 1)
        with self.db.tx() as tx:
            self.assertIsNotNone(tx.one('SELECT claimed_at FROM scma_ny2027_spin_v2')['claimed_at'])
            self.assertEqual(len(tx.rows("SELECT * FROM scma_ship_event WHERE action='sendShip'")), 1)
            self.assertFalse(tx.rows('SELECT * FROM scma_sapo_ship_sync'))
            self.assertIsNone(direct.record(tx, self.pack)['details'])

    def test_missing_province_requires_confirmation_and_preserves_recipient(self):
        self.paid(incomplete=True)
        original = self.form['recipient']
        with self.assertRaises(Stop):
            self.spx('quote', **self.form)
        # A comma in the street does not turn the last ward into a province.
        wrong = dict(street='Số 1', ward='Đường Thử', district='', province=carrier.DEST['ward'])
        with self.assertRaises(Stop):
            self.spx('quote', **dict(self.form, location=wrong))
        for change in (dict(recipient=dict(original, phone='0900000999')),
                       dict(recipient=dict(original, name='Changed')),
                       dict(location=dict(self.form['location'], street='Changed'))):
            with self.assertRaises(Stop):
                self.spx('quote', confirmProvince=True, **dict(self.form, **change))
        self.assertFalse(self.requests)
        booking = self.quote(confirmProvince=True)
        for change in (dict(confirmProvince=False), dict(location=dict(self.form['location'], province='Đà Nẵng'))):
            with self.assertRaises(Stop):
                self.spx('book', **dict(booking, **change))
        self.assertFalse(self.creates)
        self.spx('book', **booking)
        self.assertEqual(self.creates[0]['deliver_info']['deliver_state'], carrier.DEST['province'])
        with self.db.tx() as tx:
            stored = tx.one('SELECT address FROM scma_shipment WHERE id=?', self.ticket)
            self.assertEqual(stored['address'], original['address'])

    def pending(self):
        self.paid()
        booking = self.quote()
        self.uncertain = True
        with self.assertRaisesRegex(Stop, 'spx_uncertain'):
            self.spx('book', **booking)
        with self.assertRaisesRegex(Stop, 'spx_pending'):
            self.spx('book', **booking)
        self.assertTrue(self.act('preview', ids=self.ids)['spxPending'])
        self.requests.clear()

    def test_lost_booking_response_only_allows_lookup_of_same_reference(self):
        self.pending()
        self.assertEqual(self.spx('lookup')['tracking'], CODE)
        self.assertEqual([p.split('/')[-1] for p in self.requests], ['batch_search_order'])
        self.assertEqual(len(self.creates), 1)

    def test_background_recovery_never_rebooks_or_dispatches(self):
        self.pending()
        self.f.t += 21
        with patch.dict(os.environ, SAPO_API_SECRET=KEY):
            direct.recover(self.f.engine)
        self.assertEqual([p.split('/')[-1] for p in self.requests], ['batch_search_order'])
        self.assertEqual(self.act('preview', ids=self.ids)['tracking'], CODE)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT sent FROM scma_pack WHERE id=?', self.pack)['sent'])
            self.assertFalse(tx.rows('SELECT * FROM scma_sapo_ship_sync'))

    def test_register_external_label_while_disconnected_does_not_dispatch(self):
        self.ctx._mode = 'test'
        self.paid()
        self.assertFalse(self.preview['direct']['enabled'])
        result = self.spx('register', tracking=CODE)
        self.assertEqual(result['tracking'], CODE)
        self.assertNotIn('sync', result)
        with self.assertRaises(Stop):
            self.spx('register', tracking=CODE+'X')
        self.assertFalse(self.requests)
        with self.db.tx() as tx:
            self.assertIsNone(tx.one('SELECT sent FROM scma_pack WHERE id=?', self.pack)['sent'])
            self.assertFalse(tx.rows('SELECT * FROM scma_sapo_ship_sync'))

    def test_invalid_fee_or_changed_gift_prevents_booking_and_registration(self):
        self.paid()
        booking = self.quote()
        self.requests.clear()
        for bad in (dict(refunds=[{}]), dict(tracking_number=CODE), dict(tracking_numbers=[CODE]),
                    dict(fulfillments=[{}]),
                    dict(customer_id='333'), dict(financial_status='pending')):
            with patch.dict(self.f.fee_order, bad):
                with self.assertRaisesRegex(Stop, 'review'):
                    self.spx('book', **booking)
                with self.assertRaisesRegex(Stop, 'review'):
                    self.spx('register', tracking=CODE)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_stack SET lines='[]' WHERE oid='ny27-5'")
        with self.assertRaises(Stop):
            self.spx('book', **booking)
        self.assertFalse(self.requests)

    def test_unrequested_gift_cannot_get_a_label_or_be_added_to_paid_gifts(self):
        self.award(5)
        ids = ['hny27-5']
        plan = self.act('preview', ids=ids)
        self.assertFalse(plan.get('giftOnlyPaid'))
        self.assertFalse(plan['direct']['enabled'])
        with self.assertRaises(Stop):
            self.act('directSPX', ids=ids, binding=plan['binding'], action='register',
                     confirm='register', confirmStack=True, tracking=CODE)
        self.act('release', ids=ids, binding=plan['binding'], confirm='release')
        ticket = self.f.paid([self.award(3, attempt=2)])
        mixed = self.act('preview', ids=['s'+ticket, *ids])
        self.assertFalse(mixed.get('giftOnlyPaid'))
        self.assertFalse(mixed['direct']['enabled'])
        self.assertFalse(self.requests)
