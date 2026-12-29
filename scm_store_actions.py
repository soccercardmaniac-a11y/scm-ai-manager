"""Scoped Sapo UI release. Only revise the exact two reviewed account/cart templates."""
from pathlib import Path
import json
import hashlib
import time
from auction_release import BASE, THEME
from scm_identity import require, Stop
from scm_portal import digest

ACCOUNT='templates/customers/account.bwt'
CART='templates/cart.bwt'
BASELINES={
    ACCOUNT:'440023869aa091fd1f36d5f38c6731d4ca74984bfd597e2f160a7e2687db997b',
    CART:'2943987d73e4322803260d349be563697fc56d9087551b13e406f763c044a0b8',
}
LOGOUT="""{% if customer %}<li class="scm-logout-row"><a href="/account/logout" class="scm-logout"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 4H4v16h6M9 12h12m-5-5 5 5-5 5"/></svg>Đăng xuất</a></li>{% endif %}
                    """
ACCOUNT_STYLE="""
<style id="scm-account-actions">
.page_customer_account .block-account .scm-logout-row{padding-top:12px;margin-top:10px;border-top:1px solid #e5e9ef}
.page_customer_account .block-account a.scm-logout{display:inline-flex!important;align-items:center;justify-content:center;gap:9px;padding:0 16px!important;color:#a32136!important;font-size:15px!important;font-weight:650;min-height:44px;border:1px solid #edc8cf;border-radius:9px;background:#fff;line-height:1.25!important}
.page_customer_account .block-account a.scm-logout:hover,.page_customer_account .block-account a.scm-logout:focus-visible{background:#fff1f3;border-color:#b3273c}
</style>"""
TOPUP="""{% if customer %}<li class="scm-topup-row"><a class="scm-topup" href="/dau-gia?nap-vi=1">Nạp tiền vào ví SCM</a></li>{% endif %}
                    """
TOPUP_STYLE="""
<style id="scm-account-topup">
.page_customer_account .block-account .scm-topup-row{margin-top:12px}
.page_customer_account .block-account a.scm-topup{display:inline-flex!important;box-sizing:border-box;align-items:center;justify-content:center;max-width:100%;min-height:46px;padding:10px 16px!important;border-radius:10px;background:#065dd8!important;color:#fff!important;font-size:15px!important;font-weight:700;line-height:1.35!important;text-align:center;white-space:normal!important;text-decoration:none!important}
.page_customer_account .block-account a.scm-topup:is(:hover,:focus-visible){background:#064cad!important}
@media(max-width:767px){.page_customer_account .block-account a.scm-topup{width:100%}}
</style>"""
REMOVE="""
<style id="scm-line-actions">
body .main-cart-page .cartpcstyle .ajaxcart__product a.cart__btn-remove[data-line]{position:static!important;display:flex!important;visibility:visible!important;opacity:1!important;width:max-content!important;max-width:100%;min-height:40px!important;line-height:1.2!important;align-items:center;justify-content:center;gap:7px;padding:5px 13px!important;margin:7px 0 0!important;color:#a32136!important;background:#fff5f6!important;border:1px solid #efcbd0!important;border-radius:9px!important;font-size:14px!important;letter-spacing:0;font-weight:650!important;text-decoration:none!important;cursor:pointer;touch-action:manipulation}
body .main-cart-page .cartpcstyle .ajaxcart__product a.cart__btn-remove[data-line]:before{content:'';display:block;width:17px;height:17px;background:center/contain no-repeat url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23a32136' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7'/%3E%3C/svg%3E")}
body .main-cart-page .cartpcstyle .ajaxcart__product a.cart__btn-remove[data-line]:is(:hover,:focus-visible){background:#ffe5e8!important;border-color:#b3273c!important}
@media(max-width:1199px){body .main-cart-page .cartpcstyle .ajaxcart__product a.cart__btn-remove[data-line]{min-height:44px!important;padding:5px 10px!important}body .main-cart-page .cart_prices a.cart__btn-remove[data-line]{margin-left:auto!important}}
</style>
<script>
(()=>{
const area=document.querySelector('.main-cart-page .cartpcstyle');
if(!area)return;
const update=()=>area.querySelectorAll('.ajaxcart__product a.remove-item-cart[data-line]:not([data-scm-line])').forEach(a=>{
 const row=a.closest('.ajaxcart__product');
 if(!row||row.dataset.line!==a.dataset.line)return;
 const label=['.ajaxcart__product-name','.variant-title'].map(s=>row.querySelector(s)?.textContent.trim()).filter(Boolean).join(' · ');
 a.dataset.scmLine=a.dataset.line;
 a.setAttribute('aria-label','Xóa '+(label||'sản phẩm '+a.dataset.line)+' khỏi giỏ hàng');
 a.setAttribute('role','button');
 a.addEventListener('keydown',e=>{if(e.key===' '){e.preventDefault();a.click()}});
});
new MutationObserver(update).observe(area,{childList:true,subtree:true});
update();
})();
</script>"""

