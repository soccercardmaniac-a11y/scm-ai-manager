"""Offline Grading release tests. No storefront, customer or order requests."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import time

import scm_grading_theme as g


class ThemeRelease(unittest.TestCase):
    def setUp(self):
        self.before = {k:v for k,v in g.templates()[1].items() if k in g.BEFORE}
        self.assets = dict(self.before)
        self.pages = []
        self.writes = []
        self.bad = ''
        self.template_ignored = False
        self.theme = g.THEME
        self.calls = 0
        self.links = True
        self.public = True
        self.enterContext(patch.object(g,'visible',self.visible))

    def visible(self, report, links=False):
        return self.public and (not links or self.links)

    def api(self, client, method, path, **kwargs):
        self.assertEqual(method,'GET')
        self.calls += 1
        return {'themes.json':dict(themes=[dict(id=self.theme,role='main')]),
                'pages.json':dict(pages=[p.copy() for p in self.pages]),
                'themes/%d/assets.json'%g.THEME:dict(assets=[dict(key=k) for k in self.assets])}[path]

    def read(self, client, theme, key):
        self.assertEqual(theme,g.THEME)
        return self.assets[key]

    def put(self, url, json):
        if 'asset' in json:
            self.assertEqual(url,g.BASE+'themes/%d/assets.json'%g.THEME)
            src=json['asset']
            key=src['key']
            self.writes.append(key)
            if key==self.bad:
                return SimpleNamespace(status_code=422)
            self.assets[key]=src['value']
        else:
            self.assertEqual(url,g.BASE+'pages/88.json')
            self.assertEqual(json,dict(page=dict(id=88,template_layout=g.LAYOUT)))
            self.writes.append('bind')
            self.pages[0].update(json['page'])
        return SimpleNamespace(status_code=200)

    def post(self,url,json):
        self.assertEqual(url,g.BASE+'pages.json')
        self.assertFalse(self.pages)
        self.writes.append('create')
        p=dict(json['page'],id=88,published_on='2026-12-26T00:00:00Z')
        if self.template_ignored:p['template_layout']=None
        self.pages.append(p)
        return SimpleNamespace(status_code=201,json=lambda:dict(page=p))

    def launch(self):
        report={}
        g.publish(self,self.api,self.read,report,int(time.time())+1800)
        return report

    def test_install_then_repeat_without_writes(self):
        self.assertEqual(self.launch()['state'],'live_verified')
        self.assertEqual(self.writes,[g.ALT,'create',*g.BEFORE])
        self.assertEqual(self.pages[0]['alias'],'grading')
        self.assertEqual(self.assets[g.ALT],g.TEMPLATE)
        self.assertEqual(self.launch()['updated'],0)
        self.assertEqual(self.writes,[g.ALT,'create',*g.BEFORE])
        for key in g.BEFORE:
            after=self.assets[key]
            self.assertTrue(g.known(key,after))
            self.assertNotIn(g.OLD,after)
            self.assertEqual(after.count('href="/grading"'),2 if key==g.HEAD else 1)
            self.assertFalse(g.known(key,after+'new'))

    def test_new_page_ignored_layout_repair_only(self):
        self.template_ignored=True
        self.assertEqual(self.launch()['state'],'live_verified')
        self.assertIn('bind',self.writes)
        self.pages[0]['template_layout']=None
        self.writes.clear()
        with self.assertRaisesRegex(g.Stop,'existing_layout'):self.launch()
        self.assertFalse(self.writes)

    def test_module_route_is_fixed(self):
        for name in (g.MODULE,g.ADMIN_MODULE):
            self.assertIn('import("'+name+'")',g.TEMPLATE)
        self.assertIn("get('manage')==='1'",g.TEMPLATE)
        self.assertNotIn('customer.',g.TEMPLATE)
        self.assertNotIn('innerHTML',g.TEMPLATE)
        self.assertEqual(g.TEMPLATE.count('import('),2)

    def test_expiry_and_absent_token_are_noops(self):
        for expiry in (0,None,time.time()+1,int(time.time())+7200):
            g.publish(self,self.api,self.read,{},expiry)
        self.assertEqual(self.calls,0)
        self.assertFalse(self.writes)

    def test_conflicts_never_write(self):
        self.theme=2
        with self.assertRaisesRegex(g.Stop,'changed_theme'):self.launch()
        self.theme=g.THEME
        self.pages=[dict(alias='grading',title='Existing',id=42)]
        with self.assertRaisesRegex(g.Stop,'existing_page'):self.launch()
        self.pages=[]
        self.assets[g.ALT]='someone else'
        with self.assertRaisesRegex(g.Stop,'template_conflict'):self.launch()
        self.assets[g.HEAD]+='edit'
        with self.assertRaisesRegex(g.Stop,'theme_conflict'):self.launch()
        self.assertFalse(self.writes)

    def test_failed_public_page_never_exposes_menu(self):
        self.public=False
        with self.assertRaisesRegex(g.Stop,'public_page'):self.launch()
        self.assertEqual(self.writes,[g.ALT,'create'])
        self.public=True
        self.assertEqual(self.launch()['updated'],3)
        self.assertEqual(self.writes.count('create'),1)

    def test_partial_asset_failure_restores_prior(self):
        self.bad=g.HEAD
        with self.assertRaisesRegex(g.Stop,'asset_write'):self.launch()
        for key,old in self.before.items():self.assertEqual(self.assets[key],old)

    def test_failed_live_menu_check_restores_prior(self):
        self.links=False
        with self.assertRaisesRegex(g.Stop,'public_menu'):self.launch()
        for key,old in self.before.items():self.assertEqual(self.assets[key],old)
