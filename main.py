"""Python 3.11+，仅标准库。默认离线复算。运行 python main.py --help 查看选项。"""
import argparse,base64,csv,hashlib,json,math,sys
from pathlib import Path
from src.recommend import clean,rank,evaluate,route,features,document,query,expand,describe,HEAT,models

ROOT=Path(__file__).resolve().parent
def load(path):
    return json.loads((ROOT/path).read_text(encoding='utf-8-sig'))
def dump(path,x):
    (ROOT/path).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
def table(path,rows):
    if not rows: return
    with (ROOT/path).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader()
        for r in rows:
            w.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','@','+','-')) else v) for k,v in r.items()})

def profile(p,extra,v1,v2,shops,vectors):
    return {**p,'exp':extra,'features':features(p['text'],extra,v1,v2,shops,vectors)}

def refresh(shops,qs,context,pic,digest):
    alt=describe((ROOT/'assets/vision.jpg').read_bytes(),context['place'],context['culture'][0]['details'])
    extra=[expand(p['text']) for p in qs]
    qs_txt=[x for p,e in zip(qs,extra) for x in (p['text'],query(p['text'],e))]
    v=models.embed([document(d) for d in shops]+qs_txt)
    cache={'digest':digest,'chat':models.CHAT_MODEL,'embed':models.EMBED_MODEL,
           'vision':alt,'expansions':extra,'shop_vectors':v[:len(shops)],'queries':v[len(shops):]}
    return cache

