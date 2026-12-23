"""Offline checks for the scope, rollback and metadata of the auction template."""
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import tempfile,json
from pathlib import Path
import scm_social as s
from scm_identity import Stop

HEAD="""<head><link rel="canonical" href="{{ canonical_url }}"/>
<title>{{ page_title }}</title>
{% include 'fb-open-graph-tags' %}</head>"""


class Social(TestCase):
    def test_branch_only_for_auctions(self):
        block=s.transform(HEAD)
        self.assertEqual(s.original(block),HEAD)
        self.assertEqual(s.original(block.replace('\n','\r\n')),HEAD)
        self.assertIn("page.alias == 'dau-gia'",block)
        self.assertIn('scm_share_number < 100000000',block)
        self.assertNotIn('customer',block)
        self.assertRaises(Stop,s.original,block.replace('scm_share_photo','renamed'))
        self.assertRaises(Stop,s.transform,HEAD+HEAD)
        self.assertRaises(Stop,s.transform,HEAD.replace('<title>','<script>bad</script><title>'))

    def test_private_checkout_guard_and_existing_auction_layout(self):
        old=s.transform(HEAD,private=False)
        self.assertEqual(s.original(old),HEAD)
        new=s.transform(s.original(old))
        self.assertEqual(new,s.PRIVATE_HEAD+old+s.PRIVATE_END)
        self.assertIn("template contains 'product'",s.PRIVATE_HEAD)
        self.assertIn("product.url contains 'scm-win-'",s.PRIVATE_HEAD)
        self.assertIn('noindex,nofollow',s.PRIVATE_HEAD)
        self.assertNotIn('{{',s.PRIVATE_HEAD)
        self.assertIn('href="/cart"',s.PRIVATE_HEAD)
        self.assertRaises(Stop,s.original,new.replace('scm-win-v1','oops'))
        self.assertEqual(s.original(new),HEAD)

    def test_fail_closed_on_duplicate_logo(self):
        src=s.START[s.START.index('<link rel='):]
        src=src.replace('{{ scm_share_title }}','Phiên đấu giá #10007 | SCM Hobby Store')
        src=src.replace('{{ scm_share_path }}',s.ROOT_URL+'?page=10007').replace('{{ scm_share_photo }}',s.COVER+'10007.jpg')
        src+='</head><section id="scm-live" data-scm-account="guest">shareButton'
        c=SimpleNamespace(get=lambda *a,**k:SimpleNamespace(text=src,status_code=200))
        s.verify_page(c,10007,{})
        src='<meta property="og:image" content="logo.png">'+src
        self.assertRaises(Stop,s.verify_page,c,10007,{})

    def test_restore_after_failed_check(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(s,'ROOT',Path(folder)), \
              patch.object(s,'verify',side_effect=Stop('public_metadata')),patch.object(s.time,'sleep'):
            (s.ROOT/'scm_v2.json').write_text(json.dumps({'targets':{s.LAYOUT:s.digest(HEAD)}}))
            (s.ROOT/'portal_release.json').write_text(json.dumps(dict(expires=s.time.time()+900,share=True)))
            history=[HEAD]
            def put(url,json):
                history.append(json['asset']['value'])
                return SimpleNamespace(status_code=200)
            info={}
            s.publish(SimpleNamespace(put=put),lambda *a:{'themes':[dict(id=s.THEME,role='main')]},
                      lambda *a:history[-1],info,SimpleNamespace(db=None),lambda v,h:s.digest(v)==h)
            self.assertEqual(history,[HEAD,s.transform(HEAD),HEAD])
            self.assertTrue(info['social']['restored'])
