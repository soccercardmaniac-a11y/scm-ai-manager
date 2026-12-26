"""In-memory Sapo proofs, offline seed and temporary SQLite. Does not contact Sheets."""
import base64,hashlib,json,os,unittest
from unittest.mock import patch
from mcp.server.fastmcp import FastMCP
from starlette.testclient import TestClient
import scm_grading as grades
import scm_identity
import scm_store_actions
from test_scm_account_action import BASE, before_email_access
import test_scm_desk as desk
from test_scm_desk import KEY,OWNER
from test_scm_partner import sign

def sample(n=3,code='SCGR17'):
    return [n,code,'NM-MT','8,5','9','8,5','8','','Insert','Player #7','Series']

def bootstrap():
    body=grades.encode(grades.prepare([sample()])[0])
    return {'SCM_GRADING_SEED':hashlib.sha256(body).hexdigest()+':1',
            'SCM_GRADING_PART_0':base64.b64encode(body).decode()}

class Certificates(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ,bootstrap()))
        desk.Desk.setUp(self)
        self.gr=grades.Registry(self.db,KEY,{})
        self.gr.load()

    def act(self,op='status',actor=OWNER,**kw):
        return self.gr.manage(dict(proof=sign(actor),op=op,**kw))

    def test_normalization_and_results_scope(self):
        for code in ['#SCGR17','scgr 17','17']:
            r=self.gr.lookup(dict(code=code))
            self.assertEqual(r['status'],'found')
            self.assertEqual(set(r['card']),set(grades.KEYS))
            self.assertEqual(r['card']['grade'],'8.5')
            self.assertEqual(r['card']['surface'],'9')
        self.assertEqual(self.gr.lookup(dict(code='SGCR17')),{'status':'not_found'})
        for code in ['SCGR','1.7',False,[],{},'SCGR12345678901','SCGR0','SCGR17/']:
            with self.assertRaises(scm_identity.Stop):self.gr.lookup(dict(code=code))
        self.assertRaises(scm_identity.Stop,self.gr.lookup,dict(code='SCGR17',all=True))

    def test_exclude_duplicates_drafts_and_private_data(self):
        rows=[sample(),sample(4,' scgr 17 ')]
        for i,(k,v) in enumerate([(10,'#N/A'),(10,'text@abc.test'),(9,'<b>Name</b>'),
                    (9,'0900000000'),(9,' '),(8,'https://test.com'),(3,'12345,5'),(3,'0'),
                    (4,'x'),(6,'9.9'),(2,'random')],start=5):
            row=sample(i,'SCGR'+str(i))
            row[k]=v
            rows.append(row)
        cards,issues=grades.prepare(rows)
        self.assertFalse(cards)
        self.assertEqual(len(issues),len(rows))
        self.assertEqual([i['reason'] for i in issues[:2]],['duplicate','duplicate'])
        self.assertNotIn('text@',str(issues))
        self.assertRaises(scm_identity.Stop,grades.prepare,[sample()+['secret']])

    def test_owner_preview_publish_atomic_reload(self):
        before=self.act()
        payload=dict(version=before['version'],rows=[sample(3,'SCGR199'),sample(4,'CUSTOM')])
        diff=self.act('preview',**payload)
        self.assertEqual((diff['total'],diff['created'],diff['removed'],diff['skipped']),(1,1,1,1))
        self.assertEqual(self.act(),before)
        with self.assertRaisesRegex(scm_identity.Stop,'conflict'):
            self.act('publish',**payload,confirm='publish',digest='bad')
        with self.assertRaisesRegex(scm_identity.Stop,'conflict'):
            self.act('publish',**dict(payload,rows=[sample()]),confirm='publish',digest=diff['digest'])
        self.assertEqual(self.act(),before)
        out=self.act('publish',**payload,confirm='publish',digest=diff['digest'])
        self.assertNotEqual(out['version'],before['version'])
        with self.assertRaisesRegex(scm_identity.Stop,'conflict'):
            self.act('publish',**payload,confirm='publish',digest=diff['digest'])
        self.gr=grades.Registry(self.db,KEY,{})
        self.gr.load()
        self.assertEqual(self.act(),out)
        self.assertEqual(self.gr.lookup(dict(code='17'))['status'],'not_found')
        self.assertEqual(self.gr.lookup(dict(code='199'))['status'],'found')
        with self.assertRaisesRegex(scm_identity.Stop,'empty'):
            self.act('preview',rows=[sample(10,'CUSTOM')],version=out['version'])

    def test_bad_seed_and_bad_roles(self):
        with patch.dict(os.environ,SCM_GRADING_PART_0='aW52YWxpZA=='):
            self.assertRaises(scm_identity.Stop,grades.seed)
        for op in ['status','preview','publish']:
            self.assertRaisesRegex(scm_identity.Stop,'forbidden',self.act,op,actor='307')
            self.assertRaisesRegex(scm_identity.Stop,'session',self.gr.manage,dict(op=op))
        self.assertRaises(scm_identity.Stop,self.act,'other')

    def test_http_boundaries(self):
        srv=FastMCP('grade',host='0.0.0.0',stateless_http=True,json_response=True)
        info={}
        grades.install(srv,KEY,self.engine,info)
        self.assertEqual(info['grading']['records'],1)
        with TestClient(srv.streamable_http_app()) as c:
            base='/scm/grading/'
            self.assertEqual(c.post(base+'lookup',json={'code':'17'}).status_code,403)
            c.headers['origin']=scm_identity.HOST
            self.assertEqual(c.options(base+'lookup').status_code,204)
            self.assertEqual(c.get(base+'lookup').status_code,405)
            self.assertNotIn('__GRADING_CSS__',c.get(base+'view.js').text)
            self.assertIn('function mount',c.get(base+'admin.js').text)
            self.assertEqual(c.post(base+'lookup',json={'code':'#17'}).json()['card']['code'],'SCGR17')
            self.assertEqual(c.post(base+'lookup',json={'code':'*'}).status_code,400)
            self.assertEqual(c.post(base+'lookup',json={'code':'1'*250}).status_code,413)
            self.assertEqual(c.post(base+'manage',json={'op':'status'}).status_code,401)
            self.assertEqual(c.post(base+'manage',json={'op':'status','proof':sign(OWNER)}).json()['count'],1)
        self.assertTrue(self.db.validate())

    def test_upgrade_controls(self):
        shop=scm_store_actions
        with patch.dict(shop.BASELINES,{shop.ACCOUNT:shop.digest(BASE)}):
            new=shop.sale_updated(shop.ACCOUNT,BASE)
            self.assertIn('role.gradingCamera===true',new)
            before=before_email_access(new).replace("""   if(role.gradingCamera===true&&role.manager!==true)link('/grading?manage=1&photos=1'+(en?'&lang=en':''),en?'Grading photos':'Ảnh Grading');
""",'')
            self.assertEqual(shop.sale_updated(shop.ACCOUNT,before),new)
            old=before.replace("   if(role.manager===true)link('/grading?manage=1',en?'Manage grading':'Quản lý Grading');\n",'')
            self.assertNotEqual(new,old)
            self.assertEqual(shop.sale_updated(shop.ACCOUNT,old),new)
            self.assertRaises(scm_identity.Stop,shop.sale_updated,shop.ACCOUNT,old.replace('giao-hang=1','other'))
