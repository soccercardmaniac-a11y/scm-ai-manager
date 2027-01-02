"""Bounded one-time delivery of owner-requested grading photos. No HTTP changes."""
import base64
import hashlib
import json
import os
from pathlib import Path
from scm_identity import require
from scm_grading_photos import _identity, _digest, _decode

TRANSFER='.scm-frame35-delivery.pem'
BASE={"SCGR1324":["114b26321f2e5bc712d168ce2f08335d","22afc71a75386ac742915fea66be24a28c41fdab14d0eabe9a941cd424ef088b"],"SCGR1323":["a683a99be78034f1ae7a460694543ef1","1e164ff5153278e6b1a2eba20411aae46882a81baf30a37cbf5090994d437e5e"],"SCGR1322":["73444f2e6a470a058e7b940cb10237d2","d04ff7f957753dd4cbb8f810022ac3632ab0d966925fde039d3c3f762f597f0c"],"SCGR1321":["367e8e693e38194e787d4adcc4de9b2f","7f4a27baa996064273d9d8eb1789650f2af8d3f1fd4dea37a7e630e82ebdb432"],"SCGR1320":["d3778e098322d6e0fcfbcde10327bdfa","2f59e6e3ce0ca283cd8e904b4088b805be0be53e4d061249179b8b01e8899fab"],"SCGR1319":["50947a7de09b30e34a86b26f903d334f","31170b34ca0633ee2a8e757420d73247043576d98e8c28cecded8174c2101d53"],"SCGR1318":["bb3dc193e9d129115a7550feb0a58aac","f6732c2e02d598351c61fcbfe1f5ca3e839791a268523e0b3494fa2f12233829"],"SCGR1317":["c8af458fb5cc17b216f5c909ff644457","689f39778a425936c772cf601aaeb348191f47df46ef5a4b97d6cc8e6824c19b"],"SCGR1316":["66d99d8435fc23283c0950ea37aeb15e","e3637abf44e3c66049d2511d3f4d666469abe374d04e36a74a0655a2e8298939"],"SCGR1315":["804d7ea4044aa455035422ae5bd3a34c","e2f7853504a52bb4ee67764a29aca7c4303e6faed531b6d6742fd66b7226dd80"],"SCGR1314":["d6d4d5109ccd77c1ea98239fcfeadd81","7039dd1862934e388d89f4d5395064ce04da28b3f1c70e83f4964cfa7116d4a0"],"SCGR1313":["dced8501cdb278379ccb22ec53426449","b8a13db2709ea7613edb8966b44f4a179efda2fd812b6f60d76fd1e5b5c8347d"],"SCGR1312":["ad14d1d96c439eaeddeed11e37bae901","4823b1c89ae84d9482b95eec509d97b70ea69bd2e26ee53b8281f05a99016736"],"SCGR1311":["0e23b0ffac909ae5811579ecbdaf3b7a","50d093f0830c3811a19c8aa64cc6cb05a7af718f6b05de90a85acc1693891127"],"SCGR1310":["57432af58a0b6e4f6715dd903d30bff0","e66d3e9055ed3e6c02f9cb0f45096a8e4ed689bafc7aae5e4bea23cfb019004e"],"SCGR1309":["457ddc437abcf36a3356645e92a09a14","4cf5a69a3ee6d58137300768c2fb26074e0f38e382934024a99ad76e7f3c10e1"],"SCGR1308":["69a3804d97ed61fcee73e68beb7f7cda","542804441da2bcc4cbc792de1924d1139c59e75d515708eb69fe223b28769921"],"SCGR1307":["dddef2f3253aa85e3b77fa1865dc1e08","141ab11f882fc6b3d3ed7eabfec5e345dc27bdc6eb11eef34dc87693f1c3dd96"],"SCGR1306":["14e299f7c06e7614f4d21ed9a60d815d","81984cd9a74681ca9a815ce8de7ce7ec869c82dda4c6e8b66f7993b2d21344a7"],"SCGR1305":["5199f7053301692c4d1ec8198da7051e","343559b1b31879e47fec112deeb32528a2a5e2572cf6d2e046c2657fe6bfa2de"],"SCGR1304":["fafeea2473b0819fca7de16b732eaa1d","74dbb866df14fb34c3d21c2f4f5e0a8972cc618f5a934470fa2d019bab25e4e2"],"SCGR1303":["0eb1197099ddc348b3979e7861bd1bef","5da62f35b31bbfad003359dfae011d064b93e633a69fcb2ea173fa11476f7e4e"],"SCGR1302":["d8522655ab698ce366b4bafa311fcb23","78dae95cdfef7147d950d74bcdf371bfcc9f18107e78b07c60c83cc4b90c2deb"],"SCGR1301":["f4b89687fd1f38d757a060d1539f8c79","890fa069c206336762c9e9ec5f9364d11a8469b6f7e1af72227e50bc91b05b9b"],"SCGR1300":["b1ebbd1b09f71fafa94945d6983709df","f606c5296b0dd397483418fb95b6d4637131ec75f02f30bb8bddb0eca113973c"],"SCGR1299":["df13183ea2a9de1ba232c48c005b6dd3","8bd961c257ea0a78e9d9a2c3179f354937d42482cd2cb4cf77be812362d0f93f"],"SCGR1298":["07d039e55cb59431e97fe5f098c1a706","86bbd976a1e506c0b63b43908c3acd0e3b2fb827ac30010334a29dad41a1d88c"],"SCGR1297":["fb294641caf04895fac39287f5c716aa","8c0484f1e64ae754d0b714cec961a6fe5beaed679c5f91d8cd58ffa31155c5f6"],"SCGR1296":["69287ac3a42cf68f7b59dba1bfb7ff92","ed1a8fdc0bd5e65d0cbf1fe682f0a9c84511a3c5a674c95f5c02586d06040d31"],"SCGR1295":["2f9c1f5020e42707561e50a738a8b587","0aac4d8a1fe58e1cd52b2e07ea71155722e76c5a489e146fa03466f9f533f3d7"],"SCGR1294":["d5a7d03bce1226919ba5ed1c524c7dfa","6c9fe3dbc0f9d1b38ce15df144ee020ad040bc270fceaa538c7804214310327b"],"SCGR1293":["eeebe6d5f5abcfa4cc109213eae2b676","1dde2800f8a48eaf90f7d6cae14c7cbba5de40b7e198033603d41a8a221f63a8"],"SCGR1292":["433e99ba766dcd928f1321b8189e99e9","71bf35869cf001287a363f5960876d77a9ebfb2d4c2a873fbab6e8f18a97b527"],"SCGR1291":["8682d24baebe13108a7775ba736d3a6e","cb8840087fa98cb4a84318c402839c3e455efa7b5c8763c64ac776eaca507552"],"SCGR1290":["927e20f87f0d1d9a2f8e120bb80ba142","01e6e5a83026ff7a75d5b9b90b14fc351209bba35257f0fe3007fe4c63f7ee8d"]}
CODES={'SCGR'+str(i) for i in range(1290,1325)}
SCOPE=CODES|{'SCGR'+str(i) for i in range(1284,1289)}

