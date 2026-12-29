"""Bounded Buy Now offer UI release for SCM's account and retail product templates."""
import json
import re
import time

import httpx

from auction_release import BASE, THEME, PUBLIC
from scm_identity import Stop, require
from scm_portal import ROOT, digest
from scm_store_actions import ACCOUNT, ACCOUNT_UI, sale_updated
from stock_display import TOPLOADER_KEY as PRODUCT, DETAIL, stock_verified

# The pre-order layout is independently pinned and optional on Sapo.
SPECIAL = 'snippets/scm26-detail.bwt'
KEYS = (ACCOUNT, PRODUCT)
_TARGETS = json.loads((ROOT/'scm_v2.json').read_text(encoding='utf8'))['targets']
SOURCE = _TARGETS[PRODUCT]
SPECIAL_SOURCE = _TARGETS[SPECIAL]
MODULE = 'https://scm-ai-manager.onrender.com/scm/offers.js?v=1'
TAG = '<script type="module" src="'+MODULE+'"></script>'
MARK = 'id="scm-offers"'
ACCOUNT_BLOCK = '''
{% if customer %}<div id="scm-offers" data-member="1" data-account="1" data-customer="{{ customer.id }}"></div>''' + TAG + '''{% endif %}'''

# Public display hints only. The API authenticates a fresh challenge and
# checks product, ownership and stock independently.
PRODUCT_BLOCK = '''{% assign sc_offer_skip = false %}
{% assign sc_offer_text = product.name | append: ' ' | append: product.type | append: ' ' | append: product.url | downcase %}
{% if product.id == 100742234 or sc_offer_text contains 'đấu giá' or sc_offer_text contains 'thanh toán phiên' or sc_offer_text contains 'dịch vụ giao hàng' or sc_offer_text contains 'scm-win-' or sc_offer_text contains 'scm-offer-' %}{% assign sc_offer_skip = true %}{% endif %}
{% assign sc_offer_stock = false %}
{% for sc_offer_v in product.variants %}
{% assign sc_offer_sku = sc_offer_v.sku | downcase %}
{% if sc_offer_sku contains 'scm-win-' or sc_offer_sku contains 'scma-win-' or sc_offer_sku contains 'scm-offer-' or sc_offer_sku contains 'scm-auction-' or sc_offer_sku contains 'scm-deposit' or sc_offer_sku contains 'scm-topup' or sc_offer_sku contains 'scm-hold' %}{% assign sc_offer_skip = true %}{% endif %}
{% unless sc_offer_v.requires_shipping == false or sc_offer_v.gift_card %}
{% if sc_offer_v.available and sc_offer_v.inventory_quantity > 0 and sc_offer_v.price > 1 %}{% assign sc_offer_stock = true %}{% endif %}
{% endunless %}
{% endfor %}
{% unless sc_offer_skip or sc_offer_mounted %}
{% if sc_offer_stock %}
{% assign sc_offer_mounted = true %}
<div id="scm-offers" data-product="{{ product.id }}" data-member="{% if customer %}1{% else %}0{% endif %}" data-customer="{% if customer %}{{ customer.id }}{% endif %}" data-title="{{ product.name | escape }}" data-image="{{ product.featured_image.src | escape }}"><template>
{% for sc_offer_v in product.variants %}<span data-variant="{{ sc_offer_v.id }}" data-name="{{ sc_offer_v.title | escape }}" data-price="{{ sc_offer_v.price | round }}" data-stock="{{ sc_offer_v.inventory_quantity }}" data-available="{% if sc_offer_v.requires_shipping == false or sc_offer_v.gift_card %}0{% elsif sc_offer_v.available %}1{% else %}0{% endif %}" data-tracked="{% if sc_offer_v.inventory_management == 'bizweb' %}1{% else %}0{% endif %}"></span>{% endfor %}
</template></div>''' + TAG + '''
{% endif %}
{% endunless %}
'''


def source(key):
    return SOURCE if key == PRODUCT else SPECIAL_SOURCE


def known(key, value, expected):
    """Recognize only our exact insertion at the audited retail anchor."""
    if key not in (PRODUCT,SPECIAL) or expected != source(key):
        return False
    value = value.replace('\r\n', '\n')
    return (value.count(MARK) == value.count(MODULE) == 1 and
            value.count(DETAIL + PRODUCT_BLOCK) == 1 and
            stock_verified(key, value.replace(PRODUCT_BLOCK, '', 1), expected, digest))


