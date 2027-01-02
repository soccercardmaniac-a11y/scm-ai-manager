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
        require(pair and not waiting and pair.get('front_only') is True and 'back' not in pair
                and pair['identity']==_identity(reg.cards[code]) and pair['version']==old
                and pair['front']==digest and code not in reg.pending and code not in reg.hidden,'changed')
        rows[code]=row
    return rows

def run(photos):
    import shutil
    from cryptography.hazmat.primitives import serialization as fmt
    from cryptography.hazmat.primitives.asymmetric import rsa
    with photos.registry.lock,photos.db.tx() as tx:
        rows=inspect(photos,tx)
    for code,row in rows.items():
        photos._bytes(_decode(row)[1],'front')
    require(shutil.disk_usage(photos.root).free>max(150*1024**2,Path(photos.db.path).stat().st_size*3+72*1024**2),'disk')
    path=photos.root/TRANSFER
    require(not path.is_symlink(),'disk')
    if not path.exists():
        private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        with os.fdopen(os.open(path,os.O_EXCL|os.O_WRONLY|os.O_CREAT,0o600),'wb') as dst:
            dst.write(private.private_bytes(fmt.Encoding.PEM,fmt.PrivateFormat.PKCS8,fmt.NoEncryption()))
    key=fmt.load_pem_private_key(path.read_bytes(),password=None)
    public=key.public_key().public_bytes(fmt.Encoding.DER,fmt.PublicFormat.SubjectPublicKeyInfo)
    print('FRAME35 valid',len(rows),'delivery-public',base64.b64encode(public).decode(),flush=True)
