"""Public SCM catalogue. Only the background job reads Sapo. No cart or stock writes."""
from contextlib import contextmanager, closing
from pathlib import Path
import re
import sqlite3
import time
import unicodedata

import scm_offer_policy as policy
from scm_evidence import canonical_id, instant, vnd
from scm_identity import require

# Publish the entire snapshot atomically. Never expose source descriptions, tags,
# inventory counts, warehouse IDs, purchase prices, SKUs, notes or source URLs.
_snapshot = None
_FIELDS = 'id,name,alias,published_on,created_on,product_type,tags,vendor,variants,image,images'
_TRANSLATE = str.maketrans({'đ':'d','ø':'o','ł':'l','æ':'ae','œ':'oe','ı':'i','ð':'d','þ':'th'})


def normalize(text):
    text = unicodedata.normalize('NFKD', str(text or '').casefold().translate(_TRANSLATE))
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in text if not unicodedata.combining(c))))


# Match full phrases only, never substrings (MU vs Musiala, MC vs SCM).
_CLUBS = {
    'Manchester United':'MU|Man United|Man Utd|Man U|Manchester Utd|MUFC|Quỷ đỏ',
    'Manchester City':'MC|Man City|MCFC', 'Liverpool':'LFC|Liverpool FC',
    'Chelsea':'Chelsea FC|CFC', 'Arsenal':'Arsenal FC|Pháo thủ',
    'Tottenham Hotspur':'Tottenham|Spurs|Tottenham Hotspurs',
    'West Ham United':'West Ham', 'Newcastle United':'Newcastle',
    'Real Madrid':'Real Madrid CF|Real|RMA|Kền kền trắng',
    'Barcelona':'FC Barcelona|Barça|Barca|FCB Barcelona',
    'Atlético Madrid':'Atletico de Madrid|Atleti', 'Paris Saint-Germain':'PSG|Paris Saint Germain',
    'Bayern Munich':'Bayern München|Bayern|FC Bayern München|Hùm xám',
    'Borussia Dortmund':'Dortmund|BVB', 'Bayer Leverkusen':'Leverkusen',
    'Juventus':'Juve|Juventus FC', 'AC Milan':'ACM', 'Inter Milan':'Internazionale|Inter Milano',
    'AS Roma':'Roma', 'SS Lazio':'Lazio', 'Inter Miami':'Inter Miami CF', 'Al Nassr':'Al Nassr FC',
}
_PLAYERS = {
    'Cristiano Ronaldo':'CR7|C Ronaldo|Rô đỗ', 'Lionel Messi':'Leo Messi|LM10|M10|L Messi',
    'Ronaldo Nazário':'R9|Ronaldo Nazario de Lima|Ronaldo de Lima|Rô béo|Béo Ronaldo',
    'Ronaldinho':'R10|Ronaldinho Gaúcho', 'Kylian Mbappé':'KM7|Mbappe',
    'Neymar':'Neymar Jr|Neymar Junior|Neymar da Silva Santos Júnior',
    'Kevin De Bruyne':'KDB', 'Zinedine Zidane':'Zizou', 'Zlatan Ibrahimović':'Ibra',
    'David Beckham':'Becks|Beckham', 'Pelé':'Pele', 'Erling Haaland':'Haaland',
    'Heung-min Son':'Son Heung Min', 'Mohamed Salah':'Mo Salah',
    'Virgil van Dijk':'VVD', 'Robert Lewandowski':'Lewa','Trent Alexander-Arnold':'TAA',
}
_COUNTRIES = {
    'Argentina':'Ác Hen Ti Na', 'Brazil':'Brasil|Bra Xin', 'England':'Anh|Tuyển Anh',
    'Portugal':'Bồ Đào Nha|BĐN', 'France':'Pháp', 'Germany':'Đức|Deutschland',
    'Spain':'Tây Ban Nha|TBN|España', 'Italy':'Ý|Italia', 'Netherlands':'Hà Lan|Holland',
    'Belgium':'Bỉ', 'Austria':'Áo', 'Switzerland':'Thụy Sĩ|Thụy Sỹ',
    'Croatia':'Croatia', 'Czechia':'Séc|Czech Republic|CH Séc', 'Denmark':'Đan Mạch',
    'South Korea':'Korea Republic|Korea|Hàn Quốc', 'Japan':'Nhật Bản', 'Vietnam':'Việt Nam',
    'United States':'USA|Mỹ|Hoa Kỳ|USMNT', 'Sweden':'Thụy Điển', 'Norway':'Na Uy',
    'Poland':'Ba Lan', 'Uruguay':'Uruguay', 'Colombia':'Colombia', 'Scotland':'Scotland',
    'Mexico':'Mexico', 'Australia':'Úc', 'Canada':'Canada', 'Turkey':'Thổ Nhĩ Kỳ|Türkiye',
    'Serbia':'Serbia','Ukraine':'Ukraine','Wales':'Xứ Wales','Morocco':'Ma Rốc',
    'Chile':'Chile','Senegal':'Senegal','Nigeria':'Nigeria','Ghana':'Ghana','Greece':'Hy Lạp',
    'Hungary':'Hungary', 'Paraguay':'Paraguay','Ecuador':'Ecuador','South Africa':'Nam Phi',
    'China':'Trung Quốc','Saudi Arabia':'Ả Rập Xê Út','Egypt':'Ai Cập','Finland':'Phần Lan',
}
_ALIASES = {}
for _group in (_CLUBS, _COUNTRIES, _PLAYERS):
    for _canonical, _others in _group.items():
        _terms = tuple(dict.fromkeys(normalize(v) for v in [_canonical, *_others.split('|')]))
        _ALIASES[_canonical] = _terms
        for _term in _terms:
            _ALIASES[_term] = _terms