def patch(key, text):
    require(key in (*KEYS,SPECIAL) and isinstance(text, str), 'scope')
    current = text.replace('\r\n', '\n')
    if key in (PRODUCT,SPECIAL):
        expected = source(key)
        if known(key, current, expected):
            return text
        require(stock_verified(key, current, expected, digest), 'product_conflict')
        require(current.count(DETAIL) == 1 and MARK not in current and MODULE not in current, 'stock_anchor')
        target = current.replace(DETAIL, DETAIL + PRODUCT_BLOCK, 1)
        require(known(key, target, expected), 'product_patch')
    else:
        current = current.rstrip('\n')
        prior = current.removesuffix(ACCOUNT_BLOCK)
        require(prior.endswith(ACCOUNT_UI) and MARK not in prior and MODULE not in prior, 'account_anchor')
        require(digest(prior) == digest(sale_updated(key, prior)), 'account_conflict')
        target = prior + ACCOUNT_BLOCK
        if current == target:
            return text
    require(len(target.encode()) < 78000, 'asset_size')
    return target


def visible(report):
    """Check an ordinary published two-variant product without admin credentials."""
    with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as public:
        for attempt in range(3):
            page = public.get(PUBLIC+'/scm-toploader-35pt-25-cai',
                              params={'scmview': str(time.time_ns())},
                              headers={'Cache-Control': 'no-cache'})
            report['public_http'] = page.status_code
            html = page.text
            if (page.status_code == 200 and html.count(MARK) == html.count(MODULE) == 1
                    and 'data-product="100656459" data-member="0" data-customer=""' in html
                    and 'class="scm-stock-detail"' in html and 'Liquid error' not in html):
                markup = html.split(MARK, 1)[1].split('</template>', 1)[0]
                if (re.search(r'data-variant="[1-9][0-9]*"', markup) and
                        re.search(r'data-price="[1-9][0-9]*(?:\.0+)?"', markup)):
                    return True
            if attempt < 2:
                time.sleep(2)
    return False


def publish(client, api, asset, report, until):
    def window():
        return type(until) is int and 0 < until - time.time() <= 3600

    if not window():
        report['state'] = 'inactive'
        return

    def active():
        themes = api(client, 'GET', 'themes.json')['themes']
        require([x['id'] for x in themes if x.get('role') == 'main'] == [THEME], 'theme')

    def read(key):
        return asset(client, THEME, key)

    def put(key, value):
        require(key in (*KEYS,SPECIAL), 'scope')
        r = client.put(BASE+f'themes/{THEME}/assets.json', json={'asset': {'key':key, 'value':value}})
        require(r.status_code in (200, 201), 'write')
        require(digest(read(key)) == digest(value), 'readback')

    active()
    before = {key:read(key) for key in KEYS}
    # Validate both required baselines before any write. A missing or
    # customized optional snippet cannot block the standard retail layout.
    after = {key:patch(key,before[key]) for key in KEYS}
    try:
        before[SPECIAL] = read(SPECIAL)
        after[SPECIAL] = patch(SPECIAL,before[SPECIAL])
    except Exception as exc:
        report['special'] = exc.reason if isinstance(exc,Stop) else 'unavailable'
    attempted = []
    try:
        for key in KEYS:
            if before[key] == after[key]:
                continue
            active()
            require(read(key) == before[key], 'edited')
            require(window(), 'expired')
            attempted.append(key)
            put(key,after[key])
        active()
        require(all(digest(read(k)) == digest(after[k]) for k in KEYS), 'final_readback')
        require(visible(report), 'product_public')
    except Exception:
        for key in reversed(attempted):
            try:
                active()
                current = digest(read(key))
                if current == digest(after[key]):
                    put(key,before[key])
                elif current != digest(before[key]):
                    report['review'] = True
            except Exception:
                report['review'] = True
        if attempted:
            report['restored'] = not report.get('review')
        raise
    if SPECIAL in after:
        changed = False
        try:
            active()
            require(read(SPECIAL) == before[SPECIAL], 'edited')
            require(window(), 'expired')
            if before[SPECIAL] != after[SPECIAL]:
                changed = True
                put(SPECIAL,after[SPECIAL])
                attempted.append(SPECIAL)
            report['special'] = 'verified'
        except Exception as exc:
            report['special'] = exc.reason if isinstance(exc,Stop) else type(exc).__name__
            if changed:
                try:
                    active()
                    current = digest(read(SPECIAL))
                    if current == digest(after[SPECIAL]):
                        put(SPECIAL,before[SPECIAL])
                    elif current != digest(before[SPECIAL]):
                        report['review'] = True
                except Exception:
                    report['review'] = True
    report.update(state='live_verified', changed=len(attempted))


def run(client, api, asset, theme_info):
    report = theme_info['offers_theme'] = {'state':'checking'}
    try:
        job = json.loads((ROOT/'portal_release.json').read_text(encoding='utf8'))
        publish(client, api, asset, report, job.get('offers_until'))
    except Exception as exc:
        report.update(state='stopped', reason=exc.reason if isinstance(exc,Stop) else type(exc).__name__)
    print('SCM OFFER THEME', report, flush=True)
