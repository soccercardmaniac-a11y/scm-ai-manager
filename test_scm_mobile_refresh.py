"""The two storefront upgrades are time limited, exact and reversible."""
import hashlib
import time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import scm_grading_theme as g
import scm_store_actions as s
from test_scm_account_action import before_email_access

class MobileTheme(TestCase):
    def setUp(self):
        self.original = g.patch(g.HEAD,g.templates()[1][g.HEAD])
        self.value = self.original
        self.writes = []
        self.deadline = int(time.time())+1500
        self.report = {}
        self.preview = self.enterContext(patch.object(g,'visible',return_value=True))

    def api(self,c,method,path):
        self.assertEqual((method,path),('GET','themes.json'))
        return {'themes':[dict(role='main',id=g.THEME)]}

    def read(self,c,theme,key):
        self.assertEqual((theme,key),(g.THEME,g.HEAD))
        return self.value

    def put(self,url,json):
        self.assertEqual(json['asset']['key'],g.HEAD)
        self.writes.append(url)
        self.value=json['asset']['value']
        return SimpleNamespace(status_code=200)

    def release(self):
        g.refresh_menu(self,self.api,self.read,self.report,self.deadline)

    def test_menu(self):
        self.release()
        self.assertEqual(len(self.writes),1)
        self.assertTrue(g.known(g.HEAD,self.value))
        self.assertTrue(self.value.startswith(self.original.rstrip()))
        self.assertEqual(self.value.count(g.MENU_MARK),1)
        self.assertFalse(g.known(g.HEAD,self.value+'!'))
        self.preview.assert_called_once_with(self.report,links=True,menu=True)
        self.release()
        self.assertEqual(len(self.writes),1)
        self.assertFalse(self.report['changed'])

    def test_skip_unknown_or_expired(self):
        self.value+='!';self.assertRaises(g.Stop,self.release)
        self.deadline=0;self.release()
        self.assertEqual(self.report['state'],'inactive')
        self.assertFalse(self.writes)

    def test_revert_broken_public_html(self):
        self.preview.return_value=False
        self.assertRaises(g.Stop,self.release)
        self.assertTrue(self.report['reverted'])
        self.assertEqual(self.value,self.original)

    def test_preserve_existing_account_and_staff_links(self):
        baseline='<section><ul><li>test</li></ul></section>'
        with patch.dict(s.BASELINES,{s.ACCOUNT:s.digest(baseline)}):
            before=before_email_access(s.sale_updated(s.ACCOUNT,baseline)).removesuffix('\n'+s.ACCOUNT_UI)
            self.assertEqual(hashlib.sha256(before[-s.PREVIOUS_CAMERA[0]:].encode()).hexdigest(),s.PREVIOUS_CAMERA[1])
            before=before.replace("""   if(role.gradingCamera===true&&role.manager!==true)link('/grading?manage=1&photos=1'+(en?'&lang=en':''),en?'Grading photos':'Ảnh Grading');
""",'')
            self.assertTrue(hashlib.sha256(before[-s.PREVIOUS_GRADING[0]:].encode()).hexdigest()==s.PREVIOUS_GRADING[1])
            after=s.sale_updated(s.ACCOUNT,before)
            self.assertEqual(s.original(s.ACCOUNT,after),baseline)
            self.assertEqual(s.sale_updated(s.ACCOUNT,after),after)
            self.assertEqual(after.count('id="sc89-styles"'),1)
            self.assertEqual(after.count('/account/logout'),1)
            self.assertNotIn('{{',s.ACCOUNT_UI)
            self.assertNotIn('{%',s.ACCOUNT_UI)
            self.assertRaises(s.Stop,s.sale_updated,s.ACCOUNT,after+'edited')
