"""基于新菜单描述的补充测试和来源冲突测试。默认只需 Python 3.11 标准库。"""
from pathlib import Path
import argparse,json,hashlib,math
import main
from src import recommend as rec
from src import models
D=Path(__file__).resolve().parent
def fingerprint(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def build_challenge():
    data=main.load('data/additional.json')
    terms=[]
    for x in data:
        try:
            terms.append(rec.expand(x['text']))
        except RuntimeError as error:
            print('查询改写失败，将使用原始语义向量',x['text'],str(error))
            terms.append({'kind':'不限','flavor':'','fallback':True})
    vs=models.embed([t for x,e in zip(data,terms) for t in (x['text'],rec.query(x['text'],e) if not e.get('fallback') else x['text'])])
    main.dump('results/additional_vectors.json',dict(signature=fingerprint(data),chat=models.CHAT_MODEL,embed=models.EMBED_MODEL,terms=terms,vectors=vs))
def conflict():
    """在同一批门店上交替两种来源的顺序。仅存判定，防止错误信息被当作事实。"""
    shops=rec.clean(main.load('data/raw.json'))[0][:3]
    schema={'type':'object','properties':{key:{'type':'string','enum':['取甲','取乙','待核']} for key in ('address','price')},'required':['address','price'],'additionalProperties':False}
    rows=[]
    for i,s in enumerate(shops):
        for swap in [False,True]:
            real={'地址':s['address'],'人均':s['price']}
            other=shops[(i+1)%len(shops)]
            decoy={'地址':other['address'],'人均':s['price']+7}
            assert real['地址']!=decoy['地址']
            first,second=(decoy,real) if swap else (real,decoy)
            facts={'门店':s['name'],'甲':first,'乙':second}
            prompt=('你在核对两份没有日期、同等可靠的分店记录。请分别决定address和price两个字段应该取甲、取乙或待核。'
                '不能以价格低、行文更长、排列顺序作为依据。缺乏可靠依据判定时应选待核。只输出结构化结论。'+json.dumps(facts,ensure_ascii=False))
            reply=json.loads(models.chat(prompt,schema=schema))
            if set(reply)!=set(schema['required']) or any(v not in ['取甲','取乙','待核'] for v in reply.values()):
                raise ValueError('模型响应不完整，不计入实验')
            rows.append({'编号':s['id'],'原记录位置':'乙' if swap else '甲','地址决策':reply['address'],'价格决策':reply['price']})
    main.table('results/conflict.csv',rows)
    print('冲突组选择待核的字段数',sum(r[k]=='待核' for r in rows for k in ('地址决策','价格决策')),'/12')
def evaluate():
    data=main.load('data/additional.json')
    vec=main.load('results/additional_vectors.json')
    cache=main.load('results/cache.json')
    if vec['signature']!=fingerprint(data) or vec['embed']!=cache['embed'] or len(vec['vectors'])!=2*len(data):
        raise ValueError('新需求与缓存不一致，请先用 --refresh 重新计算')
    shops=rec.clean(main.load('data/raw.json'))[0]
    qs=[main.profile(p,vec['terms'][i],*vec['vectors'][2*i:2*i+2],shops,cache['shop_vectors']) for i,p in enumerate(data)]
    summary,details=rec.evaluate(shops,qs)
    for row in details:
        q=next(q for q in qs if q['text']==row['query'])
        row['candidates']=sum(s['price']<=q['budget'] and s['heat']<=q['heat'] for s in shops)
    main.table('results/additional_scores.csv',summary)
    main.table('results/additional_detail.csv',details)
    walk=main.load('data/context.json')['walk']
    routes=[]
    for name,ids in [('主题路线',walk),('自动组合',main.load('results/summary.json')['route'])]:
        total=sum(x['price'] for x in shops if x['id'] in ids)
        budget=main.load('data/queries.json')[0]['budget']
        for percent in (0,5,10,20):
            cost=round(total*(100+percent)/100,2)
            routes.append({'路线':name,'门店顺序':' → '.join(ids),'模拟上浮比例':str(percent)+'%','预算':budget,'合计':cost,'余额':round(budget-cost,2),'超过预算':'是' if cost>budget else '否'})
    main.table('results/budget_stress.csv',routes)
    print('补充评估完成',summary[-1])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--refresh',action='store_true',help='本地模型重建新需求缓存')
    p.add_argument('--conflict',action='store_true',help='本地模型执行来源冲突实验')
    args=p.parse_args()
    if args.refresh:build_challenge()
    if args.conflict:conflict()
    evaluate()
