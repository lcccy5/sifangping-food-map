"""逐项检查资料摘录与清洗表的一致性。本程序不判断商家现在的地址、定价和经营状态。"""
import re,unicodedata
from main import load,table
from src.recommend import clean
def norm(s):
    return re.sub(r'[\W_]','',unicodedata.normalize('NFKC',s)).casefold()
def compare(s,record):
    body=norm(record['address']); dest=norm(s['address'])
    if dest.endswith(body):
        add=dest[:-len(body)]
        status='保留原址' if not add else '补行政区前缀' if add.endswith(('开福区',)) else '核对补写前缀'
    else:status='地址有编辑'
    ok=lambda b:'相符' if b else '复查'
    return {'编号':s['id'],'门店':s['name'],'主页面原址':record['address'],'整理后地址':s['address'],'地址处理':status,
        '摘录人均':record['price'],'表内人均':s['price'],'价格比对':ok(s['price']==record['price']),
        '店名比对':ok(norm(s['name'])==norm(record['name'])),
        '代表菜比对':ok([norm(t) for t in s['dish'].split('、')]==[norm(t) for t in record['dishes']]),
        '坐标比对':ok(all(abs(record['coord'][x]-s[x])<1e-6 for x in ('lon','lat'))),
        '原页面':record['url'],'人工核验':'待核'}
def evaluate():
    shops,_=clean(load('data/raw.json'))
    snapshots=load('data/source_fields.json')
    key={item['url']:item for item in snapshots}
    if len(key)!=len(shops) or set(key)!={s['url'] for s in shops}:
        raise ValueError('候选名单有变，需重新摘录相应门店的来源字段。')
    rows=[compare(s,key[s['url']]) for s in shops]
    from web_review import checked_rows, reviewed
    completed=checked_rows()
    for s,row in zip(shops,rows):
        if reviewed(s,completed.get(s['id'])):
            row['人工核验']='平台资料一致'
    table('results/evidence.csv',rows)
    print('逐店比对',len(rows),'家。优先复查地址', [r['编号'] for r in rows if r['地址处理'] in ('核对补写前缀','地址有编辑')])
    if any(r[f]!='相符' for r in rows for f in ['价格比对','店名比对','代表菜比对','坐标比对']):
        raise ValueError('发现不一致，请复查 evidence.csv。')
if __name__=='__main__':evaluate()