WINS=TOPUP.replace('scm-topup','scm-wins').replace('/dau-gia?nap-vi=1','/cart#scm-wins').replace('Nạp tiền vào ví SCM','Giỏ thắng đấu giá')
WINS_STYLE=TOPUP_STYLE.replace('scm-topup','scm-wins').replace('scm-account-topup','scm-account-wins')
OLD_PHONE="""{% if customer %}<li class="scm-phone-row"><a href="/dau-gia?xac-minh=1">Xác thực số điện thoại đấu giá</a></li>{% endif %}
                    """


OLD_CONTACT=OLD_PHONE.replace('Xác thực số điện thoại đấu giá','Email và số điện thoại đấu giá')


PREVIOUS_STACK="""{% if customer %}<li class="scm-phone-row"><a href="/dau-gia?doi-tac=1&amp;kho=1">Keep Stack &amp; Đánh giá</a></li>{% endif %}
                    """
LEGACY_STACK=PREVIOUS_STACK.replace('Keep Stack &amp; Đánh giá','Ship hàng Keep Stack &amp; Đánh giá')
STACK=PREVIOUS_STACK.replace('Keep Stack &amp; Đánh giá','Ship hàng Keep Stack').replace('doi-tac=1&amp;kho=1','kho=1')
PHONE=OLD_CONTACT+STACK

# Pin the previous owner-only account script for an exact, edit-safe upgrade.
PREVIOUS_CONTROL=(2059,'0d3fdf8c20ab72f07b3848ed28fb61415b46e3196aa8ba679b644d8d653d8505')
PREVIOUS_SHIPPING=(2322,'5cd7dbefe9927239a6deaed80770b92fd3ce83146c9daccb9ae759bc525ffdbb')
# Only the accounts that pass SCM's signed role check get staff links.
# Use the existing /dau-gia proofs. No owner ID, API secret, or caller-selected
# entitlement is embedded in the theme.
PARTNER_CONTROL=r"""
{% if customer %}<script>
(()=>{
 'use strict';
 const anchor=document.querySelector('.scm-wins-row');
 const account='{{ customer.id }}';
 if(!anchor||!/^[1-9]\d{0,18}$/.test(account))return;
 let controller;
 const rows=[];
 function clear(){
  controller?.abort();
  for(const row of rows.splice(0))row.remove();
 }
 async function show(){
  clear();
  const {signal}=controller=new AbortController();
  const timer=setTimeout(()=>{if(!signal.aborted)controller.abort()},20000);
  const flags={signal,cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'};
  async function post(body){
   const r=await fetch('https://scm-ai-manager.onrender.com/scm/auction/v1',{
    ...flags,credentials:'omit',method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)
   });
   if(!r.ok)throw Error();
   return r.json()
  }
  try{
   const {challenge,pages}=await post({op:'challenge'});
   if(!/^[a-f0-9]{48}$/.test(challenge)||!Array.isArray(pages)||pages.length!==2||pages[0]===pages[1]||
      !pages.every(n=>Number.isInteger(n)&&n>=100000000&&n<900000000))return;
   const responses=await Promise.all(pages.map(async n=>{
    const r=await fetch('/dau-gia?page='+n,{...flags,credentials:'same-origin'});
    if(!r.ok)throw Error();
    const proof=(await r.text()).match(/<template id="sl-proof">([0-9]+\.[0-9]+\.[a-f0-9]{64})<\/template>/i)?.[1];
    if(!proof||!proof.startsWith(account+'.'+n+'.'))throw Error();
    return proof
   }));
   const role=await post({op:'role',proof:{challenge,responses}});
   if(signal.aborted||role.verified!==true)return;
   const en=new URLSearchParams(location.search).get('lang')==='en';
   function link(href,label){
    const row=document.createElement('li'),a=document.createElement('a');
    row.className='scm-wins-row';a.className='scm-wins';a.href=href;a.textContent=label;
    row.append(a);rows.push(row)
   }
   if(role.manager===true)link('/dau-gia?doi-tac=1',en?'Partners and staff':'Đối tác và nhân viên');
   else if(role.partner===true)link('/dau-gia?doi-tac=1',en?'Partner warehouse':'Kho đối tác');
   if(role.manager===true||role.shipping===true)link('/dau-gia?doi-tac=1&giao-hang=1',en?'Shipping':'Giao hàng');
   if(role.manager===true)link('/grading?manage=1',en?'Manage grading':'Quản lý Grading');
   if(role.gradingCamera===true&&role.manager!==true)link('/grading?manage=1&photos=1'+(en?'&lang=en':''),en?'Grading photos':'Ảnh Grading');
   if(rows.length)anchor.after(...rows)
  }catch{}finally{clearTimeout(timer)}
 }
 window.addEventListener('pagehide',clear);
 window.addEventListener('pageshow',e=>{if(e.persisted)show()});
 show()
})();
</script>{% endif %}"""