_NATION = {v:k for k in _COUNTRIES for v in _ALIASES[k]}
_CLUB = {v:k for k in _CLUBS for v in _ALIASES[k]}
_BRAND = re.compile(r'\b(Topps|Panini|DAKA|Herock|Futera|Upper Deck|Leaf|Donruss|Bowman|Merlin|Score|Select|Prizm)\b',re.I)
_SEASON = re.compile(r'(?<!\d)((?:19|20)\d{2})(?:\s*[/\-–]\s*((?:19|20)?\d{2}))?(?!\d)')
_PRINT = re.compile(r'(?<![\w/])(\d{1,6})?\s*/\s*(\d{1,6})(?![\w/])')
_GRADE = re.compile(r'\b(SCM|PSA|BGS|SGC|CGC|CSG|TAG|HGA|BVG|BAS)\s*(?:(?:GEM(?:\s+M(?:T|INT))?|MINT|GRADE)\s*)?(10(?:[.,]0)?|[1-9](?:[.,][05])?)\b(?![.,/]\d)',re.I)
_CODE = re.compile(r'(?<!\w)(?:#([a-zA-Z0-9]{1,10}(?:-[a-zA-Z0-9]{1,10}){0,3})|([A-Z]{1,6}-[A-Z0-9]{1,8}(?:-[A-Z0-9]{1,8})?))(?!\w)')
_SET_NAMES = ('National Treasures','Museum Collection','Chrome Sapphire','Chrome Platinum Anniversary',
              'Chrome','Finest','Stadium Club','Merlin','Inception','Match Attax','Total Football',
              'Dynasty','Diamond Icons','Immaculate','Flawless','Select','Donruss Optic','Donruss',
              'Obsidian','Prizm','Mosaic','Revolution','Impeccable','Noir','Spectra','Origins',
              'Chronicles','Score','Court Kings','Top Audience','Radiance','Final Whistle',
              'The Best','Ultimate Collection','Museum','Sapphire')
