"""Billing province for non-shipping Sapo checkout. Never fabricate an address.

Sapo renders the province selector empty until the client hydrates it. The
values below are the shop checkout's option IDs, not administrative codes.
"""
import re
import unicodedata
from scm_evidence import canonical_id

_NAMES=('Hà Nội|TP Hồ Chí Minh|An Giang|Bà Rịa-Vũng Tàu|Bắc Giang|Bắc Kạn|Bạc Liêu|Bắc Ninh|'
        'Bến Tre|Bình Dương|Bình Định|Bình Phước|Bình Thuận|Cà Mau|Cao Bằng|Cần Thơ|Đà Nẵng|'
        'Đắk Lắk|Đắk Nông|Điện Biên|Đồng Nai|Đồng Tháp|Gia Lai|Hà Giang|Hà Nam|Hà Tĩnh|'
        'Hải Dương|Hải Phòng|Hậu Giang|Hòa Bình|Hưng Yên|Khánh Hòa|Kiên Giang|Kon Tum|Lai Châu|'
        'Lâm Đồng|Lạng Sơn|Lào Cai|Long An|Nam Định|Nghệ An|Ninh Bình|Ninh Thuận|Phú Thọ|Phú Yên|'
        'Quảng Bình|Quảng Nam|Quảng Ngãi|Quảng Ninh|Quảng Trị|Sóc Trăng|Sơn La|Tây Ninh|'
        'Thái Bình|Thái Nguyên|Thanh Hóa|Thừa Thiên Huế|Tiền Giang|Trà Vinh|Tuyên Quang|'
        'Vĩnh Long|Vĩnh Phúc|Yên Bái')
PROVINCES={str(i):v for i,v in enumerate(_NAMES.split('|'),1)}

def key(text):
    value=unicodedata.normalize('NFD',str(text or '').casefold().replace('đ','d'))
    return re.sub(r'^(thanhpho|tp|tinh)','',re.sub('[^a-z]','',value))

NAMES={key(label):num for num,label in PROVINCES.items()}
NAMES.update(hcm='2',hue='57')

def province(address):
    if not isinstance(address,dict):return None
    name=address.get('province') or address.get('province_name')
    if isinstance(name,dict):name=name.get('name')
    if name:return NAMES.get(key(name))
    num=canonical_id(address.get('province_id'))
    return num if num in PROVINCES else None

def previous_billing(db,provider,cid):
    """Fallback only to a confirmed SCM deposit from this same customer."""
    with db.tx() as tx:
        old=tx.one("""SELECT oid FROM scma_qr_test WHERE cid=? AND status='verified'
                      UNION ALL SELECT oid FROM scma_intent
                        WHERE cid=? AND kind='deposit' AND status='paid' LIMIT 1""",cid,cid)
    if not old or not canonical_id(old['oid']):return None
    with provider.client() as c:
        order=provider.read(c,'orders/'+str(old['oid'])+'.json')['order']
    if canonical_id(order.get('id'))!=str(old['oid']):return None
    if canonical_id(order.get('customer_id') or (order.get('customer') or {}).get('id'))!=cid:return None
    return province(order.get('billing_address'))
