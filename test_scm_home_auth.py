import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
import scm_home_auth as h


class TestGuest(unittest.TestCase):
    def setUp(self):
        self.html = self.old = (Path(h.__file__).parent/'storefront'/'home.bwt').read_text()+'\n<script id="scm-lixi-2027"></script>'
        self.calls = []
        self.api = lambda *_: {'themes':[{'role':'main','id':h.THEME}]}
        self.read = lambda *_:self.html
        self.info = {'state':'checking'}
        self.now = patch.object(h.time,'time',return_value=h.UNTIL-60)
        self.now.start()
        self.addCleanup(self.now.stop)

    def put(self,url,json):
        self.assertEqual(json['asset']['key'],'templates/index.bwt')
        self.calls.append(url)
        self.html = json['asset']['value']
        return SimpleNamespace(status_code=200)

    def test_guest(self):
        page = lambda path: self.html if path=='/' else '<form id="scm-signup"><input type="password">'
        with patch.object(h,'guest_page',side_effect=page):
            for _ in range(2):
                h.publish(self,self.api,self.read,self.info)
        self.assertEqual(self.info['state'],'live_verified')
        self.assertEqual(len(self.calls),1)
        self.assertEqual(h.original(self.html),self.old)
        self.assertEqual(h.original(self.html.replace('\n','\r\n')),self.old)
        self.assertIn('{% unless customer %}',h.BLOCK)
        self.assertEqual(self.html.replace(h.BLOCK,''),self.old)
        self.assertNotIn('<script',h.BLOCK)
        self.assertEqual(h.BLOCK.count('href='),2)

    def test_stop(self):
        for bad in ('',self.old+h.MARK,self.old.replace(h.ANCHOR,'new')):
            with self.assertRaises(h.Stop):
                h.render(bad)
        with self.assertRaisesRegex(h.Stop,'edited'):
            h.publish(self,self.api,unittest.mock.Mock(side_effect=[self.old,'changed']),self.info)
        with self.assertRaisesRegex(h.Stop,'theme'):
            h.publish(self,lambda *_:dict(themes=[]),self.read,self.info)
        with patch.object(h.time,'time',return_value=h.UNTIL):
            with self.assertRaisesRegex(h.Stop,'expired'):
                h.publish(self,self.api,self.read,self.info)
        self.assertFalse(self.calls)

    def test_restore(self):
        with patch.object(h,'guest_page',return_value=h.MARK+'Liquid error'):
            with self.assertRaisesRegex(h.Stop,'render'):
                h.publish(self,self.api,self.read,self.info)
        self.assertEqual(self.old,self.html)
        self.assertEqual(len(self.calls),2)
