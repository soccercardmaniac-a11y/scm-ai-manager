"""Private operations on the SCM host. No browser routes, credentials or bank transfers."""
import argparse,os,time,sys,json,re
from datetime import datetime,timezone,timedelta
from scm_ledger import Ledger,db_path,Stop,require,enabled,trial
from scm_evidence import Sapo,canonical_id,vnd,HOLD
from scm_hold import SKU,ALIAS
VN=timezone(timedelta(hours=7))
def localtime(value):
    return int(datetime.strptime(value,'%Y-%m-%dT%H:%M').replace(tzinfo=VN).timestamp())

def inspect_item(sapo,product,sku,due,hold=False):
    product=canonical_id(product)
    require(product,'invalid_product')
    with sapo.client() as c:
        obj=sapo.read(c,'products/'+product+'.json')['product']
    require(canonical_id(obj.get('id'))==product and obj.get('published_on'),'not_published')
    vs=obj.get('variants') or []
    require(len(vs)==1 and vs[0].get('sku')==sku and canonical_id(vs[0].get('id')),'variant')
    v=vs[0]
    require(vnd(v.get('price'))==due and (v.get('inventory_management')==None or v.get('inventory_quantity',0)>0),'variant')
    if hold:require(v.get('requires_shipping')==False and obj.get('alias')==ALIAS,'shipping')
    return str(v['id'])

def process(db,sapo,args):
    if args.action=='check':
        return {'balanced':db.validate(),'accepting':db.live}
    db.tick()
    if args.action=='schedule':
        require(db.live,'offline')
        require(inspect_item(sapo,'100742234',SKU,HOLD,True)==db.variant,'hold_setup')
        db.schedule(args.lot,args.title,args.image,localtime(args.start),localtime(args.stop),args.opening,args.step)
        return {'lot':args.lot,'created':True}
    if args.action=='invoice':
        with db.tx() as tx:l=tx.one("SELECT * FROM scma_lot WHERE id=? AND status='won' AND paid=0",args.lot)
        require(l,'invalid_lot')
        sku='SCMA-WIN-'+args.lot.upper()
        vid=inspect_item(sapo,args.product,sku,l['due'])
        with db.tx() as tx:
            require(not tx.one("SELECT code FROM scma_intent WHERE lot=? AND kind='balance'",l['id']),'payment_started')
            require(not tx.one("SELECT id FROM scma_lot WHERE variant=? AND id<>?",vid,l['id']),'already_used')
            require(tx.do('UPDATE scma_lot SET variant=?,sku=? WHERE id=? AND paid=0 AND due=?',vid,sku,l['id'],l['due']).rowcount==1,'changed')
        return {'lot':l['id'],'due':l['due']}
    with db.tx() as tx:
        if args.action=='review':
            return {'pending':tx.rows("SELECT id,cid,at,amount,status FROM scma_withdrawal WHERE status IN ('pending','approved')"),
                    'attention':tx.rows("SELECT lot,cid,oid,amount,code FROM scma_intent WHERE status='review'"),
                    'due':tx.rows("SELECT id,leader,due FROM scma_lot WHERE status='won' AND paid=0")}
        if args.action=='cancel':
            l=tx.one("SELECT * FROM scma_lot WHERE id=? AND status='open'",args.lot)
            require(l and l['bids']==args.bids,'changed')
            db.settle(tx,l,db.now(),True)
            return {'cancelled':args.lot}
        w=tx.one("SELECT * FROM scma_withdrawal WHERE id=?",args.reference)
        require(w and w['amount']==args.amount,'withdrawal')
        db.resolve(tx,w,args.action,db.now(),getattr(args,'receipt',None))
        return {'status':args.action,'amount':w['amount']}

def main():
    cli=argparse.ArgumentParser(description='SCM auction administration. Times are Vietnam local time.')
    actions=cli.add_subparsers(dest='action',required=True)
    actions.add_parser('check')
    actions.add_parser('review')
    add=actions.add_parser('schedule')
    for k in ('lot','title','image','start','stop'):add.add_argument(k)
    for k in ('opening','step'):add.add_argument(k,type=int)
    inv=actions.add_parser('invoice');inv.add_argument('lot');inv.add_argument('product')
    cancel=actions.add_parser('cancel');cancel.add_argument('lot');cancel.add_argument('bids',type=int)
    for k in ('approved','rejected','sent'):
        part=actions.add_parser(k)
        part.add_argument('reference')
        part.add_argument('amount',type=int)
        if k=='sent':part.add_argument('receipt')
    args=cli.parse_args()
    path=db_path()
    require(path,'missing_durable_storage')
    sapo=Sapo(os.environ['SAPO_API_KEY'],os.environ['SAPO_API_SECRET'],os.getenv('SCM_QR_GATEWAY',''))
    require(not trial() or args.action in ('check','review'),'trial')
    db=Ledger(path,sapo.gateway,os.getenv('SCM_HOLD_VARIANT',''),enabled())
    db.validate()
    print(json.dumps(process(db,sapo,args),ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except Exception as e:sys.exit('Stopped: '+(e.reason if isinstance(e,Stop) else type(e).__name__))
