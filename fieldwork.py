"""在项目根目录执行 python fieldwork.py。只向受访者分发 survey.html。"""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def prepare(root):
    def read(path):
        return json.loads((root / path).read_text(encoding="utf-8-sig"))

    def table(path):
        with (root / path).open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))

    area = read("data/context.json")["area"]
    queries = read("data/queries.json")
    shops = {r["编号"]: r for r in table("data/shops.csv")}
    methods = ("低价", "融合")
    by_query = {}
    for r in table("results/by_query.csv"):
        if r["method"] not in methods:
            continue
        key = (r["query"], r["method"])
        ids = [x.strip() for x in r["top3"].split(",") if x.strip()]
        if key in by_query or len(ids) > 3 or not ids or len(set(ids)) != len(ids):
            raise ValueError(f"缺少有效结果或有重复 {key}")
        by_query[key] = ids
    if len(queries) != 12 or len(set(q["text"] for q in queries)) != 12:
        raise ValueError("需要 12 道互不重复的需求。")
    blind, private = [], []
    for n, q in enumerate(queries):
        ranks = [by_query[q["text"], m] for m in methods]
        # 先按原始编号合并去重。盲评页不携带方法名、原始排名、店名和相关性标签。
        ids = sorted(set(ranks[0]) | set(ranks[1]))
        fields = ["片区", "代表菜", "人均参考元", "估计辣度", "口味特点"]
        candidates = [[shops[i][field] for field in fields] for i in ids]
        core = dict(q=n, text=q["text"], budget=q["budget"], heat=q["heat"])
        blind.append(dict(**core, items=candidates))
        private.append(dict(**core, names=[shops[i]["名称"] for i in ids],
                            lists=[[ids.index(i) for i in ranked] for ranked in ranks]))
    content = json.dumps([area, blind, private], ensure_ascii=False, sort_keys=True)
    tag = hashlib.sha256(content.encode()).hexdigest()[:20]
    return (dict(area=area, tag=tag, questions=blind),
            dict(area=area, tag=tag, questions=private, methods=methods))


def generate(root=ROOT, output=None):
    output = output or root
    output.mkdir(exist_ok=True, parents=True)
    blind, private = prepare(root)
    for name, title, body, data in [
        ("survey.html", "本地饮食盲评", SURVEY, blind),
        ("aggregate.html", "盲评回收统计", SUMMARY, private),
    ]:
        source = HEAD.replace("@title@", title) + body.replace("@common@", COMMON)
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
        (output / name).write_text(source.replace("@data@", payload), encoding="utf-8")
        print("已生成", name, data["area"], data["tag"])


