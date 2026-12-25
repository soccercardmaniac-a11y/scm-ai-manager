"""Time-limited one-shot, owner-confirmed listing sheet. Never run on startup."""
import base64
import hashlib
import json
from pathlib import Path
import secrets

import scm_categories
import scm_nonpayment as policy
from scm_identity import require

START=1798171200
FIRST=1798214400
BOX=[
    '1 Box DAKA FC Barcelona Final Whistle 2025–26',
    '1 Box SCM SLABAY 2025/26 – Bóng đá',
    '1 Box SCM SLABAY 2025/26 – Bóng rổ',
    '1 Box DAKA Top Audience Juventus 2025/26',
    '1 Box DAKA Top Audience Croatia 2025/26',
    '1 Box DAKA Top Audience AC Milan 2026',
    '1 Box DAKA Top Audience Hà Lan 2026',
    '1 Box Panini Barcelona Eleven 2024/25 – Refractor',
]
SLAB=[
    'Nicolò Fagioli – 2022/23 Topps Chrome UCL Refractor RC #53 | SCM 10',
    'Levi Colwill – 2024/25 Topps UCC Raindrop #145 | SCM 9',
    'Luis Díaz – 2025/26 Topps Match Attax UCL Invinciballer #INV1 | SCM 9',
    'Marco Da Graca – 2022/23 Topps Chrome UCL Future Stars Refractor #101 | SCM 10',
    'Jérémy Doku – 2023/24 Topps Merlin Chrome UCL Refractor #77 | SCM 9',
    'Joshua Kimmich – 2025/26 Topps Match Attax Extra UCL Kings of Europe #239 | SCM 9',
    'Bukayo Saka – 2025/26 Topps Match Attax Extra UCL Pitch Perfection #217 | SCM 10',
    'Gabriel Jesus – 2022/23 Topps Finest UCL Refractor #109 | SCM 8.5',
    'Justin Oboavwoduo – 2024/25 Topps UCC Raindrop RC #144 | SCM 9.5',
    'Nicolas Jackson – 2024/25 Topps Chrome UCL Wave #41 | SCM 9.5',
    'Manuel Locatelli – 2023/24 Panini Donruss Optic Argyle #141 | SCM 9',
    'Warren Zaïre-Emery – 2024/25 Topps Chrome UCL Spackle #197 | SCM 9.5',
    'Trevoh Chalobah – 2021/22 Topps Chrome UCL Night Vision RC #59 | SCM 10',
    'Harry Kane – 2023/24 Topps Merlin Chrome UCL Refractor #44 | SCM 9.5',
    'Marquinhos – 2024/25 Topps UCC Ultimate Stage #USC-42 | SCM 9.5',
    'Oscar Bobb – 2024/25 Panini Prizm Premier League Mojo #2 | SCM 9',
    'Jamal Musiala – 2025/26 Topps Match Attax Extra UCL Pitch Perfection #222 | SCM 10',
    'Kang-in Lee – 2023/24 Topps Crystal UCL #62 | SCM 8.5',
    'Édouard Mendy – 2021/22 Topps Chrome UCL Night Vision #164 | SCM 9.5',
    'Aleksandar Pavlović – 2024/25 Topps Chrome UCL Wonderkids #WK-7 | SCM 9.5',
    'Warren Zaïre-Emery – 2024/25 Topps Chrome UCL Refractor #197 | SCM 9.5',
    'Christian Pulisic – 2022/23 Topps Chrome UCL #59-7 | SCM 9.5',
    'Alphonso Davies – 2023/24 Topps UCC #4 | SCM 8.5',
    'Senny Mayulu – 2024/25 Topps Chrome UCL Wonderkids RC #WK-15 | SCM 9.5',
    'Abou Diaby – 2025/26 Topps Chrome Premier League The Streets Won’t Forget #SWF-15 | SCM 9.5',
]
NEW='1 Box DAKA FC Barcelona Top Audience 2026/27'
IMAGE='5fe497716c9c646098fc04051ff825711bcc4c670a179e8014be5b982f017ee7'
DESCRIPTION="""Bộ thẻ chính thức của FC Barcelona mùa 2026/27 thuộc dòng Top Audience của DAKA. Một box gồm 6 pack, mỗi pack 4 thẻ, tổng cộng 24 thẻ.

Điểm nhấn của bộ sưu tập là các mẫu thẻ đánh số, thẻ chữ ký và thẻ kỷ vật của các thế hệ cầu thủ Barça. Lionel Messi và Lamine Yamal có mặt trong danh sách thẻ chữ ký của bộ này. Cầu thủ và mẫu thẻ trong từng hộp là ngẫu nhiên.

Phiên này dành cho 1 box. Ảnh minh họa cách trưng bày hộp. Hàng dự kiến về kho từ 28 đến 31/12. SCM sẽ gửi hàng hoặc lưu Keep Stack sau khi nhận hàng."""
SPECS=dict(boxes=1,packs=6,cards=4,notes='Mỗi box có 3 thẻ đánh số (Numbered). Tỷ lệ thẻ chữ ký hoặc mảnh áo (Auto/Patch) trung bình là 1 trên 20 box. Không bảo đảm có Auto/Patch trong từng box.')