def inspect(photos,tx):
    reg=photos.registry
    require(set(BASE)==CODES and set(reg.recent_ids)==SCOPE,'scope')
    require(tx.one('SELECT version FROM scmg_register ORDER BY seq DESC LIMIT 1')['version']==reg.version
            and tx.one('SELECT revision FROM scmg_sync WHERE id=1')['revision']==reg.revision,'register')
    rows={}
    for code,(old,digest) in BASE.items():
        row=tx.one('SELECT * FROM scmg_photo_pairs WHERE code=?',code)
        waiting,pair=_decode(row)
        require(pair and row['waiting'] is None and pair.get('front_only') is True and 'back' not in pair
                and pair['identity']==_identity(reg.cards[code]) and pair['version']==old
                and pair['front']==digest and code not in reg.pending and code not in reg.hidden,'changed')
        rows[code]=row
    return rows

import secrets
import shutil
import time

MANIFEST={"SCGR1290":[178879,"d4dbd075741c61ee1b95a118133b5bac1f360d194070c6728d6ea6bd25642004"],"SCGR1291":[177218,"d50d61b3036a22cfe9e8fd0cebd1ab9d2b18f76757c884d2374ea698b9b76642"],"SCGR1292":[176304,"62024b58a289e1e950596e51557f11045a79f6d472fe589a7f312aa5ad389957"],"SCGR1293":[176552,"b5a38e8837a89a6b5b25838227e4a2ecd334362f8964a159ca283d475c2e68b9"],"SCGR1294":[178707,"930336009931b63343e2ee80c28347675a5190126c4f586d0bf8072801d70ef6"],"SCGR1295":[176651,"db4e9a2df576e5c3db98408751fc53b240e4b511c29650014ee62c129a5579ab"],"SCGR1296":[177871,"6e1bf2c79c139b8daf7c1a5c3959158c43445938c1066ddf598e69732fb2c49e"],"SCGR1297":[178572,"d654834b0c04ebffadfb62d7841c7d85cca09eac90f8db7dcc7c15578a6f8e81"],"SCGR1298":[176959,"38c7f90576dc015d9561f17951c48f4f9214c8dcd7569dc9a73048cecda89188"],"SCGR1299":[178112,"ed1f2ba8517867edee5f622e43938196efad023228f654898ff9eb8107667829"],"SCGR1300":[177282,"2458667105f34994d0c5c6700af9b4f732880874faa18287d77647a005d860bc"],"SCGR1301":[172300,"670eedfb795fb3bda37e854b0dc3c524f4b40d53253f18afba99922662d7cd6d"],"SCGR1302":[179133,"33774a52eda8bbfcae8255bd264a67792a156ccdfad76728a91128e82e57290e"],"SCGR1303":[178686,"12184d487f8689bcdea17b8f3bf9ad8daef13a8a7c7545a7a89d2f93418b8eca"],"SCGR1304":[177922,"77d208280d8f43f09ff0ff3a2f74d9675d7855212652441543480f325fadc6cd"],"SCGR1305":[172817,"213585e71f0c38a3c6c9f7ac675e2df69ed16689f2f9326a5d9ac725b33e4f16"],"SCGR1306":[175157,"49705d22426f816c5095be3899f2316e8c8f81bb01d3a0e96e6cba8e5fdc2171"],"SCGR1307":[176422,"d9e921926e5c359ce2e43650cea64c306e55eb72777ae78b7e2c98826a7ebe00"],"SCGR1308":[175935,"39e00021bdb8363bc2261bf11eb35ab5a11f1dd82027da1755dc1c15cc231146"],"SCGR1309":[172262,"a2e8634980a0affe1425e5eed42768d6f40260ed78ee839c96a3acaf78ebdf68"],"SCGR1310":[175407,"7a60111dfb1419b4887410db9e36625f6633e88086ac5b0c6edae89b593d3b7e"],"SCGR1311":[179814,"3ae1bcde6d2beeb68a7be80fa0076f3760b9aa158de34d96bf62d3ed65fc124d"],"SCGR1312":[176922,"04c22f9d0648f19e11d93f3096229528217e298919cff680dbf43f08fb839ea3"],"SCGR1313":[177818,"84151f3137e8ecf45dd2aaf5610c5b15da7a6658d1953795f22cc2912d0a83e2"],"SCGR1314":[176455,"eaf050e70cbe20297361b7455762a419453762126288843528ee8da925840f24"],"SCGR1315":[174492,"0c3ff70fec0a568a8d3d25cf4348f3c10bab13b39a4d0b201f4b51e9a8ad0aa0"],"SCGR1316":[173670,"c0ff2a04fad153da77c3c77ae558166a5f0bdcdee60e58bfb295cdbab0db44f6"],"SCGR1317":[177070,"188354b00e2af9997c128e697c6ca05de07880af5c81a456f9844a2813103404"],"SCGR1318":[178258,"fc3d184f0644720e88f04b7c14f1d0efb0cab0db34dcd8f571d8686037a3c1ca"],"SCGR1319":[177639,"186e604eaf5f0430e0f2f327125883fa7c9f6abf8fcdbd0a5c03626646e23ae5"],"SCGR1320":[179111,"66ecf31e7ce1336a353a0b2d8281773035d38bf8b4e0513eca7477eceaa488ed"],"SCGR1321":[179406,"e92c7c79cf9ac1dadd369712d6ad6ad66a02fdb8d66df8a1a4e872ee1f677f07"],"SCGR1322":[172911,"a3771bab347cd5a717213e9dcd02838f68fbecd8aabb396ca3c03e1a6e887edb"],"SCGR1323":[177696,"08ab96a620ce327b5915ab98ffb44d2e298e8ae6669955ab467df4239d2675ff"],"SCGR1324":[172165,"479e7307a7af6f1f54ce32e28628cf01b505cbe9bf4eef5c8d8393f03273fe26"]}