_SET = re.compile(r'\b('+'|'.join(map(re.escape,_SET_NAMES))+r')\b',re.I)
_TYPE_RULES = (
    ('Auto',r'auto(?:graph(?:s|ed)?)?|chu ky|signatures?|signed|penmanship|rpa'),
    ('Patch',r'patch(?:es)?|rpa'),
    ('Relic',r'relics?|memorabilia|swatches|swatch|materials?|jersey|manh ao|match worn|player worn'),
    ('RC',r'rc|rookie|tan binh|rpa'),
    ('RPA',r'rpa|rookie patch auto(?:graph)?'),
    ('Numbered',r'numbered|serial|danh so'),
    ('Parallel',r'parallel|refractor|prizm (?:gold|red|blue|green)|(?:gold|red|blue|green|silver|tie dye) prizm'),
    ('Insert',r'insert'), ('Case Hit',r'case hit|kaboom|downtown'), ('Base',r'base'),
)
_TYPE_KEYS = {'autograph':'Auto','numbered':'Numbered','insert':'Insert','parallel':'Parallel',
              'base':'Base','case-hit':'Case Hit','graded-cards':'Graded'}
_DASH = re.compile(r'\s+[–—-]\s+')


def _people(title):
    # Do not infer nationality or team from a player's name. The same player
    # appears in multiple shirts. Use explicit listing text, including suffixes.
    left, _, right = title.partition('|')
    chunks = _DASH.split(left)
    player = chunks[0].strip() if len(chunks)>1 else ''
    if not player or len(player)>72 or re.search(r'\d{4}|\b(?:Topps|Panini|box|pack|PSA|BGS|SCM|auto)\b', player, re.I):
        player = ''
    location = _DASH.split(right.partition('|')[0])[0].strip()
    if not location and len(chunks)>2:
        last=normalize(chunks[-1])
        if last in _NATION or last in _CLUB:
            location=chunks[-1].strip()
    loc=normalize(location)
    if loc in _NATION:
        return player,'',_NATION[loc]
    if loc in _CLUB:
        return player,_CLUB[loc],''
    if location and len(location)<=60 and not re.search(r'\d{4}|/|#|\b(?:auto|patch|relic|PSA|BGS|SCM|RC)\b',location,re.I):
        return player,location,''
    phrase=' '+normalize(title)+' '
    for name in _CLUBS:
        if any(' '+v+' ' in phrase for v in _ALIASES[name] if len(v)>3 and v!='real'):
            return player,name,''
    return player,'',''


def attributes(title, tags=(), vendor=''):
    """Derive display data only from public title, known retail labels and vendor."""
    if isinstance(tags,str):tags=tags.split(',')
    tags={str(v).strip().casefold() for v in tags or ()}
    player,team,nation = _people(title)
    line = title.partition('|')[0]
    folded = normalize(line)
    maker = _BRAND.search(line)
    brand = maker[1] if maker and normalize(maker[1]) not in ('prizm','score','select','merlin') else vendor
    if maker and maker[1].lower()=='donruss' and normalize(vendor)=='panini':brand=vendor
    brand=next((b for b in ('Topps','Panini','DAKA','Herock','Futera','Upper Deck','Leaf') if normalize(brand)==normalize(b)),brand)
    series = _SET.search(line)
    season = _SEASON.search(line)
    year = (season[1]+('/'+season[2][-2:] if season[2] else '')) if season else ''
    # A season such as 2025/26 is never a serial. Keep unrevealed numbers blank.
    serial = ''
    run = 0
    for m in _PRINT.finditer(line):
        numerator, denominator=m.groups()
        if numerator and int(numerator)>int(denominator):continue
        if numerator and len(numerator)==4 and numerator.startswith(('19','20')) and int(denominator) in (int(numerator),int(numerator)+1):continue
        if not int(denominator):continue
        serial=(numerator or '')+'/'+denominator
        run=int(denominator)
    if not run and re.search(r'\b(?:one of one|1 of 1)\b',folded):serial,run='1/1',1
    code=next(((m[1] or m[2]).upper() for m in _CODE.finditer(line)
               if (m[1] or m[2]).upper() not in ('MATCH-WORN','ON-CARD','GAME-USED','TIE-DYE','U-21','U-23','RC-AUTO')), '')
    slab = _GRADE.search(title)
    grade = slab[1].upper()+' '+slab[2].replace(',','.') if slab else ''
    if not grade:
        agency=re.search(r'\b(PSA|BGS|SGC|CGC|CSG|HGA|BVG)\b',title,re.I)
        if agency:grade=agency[1].upper()
        elif 'graded-cards' in tags or re.search(r'\b(?:graded|slab|da cham diem)\b',normalize(title)):grade='Graded'
        else:grade='Raw'
    hits={label for label,pattern in _TYPE_RULES if re.search(r'\b(?:'+pattern+r')\b',folded)}
    hits.update(value for key,value in _TYPE_KEYS.items() if key in tags)
    if 'patch-relic' in tags and 'Patch' not in hits:hits.add('Relic')
    if run:hits.add('Numbered')
    if grade!='Raw':hits.add('Graded')
    return dict(player=player,team=team,nation=nation,brand=brand or '',season=year,
                set=series[1] if series else '',number=code,serial=serial,run=run,grade=grade,
                types=[key for key,_ in _TYPE_RULES if key in hits]+(['Graded'] if 'Graded' in hits else []))


