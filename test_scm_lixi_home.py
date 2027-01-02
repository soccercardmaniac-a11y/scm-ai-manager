import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import scm_lixi_home as badge


class TestHome(unittest.TestCase):
    def setUp(self):
        self.now = patch.object(badge.time, 'time', return_value=badge.START+100)
        self.now.start()
        self.addCleanup(self.now.stop)
        self.current = self.start = '<main class="sc-showcase" id="sc-title" data-sc-kind="home">Trang chủ</main>\r\n'
        self.writes = []
        self.active = badge.THEME
        self.status = 200

    def api(self, client, method, path):
        self.assertEqual((method, path), ('GET','themes.json'))
        return {'themes':[{'id':self.active, 'role':'main'}]}

    def asset(self, client, theme, key):
        self.assertEqual((theme,key), (badge.THEME, 'templates/index.bwt'))
        return self.current

    def put(self, url, json):
        self.assertEqual(url,badge.BASE+f'themes/{badge.THEME}/assets.json')
        self.assertEqual(json['asset']['key'], badge.INDEX)
        self.current = json['asset']['value']
        self.writes.append(self.current)
        out = self.status
        self.status = 200
        return SimpleNamespace(status_code=out)

    def deploy(self):
        info={}
        with patch('builtins.print'):
            badge.run(self, self.api, self.asset, info)
        return info['lixi_home']

    def test_only_append_once_and_audit(self):
        self.assertTrue(self.deploy()['changed'])
        self.assertTrue(self.current.startswith(self.start))
        self.assertEqual(badge.digest(badge.original(self.current)),badge.digest(self.start))
        self.assertIn(str(badge.END*1000),self.current)
        self.assertFalse(self.deploy()['changed'])
        self.assertEqual(len(self.writes),1)

    def test_outside_window(self):
        for t in (badge.START-1,badge.END):
            with patch.object(badge.time,'time', return_value=t):
                self.assertEqual(self.deploy()['state'],'inactive')
        self.assertFalse(self.writes)

    def test_unexpected_theme_or_markup(self):
        self.active = 12
        self.assertEqual(self.deploy()['reason'],'theme')
        self.active = badge.THEME
        for value in ('other', self.start+badge.MARK, self.start+'x'*78000):
            self.current=value
            self.assertEqual(self.deploy()['state'],'stopped')
        self.assertFalse(self.writes)

    def test_change_on_reread_preserved(self):
        with patch.object(self,'asset',side_effect=(self.current, self.current+'manual')):
            self.assertEqual(self.deploy()['reason'],'edited')
        self.assertFalse(self.writes)

    def test_failed_write_rolls_back_own_update_only(self):
        self.status=500
        self.assertTrue(self.deploy()['restored'])
        self.assertEqual(self.current,self.start)
        self.status=500
        with patch.object(self,'asset',side_effect=(self.start,self.start,'newer')):
            self.assertNotIn('restored',self.deploy())
        self.assertEqual(len(self.writes),3)

    def test_day2_no_theme_write_and_guest_entry_only_today(self):
        self.assertFalse(badge.day_two_entry(badge.END-1))
        for ts in (badge.END, badge.DAY2_END-1):
            with patch.object(badge.time,'time',return_value=ts):
                self.assertEqual(self.deploy()['state'],'inactive')
            tag=badge.day_two_entry(ts)
            self.assertNotIn("location.pathname",tag)
            self.assertIn("if(self===top)",tag)
            self.assertIn("lixi-home.js?v=20270102",tag)
        self.assertEqual(self.writes,[])
        self.assertFalse(badge.day_two_entry(badge.DAY2_END))

    def test_public_script(self):
        routes={}
        api=SimpleNamespace(custom_route=lambda p, methods: lambda f: routes.update({p:f}))
        badge.install(api)
        response=asyncio.run(routes['/scm/lixi-home.js'](None))
        self.assertEqual(response.headers['Access-Control-Allow-Origin'],badge.PUBLIC)
        self.assertIn(b"action:'status'",response.body)
        self.assertNotIn(b"action:'spin'",response.body)
