"""Local synthetic data only, no mail or live website calls."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import unittest

from scm_outbid_template import render


class Links(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.links, self.images, self.elements = [], [], []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        self.elements.append(tag)
        if tag == 'a':
            self.links.append(dict(attrs)['href'])
        if tag == 'img':
            self.images.append(dict(attrs)['src'])


SAMPLE = dict(title='2023/24 Topps Merlin · Kevin De Bruyne #MN-15',
              price=120000, minimum=130000,
              stop=int(datetime(2026, 12, 24, 17, 3, 8, tzinfo=timezone.utc).timestamp()),
              url='https://scmhobbystore.com/dau-gia?page=10017&lang=vi',
              image='https://scm-ai-manager.onrender.com/scm/auction/share/10017.jpg',
              preferences='https://scmhobbystore.com/dau-gia?email=1&lang=vi')


class OutbidTemplateTests(unittest.TestCase):
    def test_vi_amounts_timezone_and_links(self):
        msg=render(**SAMPLE)
        self.assertEqual(set(msg),{'subject','text','html'})
        self.assertIn('Bạn đã bị vượt giá',msg['subject'])
        self.assertIn('Kevin De Bruyne',msg['subject'])
        for part in ('text','html'):
            for value in ['120.000₫','130.000₫','00:03:08 · 25/12/2026','giờ Việt Nam',
                          'Đặt giá lại','Quản lý thông báo email']:
                self.assertIn(value,msg[part])
        for name in ('url','preferences'):
            self.assertIn(SAMPLE[name],msg['text'])
        parsed=Links(msg['html'])
        self.assertEqual(parsed.links,[SAMPLE['url'],SAMPLE['url'],SAMPLE['preferences']])
        self.assertEqual(parsed.images,[SAMPLE['image']])
        self.assertNotIn('form',parsed.elements)
        self.assertIn('&amp;lang=vi',msg['html'])

    def test_english_without_image(self):
        msg=render(**dict(SAMPLE,lang='en',image=None))
        self.assertIn('You’ve been outbid',msg['subject'])
        for part in ('text','html'):
            for value in ('120,000₫','130,000₫','Vietnam time','Bid again','Manage email notifications'):
                self.assertIn(value,msg[part])
        self.assertEqual(Links(msg['html']).images,[])
        self.assertIn('lang="en"',msg['html'])

    def test_subject_is_short_single_line_and_html_is_escaped(self):
        title='⭐ Barça & "Messi"\n\r<script>alert(1)</script>\u202e '+'ø'*120
        msg=render(**dict(SAMPLE,title=title))
        self.assertLessEqual(len(msg['subject']),76)
        self.assertNotRegex(msg['subject'],r'[\r\n\u202e]')
        self.assertIn('Barça &amp; &quot;Messi&quot;',msg['html'])
        self.assertIn('Barça & "Messi"',msg['text'])
        self.assertNotIn('script',Links(msg['html']).elements)
        self.assertIn('&lt;script&gt;',msg['html'])

    def test_only_scm_links_and_optional_image(self):
        for value in ('https://scmhobbystore.com.example.org/', 'https://scmhobbystore.com@evil.test/',
                      'javascript:123','https://scmhobbystore.com/x" onclick="x','http://scmhobbystore.com/'):
            self.assertEqual(Links(render(**dict(SAMPLE,image=value))['html']).images,[])
            for name in ('url','preferences'):
                with self.assertRaises(ValueError):
                    render(**dict(SAMPLE,**{name:value}))

    def test_no_bid_prompt_above_limit(self):
        for lang in ('vi','en'):
            msg=render(**dict(SAMPLE,lang=lang,price=10000000000,minimum=10002000000))
            for part in ('text','html'):
                self.assertNotIn('Đặt giá lại',msg[part])
                self.assertNotIn('Bid again',msg[part])
                self.assertIn('View auction' if lang=='en' else 'Xem phiên đấu giá',msg[part])