def _expand(text, group):
    plain=' '+normalize(text)+' '
    extra=[]
    for key in group:
        words=_ALIASES[key]
        if any(' '+v+' ' in plain for v in words if len(v)>=3 and v!='real'):
            extra.extend(words)
    return ' '.join(extra)


def search_text(item):
    title=item.get('title','')
    values=[title,*(item.get(key,'') for key in ('player','team','nation','brand','set','season','serial','number','grade')),
            *item.get('types',[]),*(v.get('label','') for v in item.get('variants',[]))]
    for key in ('team','nation','player'):
        values.extend(_ALIASES.get(normalize(item.get(key)),()))
    values.extend((_expand(title,_PLAYERS), _expand(title,_CLUBS)))
    if 'Auto' in item.get('types',[]):values.append('chữ ký autograph')
    if set(item.get('types',[])) & {'Relic','Patch'}:values.append('mảnh áo')
    if 'RC' in item.get('types',[]):values.append('tân binh rookie')
    if item.get('order'):values.append('pre order')
    return ' '.join(dict.fromkeys(normalize(' '.join(str(x) for x in values if x)).split()))


def _tokens(text, query):
    # Whole short tokens prevent club acronyms, set codes and run numbers
    # from matching arbitrary characters inside player names and years.
    words=set(text.split())
    return all(w in words or (len(w)>=3 and not w.isdigit() and any(v.startswith(w) for v in words))
               for w in normalize(query).split())


def matches(item,filters):
    """Same predicate for live discovery and a customer's saved search."""
    for key,raw in filters.items():
        value=str(raw or '').strip()
        if not value:continue
        if key=='q':
            qrun=re.fullmatch(r'/([0-9]{1,6})',value)
            if qrun:
                if int(qrun[1])!=item.get('run'):return False
            elif not _tokens(item.get('search') or search_text(item),value):return False
        elif key in ('player','team','nation','brand','set','season','grade'):
            field=normalize(item.get(key))
            if not field:return False
            aliases=_ALIASES.get(field,()) if key in ('player','team','nation') else ()
            if key=='grade' and value.lower()=='graded':
                if field=='raw':return False
            elif key=='season' and field!=normalize(value):return False
            elif not _tokens(' '.join([field,*aliases]),value):return False
        elif key=='type':
            labels={normalize(x) for x in item.get('types',())}
            if not all(normalize(t) in labels for t in value.split(',')):return False
        elif key=='run':
            target=re.fullmatch(r'(<=|≥|>=|≤|<|>)?\s*/?([0-9]{1,6})',value)
            run=item.get('run',0)
            if not target or not run:return False
            op,x=target[1],int(target[2])
            if not {None:run==x,'<=':run<=x,'≤':run<=x,'>=':run>=x,'≥':run>=x,'<':run<x,'>':run>x}[op]:return False
        elif key=='stock':
            if value=='sold':
                if item.get('available'):return False
            elif value not in ('ready','order','available') or not item.get('available'):return False
            elif value!='available' and (value=='order')!=item.get('order'):return False
        elif key=='offer':
            if (value.lower() in ('1','yes','true','offer','on'))!=bool(item.get('offer')):return False
        elif key=='category' and value!='all':
            if value not in item.get('categories',()):return False
    if any(filters.get(key) for key in ('min','max')):
        try:low,high=int(filters.get('min') or 0),int(filters.get('max') or 10**12)
        except (ValueError,TypeError):return False
        if not any(low<=v['price']<=high and (not item.get('available') or v.get('available'))
                   for v in item.get('variants') or [item]):return False
    return True


