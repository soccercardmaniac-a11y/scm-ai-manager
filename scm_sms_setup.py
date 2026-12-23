"""Read-only setup checks for the shop's OTP project. No keys or customer records in status."""
import re
import unicodedata

def policy_pages(rows):
    matches=[]
    for p in rows:
        alias=p.get('alias') or ''
        if not re.fullmatch('[a-zA-Z0-9_-]{1,140}',alias) or not p.get('published_on'):continue
        name=(alias+' '+str(p.get('title') or '')).lower().replace('đ','d')
        words=re.sub('[^a-z0-9]+',' ',unicodedata.normalize('NFD',name).encode('ascii','ignore').decode())
        if any(w in words for w in ('privacy','bao mat','rieng tu','bao ve thong tin','du lieu','dieu khoan',
                                    'dieu kien','terms','quy che','chinh sach','policy','quy dinh','su dung')):
            matches.append(alias)
    return sorted(set(matches))[:30]