def available(tx,t):
    return START<=t<FIRST and not tx.one("SELECT 1 FROM scma_staff_log WHERE action='publishDec25'")


def plan(engine,tx,t,cid):
    import scm_desk as desk
    require(available(tx,t) and engine.db.bid_mode and desk.ready(engine) and engine.provider,'offline')
    require(not tx.one("SELECT 1 FROM scma_sale WHERE stop BETWEEN ? AND ? AND status='open'",FIRST,FIRST+33*60),'changed')
    src=tx.rows("""SELECT i.id,i.title,i.rev,i.description,i.photos,i.step,h.id AS link,
          s.leader,s.deadline,s.status,s.stop,s.price,p.specs,c.category,a.cid AS seller
          FROM scma_item i JOIN scma_sale s ON i.id=s.lot JOIN scma_share h ON i.id=h.lot
          LEFT JOIN scma_specs p ON p.lot=i.id LEFT JOIN scma_category c ON c.lot=i.id
          LEFT JOIN scma_partner_lot a ON a.lot=i.id
          WHERE h.id BETWEEN 6 AND 52 AND i.phase='listed'""")
    boxes=[r for r in src if r['link']<=13 and r['status']=='paid' and r['title'] in BOX]
    cards=[r for r in src if r['link']>=14 and r['status']=='expired' and r['title'] in SLAB
           and FIRST-86400<=r['stop']<FIRST-86400+3600]
    require(len(boxes)==8 and {r['title'] for r in boxes}==set(BOX),'sheet_box')
    require(len(cards)==25 and {r['title'] for r in cards}==set(SLAB)
            and len({r['leader'] for r in cards})==1 and cards[0]['leader'],'sheet_slab')
    require(not policy.blocked(tx,cards[0]['leader']),'changed')
    require(not any(r['seller'] for r in cards+boxes),'changed')
    titles=[NEW]+BOX+SLAB
    for row in tx.rows("""SELECT i.title FROM scma_item i LEFT JOIN scma_sale s ON s.lot=i.id
                        WHERE i.phase IN ('draft','preview') OR s.status='open'"""):
        require(row['title'] not in titles,'duplicate')
    inputs={r['title']:r for r in cards+boxes}
    for item in inputs.values():
        photos=json.loads(item['photos'])
        require(photos and len(photos)<=4,'photo_required')
        for key in photos:
            path=desk.folder(engine.db)/(key+'.jpg')
            require(len(key)==64 and path.is_file() and not path.is_symlink(),'photo_required')
        if item['title'] in BOX:
            require(item['category'] in (None,'box'),'sheet_box')
            continue
        lot=item['id']
        require(item['category'] in (None,'single') and
                not tx.one('SELECT 1 FROM scma_relist WHERE source=? OR child=?',lot,lot),'changed')
        args=dict(id=lot,confirm='relist',customer=item['leader'],price=item['price'],deadline=item['deadline'],
                  rev=item['rev'],checkedPayment=True,banApplies=policy._eligible(tx,lot,item['leader']))
        row=policy._target(tx,args,t,'relist')
        item.update(command=args,evidence=row['evidence'])
    rows=[dict(title=name,stop=FIRST+60*n,kind='box' if n<9 else 'single') for n,name in enumerate(titles)]
    token=hashlib.sha256(json.dumps([cid,inputs,rows,DESCRIPTION,SPECS,IMAGE],sort_keys=True).encode()).hexdigest()
    return dict(token=token,rows=rows),inputs