def _categories(title,kind,tags,brand,flags,sale):
    text=normalize(title)
    categories={kind}
    if kind=='pack':categories.add('box')
    if kind in ('pack','box'):categories.add('box-pack')
    if kind=='single':
        categories.update({'single-cards','trading-cards'})
        categories.update(key for key,label in _TYPE_KEYS.items() if label in flags)
        if set(flags)&{'Patch','Relic'}:categories.add('patch-relic')
        if set(flags)&{'Base','Insert'}:categories.add('base-insert')
    if sale:categories.add('sale')
    for alias,pattern in (
        ('slabay',r'slabay'), ('bowys',r'bowys'),
        ('sleeves',r'sleeves?|tui boc the|tui dung the'), ('toploaders',r'top ?loaders?'),
        ('magnetic-holders',r'magnetic|one touch|gach nam cham'),
        ('slab-accessories',r'slab accessories|phu kien slab|slab sleeves?|tui boc slab|slab holder'),
        ('storage-display',r'chan de|trung bay|luu tru|storage|display|binder|stand'),
    ):
        if alias in tags or (kind!='single' and re.search(r'\b(?:'+pattern+r')\b',text)):
            categories.add(alias)
    if (categories & {'slabay','bowys'} or tags & {'scm-exclusive','scm-original-products'} or
            kind!='single' and (normalize(brand)=='scm' or re.search(r'\bscm\b',text))):
        categories.update({'scm-exclusive','scm-original-products'})
    return sorted(categories)


def matches_auction(lot,filters):
    """Only for public active lots from scm_featured.read_lots.

    Public standing price is visible. Retail stock, instant purchase offers,
    publication timestamps and compare-at prices are not auction attributes.
    """
    kind=lot.get('category')
    title=lot.get('title')
    price=vnd(lot.get('price'))
    if not title or price<0 or kind not in ('single','supplies','box','pack'):return False
    if filters.get('stock') in ('order','ready','sold'):return False
    if kind=='supplies':kind='accessories'
    meta=attributes(title)
    if kind!='single':
        meta.update(player='',team='',nation='',serial='',run=0,grade='',number='',types=[])
    categories=_categories(title,kind,set(),meta['brand'],meta['types'],False)
    item=dict(title=title,price=price,available=True,offer=False,order=False,
              categories=categories+['auction'],**meta)
    item['search']=search_text(item)+' '+normalize(lot.get('shareCode'))
    return matches(item,filters)


def _kind(product):
    text=normalize(product['name']+' '+(product.get('product_type') or ''))
    if re.search(r'\b(?:accessories|phu kien|supplies|tui boc|tui dung|hop dung|luu tru|top ?loaders?|'
                 r'chan de|trung bay|storage|binder|one touch|sleeves?|magnetic|holder|display)\b',text):
        return 'accessories'
    if re.search(r'\b(?:box(?:es)?|hop|slabay|blaster|booster box)\b',text):return 'box'
    if re.search(r'\b(?:packs?|goi|booster)\b',text):return 'pack'
    return 'other'


def _safe(obj):
    from scm_offers import _SPECIAL
    from scm_retail_filter import _private
    # Sapo's product projection normally supplies only published_on. The caller
    # also requires a past publication time and filters to published products.
    if obj.get('published') is False or any(obj.get(k) for k in (
            'hidden','is_hidden','is_service','is_gift_card','gift_card','is_gift','test','deleted_on','archived_on')):
        return False
    for k in ('name','title','sku','alias','handle','product_type','tags','option1','option2','option3','vendor'):
        raw=obj.get(k)
        if not raw:continue
        if _private(raw):return False
        if k=='sku' and any(x in raw.casefold() for x in (
                'scm-win-','scma-win-','scm-offer-','scm-auction-','scm-deposit','scm-topup','scm-hold')):
            return False
        if k in ('name','product_type','alias') and any(x in raw.casefold() for x in (
                'đấu giá','thanh toán phiên','dịch vụ giao hàng','scm-win-','scm-offer-')):
            return False
        text=normalize(raw)
        if _SPECIAL.search(text) or re.search(
                r'\b(?:test|testing|internal|private|hidden|dung thu|thu nghiem|noi bo|auction|'
                r'thanh toan|keep stack|phi giao|phi ship|phi van chuyen|don rieng|offer rieng|'
                r'scmo[a-f0-9]{24}|scma? (?:coupon|voucher|qr|cashout|payment|checkout))\b',text):
            return False
        if k not in ('tags','sku') and re.search(r'@|https?://|[<>\x00-\x1f]',raw,re.I):
            return False
    return True