def open_delivery(path):
    from cryptography.hazmat.primitives import serialization, hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.asymmetric import padding
    import scm_grading_photos as media
    require(path.is_file() and not path.is_symlink(),'missing')
    private=serialization.load_pem_private_key(path.read_bytes(),password=None)
    data=b''.join((Path(__file__).parent/'grade-delivery'/('%02d.bin'%i)).read_bytes() for i in range(18))
    key=private.decrypt(data[:256],padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()),
                            algorithm=hashes.SHA256(),label=None))
    body=AESGCM(key).decrypt(data[256:268],data[268:],json.dumps(MANIFEST,separators=(',',':')).encode())
    require(set(MANIFEST)==CODES and len(set(d for size,d in MANIFEST.values()))==35,'manifest')
    result={}
    for code,(size,digest) in MANIFEST.items():
        raw=body[:size]
        body=body[size:]
        require(len(raw)==size and _digest(raw)==digest and
                media._side(base64.b64encode(raw).decode())==raw,'delivery')
        result[code]=raw
    require(not body,'excess')
    return result

def capture(target,raw):
    if not target.exists():
        fd=os.open(target, os.O_CREAT|os.O_WRONLY|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
    require(not target.is_symlink() and target.is_file() and target.read_bytes()==raw,'copy')

def persist(root):
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def verify(photos):
    reg=photos.registry
    count=0
    for code,(_,digest) in MANIFEST.items():
        data=reg.lookup({'code':code})
        if data.get('frontOnly') and data.get('photos') and _digest(photos.read(code,data['photos'],'front'))==digest:
            count+=1
    return count

def run(photos):
    reg=photos.registry
    path=photos.root/TRANSFER
    n=verify(photos)
    if n==35:
        print('FRAME35 already verified',n,flush=True)
        path.unlink(missing_ok=True)
        return
    require(not n,'mixed')
    with reg.lock,photos.db.tx() as tx:
        rows=inspect(photos,tx)
    payload=open_delivery(path)
    require(shutil.disk_usage(photos.root).free>max(150*1024**2,Path(photos.db.path).stat().st_size*3+72*1024**2),'disk')
    backup=photos.root/'.archive-reframe-20270102'
    backup.mkdir(mode=0o700,exist_ok=True)
    require(backup.is_dir() and not backup.is_symlink(),'disk')
    capture(backup/'previous.json',json.dumps(rows,sort_keys=True).encode())
    now=int(time.time())
    new={}
    for code,row in rows.items():
        previous=_decode(row)[1]
        raw=photos._bytes(previous,'front')
        capture(backup/(code+'-front.jpg'),raw)
        pair=dict(previous,version=secrets.token_hex(16),front=MANIFEST[code][1],
                  time=now,reviewed=now,by='SCM GRADE 2/1',reviewer='SCM owner request',source='grading_crop')
        new[code]=pair
        target=photos._path(pair,'front')
        require(not target.exists(),'collision')
        capture(target,payload[code])
        require(photos._bytes(pair,'front')==payload[code] and
                photos._approved(reg.cards[code],json.dumps(pair))==pair,'readback')
    persist(backup)
    persist(photos.root)
    with reg.lock,photos.db.tx() as tx:
        require(inspect(photos,tx)==rows,'changed')
        for code,pair in new.items():
            n=tx.do("""UPDATE scmg_photo_pairs SET revision=?,approved=?
                        WHERE code=? AND revision=? AND waiting IS NULL AND approved=?""",
                        secrets.token_hex(16),json.dumps(pair),code,rows[code]['revision'],rows[code]['approved'])
            require(n.rowcount==1,'conflict')
    n=verify(photos)
    require(n==35,'verify')
    print('FRAME35 published',n,'backed up',len(rows),'verified',n,flush=True)
    path.unlink(missing_ok=True)