def execute(mode=False,ask=None,budget=None,heat=None):
    if not (ROOT/'data/context.json').is_file():
        raise SystemExit('需使用课程材料才能复算。仅查看虚构示例请运行 python demo.py。')
    (ROOT/'results').mkdir(exist_ok=True)
    context=load('data/context.json')
    raw=load('data/raw.json')
    qs=load('data/queries.json')
    pic=(ROOT/'assets/scene.jpg').read_bytes()
    shops,excluded=clean(raw)
    digest=hashlib.sha256(pic+(ROOT/'assets/vision.jpg').read_bytes()+json.dumps([shops,qs,context],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    if mode:
        cache=refresh(shops,qs,context,pic,digest)
        dump('results/cache.json',cache)
    else:cache=load('results/cache.json')
    if digest!=cache['digest']:raise ValueError('数据、查询或插图发生变化，请先运行 python main.py --refresh')
    vecs=cache['shop_vectors']
    if len(vecs)!=len(shops) or any(abs(math.hypot(*v)-1)>1e-4 for v in vecs+cache['queries']):raise ValueError('向量缓存无效')
    profiles=[profile(p,cache['expansions'][i],*cache['queries'][i*2:i*2+2],shops,vecs) for i,p in enumerate(qs)]
    if ask:
        if models.EMBED_MODEL!=cache['embed']:raise ValueError('请使用与缓存相同的向量模型')
        try:e=expand(ask)
        except RuntimeError:
            print('改写未完成，按原句嵌入计算。')
            e={'kind':'不限','flavor':'','fallback':True}
        p={'text':ask,'budget':budget if budget is not None else qs[0]['budget'],'heat':heat if heat is not None else qs[0]['heat']}
        current=profile(p,e,*models.embed([ask,ask if e.get('fallback') else query(ask,e)]),shops,vecs)
    else:current=profiles[0]
    # 默认方案单独应用反馈。统一对照实验和其他预设不改变，避免用答卷反改标签。
    prefs={'excludeTypes':load('data/personal.json').get('excludeTypes',[])}
    hide=prefs['excludeTypes'] if not ask or any(word in ask for word in ('不吃甜','不想吃甜','不要甜','不喝甜')) else []
    ranking=rank([s for s in shops if s['type'] not in hide],current)
    if hide:print('本次不选', '、'.join(hide),'类门店')
    print(current['text'],str(current['budget'])+'元以内',HEAT[current['heat']]+'及以下')
    for s in ranking[:5]: print(f"{s['id']} {s['name']}  参考人均{s['price']}元  匹配分{s['score']:.1f}  {s['tip']}")
    if not ranking:print('无符合条件的样本。')
    if ask:return
    from web_review import checked_rows, reviewed
    completed=checked_rows() if (ROOT/'data/check.csv').exists() else {}
    table('data/shops.csv',[{'编号':s['id'],'名称':s['name'],'详细地址':s['address'],'片区':s['zone'],
      '人均参考元':s['price'],'类别':s['type'],'代表菜':s['dish'],'估计辣度':HEAT[s['heat']],
      '口味特点':s['taste'],'点餐建议':s['tip'],'地方观察':s['story'],'经度GCJ02':s['lon'],'纬度GCJ02':s['lat'],
      '主来源':s['url'],'其他来源':' '.join(s['more']),'资料比对':s['note'],'查阅日':context['accessed'],
      '人工核验':'平台资料一致' if reviewed(s,completed.get(s['id'])) else '待核'} for s in shops])
    table('data/excluded.csv',[{'门店':s['name'],'地址':s['address'],'排除原因':s['exclude'],'出处':s['url']} for s in excluded])
    checks=ROOT/'data/check.csv'
    if not checks.exists():
        table('data/check.csv',[{'编号':s['id'],'门店':s['name'],'资料地址':s['address'],'参考人均':s['price'],
            '主来源':s['url'],'核对说明':s['note'],'人工地址核验':'待核','人工价格核验':'待核','核验日期':'','实际地址':'','核实人均':'','证据编号或链接':'','备注':''} for s in shops])
    summary,details=evaluate(shops,profiles)
    table('results/by_group.csv',[{'group':g,**r} for g in ('直接','间接') for r in evaluate(shops,[u for u in profiles if u['group']==g])[0]])
    table('results/comparison.csv',summary);table('results/by_query.csv',details)
    table('results/ranking.csv',[{'名次':i,'店名':r['name'],'编号':r['id'],'参考人均':r['price'],'综合分':r['score'],
       **{k:round(v,4) for k,v in zip(['语义分','字面分','辣度分','食材品类分','余量分'],r['parts'])}} for i,r in enumerate(ranking,1)])
    chosen=route(ranking,qs[0]['budget'])
    dump('results/summary.json',{'summary':summary,'ranking':ranking,'route':[d['id'] for d in chosen],
        'total':sum(d['price'] for d in chosen),'dimension':len(vecs[0]),'vision':cache['vision'],
        'count':len(shops),'excluded':len(excluded),'raw':len(raw)})
    dump('results/features.json',profiles)
    assert all(not r['violations'] for r in details)
    assert set(context['walk']).issubset({s['id'] for s in shops})
    x={'prefs':prefs,'geo':load('data/streets.json')['features'],'shops':shops,'profiles':profiles,'stats':summary,'ctx':context,'vision':cache['vision']}
    x['reviewed']=[s['id'] for s in shops if reviewed(s,completed.get(s['id']))]
    safe=json.dumps(x,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    tpl=(ROOT/'web/template.html').read_text(encoding='utf8')
    html=tpl.replace('@@PAYLOAD@@',safe).replace('@@SCENE@@',base64.b64encode(pic).decode()).replace('@@TITLE@@',context['title'])
    # 从压缩包单独打开地图时，也能离线进入核验页面。
    verify=(ROOT/'verify.html').read_text(encoding='utf-8-sig')
    html=html.replace('@@VERIFY@@',json.dumps(verify,ensure_ascii=False).replace('<',r'\u003c'))
    (ROOT/'index.html').write_text(html,encoding='utf8')
    print('离线页面 index.html 已生成。网页核对状态见 data/check.csv。平台人均不能代替当日实付。')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--refresh',action='store_true',help='通过本机 Ollama 重新生成模型缓存和网页')
    ap.add_argument('--ask',help='新口味，需本地 Ollama；预算与最高辣度请用参数指定')
    ap.add_argument('--budget',type=float,help='与 --ask 同用，人均上限（元）')
    ap.add_argument('--heat',type=int,choices=range(4),help='与 --ask 同用，0不辣到3重辣')
    opt=ap.parse_args()
    if not opt.ask and (opt.budget is not None or opt.heat is not None):ap.error('提供 --budget 或 --heat 时请同时给出 --ask')
    execute(opt.refresh,opt.ask,opt.budget,opt.heat)