def _photos(product,pid):
    from scm_shipping_orders import _photo
    images=product.get('images') or []
    if not isinstance(images,list):images=[]
    images=sorted((x for x in images if isinstance(x,dict)),
                  key=lambda x:x['position'] if type(x.get('position')) is int else 999)
    result=[]
    for obj in (product.get('image'),*images):
        url=_photo(obj,pid)
        if url and all(url.partition('?')[0]!=x.partition('?')[0] for x in result):result.append(url)
        if len(result)==2:break
    return (result+['',''])[:2]


def _project(tx,db,product,singles,now):
    from scm_offers import _partner, _retail_product, _retail_variant, _url
    pid=canonical_id(product.get('id'))
    if (not _retail_product(product,pid) or pid in ('100249666','101907332')
            or not _safe(product) or not _url(product)
            or not 1<=len(product['variants'])<=100
            or tx.one('SELECT 1 FROM scma_retail_hidden WHERE pid=?',pid)):return
    published=instant(product.get('published_on'))
    if not 0<published<=now:return
    owner=_partner(tx,pid)
    if not owner and product['alias'].lower().startswith(('scm-supplies-','scm-single-')):return
    variants,skus=[],{}
    for v in product['variants']:
        if not _retail_variant(tx,pid,v,owner) or not _safe(v):return
        vid=canonical_id(v['id'])
        if vid in ('244307329','246378251') or vid in skus:return
        price,compare=vnd(v.get('price')),vnd(v.get('compare_at_price'))
        if not 0<price<=10**10:return
        quantity=v.get('inventory_quantity')
        available=(type(quantity) is int and quantity>0)
        if v.get('inventory_management') is None and 'inventory_management' in v and 'inventory_quantity' not in v:
            available=v.get('available') is True
        if product.get('available') is False or v.get('available') is False:available=False
        label=v.get('title') or ' / '.join(v[k] for k in ('option1','option2','option3') if v.get(k))
        if normalize(label) in ('default title','mac dinh','default'):label=''
        variants.append(dict(id=vid,label=label[:120],price=price,compare=compare if compare>price else 0,
                             available=available))
        skus[vid]=str(v.get('sku') or '').strip()
    available=[v for v in variants if v['available']]
    chosen=min(available or variants,key=lambda v:v['price'])
    single=pid in singles or policy.is_single(product)
    title=' '.join(product['name'].split())[:220]
    tags={x.strip().casefold() for x in (product.get('tags') or '').split(',')}
    vendor=(product.get('vendor') or '').strip()[:80]
    # Suppliers are private. Restrict display brand to public hobby brands.
    if normalize(vendor) not in ('topps','panini','daka','herock','futera','upper deck','leaf','bowman',
                                'merlin','donruss','scm','ultra pro','ultrapro','pokemon','konami','bandai',
                                'wizards of the coast','beckett','fanatics','wild card','sage','score'):
        vendor=''
    meta=attributes(title,tags,vendor)
    if not single:
        meta.update(player='',team='',nation='',serial='',run=0,grade='',number='',types=[])
    coded=[bool(re.fullmatch(r'SCM-(?:M4|R7)-[0-9]+',code,re.I)) for code in skus.values()]
    lead=all(coded)
    preorder=bool(any(coded) or tags & {'pre-order','preorder','pre order','order','dat truoc','đặt trước'}
                  or re.search(r'\b(?:pre ?order|dat truoc|order)\b',normalize(title)))
    # UI hint only. Never publish inventory counts or bypass Sapo cart checks.
    quick=bool(single and len(variants)==1 and available and chosen['price']>1)
    kind='single' if single else _kind(product)
    categories=_categories(title,kind,tags,meta['brand'],meta['types'],any(v['compare'] for v in available))
    image,back=_photos(product,pid)
    created=int(instant(product.get('created_on')))
    if not 0<created<=now:created=int(published)
    if now-created<=30*86400:categories.append('new-arrivals')
    if preorder:categories.append('pre-order')
    item=dict(id=pid,title=title,url=_url(product),image=image,back=back,variants=variants,
              price=chosen['price'],compare=chosen['compare'],available=bool(available),kind=kind,
              created=created,single=single,order=preorder,quick=quick,lead=lead,
              categories=categories,offer=bool(available and policy.accepting(tx,db,pid,single)),**meta)
    item['search']=search_text(item)
    return item,skus


