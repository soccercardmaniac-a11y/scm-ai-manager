"""Synthetic fixtures only. No provider or live customer data."""
import unittest

import scm_outbid
from scm_outbid_digest import render
from test_scm_outbid_template import Links, SAMPLE


def item(n, **changes):
    return dict(dict(lot='private-key-' + str(n), title=SAMPLE['title'], price=120000,
                     share_id=n, stop=SAMPLE['stop'], lang='vi'), **changes)


class OutbidDigestTests(unittest.TestCase):
    def test_single_delegates_to_regular_message(self):
        self.assertEqual(render([item(8)]), scm_outbid._render(item(8)))

    def test_vi_closes_soonest_first_and_no_private_fields(self):
        mail = render([item(2, stop=SAMPLE['stop']+60), item(1, ceiling=999888, cid='not-public')])
        self.assertEqual(set(mail), {'html','subject','text'})
        self.assertIn('2 phiên', mail['subject'])
        for body in (mail['html'], mail['text']):
            for value in ('00:03:08 · 25/12/2026', 'giờ Việt Nam', '120.000₫', '130.000₫',
                          'Quản lý thông báo email', 'Đặt giá lại'):
                self.assertIn(value, body)
            for private in ('999888', 'not-public', 'private-key'):
                self.assertNotIn(private, body)
            self.assertLess(body.index('page=10001'), body.index('page=10002'))
        parsed = Links(mail['html'])
        self.assertEqual(parsed.links, ['https://scmhobbystore.com/dau-gia?' + q
                         for q in ('page=10001','page=10002','thong-bao=1')])
        self.assertEqual(parsed.images, ['https://scm-ai-manager.onrender.com/scm/auction/share/'
                         + str(n) + '.jpg' for n in (10001,10002)])
        self.assertNotIn('form', parsed.elements)

    def test_en_safe_title_and_limit(self):
        mail = render([item(1, lang='en',title='<script> & "a"\r\n\u202e'),
                       item(2, lang='en',price=10_000_000_000)])
        self.assertIn('You’ve been outbid on 2 items',mail['subject'])
        self.assertIn('&lt;script&gt; &amp; &quot;a&quot;', mail['html'])
        self.assertNotIn('script', Links(mail['html']).elements)
        self.assertTrue(all(link.endswith('&lang=en') for link in Links(mail['html']).links))
        for body in (mail['html'],mail['text']):
            self.assertNotIn('\u202e',body)
            self.assertIn('Vietnam time',body)
            self.assertIn('130,000₫',body)
            self.assertEqual(body.count('Bid again'),1)
            self.assertEqual(body.count('View auction'),1)
            self.assertEqual(body.count('Minimum next bid'),1)

    def test_limits_link_injection_and_compact_output(self):
        for rows in ([], [item(n) for n in range(1,41)], [item(1),item(1)],
                     [item(100000000)], [item('1&unexpected=true')], [item(1),item(0)],
                     [item(1),item(2,price='12<script>')]):
            with self.assertRaises(ValueError):
                render(rows)
        mail = render([item(n, title='Ấ'*155) for n in range(1,40)])
        self.assertEqual(len(Links(mail['html']).links),40)
        self.assertLess(len(mail['html'].encode()),90_000)
