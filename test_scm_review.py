"""Real owner desk and ledger, local Sapo doubles only. Never send a live cancellation."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import scm_desk as desk
import scm_identity
from scm_identity import Stop
import scm_winpay as pay
import test_scm_desk as staff
from test_scm_ledger import iso
import test_scm_winbatch as multi
import test_scm_winpay as single


REFERENCE = 'SCM-ROUTE-728764'


class Review:
    tearDown = staff.Desk.tearDown

    def setup_controls(self):
        # Each temporary store has its own independent owner review quota.
        limits = patch.dict(scm_identity._rates, clear=True)
        limits.start()
        self.addCleanup(limits.stop)
        self.cancels = []
        self.api.post = self.cancel
        self.confirm_void = True
        self.order_data.update(fulfillment_status=None, fulfillments=[], refunds=[],
                               token='private-link', checkout_token='private-checkout')

    def cancel(self, url, json):
        self.assertTrue(url.endswith('/admin/orders/501/cancel.json'), url)
        self.assertEqual(set(json), {'order_cancel'})
        self.assertIs(json['order_cancel']['restock'], False)
        self.assertIs(json['order_cancel']['email'], False)
        self.assertFalse(json['order_cancel'].get('refund'))
        self.assertNotIn('amount', json['order_cancel'])
        self.assertEqual(self.order_data['financial_status'], 'pending')
        self.cancels.append(url)
        if self.confirm_void:
            self.void()
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                               json=lambda: {'order': deepcopy(self.order_data)})

    def void(self):
        self.order_data.update(cancelled_on=iso(self.t), financial_status='voided')

    def receive(self):
        self.order_data.update(financial_status='paid', paid_on=iso(self.t-1))
        self.payment[0]['created_on'] = self.order_data['paid_on']
        if hasattr(self.api, 'receipts'):
            self.api.receipts['501'] = self.payment
        else:
            self.api.rows = self.payment

    def item(self, lot=None):
        return desk.detail(self.db, dict(id=lot or self.lot))['item']

    def target(self):
        item = self.item()
        return dict(id=self.lot, rev=item['rev'], customer=item['leader'], price=item['price'],
                    deadline=item['deadline'], orderId=item.get('orderId'))

    def preview(self, who=staff.OWNER, **changes):
        request = dict(self.target(), op='reviewWinner', proof=staff.proof(who))
        result = desk.handle(staff.KEY, self.engine, self.info, dict(request, **changes))
        for sensitive in ('private-link', 'private-checkout', 'test-701', '/checkout/thankyou/'):
            self.assertNotIn(sensitive, str(result))
        return result

    def decision(self, op, preview):
        return staff.cmd(op, checkedPayment=True, reviewToken=preview['reviewToken'], **self.target())

    def manual(self, preview, reference=REFERENCE):
        return dict(self.decision('approveWinner', preview), manualReference=reference)

    def assert_manual(self, lots, result):
        self.assertFalse(self.cancels)
        self.assertEqual(self.order_data['financial_status'], 'pending')
        self.assertCountEqual(self.history('approveWinner'), lots)
        self.assertFalse(self.history('cancelWinner'))
        for lot in lots:
            item = self.item(lot)
            self.assertEqual((item['status'], item['orderId']), ('paid', '501'))
            self.assertIs(item['manualPayment'], True)
            self.assertEqual(item['manualMatch'], 'pending')
            self.assertEqual(item['paymentReferenceTail'], '8764')
            self.assertNotIn(REFERENCE, str(item))
        for viewer in ('222', '333', None):
            data = self.db.snapshot(viewer)
            self.assertNotIn(REFERENCE, str(data))
            self.assertNotIn('paymentReferenceTail', str(data))
            self.assertNotIn('manualPayment', str(data))
            self.assertNotIn('manualMatch', str(data))
        self.assertNotIn(REFERENCE, str(result))
        with self.db.tx() as tx:
            receipts = tx.rows('SELECT * FROM scma_win_receipt')
            self.assertNotIn(REFERENCE, '\n'.join(tx.conn.iterdump()))
        self.assertEqual(len(receipts), 1)
        record = receipts[0]
        self.assertEqual((record['oid'], record['origin'], record['tail']), ('501','manual','8764'))
        self.assertEqual(record['fingerprint'], pay.receipt_key(REFERENCE))
        self.assertEqual(record['total'], self.order_data['total_price'])
        self.assertEqual(record['match_state'], 'pending')

    def assert_matching_receipt(self, lots):
        request = self.manual(self.preview())
        saved = self.run_action(request)
        self.t += 301
        pay.sweep(self.engine)
        self.assertEqual(self.info['winner_cart'], 'active')
        self.assert_manual(lots, saved)
        with self.db.tx() as tx:
            self.assertFalse(pay.paid_group_ok(tx, '501', self.order_data))
        # Even a successful QR cannot unlock partner processing on its own.
        # First match its reference to the owner's bank statement.
        self.receive()
        self.payment[0]['receipt']['reference'] = 'scm.route/728764'
        recorded_at = self.t - 1
        with self.db.tx() as tx:
            self.assertFalse(pay.paid_group_ok(tx, '501', self.order_data))
        self.t += 301
        pay.sweep(self.engine)
        self.assertEqual(self.info['winner_cart'], 'active')
        for lot in lots:
            item = self.item(lot)
            self.assertEqual((item['manualMatch'],item['status']), ('matched','paid'))
        with self.db.tx() as tx:
            self.assertTrue(pay.paid_group_ok(tx, '501', self.order_data))
            initial = tx.rows('SELECT lot,ref,receipt,paid_at FROM scma_winpay ORDER BY lot')
            self.assertEqual(len(initial), len(lots))
            self.assertEqual(sum(r['receipt']=='701' for r in initial), 1)
            self.assertEqual({r['paid_at'] for r in initial}, {recorded_at})
            master = tx.one('SELECT lot FROM scma_winpay WHERE oid=?', '501')['lot']
        self.t += 300
        pay.check(self.engine, master)
        self.assertEqual(self.run_action(request), saved)
        with self.db.tx() as tx:
            self.assertEqual(initial, tx.rows('SELECT lot,ref,receipt,paid_at FROM scma_winpay ORDER BY lot'))
            self.assertEqual(len(tx.rows('SELECT oid FROM scma_win_receipt')), 1)
        self.assertCountEqual(self.history('approveWinner'), lots)
        self.assertFalse(self.cancels)

    def run_action(self, data):
        return desk.mutate(self.engine, staff.OWNER, data)

    def history(self, op):
        with self.db.tx() as tx:
            return [r['subject'] for r in tx.rows(
                'SELECT subject FROM scma_staff_log WHERE cid=? AND action=?', staff.OWNER, op)]

    def expire(self):
        self.t = self.deadline + 420
        self.db.tick()
        pay.sweep(self.engine)
        self.assertEqual(self.item()['checkoutStatus'], 'review')

    def assert_safe(self):
        self.assertEqual(self.history('approveWinner') + self.history('cancelWinner'), [])
        self.assertFalse(self.db.snapshot('222')['auctionBanned'])
        self.assertFalse(self.item().get('relistedAs'))
        self.assertNotEqual(self.item()['status'], 'paid')


class SingleReview(Review, TestCase):
    call = single.Payment.call
    start = single.Payment.start
    rows = single.Payment.rows

    def setUp(self):
        single.Payment.setUp(self)
        self.deadline = self.item()['deadline']

    def pending(self, retail=0, *, overdue=True):
        self.order_data, self.payment = self.rows(False, retail)
        self.order_data.update(financial_status='pending', paid_on=None)
        self.api.rows = []
        self.setup_controls()
        pay.sweep(self.engine)
        self.assertEqual(self.item()['checkoutStatus'], 'pending')
        if overdue:
            self.expire()

    def test_owner_only_and_exact_target(self):
        self.pending()
        with patch.object(self.api, 'read', side_effect=AssertionError('not authorized')):
            self.assertRaisesRegex(Stop, 'forbidden', self.preview, '222')
            for op in ('approveWinner','cancelWinner'):
                data = staff.cmd(op, proof=staff.proof('333'), **self.target())
                self.assertRaisesRegex(Stop, 'forbidden', desk.handle, staff.KEY, self.engine, self.info, data)
        for changed in (dict(price=1), dict(customer='333'), dict(orderId='502'),
                        dict(rev=1), dict(deadline=self.deadline+1)):
            self.assertRaises(Stop, self.preview, **changed)
        self.assert_safe()
        self.assertFalse(self.cancels)

    def test_open_payment_window_does_not_allow_overdue_penalty(self):
        self.pending(overdue=False)
        self.assertLess(self.t, self.deadline)
        self.assertRaises(Stop, self.preview)
        self.assert_safe()
        self.assertFalse(self.cancels)

    def test_pending_order_requires_explicit_checked_cancel_and_fresh_token(self):
        self.pending()
        preview = self.preview()
        self.assertEqual(preview['decision'], 'pending')
        self.assertTrue(preview['canCancel'])
        self.assertFalse(preview['canApprove'])
        self.assertEqual((preview['orderId'],preview['total'],preview['fulfillment']), ('501',130000,'ship'))
        self.assertEqual(preview['count'], 1)
        req = self.decision('cancelWinner', preview)
        self.assertRaises(Stop, self.run_action, self.decision('approveWinner', preview))
        for change in (dict(checkedPayment=False),dict(checkedPayment=1),dict(confirm='approveWinner'),
                       dict(reviewToken='invalid'), dict(orderId='222'), dict(price=1)):
            self.assertRaises(Stop, self.run_action, dict(req, **change))
        self.assertFalse(self.cancels)
        self.assert_safe()
        first = self.run_action(req)
        self.assertEqual(self.run_action(req), first)
        self.assertTrue(first['saved'])
        self.assertEqual(len(self.cancels), 1)
        self.assertEqual(self.history('cancelWinner'), [self.lot])
        self.assertEqual(self.item()['status'], 'expired')
        self.assertIsNone(self.item()['orderId'])
        self.assertFalse(self.db.snapshot('222')['auctionBanned'])
        self.assertFalse(self.item().get('relistedAs'))

    def test_cancel_requires_remote_void_readback(self):
        self.pending()
        self.confirm_void = False
        self.assertRaises(Stop, self.run_action, self.decision('cancelWinner', self.preview()))
        self.assertEqual(len(self.cancels), 1)
        self.assert_safe()
        self.assertEqual(self.item()['orderId'], '501')
        self.assertFalse(self.item().get('canRelist'))

    def test_bank_reference_approves_pending_once_without_changing_sapo(self):
        self.pending()
        before = deepcopy(self.order_data)
        preview = self.preview()
        self.assertEqual(preview['decision'], 'pending')
        self.assertIs(preview['canApprove'], False)
        self.assertIs(preview['canManual'], True)
        request = self.manual(preview)
        result = self.run_action(request)
        self.assertTrue(result['saved'])
        self.assertEqual(result, self.run_action(request))
        self.assertRaises(Stop, self.run_action, dict(request, manualReference='OTHER-123456'))
        pay.sweep(self.engine)
        self.assertEqual(before, self.order_data)
        self.assertEqual(self.api.rows, [])
        self.assertEqual(self.item()['fulfillment'], 'ship')
        self.assert_manual([self.lot], result)

    def test_bank_reference_requires_explicit_check_and_valid_format(self):
        self.pending()
        preview = self.preview()
        for invalid in (None, 123456, '', 'a12B3', 'x'*81, 'BANK:1234', 'REF 12345', '<QA-55>'):
            with self.subTest(invalid=invalid):
                self.assertRaises(Stop, self.run_action, self.manual(preview, invalid))
        for checked in (False, 1, 'true'):
            req = dict(self.manual(preview), checkedPayment=checked)
            self.assertRaises(Stop, self.run_action, req)
        self.assert_safe()
        self.assertFalse(self.cancels)

    def test_bank_reference_cannot_claim_another_orders_sapo_receipt(self):
        self.pending()
        prompt = self.preview()
        alias = 'scm.route/728764'
        self.assertEqual(pay.receipt_key(REFERENCE), pay.receipt_key(alias))
        with self.db.tx() as tx:
            tx.do('INSERT INTO scma_win_receipt(oid,fingerprint,origin,tail,at,match_state) VALUES(?,?,?,?,?,?)',
                  '502', pay.receipt_key(REFERENCE), 'sapo', None, self.t, 'matched')
        self.assertRaisesRegex(Stop, 'review_duplicate', self.run_action, self.manual(prompt, alias))
        with self.db.tx() as tx:
            self.assertEqual([r['oid'] for r in tx.rows('SELECT oid FROM scma_win_receipt')], ['502'])
        self.assert_safe()
        self.assertFalse(self.cancels)

    def test_new_sapo_payment_invalidates_manual_confirmation(self):
        self.pending()
        req = self.manual(self.preview())
        self.receive()
        self.assertRaises(Stop, self.run_action, req)
        fresh = self.preview()
        self.assertTrue(fresh['canApprove'])
        self.assertFalse(fresh['canManual'])
        self.assert_safe()
        self.assertFalse(self.cancels)

    def test_late_qr_matches_manual_once(self):
        self.pending()
        self.assert_matching_receipt([self.lot])

    def test_different_late_qr_blocks_partner_processing_without_a_second_credit(self):
        self.pending()
        self.run_action(self.manual(self.preview()))
        original_time = self.t
        self.t += 301
        self.receive()
        self.assertNotEqual(pay.receipt_key(self.payment[0]['receipt']['reference']),
                            pay.receipt_key(REFERENCE))
        for _ in range(2):
            pay.sweep(self.engine)
            self.assertEqual(self.info['winner_cart'], 'active')
            self.assertEqual(self.item()['manualMatch'], 'review')
            self.assertEqual(self.item()['status'], 'paid')
            self.t += 301
        with self.db.tx() as tx:
            self.assertFalse(pay.paid_group_ok(tx, '501', self.order_data))
            row = tx.one('SELECT paid_at,receipt FROM scma_winpay WHERE lot=?', self.lot)
            self.assertEqual((row['paid_at'],row['receipt']), (original_time,'manual:501'))
            self.assertEqual(len(tx.rows('SELECT oid FROM scma_win_receipt')), 1)
        self.assertEqual(self.history('approveWinner'), [self.lot])
        self.assertFalse(self.cancels)

    def test_expired_lease_with_no_sapo_order_hides_product_without_post(self):
        self.start()
        self.t = self.deadline
        self.db.tick()
        self.assertIsNone(self.target()['orderId'])
        prompt = self.preview()
        self.assertEqual(prompt['decision'], 'empty')
        self.assertTrue(prompt['canCancel'])
        self.assertFalse(prompt['canApprove'])
        self.assertFalse(prompt['canManual'])
        self.assertRaises(Stop, self.run_action, self.manual(prompt))
        with patch.object(self.api, 'post', side_effect=AssertionError('no order to cancel')):
            self.run_action(self.decision('cancelWinner', prompt))
        self.assertIsNone(self.api.p['published_on'])
        self.assertEqual(self.api.p['variants'][0]['inventory_quantity'], 0)
        self.assertEqual(self.item()['unpaidEvidence'], 'closed_checkout')
        self.assertFalse(self.db.snapshot('222')['auctionBanned'])

    def test_timeout_after_sapo_void_does_not_trigger_second_post(self):
        self.pending()
        request = self.decision('cancelWinner', self.preview())

        def slow_response(url, json):
            self.cancel(url, json)
            raise TimeoutError

        self.api.post = slow_response
        first = self.run_action(request)
        self.assertEqual(first, self.run_action(request))
        self.assertEqual(len(self.cancels), 1)
        self.assertEqual(self.history('cancelWinner'), [self.lot])

    def test_payment_after_preview_cannot_be_cancelled(self):
        self.pending()
        request = self.decision('cancelWinner', self.preview())
        self.receive()
        self.assertRaises(Stop, self.run_action, request)
        self.assertFalse(self.cancels)
        self.assert_safe()
        self.assertFalse(self.item().get('canRelist'))

    def test_already_voided_does_not_post_again(self):
        self.pending()
        self.void()
        prompt = self.preview()
        self.assertEqual(prompt['decision'], 'void')
        self.assertFalse(prompt['canApprove'])
        self.assertFalse(prompt['canManual'])
        self.assertRaises(Stop, self.run_action, self.manual(prompt))
        self.assertTrue(prompt['canCancel'])
        self.run_action(self.decision('cancelWinner', prompt))
        self.assertFalse(self.cancels)
        self.assertEqual(self.history('cancelWinner'), [self.lot])
        self.assertIsNone(self.item()['orderId'])

    def test_do_not_cancel_a_partly_dispatched_line(self):
        self.pending()
        request = self.decision('cancelWinner', self.preview())
        self.order_data['line_items'][0].update(fulfilled_quantity=1, fulfillable_quantity=0)
        self.assertFalse(self.preview()['canCancel'])
        self.assertRaises(Stop, self.run_action, request)
        self.assertFalse(self.cancels)
        self.assert_safe()

    def test_multiple_pending_sales_require_provider_review(self):
        self.pending()
        self.api.rows = [dict(self.payment[0], id=k, status='pending') for k in (710, 711)]
        prompt = self.preview()
        self.assertFalse(prompt['canCancel'] or prompt['canApprove'])
        self.assertRaises(Stop, self.run_action, self.decision('cancelWinner', prompt))
        self.assertFalse(self.cancels)
        self.assert_safe()

    def test_mixed_retail_order_cannot_be_cancelled_from_auction_desk(self):
        self.pending(retail=35000)
        prompt = self.preview()
        self.assertFalse(prompt['canCancel'])
        self.assertFalse(prompt['canManual'])
        self.assertRaises(Stop, self.run_action, self.manual(prompt))
        self.assertRaises(Stop, self.run_action, self.decision('cancelWinner', prompt))
        self.assertFalse(self.cancels)
        self.assert_safe()

    def test_refund_invalidates_approval_before_commit(self):
        self.pending()
        self.receive()
        request = self.decision('approveWinner', self.preview())
        self.order_data['refunds'] = [dict(id='999')]
        self.assertRaises(Stop, self.run_action, request)
        self.assertFalse(self.cancels)
        self.assert_safe()

    def test_late_qr_without_order_timestamp_keeps_bank_time(self):
        self.pending()
        self.receive()
        self.order_data.pop('paid_on')
        self.t += 180
        pay.sweep(self.engine)
        self.assertEqual(self.item()['checkoutStatus'], 'review')
        prompt = self.preview()
        self.assertTrue(prompt['canApprove'])
        self.run_action(self.decision('approveWinner', prompt))
        self.assertEqual(self.item()['status'], 'paid')
        self.assertEqual(self.item()['fulfillment'], 'ship')
        with self.db.tx() as tx:
            row = tx.one('SELECT paid_at,receipt FROM scma_winpay WHERE lot=?', self.lot)
        self.assertEqual((row['paid_at'], row['receipt']), (self.t-181, '701'))

    def test_ambiguous_duplicate_order_blocks_decision(self):
        self.pending()
        request = self.decision('cancelWinner', self.preview())
        self.api.orders.append(dict(self.order_data, id='502'))
        self.assertRaises(Stop, self.run_action, request)
        self.assertFalse(self.cancels)
        self.assert_safe()

    def test_order_discovered_only_after_expiry(self):
        self.order_data, self.payment = self.rows()
        self.order_data.update(financial_status='pending', paid_on=None)
        self.api.rows = []
        self.setup_controls()
        self.expire()
        self.assertIsNone(self.target()['orderId'])
        self.receive()
        prompt = self.preview()
        self.assertEqual(prompt['orderId'], '501')
        self.assertTrue(prompt['canApprove'])
        self.run_action(self.decision('approveWinner', prompt))
        self.assertEqual(self.item()['status'], 'paid')
        self.assertEqual(self.item()['orderId'], '501')

    def test_edited_payment_reference_or_amount_cannot_approve(self):
        self.pending()
        self.receive()
        request = self.decision('approveWinner', self.preview())
        self.payment[0]['amount'] += 1
        self.assertRaises(Stop, self.run_action, request)
        self.payment[0]['amount'] -= 1
        self.payment[0]['receipt']['reference'] = 'changed-receipt'
        self.assertRaises(Stop, self.run_action, request)
        self.assertFalse(self.cancels)
        self.assert_safe()


class GroupReview(Review, TestCase):
    call = multi.CombinedWins.call
    view = multi.CombinedWins.view
    batch = multi.CombinedWins.batch
    order = multi.CombinedWins.order
    assertSettled = multi.CombinedWins.assertSettled

    def setUp(self):
        multi.CombinedWins.setUp(self)
        self.lot = self.ids[-1]  # Decide on a sibling instead of the master.
        self.order_data, self.payment = self.order(self.batch(), pending=True, stack=True)
        self.setup_controls()
        pay.sweep(self.engine)
        self.expire()

    def test_review_approves_entire_late_payment_and_logs_siblings_once(self):
        self.receive()
        preview = self.preview()
        self.assertEqual((preview['decision'], preview['count'], preview['total'], preview['fulfillment']),
                         ('paid', 4, 700000, 'stack'))
        self.assertEqual(len(preview['items']), 4)
        self.assertTrue(preview['canApprove'])
        self.assertFalse(preview['canCancel'])
        request = self.decision('approveWinner', preview)
        self.assertRaises(Stop, self.run_action, self.decision('cancelWinner', preview))
        result = self.run_action(request)
        self.assertEqual(self.run_action(request), result)
        self.assertSettled(self.ids, method='stack')
        self.assertCountEqual(self.history('approveWinner'), self.ids)
        self.assertFalse(self.cancels)
        with self.db.tx() as tx:
            self.assertTrue(pay.paid_group_ok(tx, '501', self.order_data))
            receipts = tx.rows('SELECT oid,receipt,paid_at FROM scma_winpay')
        self.assertEqual({r['paid_at'] for r in receipts}, {self.t-1})
        self.assertEqual(sum(r['receipt']=='701' for r in receipts), 1)

    def test_one_manual_reference_settles_all_four_wins_once(self):
        preview = self.preview()
        self.assertEqual((preview['decision'], preview['count'], preview['total']),
                         ('pending', 4, 700000))
        self.assertTrue(preview['canManual'])
        request = self.manual(preview)
        result = self.run_action(request)
        self.assertEqual(result, self.run_action(request))
        self.assertSettled(self.ids, method='stack')
        self.assert_manual(self.ids, result)

    def test_late_qr_matches_four_manual_wins_as_one_payment(self):
        self.assert_matching_receipt(self.ids)
        self.assertSettled(self.ids, method='stack')

    def test_group_cancel_calls_sapo_once_and_does_not_ban_or_relist(self):
        preview = self.preview()
        self.assertEqual(preview['count'], 4)
        request = self.decision('cancelWinner', preview)
        with ThreadPoolExecutor(max_workers=3) as pool:
            result, retry, concurrent = pool.map(self.run_action, [request]*3)
        self.assertEqual(result, retry)
        self.assertEqual(result, concurrent)
        self.assertEqual(self.run_action(request), result)
        self.assertEqual(len(self.cancels), 1)
        self.assertCountEqual(self.history('cancelWinner'), self.ids)
        self.assertFalse(self.db.snapshot('222')['auctionBanned'])
        for lot in self.ids:
            item = self.item(lot)
            self.assertEqual(item['status'], 'expired')
            self.assertIsNone(item['orderId'])
            self.assertFalse(item.get('relistedAs'))

    def test_changed_group_cannot_approve_subset(self):
        self.receive()
        request = self.decision('approveWinner', self.preview())
        self.order_data['total_price'] -= self.order_data['line_items'].pop()['price']
        self.payment[0]['amount'] = self.order_data['total_price']
        self.assertRaises(Stop, self.run_action, request)
        self.assertFalse(any(i['paid'] for i in self.view().values()))
        self.assert_safe()
