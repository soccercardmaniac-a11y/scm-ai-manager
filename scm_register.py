"""Guarded Sapo register template. Never handle a Sapo password on Render."""
from pathlib import Path
import re

import scm_sms
from auction_release import BASE, THEME
from scm_identity import require
from scm_portal import digest

KEY='templates/customers/register.bwt'
BASELINE='8314d316749f9e92d2f542cae6cbe883db6a54cb3b419c8bfd84a2e1a2a10228'
PHONE=r'<input placeholder="Số điện thoại" type="text" pattern="\d+" class="form-control form-control-comment form-control-lg" name="Phone" Required>'
BUTTON='<button type="submit" value="Đăng ký"'
SOCIAL=r'<div class="block social-login--facebooks margin-top-15">.*?</div>'
NUMBER=('<input placeholder="Số điện thoại di động" aria-label="Số điện thoại di động" '
        'type="tel" inputmode="tel" autocomplete="tel" id="scm-phone" maxlength="22" '
        'class="form-control form-control-comment form-control-lg" name="Phone" required>')
SUBMIT='<button data-scm-submit disabled type="submit" value="Đăng ký"'

def code():
    root=Path(__file__).parent/'auction'
    css,js=((root/x).read_text(encoding='utf-8') for x in ('signup.css','signup.js'))
    require(not any(x in css+js for x in ('{{','{%','</script','</style','document.cookie',
            'localStorage','sessionStorage','__SERVER_ONLY__','FormData(','password.value')),'unsafe')
    return '\n<style id="scm-signup-style">'+css+'</style>\n<script>'+js+'</script>'

def render(base):
    require(digest(base)==BASELINE,'conflict')
    require(base.count(PHONE)==base.count(BUTTON)==base.count('{% form "customer_register" %}')==1,'anchor')
    body,count=re.subn(SOCIAL,'',base,flags=re.S)
    require(count==1 and 'social_login.' not in body,'anchor')
    body=body.replace(PHONE,NUMBER+'<div id="scm-signup"></div><noscript>Bật JavaScript để xác minh số điện thoại.</noscript>')
    return body.replace(BUTTON,SUBMIT)+code()

def provision(c,api,asset,info):
    # No timer-based activation. Only the owner's explicit eOTP configuration
    # may replace this exact reviewed template, and only on the pinned theme.
    read=lambda:asset(c,THEME,KEY).replace('\r\n','\n')
    before=read()
    if 'id="scm-signup"' in before:
        require(before.rstrip().endswith(code().rstrip()) and SUBMIT in before,'conflict')
        info['store_signup']='active' if scm_sms.ready() else 'missing_keys'
        return
    after=render(before)
    if not scm_sms.ready():
        info['store_signup']='waiting_for_keys'
        return
    require(info.get('ledger')=='attached' and info.get('backup')=='verified','storage')
    def active():
        require([a['id'] for a in api(c,'GET','themes.json')['themes'] if a.get('role')=='main']==[THEME],'theme')
    def put(text):
        response=c.put(BASE+f'themes/{THEME}/assets.json',json={'asset':dict(key=KEY,value=text)})
        require(response.status_code in (200,201),'write')
        require(digest(read())==digest(text),'readback')
    active()
    require(digest(read())==BASELINE,'edit')
    try:
        put(after)
    except Exception:
        active()
        if digest(read())==digest(after):put(before)
        raise
    info['store_signup']='active'
