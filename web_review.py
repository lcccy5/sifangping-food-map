"""按网页主记录模拟核对，人工结论与程序比对分栏。只读课内保存的字段，不联网。"""
import csv, json, re, unicodedata
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parent

def canonical(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC',text)).removeprefix('湖南省长沙市开福区')

def checked_rows(root=ROOT):
    with (root/'data/check.csv').open(encoding='utf-8-sig',newline='') as f:
        return {v['编号']:v for v in csv.DictReader(f)}

def reviewed(s, row):
    if not row or not row.get('证据编号或链接') or not row.get('核验日期'):return False
    try:
        return (row['人工地址核验']==row['人工价格核验']=='一致' and
                date.fromisoformat(row['核验日期'])<=date.today() and
                (s['id'],s['name'],s['address'],s['price'],s['url'])==
                (row['编号'],row['门店'],row['资料地址'],float(row['参考人均']),row['主来源']))
    except (KeyError,ValueError):
        return False

def match(s,e):
    return (e['id']==s['id'] and e['url']==s['url'] and canonical(e['name'])==canonical(s['name']),
            canonical(e['address'])==canonical(s['address']),
            e['averagePrice']==s['price'])

def collect(root,shops):
    path=root/'data/web_capture.json'
    if not path.exists():return {}
    evidence={e['id']:e for e in json.loads(path.read_text(encoding='utf-8-sig'))}
    checks=checked_rows(root)
    result={}
    for s in shops:
        e=evidence.get(s['id'])
        if not e or not all(match(s,e)):continue
        c=checks.get(s['id'])
        result[s['id']]={**e,'fullAddress':s['address'],'confirmedDate':c['核验日期'] if reviewed(s,c) and c['证据编号或链接']==e['url'] and '平台截图' in c['备注'] else ''}
    return result

def run():
    from src.recommend import clean
    from main import load,table
    shops,_=clean(load('data/raw.json'))
    evidence={v['id']:v for v in load('data/web_capture.json')}
    checks=checked_rows()
    out=[]
    for s in shops:
        k=s['id']
        e=evidence[k]
        c=checks[k]
        m=match(s,e)
        out.append({'编号':k,'分店':s['name'],'网页原址':e['address'],'作业地址':s['address'],
                    '网页人均元':e['averagePrice'],'作业人均元':s['price'],
                    '模拟核对分店':'相符' if m[0] else '复查',
                    '模拟核对地址':'相符' if m[0] and m[1] else '复查',
                    '模拟核对人均':'相符' if m[0] and m[2] else '复查',
                    '人工核对网页':'两项一致' if reviewed(s,c) and '平台截图' in c['备注'] and all(m) else '待核',
                    '人工核对日期':c['核验日期'] if reviewed(s,c) and all(m) else '',
                    '到店实付':'未采集','证据范围与差异':e['observation'],'页面读取时间':e['at'],
                    '原始链接':e['url'],'补充资料':' '.join(e['refs']),'网页记录编号':e['poiId'],'原始网页SHA256':e['sha256']})
    table('results/web_review.csv',out)
    print('网页比对',len(out),'家，需复查',[row['编号'] for row in out if '复查' in row.values()])
    if len(out)!=len(evidence) or any('复查' in row.values() for row in out):
        raise ValueError('资料有差异，请检查 results/web_review.csv。')
if __name__=='__main__':run()