PREVIOUS_GRADING=(2413,'0dbe72e56370f3e9e35598462a506b6069392caf97a29f69e5e75ab9170baa0a')
PREVIOUS_CAMERA=(2555,'f8cab8f3be0d1a661337b77309d310e14005ecbbd4195a3517a152f409363970')
ACCOUNT_UI=(Path(__file__).parent/'storefront'/'account89.bwt').read_text(encoding='utf8').strip()
PARTNER_CONTROL+='\n'+ACCOUNT_UI


def cart_block():
    root=Path(__file__).parent/'auction'
    css,js=((root/name).read_text(encoding='utf-8') for name in ('wins.css','wins.js'))
    require(not any(s in css+js for s in ('{{','{%','</script','</style','localStorage','sessionStorage','document.cookie')),'unsafe')
    return ('{% for l in cart.items %}{% assign sp = l.sku | default: l.variant.sku | slice: 0,7 %}{% if sp == "SCM-SP-" or sp == "SCM-SI-" %}'
            '<p role="note" style="padding:12px;background:#eef6ff;color:#14365a"><b>Giao hàng từ SCM</b> · SCM gom đủ hàng rồi gửi chung. Bạn có thể chọn Keep Stack miễn phí và yêu cầu giao sau.</p>'
            '{% break %}{% endif %}{% endfor %}'
            '{% if customer %}<section id="scm-wins" data-account="{{ customer.id }}"><h2>Giỏ thắng đấu giá</h2><div id="sw-list" aria-live="polite">Đang kiểm tra phiên thắng…</div>'
            +'<style>'+css+'</style><script>'+js+'</script></section>{% endif %}\n')


OLD_CART_BLOCKS=((35592,'eb02ce7c3042fabfd39d216fb650c856bce434c9581746bccc67768bf06f5a02'),
                 (36020,'263a913a854ee74d13872a7185688cc58176f361fc5f4bb4d57913e609be8a76'),
                 (35383,'2820acf416310ae3bca3d2f12251e276cdff4ce37e29cdea0d15f3d669355040'),
                 (29206,'019f2c9d2920f9774b296c793bc829d4912b447fabc806bbb7861a3d36fdf1c2'),
                 (26590,'256e8f7535ac35ec3ae953972ec3fbc9b7c5797735aab677cc47e96cdb0fa3d0'),
                 (17310,'3348d6c259acd9cc205c59db1fd649be3dc5eaef13fc8cb60df9569102579be6'),
                 (17011,'81f5686dcf3cfde82e66a98ecff98e8851a8aabc895a2c0311c48021a13d8b7e'),
                 (17124,'873040bd86a80660f1a9a2f454802d74bb44bce835ddf33f1dbe7f8e5bed5da4'),
                 (16266,'59732c2d5359924734d3723689a8c1e3e03ae8773dc8092cab3ea28e2839b9d6'),
                 (16465,'d5ea0a6f056aea6cf541e1a169248163396e108797f06ce5ec3681e49e074ee9'))