@contextmanager
def _reader(path):
    from scm_ledger import Tx
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=1)) as conn:
        conn.row_factory=sqlite3.Row
        yield Tx(conn,False)


def refresh(engine):
    """Cron/worker only. Do not hold ledger locks while paginating remote records."""
    global _snapshot
    from scm_partner_catalog import _collections,_pages
    api,db=engine.provider,engine.db
    require(db and db.desk and api,'offline',503)
    with api.client() as client:
        group=canonical_id(_collections(api,client)['single-cards']['id'])
        require(group,'review')
        singles=set()
        for link in _pages(api,client,'collects',collection_id=int(group)):
            pid=canonical_id(link.get('product_id'))
            require(pid and canonical_id(link.get('collection_id'))==group,'review')
            singles.add(pid)
        items,sku_map=[],{}
        with _reader(db.path) as tx:
            for product in _pages(api,client,'products',published_status='published',fields=_FIELDS):
                try:
                    row=_project(tx,db,product,singles,db.now())
                except (ValueError,TypeError,AttributeError,KeyError,IndexError):
                    continue # malformed variants, publisher data or partner mapping: fail closed
                if row:
                    item,skus=row
                    items.append(item)
                    if item['single']:sku_map[item['id']]=skus
    require(items,'review')
    items.sort(key=lambda x:(x['created'],int(x['id'])),reverse=True)
    _snapshot=(time.monotonic(),db,items,sku_map)
    return items


def _visible(snapshot):
    if not snapshot or time.monotonic()-snapshot[0]>900:return []
    _,db,items,_=snapshot
    # A partner taking a listing down must not wait for another Sapo sweep.
    # Check explicit suppressions and shop/seller switches against the live
    # read-only ledger, without touching public or administrative order APIs.
    try:
        with _reader(db.path) as tx:
            hidden={r['pid'] for r in tx.rows("""SELECT pid FROM scma_retail_hidden
                UNION SELECT p.pid FROM scma_partner_product p LEFT JOIN scma_partner a ON p.cid=a.cid
                WHERE p.stage<>'published' OR a.active IS NOT 1""")}
            prefs=tx.rows("""SELECT scope,reference,enabled FROM scma_buy_preference
                WHERE rev IN (SELECT max(rev) FROM scma_buy_preference GROUP BY scope,reference)""")
            blocked={(r['scope'],r['reference']) for r in prefs if not r['enabled']}
            owners={r['pid']:r['cid'] for r in tx.rows("SELECT pid,cid FROM scma_partner_product WHERE stage='published'")}
    except (sqlite3.Error,OSError):return []
    visible=[]
    for item in items:
        pid=item['id']
        if pid in hidden:continue
        offer=(item['available'] and (pid in owners or policy.shop_product(db,pid,item['single']))
               and ('shop','all') not in blocked and ('product',pid) not in blocked
               and ('seller',owners.get(pid)) not in blocked)
        visible.append(dict(item,offer=offer))
    return visible


def catalog():
    return _visible(_snapshot)


def single_skus():
    """For server-side receipt integrity checks only. Not part of any client response."""
    snapshot=_snapshot
    return {p['id']:dict(snapshot[3][p['id']]) for p in _visible(snapshot) if p['single']}
