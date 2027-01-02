"""Private auction reminders. Real signed sessions and temporary SQLite, no network."""
import unittest
import uuid
from unittest.mock import patch

import scm_collector as collector
import scm_desk
import scm_identity as auth
import scm_outbid as mail
import scm_reminder_mail as reminders
import test_scm_desk as fixture
from test_scm_partner import sign


class AuctionReminder(unittest.TestCase):
    def setUp(self):
        fixture.Desk.setUp(self)
        self.cid = str(1000 + uuid.uuid4().int % 10**9)
        self.other = str(int(self.cid) + 1)
        self.db.live = self.db.bid_mode = True
        self.engine.provider = object()
        self.engine.info.update(outbid_mail='ready', reminder_mail='ready')
        self.enterContext(patch.object(mail, '_config', return_value=('resend','auctions@example.com','test')))
        self.recipient = self.enterContext(patch.object(mail, '_recipient', return_value='recipient@example.org'))
        self.send = self.enterContext(patch.object(mail, '_resend', return_value='sent'))
        self.end = self.t + 1800
        lot = fixture.Desk.write(self, 'save', **dict(self.fields, stop=self.end, opening=0))
        fixture.Desk.write(self, 'publishSale', id=lot, rev=1)
        with self.db.tx() as tx:
            self.ref = str(tx.one('SELECT id FROM scma_share WHERE lot=?', lot)['id'] + scm_desk.SHARE_OFFSET)
        self.t += 120

    def call(self, op='follow', *, who=None, **fields):
        args = dict(op=op, proof=sign(who or self.cid))
        if op != 'mine':
            args.update(kind='sale', ref=self.ref)
        args.update(fields)
        return collector.handle(self.engine, fixture.KEY, args)['items']

    def follow(self, lang='vi'):
        return self.call(email=True, lang=lang)[0]['filters']

    def disable(self):
        mail.save(self.db, self.cid, dict(enabled=False, lang='vi'))

    def test_ten_minutes_one_mail_and_correct_public_link_without_bidding(self):
        self.assertEqual(self.follow(), dict(email=True, lang='vi'))
        self.assertEqual(self.call('mine', who=self.other), [])
        self.t = self.end - 601
        self.assertIsNone(reminders.process(self.engine))
        self.send.assert_not_called()
        self.t += 1
        with self.db.tx() as tx:
            self.assertEqual(len(collector.events(tx, self.cid, self.t)), 1)
        self.assertEqual(reminders.process(self.engine), 'sent')
        self.recipient.assert_called_with(self.engine, self.cid)
        _, _, to, body, key = self.send.call_args.args
        self.assertEqual(to, 'recipient@example.org')
        url = auth.HOST + '/dau-gia?page=' + self.ref
        for part in ('html', 'text'):
            self.assertIn(url, body[part])
            self.assertIn(self.fields['title'], body[part])
        self.assertNotIn('vượt giá', body['subject'].lower())
        self.assertNotIn(to, str(self.call('mine')))
        self.assertNotIn(to, key)
        self.t += 120
        reminders.process(self.engine)
        self.send.assert_called_once()
        with self.db.tx() as tx:
            self.assertEqual(tx.one('SELECT bids FROM scma_sale')['bids'], 0)
            self.assertNotIn(to, '\n'.join(tx.conn.iterdump()))

    def test_legacy_bell_and_favourite_do_not_opt_in(self):
        self.assertEqual(self.call()[0]['filters'], {})
        self.call(kind='lot', who=self.other)
        self.t = self.end - 300
        with self.db.tx() as tx:
            self.assertEqual(len(collector.events(tx, self.cid, self.t)), 1)
            self.assertEqual(collector.events(tx, self.other, self.t), [])
        reminders.process(self.engine)
        self.send.assert_not_called()

    def test_explicit_upgrade_of_old_bell_and_repeated_clicks_send_only_once(self):
        self.call()
        self.assertEqual(self.follow(), dict(email=True, lang='vi'))
        self.follow()
        self.assertEqual(len(self.call('mine')), 1)
        self.t = self.end - 520
        self.assertEqual(reminders.process(self.engine), 'sent')
        self.call('unfollow')
        self.follow()
        self.t += 100
        reminders.process(self.engine)
        self.send.assert_called_once()

    def test_cannot_specify_recipient_or_opt_in_an_unrelated_action(self):
        for extra in [dict(email='other@example.org'), dict(email=True, lang='vi', to='other@example.org'),
                      dict(email=True, lang='vi', cid=self.other), dict(kind='lot', email=True, lang='vi'),
                      dict(email=True, lang='invalid')]:
            with self.assertRaises(auth.Stop):
                self.call(**extra)
        self.assertEqual(self.call('mine'), [])

    def test_late_opt_in_with_english_template(self):
        self.t = self.end - 90
        self.assertEqual(self.follow('en'), dict(email=True, lang='en'))
        self.assertEqual(reminders.process(self.engine), 'sent')
        body = self.send.call_args.args[3]
        self.assertIn('page=' + self.ref, body['text'])
        self.assertIn('lang=en', body['text'])
        self.assertNotIn('outbid', body['subject'].lower())

    def test_no_message_after_end_even_if_ledger_has_not_ticked(self):
        self.follow()
        self.t = self.end
        reminders.process(self.engine)
        self.send.assert_not_called()
        self.assertRaisesRegex(auth.Stop, 'closed', self.follow)

    def test_unsubscribe_before_deadline(self):
        self.follow()
        self.assertEqual(self.call('unfollow'), [])
        self.t = self.end - 580
        reminders.process(self.engine)
        self.send.assert_not_called()

    def test_auction_ends_during_sapo_lookup(self):
        self.follow()
        self.t = self.end - 2
        def delayed(engine, cid):
            self.t = self.end
            return 'recipient@example.org'
        self.recipient.side_effect = delayed
        reminders.process(self.engine)
        self.assertEqual(self.t, self.end)
        self.send.assert_not_called()

    def test_unsubscribe_during_sapo_lookup(self):
        self.follow()
        self.t = self.end - 540
        def unsubscribe(engine, cid):
            self.call('unfollow')
            return 'recipient@example.org'
        self.recipient.side_effect = unsubscribe
        reminders.process(self.engine)
        self.assertEqual(self.call('mine'), [])
        self.send.assert_not_called()

    def test_disabled_email_keeps_only_the_bell(self):
        self.disable()
        self.assertEqual(self.follow(), {})
        self.t = self.end - 250
        reminders.process(self.engine)
        self.send.assert_not_called()

    def test_new_global_opt_out_prevents_delivery(self):
        self.follow()
        self.disable()
        self.t = self.end - 320
        reminders.process(self.engine)
        self.send.assert_not_called()

    def test_missing_verified_address_keeps_only_the_bell(self):
        self.recipient.return_value = None
        self.assertEqual(self.follow(), {})
        self.t = self.end - 470
        reminders.process(self.engine)
        self.send.assert_not_called()

    def test_retry_same_payload_and_event_key_then_no_second_delivery(self):
        self.follow()
        self.t = self.end - 600
        self.send.side_effect = ['retry', 'sent']
        reminders.process(self.engine)
        reminders.process(self.engine)
        self.send.assert_called_once()
        self.t += 120
        self.assertEqual(reminders.process(self.engine), 'sent')
        self.t += 60
        reminders.process(self.engine)
        self.assertEqual(self.send.call_count, 2)
        first, second = self.send.call_args_list
        self.assertEqual(first.args, second.args)

    def test_retry_cannot_switch_to_a_different_address(self):
        self.follow()
        self.t = self.end - 600
        self.send.return_value = 'retry'
        reminders.process(self.engine)
        self.recipient.return_value = 'changed@example.org'
        self.t += 120
        reminders.process(self.engine)
        self.send.assert_called_once()


    def test_extended_auction_waits_for_new_window_even_during_lookup(self):
        self.follow()
        self.t = self.end - 600
        def extend(engine,cid):
            with self.db.tx() as tx:
                tx.do('UPDATE scma_sale SET stop=?', self.end + 300)
            return 'recipient@example.org'
        self.recipient.side_effect = extend
        reminders.process(self.engine)
        self.send.assert_not_called()
        self.t += 299
        reminders.process(self.engine)
        self.send.assert_not_called()
        self.recipient.side_effect = None
        self.t += 1
        self.assertEqual(reminders.process(self.engine), 'sent')
        self.send.assert_called_once()

    def test_background_worker_picks_up_saved_reminder_without_browser(self):
        self.follow()
        self.t = self.end - 599
        def stop_after_one_cycle(seconds):
            self.engine.db = None
        with patch.object(reminders.time, 'sleep', side_effect=stop_after_one_cycle):
            reminders.worker(self.engine)
        self.send.assert_called_once()
        self.assertEqual(self.engine.info['reminder_mail'], 'ready')

    def test_masked_recipient_and_unavailable_mail_stay_on_bell(self):
        self.recipient.return_value='a***@example.com'
        self.assertEqual(self.follow(), {})
        self.recipient.return_value='recipient@example.org'
        with patch.object(mail,'_config',return_value=None):
            self.assertEqual(self.follow(), {})
        self.t = self.end - 100
        reminders.process(self.engine)
        self.send.assert_not_called()