HEAD = r"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>@title@</title>
<style>
:root{--ink:#153e37;--muted:#4c665c;--jade:#08634f;--bg:#f7f5ed;--line:#cfdbd2;--warm:#914324}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 "Microsoft YaHei",system-ui,sans-serif}
main{max-width:1000px;padding:30px 20px 54px;margin:auto}
header{margin-bottom:22px;border-bottom:1px solid var(--line);padding-bottom:17px}
h1,h2,h3,p{margin:0}h1{font:700 clamp(26px,4vw,35px)/1.5 "Noto Serif SC",SimSun,serif;letter-spacing:.06em}
h2{font-size:21px;line-height:1.5;margin:3px 0 10px}h3{font-size:18px}
h1+p,.dim,small,footer{color:var(--muted);font-size:14px}p+p{margin-top:8px}
.kicker{font-weight:bold;letter-spacing:.13em;color:var(--jade);font-size:14px}
aside,.box,article{background:white;border:1px solid var(--line);border-radius:13px;padding:20px;margin:14px 0}
aside{background:#e6efe8;border:none}
button,select{border-radius:8px;border:1px solid #a3bdb3;font:inherit;color:var(--ink);background:white;font-weight:600;min-height:42px;cursor:pointer;padding:7px 14px}
button:hover{background:#eef6f0}.primary{background:var(--jade);color:white;border-color:var(--jade)}.primary:hover{background:#044e3f}
button:disabled{opacity:.45;cursor:default}
.actions,.line{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.line{justify-content:space-between;gap:4px 10px}.actions{margin-top:15px}
#alert,.accent{color:var(--warm);font-weight:bold}
#alert:empty{display:none}#alert{margin:10px 0}
:focus-visible{outline:3px solid #e4a159;outline-offset:2px}
[hidden]{display:none!important}
#cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
article{display:flex;flex-direction:column;margin:0}
article p{font-size:15px;margin:6px 0 16px;color:var(--muted)}
article h3{margin-top:8px}
.ratings{margin-top:auto}
.rating{display:flex;align-items:center;justify-content:space-between;gap:6px;border-top:1px solid #e7ede7;padding:7px 0;font-size:15px}
.rating span{flex-shrink:0;font-weight:600}
.scores{display:flex;gap:5px}
.scores button{padding:0;min-width:34px;min-height:36px;font-size:15px}
.scores button[aria-pressed=true]{color:white;background:var(--jade)}
#slot,#pick{min-width:140px}
label{font-weight:600}
.cols{overflow-x:auto;max-height:64vh}table{width:100%;border-collapse:separate;border-spacing:0;font-size:14px}
td,th{padding:10px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{background:#e3ece5;position:sticky;top:0;z-index:1}
td:first-child{white-space:normal;min-width:105px}
#counter{font-weight:bold;font-size:18px;margin-top:16px}
footer{margin-top:26px;text-align:center}
@media(max-width:760px){main{padding:17px 12px 40px}aside,article,.box{padding:15px}#cards{grid-template-columns:1fr}.actions{gap:8px}
.scores{gap:4px}.scores button{min-width:clamp(29px,8.5vw,39px)}
button,select{padding:7px 10px}h2{font-size:19px}.rating{font-size:14px}}
</style></head><body>
<main><header><div class="kicker" id="area"></div><h1>@title@</h1></header>
<script type="application/json" id="dataset">@data@</script>
"""

COMMON = r"""
'use strict';
const $=id=>document.getElementById(id), data=JSON.parse($('dataset').textContent);
$('area').textContent=data.area+'　/　课程研究';
function node(tag,text,cls=''){
  const e=document.createElement(tag);e.textContent=text;e.className=cls;return e;
}
function save(name,text,type){
  const url=URL.createObjectURL(new Blob([text],{type}));
  const a=document.createElement('a');a.href=url;a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
const dimensions=['口味匹配','划算程度','地方特色'];
const group=slot=>data.questions.filter(q=>q.q%3==='ABC'.indexOf(slot[0]));
const range=n=>Array.from({length:n},(_,i)=>i);
"""

SURVEY = r"""
<section class="box" id="welcome">
<h2>如果是你，会选哪一家？</h2>
<p>请熟悉当地饮食的居民自愿参加，按自己的经验评 4 道题。候选只展示片区、代表菜和参考人均等线索。门店资料未经现场核实，不熟悉的项目可以留空。</p>
<p>口味匹配看菜品是否符合这道题的要求，划算程度看这个价钱值不值，地方特色看它能否代表本地。1 分最低，5 分最高。每道题可选一家首选，也可以不选。</p>
<aside>请使用收集者分配的匿名问卷号，每人只用一个号。无需填写姓名和联系方式，结果只在本机生成。完成后自行把 JSON 文件交给收集者。</aside>
<div class="actions"><label for="slot">匿名问卷号</label><select id="slot"><option value="">请选择</option></select>
<button class="primary" id="start" disabled>开始盲评</button></div>
</section>
<section id="task" hidden>
<div class="line"><b id="step"></b><span class="dim" id="bounds"></span></div>
<h2 id="goal" tabindex="-1"></h2>
<p class="dim">1 分最低，5 分最高。再次点选可取消，留空表示无法判断。候选顺序随机。</p>
<div id="cards" style="margin-top:15px"></div>
<div class="box"><label for="pick">这一题的首选　</label><select id="pick"></select>
<div class="actions"><button id="prev">上一题</button><button id="skip">本题无法判断</button><button class="primary" id="next">下一题</button></div>
<p role="alert" id="alert"></p></div></section>
<section class="box" id="finish" hidden><h2>确认后导出匿名答卷</h2><p id="status"></p>
<p>只保存问卷号、题目与候选顺序、评分和首选。页面不会上传或自动保存，关闭前请下载并交回一份文件。</p>
<div class="actions"><button id="edit">返回检查</button><button id="export" class="primary">导出答卷 JSON</button></div>
<p role="status" id="saved"></p></section>
<footer>只限课程研究。请独立完成，未体验过的项目无需猜测。</footer></main>
<script>
@common@
const heat=['不辣','微辣','中辣','重辣'];
function shuffle(xs){
  for(let i=xs.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[xs[i],xs[j]]=[xs[j],xs[i]]}
  return xs;
}
let slot='', page=0, answers=[],dirty=false;
const label=i=>'候选'+'甲乙丙丁戊己'[i];
for(let i=1;i<=9;i++)for(const letter of 'ABC')$('slot').add(new Option(letter+i,letter+i));
$('slot').value='';$('slot').onchange=()=>$('start').disabled=!$('slot').value;
$('start').onclick=()=>{
  slot=$('slot').value;
  answers=shuffle(group(slot)).map(x=>({q:x.q,order:shuffle(range(x.items.length)),
    scores:x.items.map(()=>[null,null,null]),pick:null}));
  $('welcome').hidden=true;render();
};
function answered(a){return a.pick!==null||a.scores.some(r=>r.some(n=>n!==null))}
function render(){
  $('task').hidden=false;$('finish').hidden=true;$('alert').textContent='';
  const a=answers[page],q=data.questions[a.q];
  $('step').textContent=slot+'　题目 '+(page+1)+' / 4';
  $('goal').textContent=q.text;
  $('bounds').textContent='每人 '+q.budget+' 元以内，最高'+heat[q.heat];
  $('cards').replaceChildren();$('pick').replaceChildren(new Option('无法判断',''));
  a.order.forEach((k,i)=>{
    const [zone,dish,price,hot,taste]=q.items[k];
    const card=node('article',''),title=node('div','','line');
    title.append(node('b',label(i)+'　'+zone),node('b','约 '+price+' 元 / 人','accent'));
    card.append(title,node('h3',dish),node('p','预计'+hot+'　'+taste));
    const grid=node('div','','ratings');
    dimensions.forEach((name,d)=>{
      const row=node('div','','rating'),btns=node('div','','scores');
      function update(){Array.from(btns.children).forEach((b,u)=>b.setAttribute('aria-pressed',String(a.scores[k][d]===u+1)))}
      for(let v=1;v<=5;v++){
        const b=node('button',v);b.setAttribute('aria-label',label(i)+name+v+'分');
        b.onclick=()=>{a.scores[k][d]=a.scores[k][d]===v?null:v;dirty=true;update();$('alert').textContent=''};
        btns.append(b);
      }
      update();row.append(node('span',name),btns);grid.append(row);
    });
    card.append(grid);$('cards').append(card);$('pick').add(new Option(label(i),String(k)));
  });
  $('pick').value=a.pick===null?'':String(a.pick);
  $('pick').onchange=()=>{a.pick=$('pick').value===''?null:Number($('pick').value);dirty=true;$('alert').textContent=''};
  $('prev').disabled=page===0;
  $('next').textContent=page===3?'检查答卷':'下一题';
  $('goal').focus({preventScroll:true});window.scrollTo(0,0);
}
function advance(){
  if(page<3){page++;render();return}
  $('task').hidden=true;$('finish').hidden=false;
  $('status').textContent='问卷号 '+slot+'，已回答 '+answers.filter(answered).length+' / 4 题，已选首选 '+answers.filter(a=>a.pick!==null).length+' 题。';
  $('saved').textContent='';window.scrollTo(0,0);
}
$('prev').onclick=()=>{page--;render()};
$('next').onclick=()=>{if(answered(answers[page]))advance();else $('alert').textContent='请至少选择一项，或点“本题无法判断”跳过。'};
$('skip').onclick=()=>{
  const a=answers[page];if(answered(a)&&!confirm('已选择的本题评分和首选将清空，确认跳过？'))return;
  a.scores=a.order.map(()=>[null,null,null]);a.pick=null;dirty=true;advance();
};
$('edit').onclick=()=>{page=0;render()};
$('export').onclick=()=>{
  save('blind-'+data.tag.slice(0,6)+'-'+slot+'.json',JSON.stringify({survey:data.tag,slot,answers},null,2),'application/json;charset=utf-8');
  dirty=false;$('saved').textContent='已请求下载。确认文件已保存后再关闭页面。';
};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
</script></body></html>"""

SUMMARY = r"""
<section class="box">
<h2>仅供收集者使用</h2>
<p>只向受访者发放 survey.html。给 5 位熟悉当地饮食的居民依次分配 A1、B1、C1、A2、B2，每人一号，独立作答。字母确定四道题，数字区分答卷。不要登记姓名与问卷号的对应关系。</p>
<p class="dim">可追加至每组 9 份。本页只接受同一版数据的匿名答卷。按问卷号去重，同号内容不同时保留先导入的一份。需替换时清空后重选。匿名编号无法识别同一人使用不同编号的情况。</p>
<div class="actions">
<input id="files" type="file" multiple accept="application/json,.json" hidden>
<button id="select" class="primary">导入多份 JSON</button><button id="export" disabled>导出统计 CSV</button><button id="clear" disabled>清空本页</button>
</div>
<p id="alert" role="status"></p>
<p id="counter" aria-live="polite"></p><p id="slots" class="dim"></p>
<p class="dim">仅在本页内存中计算，刷新会清空。请在本地保管答卷原件，复算时重新导入。</p>
</section>
<section class="box"><h2>两份候选名单的对照</h2>
<p id="chosen"></p>
<div class="cols" id="methods"></div>
<aside>每题取低价与融合各自前 3 家，不足 3 家按实际数量。重复门店只评一次，统计时分别计入两份名单。每列为所有有效单店评分的中位数和评分条数。各份答卷不一定评完同样多的候选，未答项不填零。</aside>
<p class="dim">首选覆盖率为首选落在该名单的题次除以作出首选的题次。同一店可能出现在两份名单里，两项之和可以超过 100%。这项比较检验候选集合，不检验原始排序先后。</p>
</section>
<section class="box"><h2>逐题逐店回收结果</h2>
<p class="dim">每家店的首选比例以该题有效首选数为分母。没有评分或首选时显示“—”。CSV 含各分值频数，便于核对小样本分布。</p>
<div class="cols" id="detail"></div></section>
<footer>空白答卷不参与计算。只作课程研究，问卷不能替代门店地址与价格核验。</footer>
</main>
<script>
@common@
const entries=new Map();
function exact(o,keys){
  return o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join('/')===keys.split(' ').sort().join('/');
}
function perm(values,ids){
  return Array.isArray(values)&&values.length===ids.length&&new Set(values).size===ids.length&&values.every(v=>ids.includes(v));
}
function valid(b){
  if(!exact(b,'survey slot answers')||b.survey!==data.tag||typeof b.slot!=='string'||!/^[ABC][1-9]$/.test(b.slot))return false;
  if(!Array.isArray(b.answers)||!perm(b.answers.map(a=>a.q),group(b.slot).map(q=>q.q)))return false;
  return b.answers.every(a=>{
    const ids=range(data.questions[a.q].names.length);
    return exact(a,'q order scores pick')&&perm(a.order,ids)&&(a.pick===null||ids.includes(a.pick))&&
      Array.isArray(a.scores)&&a.scores.length===ids.length&&a.scores.every(row=>
        Array.isArray(row)&&row.length===3&&row.every(n=>n===null||Number.isInteger(n)&&n>=1&&n<=5));
  });
}
function answered(a){return a.pick!==null||a.scores.some(row=>row.some(n=>n!==null))}
function signature(b){
  return JSON.stringify(b.answers.slice().sort((a,z)=>a.q-z.q).map(a=>[a.q,a.scores,a.pick]));
}
$('select').onclick=()=>$('files').click();
$('files').onchange=async()=>{
  const files=Array.from($('files').files);$('files').value='';
  $('select').disabled=$('clear').disabled=$('export').disabled=true;
  let ok=0,duplicate=0,bad=0,empty=0,conflicts=[];
  for(const file of files){
    try{
      if(file.size>65536)throw Error();
      const b=JSON.parse(await file.text());
      if(!valid(b))throw Error();
      if(!b.answers.some(answered)){empty++;continue}
      if(entries.has(b.slot)){
        if(signature(entries.get(b.slot))===signature(b))duplicate++;
        else conflicts.push(b.slot);
      }else{entries.set(b.slot,b);ok++}
    }catch{bad++}
  }
  $('alert').textContent='新增 '+ok+' 份，重复 '+duplicate+' 份，全空 '+empty+' 份，格式或版本不符 '+bad+' 份。'+
    (conflicts.length?'同号内容冲突，已保留原答卷。请核对 '+conflicts.join('、')+'。':'');
  $('select').disabled=false;refresh();
};
$('clear').onclick=()=>{if(confirm('清空本页统计？原始文件不会删除。')){entries.clear();$('alert').textContent='';refresh()}};
function stats(){return {scores:[[],[],[]],votes:0}}
function push(s,row){row.forEach((n,i)=>{if(n!==null)s.scores[i].push(n)})}
function median(arr){
  if(!arr.length)return '';
  const xs=[...arr].sort((a,b)=>a-b),k=Math.floor(xs.length/2);
  return xs.length%2?xs[k]:(xs[k-1]+xs[k])/2;
}
function ratio(n,den){return den?(100*n/den).toFixed(1)+'%':''}
function table(id,head,body){
  const el=node('table',''),tr=node('tr','');
  head.forEach(h=>tr.append(node('th',h)));el.append(tr);
  for(const row of body){
    const r=node('tr','');row.forEach(s=>r.append(node('td',s)));el.append(r);
  }
  $(id).replaceChildren(el);
}
function view(t,den){
  return [...t.scores.map(a=>a.length?median(a)+'（'+a.length+' 条）':'—'),
    den?t.votes+'/'+den+'　'+ratio(t.votes,den):'—'];
}
let csv=[];
function record(level,item,method,t,den){
  csv.push([data.area,entries.size,level,item,method,...t.scores.flatMap(a=>
    [median(a),a.length,...[1,2,3,4,5].map(n=>a.filter(v=>v===n).length)]),t.votes,den,ratio(t.votes,den)]);
}
function refresh(){
  const sets=[stats(),stats()],detail=data.questions.map(q=>q.names.map(stats));
  const totals=data.questions.map(()=>0);
  let votes=0,shared=0,answeredCount=0;
  for(const b of entries.values())for(const a of b.answers){
    if(!answered(a))continue;
    answeredCount++;
    const q=data.questions[a.q];
    a.scores.forEach((r,k)=>push(detail[a.q][k],r));
    q.lists.forEach((ids,i)=>{for(const k of ids)push(sets[i],a.scores[k])});
    if(a.pick===null)continue;
    votes++;totals[a.q]++;detail[a.q][a.pick].votes++;
    q.lists.forEach((ids,i)=>{if(ids.includes(a.pick))sets[i].votes++});
    if(q.lists.every(ids=>ids.includes(a.pick)))shared++;
  }
  $('counter').textContent='有效答卷 '+entries.size+' 份　已答 '+answeredCount+' / '+entries.size*4+' 题次　有效首选 '+votes+' 次';
  $('slots').textContent=entries.size?'已计入 '+[...entries.keys()].sort().join('、'):'尚未导入有效答卷。';
  $('clear').disabled=$('export').disabled=!entries.size;
  $('chosen').textContent=votes?'仅低价名单 '+(sets[0].votes-shared)+' 次，仅融合名单 '+(sets[1].votes-shared)+' 次，两者共同 '+shared+' 次。':'暂无有效首选。';
  csv=[['地区','有效答卷数','统计层级','题目','方法或候选',...dimensions.flatMap(k=>[k+'中位数',k+'条数',...[1,2,3,4,5].map(n=>k+n+'分频数')]),'首选数','有效首选分母','首选比例']];
  table('methods',['候选名单',...dimensions,'首选覆盖'],sets.map((s,i)=>{
    record('名单','',''+data.methods[i],s,votes);return [data.methods[i],...view(s,votes)]
  }));
  const rows=[];
  data.questions.forEach((q,i)=>{
    q.names.forEach((name,k)=>{
      const s=detail[i][k],den=totals[i];
      record('逐店',q.text,name,s,den);
      rows.push([q.text,name,...view(s,den)]);
    });
  });
  table('detail',['需求','门店',...dimensions,'首选比例'],rows);
}
function safe(v){
  let str=String(v).replace(/\0/g,'');
  if(/^[\s\u200B-\u200F\u202A-\u202E\u2060-\u206F]*[=+@-]/.test(str.normalize('NFKC'))||/^[\t\r\n]/.test(str))str="'"+str;
  return '"'+str.replaceAll('"','""')+'"';
}
$('export').onclick=()=>{
  if(entries.size)save('summary-'+data.tag.slice(0,6)+'.csv','\uFEFF'+csv.map(r=>r.map(safe).join(',')).join('\r\n')+'\r\n','text/csv;charset=utf-8');
};
refresh();
</script></body></html>"""


if __name__ == "__main__":
    generate()