def original(key,text):
    if key==CART and text.rstrip('\r\n').endswith(REMOVE):
        body=text.rstrip('\r\n')[:-len(REMOVE)]
        if 'id="scm-wins"' in body:
            current=cart_block()
            if body.startswith(current):return body[len(current):]
            for count,expected in OLD_CART_BLOCKS:
                if hashlib.sha256(body[:count].encode()).hexdigest()==expected:
                    return body[count:]
        return body
    if key==ACCOUNT:
        current=text.replace('\r\n','\n').rstrip('\r\n')
        suffix=len(PARTNER_CONTROL) if current.endswith(PARTNER_CONTROL) else next((
            length+len(tail) for tail in ('\n'+ACCOUNT_UI,'') if current.endswith(tail)
            for length,expected in (PREVIOUS_CAMERA,PREVIOUS_GRADING,PREVIOUS_SHIPPING,PREVIOUS_CONTROL)
            if hashlib.sha256(current.removesuffix(tail)[-length:].encode()).hexdigest()==expected),0)
        if suffix:
            current=current[:-suffix]
            current=current.replace(OLD_CONTACT+LEGACY_STACK+WINS,PHONE+WINS,1)
            current=current.replace(OLD_CONTACT+PREVIOUS_STACK+WINS,PHONE+WINS,1)
            require(current.endswith(ACCOUNT_STYLE+WINS_STYLE) and current.count(PHONE+WINS+LOGOUT+'</ul>')==1,'conflict')
        for row,style in ((PHONE+WINS+LOGOUT,ACCOUNT_STYLE+WINS_STYLE),(OLD_CONTACT+WINS+LOGOUT,ACCOUNT_STYLE+WINS_STYLE),(OLD_PHONE+WINS+LOGOUT,ACCOUNT_STYLE+WINS_STYLE),(WINS+LOGOUT,ACCOUNT_STYLE+WINS_STYLE),(TOPUP+LOGOUT,ACCOUNT_STYLE+TOPUP_STYLE),(LOGOUT,ACCOUNT_STYLE)):
            if current.endswith(style) and current.count(row+'</ul>')==1:
                return current[:-len(style)].replace(row+'</ul>','</ul>',1)
    return text

def updated(key,text):
    text=text.replace('\r\n','\n')
    base=original(key,text)
    require(digest(base)==BASELINES[key],'conflict')
    if key==CART:return text if base!=text else text+REMOVE
    require(base.count('</ul>')==1 and '/account/logout' not in base and 'scm-topup' not in base,'anchor')
    return base.replace('</ul>',TOPUP+LOGOUT+'</ul>')+ACCOUNT_STYLE+TOPUP_STYLE

def sale_updated(key,text):
    # Preserve the exact separately released offers module on the account page.
    if key==ACCOUNT and 'id="scm-offers"' in text:
        from scm_offer_theme import ACCOUNT_BLOCK
        trimmed=text.replace('\r\n','\n').rstrip('\n')
        require(trimmed.endswith(ACCOUNT_BLOCK) and trimmed.count('id="scm-offers"')==1,'conflict')
        return sale_updated(key,trimmed.removesuffix(ACCOUNT_BLOCK))+ACCOUNT_BLOCK
    base=original(key,text.replace('\r\n','\n'))
    require(digest(base)==BASELINES[key],'conflict')
    if key==CART:
        return cart_block()+base+REMOVE
    require(base.count('</ul>')==1 and '/account/logout' not in base and 'scm-wins' not in base,'anchor')
    return base.replace('</ul>',PHONE+WINS+LOGOUT+'</ul>')+ACCOUNT_STYLE+WINS_STYLE+PARTNER_CONTROL


def run(c,api,asset,info):
    def active():
        require([x['id'] for x in api(c,'GET','themes.json')['themes'] if x.get('role')=='main']==[THEME],'theme')
    def put(key,text):
        r=c.put(BASE+f'themes/{THEME}/assets.json',json={'asset':dict(key=key,value=text)})
        require(r.status_code in (200,201),'write')
    job=json.loads(Path(__file__).with_name('portal_release.json').read_text())
    for key,name in ((ACCOUNT,'store_account'),(CART,'store_cart')):
        try:
            read=lambda:asset(c,THEME,key)
            before=read()
            after=(sale_updated if job.get("auction_cart") is True else updated)(key,before)
            if digest(before)!=digest(after):
                deadline=job.get('account_until' if key==ACCOUNT else 'store_until',0)
                require(0<deadline-time.time()<3600,'window')
                active()
                require(digest(read())==digest(before),'edit')
                require(0<deadline-time.time()<3600,'window')
                put(key,after)
                require(digest(read())==digest(after),'readback')
            info[name]='verified'
        except Exception as ex:
            info[name]=ex.reason if isinstance(ex,Stop) else type(ex).__name__
