"""One-time slab catch-up using only a temporary ledger and mock delivery."""
import hashlib
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import scm_outbid as mail
import scm_slab78
import test_scm_auctions as fixtures
from test_scm_auctions import A, B, C, offer


def lot(code):
    return f'SCM-{code:012X}'


class SlabCatchup(TestCase):
    publish = fixtures.Auctions.publish
    submit = fixtures.Auctions.submit

    def setUp(self):
        self.enterContext(patch.dict(os.environ, SCM_OUTBID_RESEND_KEY='re_'+'x'*24,
                                     SCM_OUTBID_GMAIL_USER='', SCM_OUTBID_GMAIL_APP_PASSWORD=''))
        self.enterContext(patch('time.sleep'))
        self.enterContext(patch('scm_desk.ready', return_value=True))
        self.send = self.enterContext(patch.object(mail, '_resend', return_value='sent'))
        self.recipient = self.enterContext(patch.object(mail, '_recipient',
            side_effect=lambda engine, cid: f'bidder{cid}@example.org'))
        fixtures.Auctions.setUp(self)
        self.t = 1798104500
        self.engine = SimpleNamespace(db=self.db, info={})
        self.db.bid_mode = self.db.live = True
        self.cutoff = self.t - 60
        _, sender, key = mail._config()
        config_tag = hashlib.sha256((sender+'\0'+key).encode()).hexdigest()
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_sender_check VALUES('resend',?,?)", config_tag, self.cutoff)
            if not tx.do("UPDATE sqlite_sequence SET seq=13 WHERE name='scma_share'").rowcount:
                tx.do("INSERT INTO sqlite_sequence VALUES('scma_share',13)")
        self.t -= 1800
        for num in range(14, 53):
            self.stop = 1798128000 + (num-14)*60
            self.publish(lot=lot(num), opening=0)
        with self.db.tx() as tx:
            for num in range(14, 53):
                tx.do('UPDATE scma_item SET title=? WHERE id=?', f'Player {num} | SCM 9.5', lot(num))
                tx.do("INSERT INTO scma_category VALUES(?,'single')", lot(num))
                self.assertEqual(tx.one('SELECT id FROM scma_share WHERE lot=?',lot(num))['id'], num)
        self.t += 1800

    def history(self, num, *bids, at=None):
        # Historical bids were made before the sender was enabled.
        with patch.object(mail, 'available', return_value=False):
            saved = self.t
            self.t = self.cutoff - 900 if at is None else at
            try:
                for n, (cid, price) in enumerate(bids):
                    self.submit(cid, offer(price, n, lot(num)))
            finally:
                self.t = saved

    def displaced(self, num=14, cid=A, at=None):
        self.history(num, (cid, 120000), (B, 218753), at=at)

    def process(self):
        return scm_slab78.run(self.engine)

    def test_digest_combines_eligible_lots_once_including_both_range_edges(self):
        self.displaced(14)
        self.displaced(52)
        self.process()
        self.engine.info.clear()
        self.process()
        self.send.assert_called_once()
        sender, _, recipient, payload, _ = self.send.call_args.args
        self.assertEqual(sender, 'dau-gia@scmhobbystore.com')
        self.assertEqual(recipient, f'bidder{A}@example.org')
        for part in ('html', 'text'):
            self.assertIn('page=10014', payload[part])
            self.assertIn('page=10052', payload[part])
            self.assertNotRegex(payload[part], r'218[.,]?753|916030[123]|re_xxxx|@example.org')

    def test_only_former_leaders_get_their_own_lots(self):
        self.history(14, (A, 120000), (C, 45000), (B, 330000))
        self.history(15, (C, 140000), (B, 250000))
        self.process()
        self.assertEqual(self.send.call_count, 2)
        bodies = {call.args[2]: call.args[3]['text'] for call in self.send.call_args_list}
        self.assertEqual(set(bodies), {f'bidder{A}@example.org', f'bidder{C}@example.org'})
        for cid, own, other in ((A,14,15), (C,15,14)):
            self.assertIn(f'page=100{own}', bodies[f'bidder{cid}@example.org'])
            self.assertNotIn(f'page=100{other}', bodies[f'bidder{cid}@example.org'])

    def test_winner_proxy_loser_and_opted_out_former_leader_are_excluded(self):
        self.history(14, (A, 120000), (C, 50000), (B, 250000), (A, 310000))
        mail.save(self.db, B, dict(enabled=False, lang='vi'))
        self.process()
        self.send.assert_not_called()

    def test_existing_notification_and_cutoff_are_never_replayed(self):
        self.displaced(14)
        self.displaced(15, at=self.cutoff)
        self.displaced(16, at=self.cutoff+1)
        with self.db.tx() as tx:
            tx.do("""INSERT INTO scma_outbid(lot,n,cid,at,state,next_at)
                     VALUES(?,2,?,?,'sent',?)""", lot(14), A, self.cutoff-900, self.t)
        self.process()
        self.send.assert_not_called()

    def test_regaining_lead_during_lookup_cancels_catchup(self):
        self.displaced()
        def regain(engine, cid):
            self.submit(A, offer(400000, 2, lot(14)))
            return 'oldleader@example.org'
        self.recipient.side_effect = regain
        self.process()
        self.recipient.assert_called()
        self.send.assert_not_called()

    def test_unsubscribe_during_lookup_prevents_delivery(self):
        self.displaced()
        def unsubscribe(engine, cid):
            mail.save(self.db, cid, dict(enabled=False, lang='vi'))
            return 'oldleader@example.org'
        self.recipient.side_effect = unsubscribe
        self.process()
        self.recipient.assert_called()
        self.send.assert_not_called()

    def test_fail_closed_on_incorrect_batch(self):
        self.displaced()
        with self.db.tx() as tx:
            tx.do("UPDATE scma_item SET title='SCM SLABAY BOX' WHERE id=?", lot(52))
        self.process()
        self.send.assert_not_called()

    def test_cannot_send_after_rollout_window(self):
        self.displaced()
        self.t = 1798110000
        self.process()
        self.send.assert_not_called()

    def test_unsent_lookup_and_closed_auction(self):
        self.displaced(14)
        self.displaced(15,cid=C)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sale SET status='cancelled' WHERE lot=?",lot(15))
        self.recipient.side_effect=None
        self.recipient.return_value=None
        stats=self.process()
        self.send.assert_not_called()
        self.recipient.assert_called_once_with(self.engine,A)
        self.assertEqual(stats['summary'],{'no_address':1})

    def test_counts_actual_lead_changes_not_private_raises_or_proxy_defenses(self):
        self.history(14,(A,120000),(C,50000),(B,250000),(A,310000))
        self.displaced(15)
        stats=self.process()
        self.assertEqual((stats['people'],stats['entries'],stats['bids'],stats['changes']), (3,5,6,3))
        self.assertEqual((stats['eligible_items'],stats['sent_items']), (2,2))
        self.assertEqual(stats['final']['existing'],dict(sent=2))
        self.assertNotRegex(str(stats),r'916030[123]|@|/dau-gia|re_xxx|Player')

    def test_retries_use_same_payload_and_key_then_stop(self):
        self.displaced(14)
        self.displaced(22)
        self.send.side_effect=['retry','sent']
        self.process()
        self.process()
        self.assertEqual(self.send.call_count,2)
        self.assertEqual(self.send.call_args_list[0],self.send.call_args_list[1])

    def test_only_latest_transition_in_digest(self):
        self.history(14,(A,120000),(B,210000),(A,310000),(B,350000))
        self.displaced(22)
        self.process()
        self.send.assert_called_once()
        with self.db.tx() as tx:
            self.assertEqual(tx.rows('SELECT n FROM scma_outbid ORDER BY n'),[{'n':2},{'n':4}])

    def test_sender_tag_must_match(self):
        self.displaced()
        with self.db.tx() as tx:
            tx.do("UPDATE scma_sender_check SET config_tag='old'")
        self.process()
        self.send.assert_not_called()
