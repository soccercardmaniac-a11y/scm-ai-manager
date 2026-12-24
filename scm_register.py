"""Guarded Sapo register template. Never handle a Sapo password on Render."""
from pathlib import Path
import os
import re
import stat
import tempfile

import scm_disk
import scm_sms
from auction_release import BASE, THEME
from scm_identity import require
from scm_portal import digest

KEY='templates/customers/register.bwt'
BASELINE='8314d316749f9e92d2f542cae6cbe883db6a54cb3b419c8bfd84a2e1a2a10228'
VOLUME=Path('/var/data')
BACKUP=f'scm-register-{THEME}-pre-eotp-v1.bwt'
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

def original(save=None):
    """Publish a complete private backup once. Always verify the mounted copy."""
    require(not VOLUME.is_symlink() and scm_disk.mounted(str(VOLUME)),'storage')
    path=VOLUME/BACKUP
    try:
        if save is not None:
            require(digest(save)==BASELINE,'conflict')
            if not path.exists():
                # A hard link publishes the fully flushed file without ever
                # replacing an existing backup, including a concurrent writer's.
                with tempfile.NamedTemporaryFile(dir=VOLUME) as f:
                    f.write(save.encode('utf-8'))
                    f.flush()
                    os.fsync(f.fileno())
                    try:os.link(f.name,path)
                    except FileExistsError:pass
            directory=os.open(VOLUME,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:os.fsync(directory)
            finally:os.close(directory)
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            st=os.fstat(f.fileno())
            require(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid()
                    and not st.st_mode&0o077 and st.st_nlink==1 and st.st_size<=1024*1024,'signup_backup')
            value=f.read().decode('utf-8')
        require(digest(value)==BASELINE and (save is None or value==save),'signup_backup')
        return value
    except (OSError,UnicodeError):
        require(False,'signup_backup')

def provision(c,api,asset,info):
    # No timer-based activation. Only the owner's explicit eOTP configuration
    # may replace this exact reviewed template, and only on the pinned theme.
    read=lambda:asset(c,THEME,KEY)
    def active():
        require([a['id'] for a in api(c,'GET','themes.json')['themes'] if a.get('role')=='main']==[THEME],'theme')
    def put(text):
        response=c.put(BASE+f'themes/{THEME}/assets.json',json={'asset':dict(key=KEY,value=text)})
        require(response.status_code in (200,201),'write')
        require(digest(read())==digest(text),'readback')
    before=read()
    if 'id="scm-signup"' in before:
        # An absent key is not permission to weaken the registration policy.
        if os.getenv('SCM_EOTP_ENABLED')=='0' and os.getenv('SCM_BID_PHONE_VERIFY')!='1':
            base=original()
            require(digest(before)==digest(render(base)),'conflict')
            active()
            require(digest(read())==digest(before),'edit')
            put(base)
            info['store_signup']='restored'
            return
        require(before.replace('\r\n','\n').rstrip().endswith(code().rstrip()) and SUBMIT in before,'conflict')
        info['store_signup']='active' if scm_sms.ready() else 'missing_keys'
        return
    after=render(before)
    if not scm_sms.ready():
        info['store_signup']='waiting_for_keys'
        return
    require(info.get('ledger')=='attached' and info.get('backup')=='verified','storage')
    active()
    original(before)
    active()
    require(digest(read())==BASELINE,'edit')
    try:
        put(after)
    except Exception:
        active()
        if digest(read())==digest(after):put(before)
        raise
    info['store_signup']='active'
