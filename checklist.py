"""运行 python checklist.py，用本项目有效门店生成可离线填写的 verify.html。"""
import hashlib
import json
from pathlib import Path

from src.recommend import clean


def build(root: Path) -> Path:
    data = root / "data"
    shops, _ = clean(json.loads((data / "raw.json").read_text(encoding="utf-8-sig")))
    context = data / "context.json"
    place = json.loads(context.read_text(encoding="utf-8-sig")).get("place", "") if context.exists() else ""
    records = []
    for s in shops:
        more = s.get("more") or []
        records.append({
            "id": s["id"], "name": s["name"], "address": s["address"],
            "price": s["price"], "note": s.get("note", ""), "zone": s.get("zone", ""),
            "url": s["url"], "more": [v for v in more if isinstance(v, str)] if isinstance(more, list) else [],
        })
    # 仅把表格所需的公开字段带到网页中。资料有变动时，不复用旧版核验结论。
    fingerprint = hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
    payload = json.dumps({"shops": records, "place": place, "key": fingerprint},
                         ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    paths=data / 'source_fields.json'
    if paths.exists():
        snapshots={r['url']:r for r in json.loads(paths.read_text(encoding='utf-8-sig'))}
        payload=json.dumps(dict(shops=records,place=place,key=fingerprint,snapshots=snapshots),ensure_ascii=False).replace('<',r'\u003c')
    from web_review import collect
    fields=json.loads(payload)
    fields['webEvidence']=collect(root,shops)
    payload=json.dumps(fields,ensure_ascii=False).replace('<',r'\u003c')
    out = root / "verify.html"
    out.write_text(HTML.replace("@@DATA@@", payload), encoding="utf-8")
    return out


HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>门店人工核验</title>
<style>
:root{--ink:#193b38;--muted:#546960;--jade:#106653;--rule:#d4dfd8;--rice:#f5f5ef;--rust:#913f1d}
*{box-sizing:border-box}
body{font:15px/1.65 "Microsoft YaHei","PingFang SC",system-ui,sans-serif;margin:0;color:var(--ink);background:var(--rice)}
main{max-width:1080px;margin:auto;padding:36px 25px 60px}
h1,h2,p{margin:0}
h1{font:700 clamp(27px,4vw,38px)/1.36 "Noto Serif SC",SimSun,serif;letter-spacing:.04em;margin:6px 0}
header{display:grid;grid-template-columns:1fr 240px;align-items:center;gap:24px}
header p{color:var(--muted)}
#place{font-weight:bold;color:var(--jade);letter-spacing:.12em}
.count{font-variant-numeric:tabular-nums;text-align:right}
.count strong{font-size:31px;color:var(--jade);padding:0 4px}
progress{display:block;width:100%;height:8px;border-radius:10px;overflow:hidden;background:#dde4da;border:0;accent-color:var(--jade)}
progress::-webkit-progress-bar{background:#dde4da}progress::-webkit-progress-value{background:var(--jade)}
details{margin-top:20px;color:var(--muted);background:#e7eee7;padding:11px 16px;border-radius:8px;font-size:14px}
summary{cursor:pointer;font-weight:bold;color:var(--ink)}
ol{padding-left:20px;margin:8px 0 0}
nav{display:flex;flex-wrap:wrap;align-items:center;gap:9px;position:sticky;top:0;z-index:2;padding:16px 0 12px;background:var(--rice)}
input,select,button,textarea{font:inherit;color:inherit;background:#fff;border:1px solid #b9ccc2;border-radius:7px;min-width:0;padding:8px 11px;line-height:1.35}
button,select{cursor:pointer}
input,select,button{min-height:41px}
button{font-weight:bold;color:var(--jade)}
button:hover{background:#e3f0e9}button.primary{background:var(--jade);color:white;border-color:var(--jade)}button.primary:hover{background:#064a3a}
:focus-visible{outline:3px solid #d89644;outline-offset:2px}
#search{flex:1 1 185px}
#msg{font-size:14px;color:var(--muted);margin-bottom:13px}
#msg[data-error="yes"]{color:var(--rust);font-weight:bold}
article{background:white;border:1px solid var(--rule);border-radius:12px;margin-bottom:18px;padding:22px 24px;box-shadow:0 2px 3px #22352a04}
article[data-done="yes"]{border-color:#77b49c}
.top,.head,.refs{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px}
.top{justify-content:space-between}
.head{flex:1 1 360px}
h2{font-size:20px;line-height:1.5;overflow-wrap:anywhere}
.num{font:bold 15px/30px ui-monospace,monospace;border-radius:50%;color:var(--jade);background:#e5f1e9;text-align:center;min-width:30px}
.zone,.status{font-size:13px;font-weight:bold}
.zone{color:var(--muted)}
.status{background:#f2eee4;color:#764d21;padding:4px 10px;border-radius:6px}
article[data-done="yes"] .status{color:var(--jade);background:#def2e8}
article[data-diff="yes"] .status{color:var(--rust);background:#fdeadf}
.fact{margin-top:12px;display:flex;justify-content:space-between;align-items:center;gap:16px;background:#f5f7f3;padding:10px 13px;border-radius:7px;overflow-wrap:anywhere}
.cost{white-space:nowrap;color:var(--rust);text-align:right}.cost strong{font-size:21px}
.note,.refs{font-size:14px;margin-top:9px;color:var(--muted);overflow-wrap:anywhere}
a{color:var(--jade);text-underline-offset:4px}
.form{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px;margin-top:16px;padding-top:17px;border-top:1px solid var(--rule)}
label{grid-column:span 2;font-size:14px;display:flex;flex-direction:column;gap:5px;font-weight:bold}
label.wide{grid-column:span 4}label.half{grid-column:span 3}
label :is(input,select,textarea){width:100%;font-size:15px;font-weight:400}
textarea{resize:vertical;min-height:63px}
.hint{font-size:13px;margin-top:8px;color:var(--rust)}
#none{padding:36px;text-align:center}
footer{font-size:13px;text-align:center;color:var(--muted);padding-top:10px}
[hidden]{display:none!important}
@media(max-width:760px){
main{padding:24px 14px 40px}header{grid-template-columns:1fr;gap:10px}.count{text-align:left}.count strong{font-size:24px}
article{padding:16px}.form{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 8px}label{grid-column:span 1}
label.half,label.wide,label.full{grid-column:1/-1}
nav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px}
nav button{padding:7px 2px;font-size:14px}#search{grid-column:span 2}#filter{padding-inline:4px}
.head{gap:6px 9px}h2{font-size:18px}.fact{flex-direction:column;align-items:flex-start;gap:4px}
label :is(input,select,textarea){font-size:16px}
}
.capture{border-top:1px solid #cedbd4;display:grid;grid-template-columns:375px minmax(0,1fr);gap:18px;margin-top:10px;padding:14px 0 0;align-items:start}
.capture>div{min-width:0}.capture b{font-size:14px;display:block;margin-bottom:5px;color:#11624d}
.capture img{max-width:100%;height:auto;display:block;margin:3px 0}
.capture p{font-size:14px;line-height:1.55;color:#45584f}.capture .refs{margin-top:6px;gap:4px 12px}
.confirmOne{border-color:var(--jade);background:#edf6f2;margin-top:12px;font-size:14px;line-height:1.5;white-space:normal}
article[data-done="yes"] .confirmOne{display:none}
article{scroll-margin-top:92px}.address{word-break:break-word}a{overflow-wrap:anywhere}
@media(max-width:875px){.capture{grid-template-columns:minmax(0,1fr);gap:10px}.capture img{max-width:100%}}
@media(max-width:760px){article{scroll-margin-top:150px}.confirmOne{width:100%}}
</style>
</head>
<body>
<main>
<header>
 <div><p id="place"></p><h1>门店人工核验</h1><p>逐店核对分店地址和参考人均。若提供了对应的网页证据，程序比对和人工记录将分栏显示。离开前请导出 JSON。</p></div>
 <div class="count" aria-live="polite">已核 <strong id="done">0</strong> / <span id="total"></span> 家
 <progress id="progress" value="0" aria-label="核验完成进度"></progress><span id="sub"></span></div>
</header>
<details open>
<summary>怎样记录一次核验</summary>
<ol>
<li>逐家核对主来源或留存的网页截图。对照上方作业记录，有截图时可使用本店的确认按钮。仅核对平台资料，不代表到店、在营或当日实付。</li>
<li>如有差异或看不清，请在下方分别选择。两项均为“一致”或“有差异”，并写明日期和证据后才计入已核。有差异时须填实际值，缺少证据可选“无法核实”。</li>
<li>只写公开链接或脱敏编号，勿填姓名、电话或订单号。用 CSV 交表，用 JSON 备份续填。记录只在本页处理，不改写源数据。</li>
</ol>
</details>
<nav aria-label="查找与保存">
<input type="search" id="search" placeholder="查找门店、地址或片区" aria-label="查找门店、地址或片区" autocomplete="off">
<select id="filter" aria-label="按进度筛选"><option>全部门店</option><option>尚未核完</option><option>已核</option><option>有差异</option><option>无法核实</option></select>
<button type="button" id="load">导入 JSON</button><input type="file" hidden accept=".json,application/json" id="file">
<button type="button" id="save">导出 JSON</button><button type="button" class="primary" id="csv">导出 CSV</button>
</nav>
<p id="msg" role="status">筛选只影响显示，导出保留全部门店。打开来源链接需要联网。</p>
<section id="list" aria-label="核验清单"></section>
<p hidden id="none">没有符合条件的门店。请修改检索词或筛选条件。</p>
<footer>仅供课程研究使用。核实结果有差异时，应先修订源数据，再重新生成推荐。</footer>
</main>
<template id="row">
<article>
 <div class="top"><div class="head"><span class="num"></span><h2></h2><span class="zone"></span></div><span class="status"></span></div>
 <div class="fact"><div class="address"></div><div class="cost">平台参考人均 <strong></strong> 元</div></div>
 <p class="note"></p><div class="refs"></div>
 <div class="form">
   <label>地址核验<select name="a"></select></label>
   <label>价格核验<select name="p"></select></label>
   <label class="full">核验日期<input name="date" type="date" min="1900-01-01"></label>
   <label class="wide">核实地址<input name="actual" maxlength="300" placeholder="与资料一致时可留空" autocomplete="off"></label>
   <label class="full">核实人均（元）<input name="amount" inputmode="decimal" maxlength="12" placeholder="有差异时必填" autocomplete="off"></label>
   <label class="half">证据链接或编号<textarea name="proof" maxlength="1000" placeholder="公开网页链接或脱敏凭证编号" autocomplete="off"></textarea></label>
   <label class="half">备注<textarea name="memo" maxlength="1000" placeholder="例如分店更名、套餐人数、核价方式" autocomplete="off"></textarea></label>
 </div>
 <p class="hint"></p>
</article>
</template>
<script type="application/json" id="data">@@DATA@@</script>
<script>
'use strict';
const $=s=>document.getElementById(s);
const {shops,place,key,snapshots={},webEvidence={}}=JSON.parse($('data').textContent);
const options=['待核','一致','有差异','无法核实'];
const fields=['a','p','date','actual','amount','proof','memo'];
const limits={a:10,p:10,date:10,actual:300,amount:12,proof:1000,memo:1000};
const today=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
let dirty=false;
$('place').textContent=place||'家乡美食地图';
document.title=$('place').textContent+' · 门店人工核验';
$('total').textContent=shops.length;
$('progress').max=shops.length||1;

function source(el,raw,caption){
  let url;
  try{url=new URL(raw)}catch{return}
  if(!['https:','http:'].includes(url.protocol)||url.username||url.password)return;
  const link=document.createElement('a');
  link.textContent=caption+' · '+url.hostname;
  link.href=url.href; link.title=url.href; link.target='_blank'; link.rel='noopener noreferrer';
  el.append(link);
}
function read(r){
  const v={id:r.s.id};
  for(const k of fields)v[k]=r.inputs[k].value;
  return v;
}
function dateOK(x){
  const d=new Date(x+'T00:00:00Z');
  return /^\d{4}-\d{2}-\d{2}$/.test(x)&&x>='1900-01-01'&&x<=today()&&
    !Number.isNaN(d.valueOf())&&d.toISOString().slice(0,10)===x;
}
// 原始资料和核验者输入分开保存，永不根据其他输入自动选择“一致”。
function status(s,v){
  const diff=[v.a,v.p].includes('有差异'),unknown=[v.a,v.p].includes('无法核实');
  let hint='';
  const addr=v.actual.trim(), amount=v.amount.trim();
  if(v.date&&!dateOK(v.date))hint='请填写有效日期，不能晚于今天。';
  else if(amount&&(!/^\d+(\.\d{1,2})?$/.test(amount)||Number(amount)<=0))hint='人均须大于零，最多保留两位小数。';
  else if(v.a==='有差异'&&(!addr||addr===s.address))hint='地址有差异，请填写不同的核实地址。';
  else if(v.p==='有差异'&&(!amount||Number(amount)===s.price))hint='价格有差异，请填写不同的核实人均。';
  else if(v.p==='一致'&&amount&&Number(amount)!==s.price)hint='核实人均与参考人均不同，请复查价格结论。';
  else if(v.a==='一致'&&addr&&addr!==s.address)hint='核实地址与资料写法不同，请复查结论，地址一致时可留空。';
  else if(!unknown&&![v.a,v.p].includes('待核')&&(!v.date||!v.proof.trim()))hint='请补齐核验日期和证据链接或编号。';
  const done=!hint&&!unknown&&![v.a,v.p].includes('待核');
  const label=done?(diff?'已核 · 有差异':'已核 · 一致'):unknown?'无法核实':diff?'有差异 · 待补充':hint?'待补充':'待核';
  return {done,diff,unknown,hint,label};
}
const cards=shops.map(s=>{
  const row=$('row').content.firstElementChild.cloneNode(true);
  const item=selector=>row.querySelector(selector);
  item('.num').textContent=s.id;
  item('h2').textContent=s.name;
  item('.zone').textContent=s.zone;
  item('.address').textContent=s.address;
  item('.cost strong').textContent=s.price;
  item('.note').textContent=s.note||'请对照来源核实地址与人均。';
  const snap=snapshots[s.url];
  if(snap){
    const extra=document.createElement('details');
    const sum=document.createElement('summary');sum.textContent='核对原始字段与定位';extra.append(sum);
    const p=document.createElement('p');p.textContent='平台原文（'+snap.accessed+'）　'+snap.name+'　'+snap.address+'　人均 '+snap.price+' 元。平台原址可能不含行政区前缀。人均为用户反馈，仅供估算。';extra.append(p);
    source(extra,'https://uri.amap.com/marker?position='+snap.coord.lon+','+snap.coord.lat+'&name='+encodeURIComponent(s.name)+'&coordinate=gaode','对照地图');
    item('.note').after(extra);
  }
  source(item('.refs'),s.url,'主来源');
  s.more.forEach((link,i)=>source(item('.refs'),link,'补充 '+(i+1)));
  const inputs=Object.fromEntries(fields.map(k=>[k,item('[name="'+k+'"]')]));
  for(const k of ['a','p'])for(const label of options)inputs[k].add(new Option(label,label));
  inputs.date.max=today();
  for(const x of Object.values(inputs))x.autocomplete='off';
const e=webEvidence[s.id];
  if(e && e.url===s.url && e.name===s.name && e.fullAddress===s.address && e.averagePrice===s.price){
    const box=document.createElement('section');
    box.className='capture';
    const pics=document.createElement('div');
    const info=document.createElement('div');
    const cap=document.createElement('b');
    cap.textContent='原始网页截图 · '+e.at.slice(0,10);
    pics.append(cap);
    for(const [i,v] of e.clips.entries()){
      const pic=new Image();
      pic.src='data:image/png;base64,'+v;
      pic.alt=[e.name,'平台参考人均 '+e.averagePrice+' 元',e.address][i];
      pic.width=e.widths[i];
      pics.append(pic);
    }
    const badge=document.createElement('b');
    badge.textContent='程序比对　地址相符 · 人均相符';
    const txt=document.createElement('p');txt.textContent=e.observation;
    const refs=document.createElement('div');refs.className='refs';
    source(refs,e.url,'查看原页');
    e.refs.forEach((v,i)=>source(refs,v,'旁证 '+(i+1)));
    info.append(badge,txt,refs);
    box.append(pics,info);
    item('.fact').after(box);
    item('.note').hidden=true;
    const proof=e.url;
    const note='人工对照平台截图，限资料中的地址和参考人均。未到店核价。';
    inputs.proof.value=proof;
    if(e.confirmedDate){
      inputs.a.value='一致';inputs.p.value='一致';inputs.date.value=e.confirmedDate;inputs.memo.value=note;
    }
    const yes=document.createElement('button');yes.type='button';yes.className='confirmOne';
    yes.textContent='我已逐项看过，本店地址和人均与截图一致';
    yes.onclick=()=>{
      if(inputs.a.value==='有差异'||inputs.p.value==='有差异'||inputs.actual.value.trim()||inputs.amount.value.trim()||(inputs.memo.value.trim()&&inputs.memo.value!==note)||inputs.proof.value!==proof){
        message('请保留已有的证据和差异，在下方单独核对两个字段。',true);return;
      }
      inputs.a.value='一致';inputs.p.value='一致';inputs.date.value=today();inputs.memo.value=note;
      inputs.a.dispatchEvent(new Event('input',{bubbles:true}));
      const next=cards.find(c=>!c.row.hidden&&!status(c.s,read(c)).done);
      if(next)next.row.scrollIntoView({block:'start'});
      else $('msg').scrollIntoView({block:'center'});
      message('已记录 '+s.id+' 的网页核对结果。离开前请导出 JSON 备份，CSV 可用作明细表。');
    };
    info.append(yes);
  }

  $('list').append(row);
  return {s,row,inputs,label:item('.status'),hint:item('.hint')};
});
window.verificationSummary=()=>{
 const ok=[],diff=[];
 for(const c of cards){
    const st=status(c.s,read(c));
    if(st.diff)diff.push(c.s.id);
    else if(st.done)ok.push(c.s.id);
 }
 return {ok,diff};
};
function refresh(){
  const q=$('search').value.trim().toLowerCase();
  let done=0,diff=0,shown=0;
  for(const c of cards){
    const st=status(c.s,read(c));
    done+=Number(st.done);diff+=Number(st.diff);
    c.row.dataset.done=st.done?'yes':'no'; c.row.dataset.diff=st.diff?'yes':'no';
    c.label.textContent=st.label; c.hint.textContent=st.hint;
    const match=[true,!st.done,st.done,st.diff,st.unknown][$('filter').selectedIndex];
    c.row.hidden=!match||![c.s.id,c.s.name,c.s.address,c.s.zone].join(' ').toLowerCase().includes(q);
    if(!c.row.hidden)shown++;
  }
  $('done').textContent=$('progress').value=done;
  $('sub').textContent='有差异 '+diff+' 家　当前显示 '+shown+' 家';
  $('none').hidden=shown>0;
}
function message(text,error=false){
  $('msg').dataset.error=error?'yes':'no';$('msg').textContent=text;
}
$('filter').onchange=refresh;
$('search').oninput=refresh;
$('list').oninput=()=>{dirty=true;refresh();message('有尚未备份的修改，离开前请导出 JSON。')};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
function download(content,mime,suffix){
  const link=document.createElement('a');
  const url=URL.createObjectURL(new Blob([content],{type:mime}));
  link.href=url;link.download='门店核验-'+key.slice(0,8)+'-'+today()+suffix;
  document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}
// CSV 每格加引号，再对公式起始字符（含全角、隐藏字符前缀）加单引号。
function cell(raw){
  let t=String(raw??'').replace(/\0/g,'');
  if(/^[\s\u200B-\u200F\u202A-\u202E\u2060-\u206F]*[=+@-]/.test(t.normalize('NFKC'))||/^[\t\r\n]/.test(t))t="'"+t;
  return '"'+t.replaceAll('"','""')+'"';
}
$('csv').onclick=()=>{
  const table=[['编号','门店','资料地址','参考人均','主来源','核对说明','人工地址核验','人工价格核验','核验日期','实际地址','核实人均','证据编号或链接','备注','核验进度','其他来源']];
  for(const c of cards){
    const s=c.s,v=read(c);
    table.push([s.id,s.name,s.address,s.price,s.url,s.note,v.a,v.p,v.date,v.actual,v.amount,v.proof,v.memo,status(s,v).label,s.more.join(' ')]);
  }
  download('\uFEFF'+table.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n','text/csv;charset=utf-8','.csv');
  message('已请求下载 CSV。需要继续编辑时，请另存 JSON 备份。');
};
$('save').onclick=()=>{
  download(JSON.stringify({version:1,key,rows:cards.map(read)},null,2),'application/json;charset=utf-8','.json');
  dirty=false;message('已请求下载 JSON，请确认备份已保存。');
};
$('load').onclick=()=>$('file').click();
$('file').onchange=async()=>{
  const file=$('file').files[0];$('file').value='';
  if(!file)return;
  try{
    if(file.size>4*1024*1024)throw Error();
    const backup=JSON.parse(await file.text());
    if(backup.version!==1||backup.key!==key||!Array.isArray(backup.rows)||backup.rows.length!==cards.length)throw Error();
    // 先校验全部记录，再覆盖当前表格。忽略文件中的任何额外字段。
    backup.rows.forEach((v,i)=>{
      if(!v||v.id!==shops[i].id||!options.includes(v.a)||!options.includes(v.p))throw Error();
      for(const k of fields)if(typeof v[k]!=='string'||v[k].length>limits[k])throw Error();
      if(v.date&&!/^\d{4}-\d{2}-\d{2}$/.test(v.date))throw Error();
    });
    if(dirty&&!confirm('导入将替换本页尚未备份的修改，是否继续？'))return;
    cards.forEach((c,i)=>{for(const k of fields)c.inputs[k].value=backup.rows[i][k]});
    $('filter').selectedIndex=0;$('search').value='';
    dirty=false;refresh();message('已导入本版清单备份，完成数已按表单重新计算。');
  }catch{message('导入失败。请使用同一版核验页导出的 JSON 备份，原记录已保留。',true)}
};
refresh();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    print("已生成", build(Path(__file__).resolve().parent).name)
