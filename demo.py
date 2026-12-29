"""公开示例。Python 3.11+ 在项目根目录运行 python demo.py，再双击 demo.html。

仅依赖 src/ 和标准库。默认离线，查询扩展为手写短语，向量为归一化汉字频数。
可选 python demo.py --ollama，调用本机已安装的向量模型。两种模式均为虚构示例。
生成文件只包含本脚本中的示例数据与排序结果，不读取课程数据、插画或缓存。
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

from src import recommend as rec


# 名称、餐型、菜品、口味、模拟人均、辣度、相对坐标。没有现实中的对应地点。
MENU = [
    ("云朵粉摊", "粉面", "牛肉米粉", "汤鲜微辣", 16, 1, 94, 72),
    ("泡泡茶铺", "甜饮", "柠檬乌龙茶", "酸甜清凉", 11, 0, 316, 72),
    ("月光食堂", "湘菜", "鲈鱼炖豆腐", "清淡鲜嫩", 38, 0, 516, 72),
    ("木星小串", "烧烤", "蒜蓉烤虾", "蒜香微辣", 32, 1, 182, 180),
    ("星星小锅", "火锅", "麻辣牛肉火锅", "麻香浓郁", 58, 3, 430, 180),
    ("彗星饼屋", "小吃", "葱花鸡蛋饼", "葱香酥脆", 9, 0, 106, 288),
    ("薄雾厨房", "湘菜", "酸菜炒鸡", "酸辣下饭", 28, 2, 346, 288),
]
# 原句、人工补充词、默认预算和最高辣度。
PRESETS = [
    ("微辣牛肉米粉", "鲜汤 牛肉", 30, 1),
    ("蒜香水产", "蒜蓉 烤虾", 50, 1),
    ("鱼和豆腐", "清淡 鲜嫩", 50, 0),
    ("冰凉柑橘饮料", "柠檬 酸甜", 20, 0),
    ("重辣火锅", "麻辣 牛肉", 80, 3),
]
BUDGETS = (8, 15, 20, 30, 40, 50, 60, 80)


def shops():
    data = []
    for i, (name, kind, dish, taste, price, heat, x, y) in enumerate(MENU, 1):
        # 将示意坐标线性映射到校验范围，仅供路线算法模拟距离，不对外提供导航。
        data.append(dict(name="虚构·" + name, type=kind, dish=dish, taste=taste,
                         price=price, heat=heat, x=x, y=y, address=f"示例城虚构街 {i} 号",
                         url=f"https://example.org/demo/{i}",
                         lon=112 + x / 40000, lat=28 - y / 40000))
    kept, dropped = rec.clean(data)
    if dropped:
        raise ValueError("请检查示例门店格式")
    return kept


def character_vectors(texts):
    """简单可复算的示意向量。字符相似性无法代替语义理解。"""
    vocab = sorted({ch for text in texts for ch in text if "\u4e00" <= ch <= "\u9fff"})
    vectors = []
    for text in texts:
        counts = Counter(text)
        raw = [counts[ch] for ch in vocab]
        length = math.hypot(*raw) or 1
        vectors.append([n / length for n in raw])
    return vectors


def build(ollama=False):
    stores = shops()
    texts = [rec.document(s) for s in stores]
    for text, phrase, _, _ in PRESETS:
        texts.extend([text, rec.query(text, dict(kind="不限", flavor=phrase))])
    if ollama:
        url = urlsplit(rec.models.BASE_URL)
        if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("示例仅允许本机 Ollama 服务")
        vec = rec.models.embed(texts)
        mode = "向量来自本机 Ollama，模型为 " + rec.models.EMBED_MODEL
    else:
        vec = character_vectors(texts)
        mode = "离线模式使用汉字频数示意向量，未调用大模型"
    profiles = []
    n = len(stores)
    for i, (text, phrase, budget, heat) in enumerate(PRESETS):
        extra = dict(kind="不限", flavor=phrase)
        j = n + i * 2
        features = rec.features(text, extra, vec[j], vec[j + 1], stores, vec[:n])
        cases = {}
        # 浏览器只展示结果，所有分数、硬筛选和路线都交给项目原有 Python 代码。
        for limit in BUDGETS:
            for level in range(4):
                q = dict(text=text, exp=extra, features=features, budget=limit, heat=level)
                for skip in (0, 1):
                    pool = [s for s in stores if not skip or s["type"] != "甜饮"]
                    ranked = rec.rank(pool, q)
                    path = rec.route(ranked, limit)
                    cases[f"{limit}-{level}-{skip}"] = dict(
                        rows=[[s["id"], round(s["score"], 2), [round(k, 2) for k in s["parts"]]]
                              for s in ranked],
                        route=[s["id"] for s in path], total=sum(s["price"] for s in path))
        profiles.append(dict(text=text, budget=budget, heat=heat, phrase=phrase, cases=cases,
                             wanted=features[stores[0]["id"]]["wanted"],
                             found={k: v["found"] for k, v in features.items()}))
    return dict(mode=mode, budgets=BUDGETS, labels=rec.HEAT, profiles=profiles,
                stores={s["id"]: {k: v for k, v in s.items() if k not in ("lon", "lat")}
                        for s in stores})


PAGE = r"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>星云小街 · 虚构美食地图</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;width:min(1060px,94%);font:15px/1.6 system-ui,sans-serif;background:#f7f5ec;color:#163f39;padding:24px 0}
h1,h2,p{margin:0}h1{font:700 clamp(24px,4vw,38px)/1.5 serif}h2{font-size:18px}
header{background:#124f43;color:#fff8de;padding:24px;border-radius:12px}header b{letter-spacing:.16em;color:#ffd893;font-size:13px}
form,.grid{display:grid;gap:12px;margin:16px 0}form{grid-template-columns:2fr 1fr 1fr auto;align-items:end}
select,button{font:inherit;color:inherit;background:white;border:1px solid #c8cfc3;border-radius:7px;padding:8px;width:100%;cursor:pointer}
label{font-size:14px}form label:last-child{padding:9px 0}.grid{grid-template-columns:3fr 2fr}
article,section{background:#fffdf7;border:1px solid #deded3;border-radius:12px;padding:16px;min-width:0}
.map{position:relative;margin:15px 0;background:#dbe8db;border-radius:8px}svg{width:100%;display:block}
.map button{position:absolute;width:34px;height:34px;transform:translate(-50%,-50%);padding:0;background:#14604f;color:white;border-radius:50%;border:2px solid white}
.map button:disabled{background:#71827c;opacity:.55;cursor:default}.map button[aria-pressed=true]{background:#a84123;outline:3px solid #ffcc74}
#list button{display:flex;justify-content:space-between;margin-top:7px;text-align:left;gap:10px}
#list button[aria-pressed=true]{background:#fff1da;border-color:#ba6a27}#list b,#route{color:#91391c}#detail p{margin-top:5px}
small,footer{font-size:13px;color:#526b63}footer{margin-top:14px}
@media(max-width:720px){.grid{grid-template-columns:1fr}form{grid-template-columns:1fr 1fr}header{padding:16px}}
</style>
<header><b>虚构街区　/　交互示例</b><h1>星云小街，今天吃什么？</h1>
<p>七家店、地址、价格和位置均为虚构，仅演示排序与路线，不作导航或实验依据。</p><p id="mode"></p></header>
<form><label>想吃什么<select id="profile"></select></label><label>预算上限（元）<select id="budget"></select></label>
<label>最高辣度<select id="heat"></select></label><label><input type="checkbox" id="skip"> 跳过甜饮</label></form>
<div class="grid"><article><h2>街区示意图</h2><div class="map" id="map">
<svg viewBox="0 0 600 360" aria-hidden="true"><path d="M0 72H600M0 180H600M0 288H600M182 0V360M430 0V360" fill="none" stroke="#fffdf7" stroke-width="22"/>
<polyline id="path" fill="none" stroke="#a84123" stroke-width="5" stroke-dasharray="9 7"/></svg></div>
<p id="route" aria-live="polite"></p><small>灰色点未入选。虚线连接建议的两站，不代表实际道路。</small></article>
<article><h2 id="count"></h2><div id="list"></div></article></div>
<section id="detail" aria-live="polite"></section>
<footer>先筛预算和辣度，再按向量、字面、辣度、食材与预算余量评分。总分取未舍入分项之和。路线保留榜首，预算允许时补一处邻近的不同品类。</footer>
<script>
'use strict';
const data=@@DEMO@@, $=id=>document.getElementById(id), stores=data.stores;
$('mode').textContent=data.mode+'。查询扩展词由人工编写。';
data.profiles.forEach((p,i)=>$('profile').add(new Option(p.text,i)));
data.budgets.forEach(b=>$('budget').add(new Option(b,b)));
data.labels.forEach((h,i)=>$('heat').add(new Option(h,i)));
for(const [id,s] of Object.entries(stores)){
 const b=document.createElement('button');b.id='pin'+id;b.textContent=id;b.title=s.name;
 b.style.left=s.x/6+'%';b.style.top=s.y/3.6+'%';b.onclick=()=>render(id);$('map').append(b);
}
function render(selected){
 const p=data.profiles[+$('profile').value], a=p.cases[[$('budget').value,$('heat').value,+$('skip').checked].join('-')];
 const row=a.rows.find(r=>r[0]===selected)||a.rows[0];
 $('count').textContent='可选 '+a.rows.length+' 家 · 匹配分 / 100';
 $('path').setAttribute('points',a.route.map(i=>stores[i].x+','+stores[i].y).join(' '));
 $('route').textContent=row?'建议 '+a.route.map(i=>i+' '+stores[i].name).join(' → ')+'　约 '+a.total+' 元':'暂无路线';
 for(const id of Object.keys(stores)){
  $('pin'+id).disabled=!a.rows.some(r=>r[0]===id);
  $('pin'+id).setAttribute('aria-pressed',String(row?.[0]===id));
 }
 $('list').replaceChildren();$('detail').replaceChildren();
 if(!row){$('list').textContent='没有符合上限的店。';$('detail').textContent='可试试提高预算或更换辣度。';return}
 for(const [id,score] of a.rows){
  const b=document.createElement('button'), v=document.createElement('b');
  b.textContent=id+' '+stores[id].name+' · '+stores[id].price+' 元';v.textContent=score.toFixed(1);b.append(v);
  b.setAttribute('aria-pressed',String(id===row[0]));b.onclick=()=>render(id);$('list').append(b);
 }
 const s=stores[row[0]], add=(tag,text)=>{let el=document.createElement(tag);el.textContent=text;$('detail').append(el)};
 add('h2',s.dish+' · '+data.labels[s.heat]+' · '+s.taste);
 add('p',s.name+'　'+s.address+'　模拟人均 '+s.price+' 元');
 add('p','手写扩展词为“'+p.phrase+'”。需求概念为 '+(p.wanted.join('、')||'无')+'，本店命中 '+(p.found[row[0]].join('、')||'无')+'。');
 add('p',row[2].map((v,i)=>['向量','字面','辣度','食材或品类','预算余量'][i]+' '+v.toFixed(2)).join('　'));
}
function preset(){const p=data.profiles[+$('profile').value];$('budget').value=p.budget;$('heat').value=p.heat;$('skip').checked=false;render()}
$('profile').onchange=preset;for(const id of ['budget','heat','skip'])$(id).onchange=()=>render();preset();
</script></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", action="store_true", help="可选，仅向本机 Ollama 请求示例向量")
    args = parser.parse_args()
    data = json.dumps(build(args.ollama), ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).replace("<", r"\u003c")
    Path(__file__).with_name("demo.html").write_text(PAGE.replace("@@DEMO@@", data), encoding="utf8", newline="\n")
    print("已生成 demo.html，双击即可离线查看虚构示例。")


if __name__ == "__main__":
    main()