def preview(engine,cid):
    with engine.db.tx() as tx:
        return plan(engine,tx,engine.db.now(),cid)[0]


def new_box(db,tx,t,stop):
    import scm_desk as desk
    photo=Path(__file__).with_name('dec25-barca.jpg').read_bytes()
    require(hashlib.sha256(photo).hexdigest()==IMAGE,'photo')
    return desk.save(db,tx,dict(title=NEW,category='box',opening=0,stop=stop,specs=SPECS,
                 description=DESCRIPTION,photos=[base64.b64encode(photo).decode()]),t)


def copy_box(tx,src,stop,t):
    import scm_desk as desk
    lot='SCM-'+secrets.token_hex(6).upper()
    tx.do("""INSERT INTO scma_item(id,title,description,photos,start,stop,opening,step,phase,rev,updated)
             VALUES(?,?,?,?,NULL,?,0,?,'draft',1,?)""",lot,src['title'],src['description'],
             src['photos'],stop,desk.scm_auctions.increment(0),t)
    scm_categories.store(tx,lot,'box')
    if src['specs']:desk.set_specs(tx,lot,json.loads(src['specs']))
    return lot


def publish(engine,cid,data,previous,digest):
    import scm_desk as desk
    require(data.get('confirm')=='publishDec25' and data.get('checkedPayment') is True
            and data.get('noBan') is True and type(data.get('token')) is str,'confirm')
    db=engine.db
    with db.tx() as tx:
        replay=previous(tx)
        if replay:return replay
        sheet,src=plan(engine,tx,db.now(),cid)
        require(sheet['token']==data['token'],'changed')
    # Use the existing relist checks. No external I/O during the publication
    # transaction. Every slab is revalidated against the exact reviewed set.
    checked={}
    for title in SLAB:
        checked[title]=policy.preflight(engine,src[title]['command'],'relist',previous)
        require(checked[title]==src[title]['id'],'changed')
    with db.tx() as tx:
        replay=previous(tx)
        if replay:return replay
        t=db.now()
        db.advance(tx,t)
        sheet,src=plan(engine,tx,t,cid)
        require(sheet['token']==data['token'],'changed')
        launched=[]
        for n,row in enumerate(sheet['rows']):
            title,stop=row['title'],row['stop']
            if title==NEW:
                lot=new_box(db,tx,t,stop)
            elif title in BOX:
                lot=copy_box(tx,src[title],stop,t)
            else:
                lot=policy.apply(tx,src[title]['command'],t,'relist',checked[title],cid)
                scm_categories.store(tx,lot,'single')
                require(tx.do("""UPDATE scma_item SET stop=?,opening=0,step=? WHERE id=?
                           AND rev=1 AND phase='draft'""",stop,desk.scm_auctions.increment(0),lot).rowcount==1,'changed')
            args=dict(id=lot,rev=1,confirm='publishNow')
            desk.write(engine,tx,args,t,'publishNow',lot,cid)
            key=data['key'] if n==0 else data['key']+'/'+str(n)
            tx.do('INSERT INTO scma_staff_log VALUES(?,?,?,?,?,?)',key,cid,digest,t,'publishDec25',lot)
            launched.append(lot)
        require(len(set(launched))==34 and not policy.blocked(tx,src[SLAB[0]]['leader']),'changed')
        return dict(saved=True,id=launched[0])
