from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import time

import scm_storefront as app


class StorefrontTest(TestCase):
    def setUp(self):
        self.live,self.new=app.templates()
        self.item=dict(id=app.PID,alias=app.ALIAS,variants=[dict(sku=app.SKU,price=199000)],published_on='2026-12-13')
        self.cfg=dict(targets={k:app.digest(v) for k,v in self.new.items()},retire=app.PID,expires=time.time()+1800)
        self.mains=[dict(id=app.THEME,role='main')]
        self.fail=None
        self.writes=[]

    def put(self,url,json):
        self.writes.append(url)
        if 'product' in json:
            self.assertEqual(url,app.ADMIN+'products/100249666.json')
            self.assertEqual(json,{'product':{'id':app.PID,'published_on':None}})
            self.item.update(json['product'])
        else:
            k=json['asset']['key']
            self.assertEqual(url,app.ADMIN+'themes/1190063/assets.json')
            self.live[k]=json['asset']['value']
            if k==self.fail:
                self.fail=None
                return SimpleNamespace(status_code=500)
        return SimpleNamespace(status_code=200)

    def deploy(self):
        info={}
        with patch.object(app,'manifest',return_value=self.cfg):
            app.run(self,lambda *_:{'themes':self.mains},lambda c,t,k:self.live[k],lambda _:self.item,info)
        return info['storefront']

    def test_legal_footer_isolated_and_reversible(self):
        self.cfg.pop('retire')
        self.cfg.update(scope='legal81',previous=app.LEGAL_FROM)
        self.live[app.FOOT]=before=app.pre_order(self.live[app.FOOT])
        self.assertEqual(app.digest(before),app.LEGAL_FROM[app.FOOT])
        self.live[app.FOOT]+='manual edit'
        self.assertEqual(self.deploy()['reason'],'theme_conflict')
        self.assertFalse(self.writes)
        self.live[app.FOOT]=before
        self.fail=app.FOOT
        self.assertEqual(self.deploy()['rollback'],[app.FOOT])
        self.assertEqual(self.live[app.FOOT],before)
        snapshot=self.live.copy()
        self.assertEqual(self.deploy()['updated'],1)
        foot=self.live[app.FOOT]
        for text in ('01E8039624','40 ngõ 29 Vũ Thạnh','/chinh-sach','/dieu-khoan#dau-gia',
                     '/dieu-khoan#khieu-nai','/dieu-khoan#doi-tra','/dieu-khoan#giao-hang',
                     '/dieu-khoan#thanh-toan','sc81-accept','https://online.gov.vn/'):
            self.assertIn(text,foot)
        self.assertNotIn('Đã thông báo',foot)
        self.assertEqual([k for k in snapshot if snapshot[k]!=self.live[k]],[app.FOOT])
        self.assertEqual(self.deploy()['updated'],0)
        self.assertEqual(self.item['published_on'],'2026-12-13')

    def test_bid_counts_release_only_two_shelves_without_touching_products(self):
        self.assertEqual(set(app.BID_COUNT_FROM),{app.CAT,app.INDEX})
        before={key:'old '+key for key in app.BID_COUNT_FROM}
        pins={key:app.digest(v) for key,v in before.items()}
        self.cfg.pop('retire')
        self.cfg.update(scope='bid-count86',previous=pins)
        self.live=before.copy()
        self.assertEqual(self.deploy()['reason'],'artifact')
        with patch.object(app,'BID_COUNT_FROM',pins),patch.object(app,'PID',None):
            self.live[app.INDEX]+='changed'
            self.assertEqual(self.deploy()['reason'],'theme_conflict')
            self.assertFalse(self.writes)
            self.live=before.copy()
            self.fail=app.INDEX
            self.assertEqual(self.deploy()['rollback'],[app.INDEX,app.CAT])
            self.assertEqual(self.live,before)
            self.writes.clear()
            self.assertEqual(self.deploy(),dict(state='verified',verified=2,updated=2))
            self.assertEqual(self.live,{k:self.new[k] for k in before})
            self.assertEqual(self.deploy()['updated'],0)
            self.assertEqual(len(self.writes),2)
            self.assertTrue(self.item['published_on'])

    def test_expected_website_changes(self):
        self.assertIn('Đấu giá nổi bật',self.new[app.INDEX])
        self.assertNotIn('drop.',self.new[app.INDEX])
        self.assertNotIn('Mẫu thẻ nổi bật',self.new[app.INDEX])
        self.assertIn('SCM Grading',self.new[app.INDEX])
        self.assertIn('scm-au-nav',self.new[app.HEAD])
        self.assertIn("assign sc_shelf = collections['single-cards']",self.new[app.CAT])
        self.assertIn('scm-win-',self.new[app.TILE])
        self.assertIn('SCM STOCK TILE',self.new[app.TILE])
        for k in (app.HEAD,app.LIST):
            self.assertNotIn('Football Cards',self.new[k])
            self.assertNotIn('FOOTBALL CARDS',self.new[k])
            self.assertIn('Trading Cards',self.new[k])
            self.assertIn('Thẻ lẻ',self.new[k])

    def test_deploy_repeats_without_writes(self):
        self.assertEqual(self.deploy()['state'],'verified')
        self.assertEqual(self.live,self.new)
        self.assertEqual(len(self.writes),len(self.new)+1)
        self.writes.clear()
        self.assertEqual(self.deploy()['updated'],0)
        self.assertEqual(self.writes,[])
        self.assertIsNone(self.item['published_on'])

    def test_any_changed_theme_asset_stops_before_writes(self):
        self.live[app.HEAD]+='newer'
        self.assertEqual(self.deploy()['reason'],'theme_conflict')
        self.assertEqual(self.writes,[])

    def test_unexpected_sku_and_expiry(self):
        self.item['variants'][0]['sku']='other'
        self.assertEqual(self.deploy()['reason'],'product')
        self.cfg['expires']=1
        self.assertEqual(self.deploy()['state'],'expired')
        self.assertEqual(self.writes,[])

    def test_partial_write_restores_only_owned_assets(self):
        before=self.live.copy()
        self.fail=app.LIST
        self.assertEqual(self.deploy()['reason'],'asset_write')
        self.assertEqual(before,self.live)
        self.assertIsNone(self.item['published_on'])

    def test_no_checkout_count_or_double_encoded_query_in_search(self):
        search=self.new[app.SEARCH]
        self.assertNotIn('search.results_count',search)
        self.assertNotIn('search.terms | escape',search)
        self.assertIn(app.RETAIL,search)
        self.assertIn(app.RETAIL,self.new[app.TILE])
        self.assertIn('sc_results > 0',search)
        self.assertIn('Không tìm thấy sản phẩm phù hợp',search)
        self.assertTrue(app.known(app.SEARCH,search))
        self.assertIn("include 'paginate-pages'",search.split('Không tìm thấy sản phẩm phù hợp')[-1])

    def test_search_only_update_leaves_standing_shop_unchanged(self):
        self.item['published_on']=None
        self.live.update({k:v for k,v in self.new.items() if k!=app.SEARCH})
        self.assertEqual(self.deploy()['updated'],1)
        self.assertEqual(self.live,self.new)
        self.assertEqual(self.deploy()['updated'],0)
        self.assertEqual(len(self.writes),1)

    def test_search_tools_only_replace_the_verified_search_template(self):
        self.cfg.pop('retire')
        self.cfg.update(scope='search-filters',previous=app.SEARCH_FROM)
        self.assertEqual(set(app.SEARCH_FROM),{app.SEARCH})
        current=self.new[app.SEARCH]
        for tag in ('id="sc-search-filters"','id="sc-product-query"','id="sc-search-order"',
                    'value="price_min:asc"','value="price_min:desc"','value="created_on:desc"',
                    'id="sc-price-from"','id="sc-price-to"',"paginate search.results by 16"):
            self.assertEqual(current.count(tag),1)
        old=current[:current.index('<style>')]+current[current.index('<form '):current.index('</form>')+7]
        old+="""\n<script>document.getElementById('sc-product-query').value=new URLSearchParams(location.search).get('query')||'';</script>"""
        old+=current[current.index('{% if search.performed')-1:]
        self.assertEqual(app.digest(old),app.SEARCH_FROM[app.SEARCH])
        self.assertEqual(self.deploy()['reason'],'theme_conflict')
        self.assertFalse(self.writes)
        self.live[app.SEARCH]=old
        self.fail=app.SEARCH
        self.assertEqual(self.deploy()['rollback'],[app.SEARCH])
        self.assertEqual(self.live[app.SEARCH],old)
        snapshot=self.live.copy()
        self.assertEqual(self.deploy()['updated'],1)
        self.assertEqual(self.deploy()['updated'],0)
        self.assertEqual([k for k in self.live if self.live[k]!=snapshot[k]],[app.SEARCH])
        self.assertEqual(self.item['published_on'],'2026-12-13')

    def test_cardshow_migration_pins_both_live_assets_and_nothing_else(self):
        previous={app.CAT:'verified collection',app.INDEX:'verified home'}
        pins={k:app.digest(v) for k,v in previous.items()}
        self.live.update(self.new)
        self.live.update(previous)
        self.cfg.pop('retire')
        self.cfg.update(scope='cardshow59',previous=pins)
        with patch.object(app,'CARD_SHOW_FROM',pins):
            self.assertEqual(self.deploy()['updated'],2)
            self.assertEqual(self.live,self.new)
            self.assertTrue(self.item['published_on'])
            self.assertEqual(self.deploy()['updated'],0)
            self.assertEqual(len(self.writes),2)
            for key in self.live:
                self.live[key]+='other edit'
                self.assertEqual(self.deploy()['reason'],'theme_conflict')
                self.live[key]=self.new[key]
            self.assertEqual(len(self.writes),2)

    def test_cardshow_manifest_never_migrates_base_sapo(self):
        self.cfg.pop('retire')
        self.cfg.update(scope='cardshow59',previous=app.CARD_SHOW_FROM)
        for key in (app.CAT,app.INDEX):
            base=self.live[key]
            self.live.update(self.new)
            self.live[key]=base
            self.assertEqual(self.deploy()['reason'],'theme_conflict')
            self.assertEqual(self.writes,[])
            self.live,_=app.templates()

    def test_notice_only_updates_exact_previous_header(self):
        header=self.new[app.HEAD]
        with patch.object(app,'mobile_account',side_effect=lambda h:h):
            original=app.templates()[1][app.HEAD]
        previous=original[original.index('{% assign sc_pre'):]
        self.assertEqual(app.digest(previous),app.NOTICE_FROM[app.HEAD])
        self.assertEqual(header.count('Săn thẻ đấu giá từ 1.000đ'),1)
        self.assertIn('Free Keep Stack',header)
        self.assertIn('Gom nhiều thẻ, ship một lần khi cần',header)
        self.assertIn('Ship một lần khi cần',header)
        self.assertNotRegex(header[:header.index('{% assign sc_pre')],r'20[.,]000|20[Kk]')
        self.assertLess(header.index('sc-deals67'),header.index('<header'))
        self.cfg.pop('retire')
        self.cfg.update(scope='notice67',previous=app.NOTICE_FROM)
        self.live[app.HEAD]=previous
        before=self.live.copy()
        with patch.object(app,'PID',None):
            self.assertEqual(self.deploy()['updated'],1)
            self.assertEqual(self.live,{**before,app.HEAD:header})
            self.assertEqual(self.deploy()['updated'],0)
            self.assertEqual(len(self.writes),1)
            self.live[app.HEAD]=previous+'manual edit'
            self.assertEqual(self.deploy()['reason'],'theme_conflict')
            self.assertEqual(len(self.writes),1)
            self.live[app.HEAD]=previous
            self.fail=app.HEAD
            self.assertEqual(self.deploy()['rollback'],[app.HEAD])
            self.assertEqual(self.live,before)

    def test_phone_account_reuses_the_existing_sapo_link_and_updates_only_the_header(self):
        with patch.object(app,'mobile_account',side_effect=lambda h:h):
            previous=app.templates()[1][app.HEAD]
        self.assertEqual(app.digest(previous),app.MOBILE_ACCOUNT_FROM[app.HEAD])
        header=self.new[app.HEAD]
        self.assertEqual(header.count('class="s-acct"'),1)
        self.assertIn('href="{% if customer %}/account{% else %}/account/login{% endif %}"',header)
        self.assertIn('aria-labelledby="sc-account-label"',header)
        self.assertEqual(header.count('id="sc-account-label" data-sc-en="Account">Tài khoản</span>'),1)
        self.assertLess(header.index('class="scm-au-mini"'),header.index('class="s-acct"'))
        self.assertLess(header.index('class="s-acct"'),header.index('class="s-bag"'))
        self.assertIn('Ship một lần khi cần',header)
        self.assertIn('class="s-find" action="/search"',header)
        self.assertIn('class="s-bag" href="/cart"',header)
        self.cfg.pop('retire')
        self.cfg.update(scope='mobile-account77',previous=app.MOBILE_ACCOUNT_FROM)
        self.live={app.HEAD:previous+'shop edit'}
        self.assertEqual(self.deploy()['reason'],'theme_conflict')
        self.assertEqual(self.writes,[])
        self.live={app.HEAD:previous}
        self.fail=app.HEAD
        self.assertEqual(self.deploy()['rollback'],[app.HEAD])
        self.assertEqual(self.live,{app.HEAD:previous})
        self.writes.clear()
        with patch.object(app,'PID',None):
            self.assertEqual(self.deploy(),dict(state='verified',verified=1,updated=1))
            self.assertEqual(self.live,{app.HEAD:header})
            self.assertEqual(self.deploy()['updated'],0)
            self.assertEqual(len(self.writes),1)

    def test_banner_only_changes_home_and_header_and_preserves_supplies(self):
        page=self.new[app.INDEX]
        for kind,widths in (('box',(360,472)),('single',(360,720))):
            card=page.split('<a class="sc-'+kind+'"',1)[1].split('</a>',1)[0]
            for width in widths:
                self.assertIn(f'cardshow73-{kind}-{width}.webp {width}w',card)
        self.assertIn('scm-toploader-35pt-01.webp',page)
        self.cfg.pop('retire')
        before={k:self.live[k] for k in (app.INDEX,app.HEAD)}
        pins={k:app.digest(v) for k,v in before.items()}
        self.cfg.update(scope='banner73',previous=pins)
        with patch.object(app,'BANNER_FROM',pins):
            self.live[app.HEAD]+='newer'
            self.assertEqual(self.deploy()['reason'],'theme_conflict')
            self.assertEqual(self.writes,[])
            self.live=before.copy()
            self.fail=app.HEAD
            self.assertEqual(self.deploy()['rollback'],[app.HEAD,app.INDEX])
            self.assertEqual(self.live,before)
            self.writes.clear()
            self.assertEqual(self.deploy(),dict(state='verified',verified=2,updated=2))
            self.assertEqual(self.deploy()['updated'],0)
            self.assertEqual(self.live,{k:self.new[k] for k in before})
            self.assertTrue(self.item['published_on'])
            self.assertEqual(len(self.writes),2)

    def test_cover_release_only_updates_matching_collection(self):
        self.cfg.pop('retire')
        self.live={app.CAT:'verified previous category page'}
        pins={app.CAT:app.digest(self.live[app.CAT])}
        self.cfg.update(scope='covers74',previous=pins)
        with patch.object(app,'COLLECTION_FROM',pins):
            prior=self.live.copy()
            self.live[app.CAT]+='new edit'
            self.assertEqual(self.deploy()['reason'],'theme_conflict')
            self.assertEqual(self.writes,[])
            self.live=prior.copy()
            self.fail=app.CAT
            self.assertEqual(self.deploy()['rollback'],[app.CAT])
            self.assertEqual(self.live,prior)
            self.writes.clear()
            self.assertEqual(self.deploy(),dict(state='verified',verified=1,updated=1))
            self.assertEqual(self.live,{app.CAT:self.new[app.CAT]})
            self.assertEqual(self.deploy()['updated'],0)
            self.assertEqual(len(self.writes),1)
            self.assertTrue(self.item['published_on'])

    def test_covers_must_use_exact_same_files_as_the_homepage(self):
        self.cfg.pop('retire')
        self.cfg.update(scope='covers74',previous=app.COLLECTION_FROM)
        self.new[app.CAT]=self.new[app.CAT].replace('cardshow73-box-472','cardshow59-box-720')
        self.cfg['targets'][app.CAT]=app.digest(self.new[app.CAT])
        with patch.object(app,'templates',return_value=(self.live,self.new)):
            self.assertEqual(self.deploy()['reason'],'cover_mismatch')
            self.assertEqual(self.writes,[])
