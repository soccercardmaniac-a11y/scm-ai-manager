"""Signed offer requests, a temporary ledger, simulated Sapo and captured mail only."""
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import scm_offer_mail as mail
import scm_offers as offers
import scm_outbid as bids
import test_scm_offers as base
import test_scm_offer_reviewers as reviewers
from scm_identity import HOST, Stop

OWNER = base.OWNER
SELLER = reviewers.SINGLE


class Mail(unittest.TestCase):
    call = base.Offers.call
    new = base.Offers.new
    permission = reviewers.Reviewers.permission
    warehouse = reviewers.Reviewers.warehouse

    def setUp(self):
        reviewers.Reviewers.setUp(self)
        self.engine.offers_auto = True
        self.info['outbid_mail'] = 'ready'
        self.enterContext(patch.dict(os.environ, SAPO_API_SECRET=base.KEY))
        self.config = self.enterContext(patch.object(bids, '_config',
                        return_value=('resend','store@example.org','test')))
        self.send = self.enterContext(patch.object(bids, '_resend', return_value='sent'))
        self.smtp = self.enterContext(patch.object(bids, '_gmail', return_value='sent'))
        self.profiles = {}
        self.lookups = []
        read = self.api.read

        def get(c, path, **kwargs):
            if path.startswith('customers/'):
                cid = path.split('/')[1].split('.')[0]
                self.lookups.append(cid)
                customer = dict(id=int(cid), email=cid+'@example.org', verified_email=True)
                customer.update(self.profiles.get(cid, {}))
                return dict(customer=customer)
            return read(c, path, **kwargs)
        self.api.read = get
        with self.db.tx() as tx:
            for cid in ('release', self.alt, OWNER):
                tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',cid,cid,'test',self.t,'test','')

    def drain(self):
        for _ in range(20):
            if mail.process(self.engine) is None:
                break
        else:
            self.fail('queue did not drain')
        sent = [(c.args[2].split('@')[0], c.args[3]) for c in self.send.call_args_list]
        self.send.reset_mock()
        return sent

    def check(self, *expected):
        sent = self.drain()
        self.assertCountEqual([(cid,m['subject'].split(' · ')[0]) for cid,m in sent], expected)
        for cid, m in sent:
            inbox = cid in (OWNER, SELLER)
            target = HOST+'/account#scm-offers'+('-inbox' if inbox else '')
            for field in ('text','html'):
                self.assertIn(target, m[field])
                self.assertNotIn('SCMO', m[field])
                self.assertNotIn('@example.org', m[field])
        return sent

    def test_both_directions_and_exact_price_for_each_round(self):
        a = self.new()
        self.assertFalse(self.lookups)
        self.check((self.actor,'Bạn đã gửi Offer'), (OWNER,'Bạn có Offer mới'))
        b = self.call(OWNER,'counter',a,price=32000)['offer']
        body = self.check((self.actor,'SCM gửi Counter Offer'))[0][1]['text']
        for value in ('27.000₫','32.000₫','35.000₫','Hạn phản hồi','giờ Việt Nam'):
            self.assertIn(value, body)
        self.assertNotIn('đề xuất giá khác', body)
        with self.assertRaisesRegex(Stop,'duplicate'):
            self.call(self.actor,'counter',b,price=29000)
        self.check()
        with self.assertRaises(Stop):
            self.call(OWNER,'decline',a)
        self.call(self.actor,'decline',b)
        self.check((OWNER,'Khách đã từ chối Counter Offer'))
        self.call(OWNER,'decline',self.new(self.alt))
        self.check((self.alt,'SCM đã từ chối Offer'))
        self.t += offers.DAY
        self.check()

    def test_accept_after_counter_fast_coupon_no_codes_and_no_replay(self):
        b = self.call(OWNER,'counter',self.new(),price=30000)['offer']
        r = self.call(self.actor,'accept',b)['offer']
        with patch.object(offers.codes,'issue',return_value='332'):
            self.call(self.actor,'pay',r)
        sent = self.check((self.actor,'Bạn đã chấp nhận Counter Offer'),
                          (OWNER,'Khách đã chấp nhận Counter Offer'))
        for _, message in sent:
            self.assertIn('Hạn thanh toán',message['text'])
        self.t = r['expires']+120
        self.check((self.actor,'Hết hạn thanh toán theo giá đã chốt'))
        self.call(self.actor,'mine')
        self.check()

    def test_manual_then_ready_and_sapo_payment_supersedes_expiry(self):
        self.engine.offers_auto = False
        r = self.call(OWNER,'accept',self.new())['offer']
        sent = self.check((self.actor,'SCM đã chấp nhận Offer'),(OWNER,'Cần tạo mã cho Offer đã chốt'))
        self.assertIn('đang chuẩn bị',dict(sent)[self.actor]['text'])
        a = self.call(OWNER,'attach',r,coupon=r['suggested'])['offer']
        self.check((self.actor,'Mã ưu đãi đã sẵn sàng'))
        order = self.api.add(customer={'id':self.actor},total_discounts=8000,total_price=47000,
                             discount_codes=[dict(code=r['suggested'],amount=8000)],
                             financial_status='paid',paid_on=base.iso(self.t))
        order['line_items'][0].update(quantity=1,sku=self.v['sku'])
        offers.receipts.observe(self.db,[order])
        self.t = a['expires']+240
        self.assertEqual(self.call(self.actor,'mine')['items'][0]['state'],'paid')
        self.check()

    def test_rapid_manual_attach_replaces_acceptance_email(self):
        self.engine.offers_auto = False
        r = self.call(OWNER,'accept',self.new())['offer']
        self.call(OWNER,'attach',r,coupon=r['suggested'])
        self.check((self.actor,'Mã ưu đãi đã sẵn sàng'))

    def test_issue_fallback_and_review(self):
        a = self.call(OWNER,'accept',self.new())['offer']
        with patch.object(offers.codes,'issue',side_effect=Stop('manual')):
            self.call(self.actor,'pay',a)
        self.check((self.actor,'SCM đã chấp nhận Offer'),(OWNER,'Cần tạo mã cho Offer đã chốt'))
        self.t += offers.PAY_WINDOW+1
        b = self.call(OWNER,'accept',self.new(self.alt))['offer']
        with patch.object(offers.codes,'issue',side_effect=TimeoutError), self.assertRaises(Stop):
            self.call(self.alt,'pay',b)
        self.check((self.alt,'SCM đang kiểm tra giao dịch'))

    def test_expiration_before_and_after_lazy_sweep(self):
        a = self.new()
        self.t = a['expires']
        expired = self.check((self.actor,'Offer đã hết hạn'))[0][1]['text']
        self.assertNotIn('gửi đề nghị mới', expired)
        self.call(self.actor,'mine')
        self.check()
        b = self.call(OWNER,'counter',self.new(self.alt),price=30000)['offer']
        self.t = b['expires']
        self.call(OWNER,'inbox')
        self.check((self.alt,'Offer đã hết hạn'))

    def test_reviewer_grant_and_scope_rechecked_even_on_regrant(self):
        grant = self.permission()
        self.permission(id=reviewers.SUPPLIES)
        a = self.new()
        self.check((self.actor,'Bạn đã gửi Offer'),(OWNER,'Bạn có Offer mới'),(SELLER,'Bạn có Offer mới'))
        b = self.call(SELLER,'counter',a,price=31000)['offer']
        self.check((self.actor,'SCM gửi Counter Offer'))
        self.call(self.actor,'decline',b)
        revoked = self.permission(enabled=False,version=grant['reviewVersion'])
        self.permission(version=revoked['reviewVersion'])
        self.check((OWNER,'Khách đã từ chối Counter Offer'))
        self.new(self.alt)
        with self.db.tx() as tx:
            tx.do("UPDATE scma_partner_product SET variants='{}' WHERE cid=?",SELLER)
        self.check((self.alt,'Bạn đã gửi Offer'),(OWNER,'Bạn có Offer mới'))

    def test_only_current_owner_and_matching_verified_sapo_login(self):
        self.new()
        self.profiles[self.actor] = dict(verified_email=False)
        with patch.dict(os.environ, SCM_AUCTION_OWNER_REF='a'*24):
            self.check()
        self.assertEqual(self.lookups,[self.actor])
        self.profiles[OWNER] = dict(email='m***@example.org')
        self.profiles[self.alt] = dict(id=self.actor)
        self.new(self.alt)
        self.check()

    def test_separate_preferences_disable_pending_and_never_resurrect(self):
        who = self.actor
        a = self.new()
        for kw in (dict(enabled=1),dict(enabled=False,cid=OWNER),dict(enabled=False,email='x@example.org')):
            with self.assertRaises(Stop):
                self.call(who,'offerMail',lang='vi',**kw)
        res = self.call(who,'offerMail',lang='vi',enabled=False)
        self.assertEqual(res['offerMail'],dict(enabled=False,available=True))
        self.assertFalse(self.call(who,'mine')['offerMail']['enabled'])
        self.assertTrue(self.call(OWNER,'inbox')['offerMail']['enabled'])
        with self.db.tx() as tx:
            self.assertTrue(bids.preference(tx,who)['enabled'])
        self.call(who,'offerMail',lang='vi',enabled=True)
        self.check((OWNER,'Bạn có Offer mới'))
        self.call(OWNER,'decline',a)
        self.check((who,'SCM đã từ chối Offer'))

    def test_english_and_existing_opt_out_respected(self):
        with self.db.tx() as tx:
            tx.do("INSERT INTO scma_mail_pref VALUES(?,0,'vi')",OWNER)
        self.call(self.actor,'create',product='92',variant='88',price=27000,lang='en')
        [(cid,m)] = self.drain()
        self.assertEqual(cid,self.actor)
        self.assertIn('Your offer was sent',m['subject'])
        self.assertIn('/account?lang=en#scm-offers',m['html'])

    def test_rollback_sender_unavailable_and_concurrent_claim(self):
        with patch.object(offers,'_public',side_effect=ValueError), self.assertRaises(ValueError):
            self.new()
        self.check()
        self.config.return_value = None
        self.new()
        self.assertFalse(self.call(self.actor,'mine')['offerMail']['available'])
        self.config.return_value = ('resend','store@example.org','test')
        self.check()
        self.new(self.alt)
        with ThreadPoolExecutor(4) as pool:
            states = list(pool.map(mail.process,[self.engine]*4))
        self.assertEqual(states.count('sent'),2)
        self.assertEqual(len(set(c.args[4] for c in self.send.call_args_list)),2)

    def test_recipient_or_offer_changed_during_delivery(self):
        a = self.new()
        with patch.object(bids,'_recipient',side_effect=lambda *_:
                self.call(OWNER,'decline',a) and 'example@example.org'):
            self.assertEqual(mail.process(self.engine),'skipped')
        self.check((self.actor,'SCM đã từ chối Offer'))

    def test_retry_is_idempotent_changed_address_invalidates_it(self):
        self.new()
        self.send.return_value = 'retry'
        for _ in range(2):
            self.assertEqual(mail.process(self.engine),'pending')
        self.profiles[self.actor] = dict(email='changed@example.org')
        self.t += 5
        self.send.return_value = 'sent'
        for _ in range(2):
            mail.process(self.engine)
        a,b,c = self.send.call_args_list
        self.assertEqual(b,c)
        self.assertNotEqual(a.args[4],c.args[4])
        self.assertNotIn(self.actor+'@',c.args[2])
        with self.db.tx() as tx:
            data = str(tx.rows('SELECT * FROM scma_offer_mail'))
        self.assertNotIn('@',data)
        self.assertNotIn('Slab A',data)

    def test_unknown_smtp_submission_not_retried(self):
        self.config.return_value = ('gmail','store@example.org','test')
        self.smtp.return_value = 'unknown'
        self.new()
        self.check()
        self.t += 180
        self.check()
        self.assertEqual(self.smtp.call_count,2)
        self.assertNotEqual(*[call.args[4] for call in self.smtp.call_args_list])

    def test_all_templates_safe_html_and_text(self):
        for kind in ('created','incoming','buyer_counter','shop_counter','buyer_decline','shop_decline',
                     'buyer_accept','accepted','shop_accept','manual','ready','review','lapsed','expired'):
            for lang in ('vi','en'):
                r = dict(kind=kind,title='A\r\n<script>&',option='B',listed=35000,price=32000,
                         image='https://example.org/track',previous=27000,lang=lang,expires=self.t)
                rendered = mail.template.render(r)
                self.assertNotIn('\n',rendered['subject'])
                self.assertNotIn('<script>',rendered['html'])
                self.assertIn('&lt;script&gt;',rendered['html'])
                self.assertNotIn('example.org',json.dumps(rendered))
                self.assertIn(HOST+'/account',rendered['text'])
