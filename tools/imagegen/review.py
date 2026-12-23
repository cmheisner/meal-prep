"""Review page for the AI pictures: keep / redo per picture. Local only (127.0.0.1:8772).

  .venv\\Scripts\\python.exe review.py      then open http://127.0.0.1:8772/
The page shows one picture at a time, big, beside the one it replaces: Keep or Redo saves and goes on to the next,
Back goes to the last one again (keys: K keep, R redo, left arrow / Backspace back, right arrow skip).
http://127.0.0.1:8772/grid is the older page with every picture in a grid.
Decisions are saved to data/aigen/decisions.json. "Redo" ones are remade by `gen.py --redo-marked`.
Nothing here touches the live database; swap.py does that after you are done.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from jsonfile import jload, locked, write_json

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("MEALPREP_DATA_DIR") or ROOT / "data")
OUT = DATA / "aigen"
DEC = OUT / "decisions.json"


GRID = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>AI picture review</title><style>
body{font:14px system-ui,sans-serif;background:#1c1c1e;color:#eee;margin:0}
header{position:sticky;top:0;background:#111;padding:8px 12px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;z-index:5}
button,select{font:inherit;padding:6px 10px;border-radius:6px;border:1px solid #555;background:#333;color:#eee;cursor:pointer}
button.on{background:#2d7;color:#000;border-color:#2d7} button.red.on{background:#e53;color:#fff;border-color:#e53}
#g{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px;padding:10px}
.c{background:#2a2a2c;border-radius:8px;padding:8px}.c.keep{outline:2px solid #2d7}.c.redo{outline:2px solid #e53}
.pair{display:flex;gap:6px}.pair figure{margin:0;flex:1;min-width:0}.pair img{width:100%;aspect-ratio:1;object-fit:contain;background:#999;border-radius:6px}
.cover .pair img{aspect-ratio:16/9;object-fit:cover}.pair .only img{aspect-ratio:1}
figcaption{font-size:10px;color:#999;text-align:center}.t{font-weight:600;margin:4px 0}.p{font-size:10px;color:#999;max-height:3.6em;overflow:hidden}
.row{display:flex;gap:6px;margin-top:6px}.row button{flex:1}
</style><header><b>AI pictures</b>
<select id=k><option value="">all</option><option>cover</option><option>item</option></select>
<select id=s><option value="">any state</option><option value=undecided>undecided</option><option>keep</option><option>redo</option></select>
<span id=n></span><button id=ka>Keep all shown that are undecided</button></header><div id=g></div>
<script>
let D={},M={};const g=document.getElementById('g');
async function load(){M=await (await fetch('/manifest')).json();D=await (await fetch('/decisions')).json();draw()}
function draw(){const k=kk.value,s=ss.value;g.innerHTML='';let n=0,cnt={keep:0,redo:0};
 for(const id in D)cnt[D[id]]=(cnt[D[id]]||0)+1;
 const inUse=([id,j])=>!D[id]&&j.photo_ids.length?1:0,left=Object.entries(M).filter(inUse).length;
 const all=Object.entries(M);if(s==='undecided')all.sort((a,b)=>inUse(b)-inUse(a));
 for(const[id,j] of all){const d=D[id]||'';if(k&&j.kind!=k)continue;if(s==='undecided'?d:s&&d!==s)continue;
  if(++n>300)continue;const c=document.createElement('div');c.className='c '+j.kind+' '+d;
  c.innerHTML=`<div class=pair>${j.old?`<figure><img loading=lazy src="/old/${j.old}"><figcaption>current</figcaption></figure>`:''}<figure class="${j.old?'':'only'}"><img loading=lazy src="/img/${id}.jpg"><figcaption>AI · seed ${j.seed}</figcaption></figure></div>
  <div class=t>${j.title}${j.photo_ids.length?'':' <small>(new)</small>'}</div><div class=p>${j.prompt}</div>
  <div class=row><button class="${d==='keep'?'on':''}" data-id=${id} data-v=keep>Keep</button><button class="red ${d==='redo'?'on':''}" data-id=${id} data-v=redo>Redo</button></div>`;g.appendChild(c)}
 document.getElementById('n').textContent=`${Object.keys(M).length} made · ${cnt.keep||0} keep · ${cnt.redo||0} redo · ${left} in use left · showing ${Math.min(n,300)} of ${n}`}
const kk=document.getElementById('k'),ss=document.getElementById('s');kk.onchange=ss.onchange=draw;
async function set(id,v){D[id]=D[id]===v?'':v;if(!D[id])delete D[id];await fetch('/decide',{method:'POST',body:JSON.stringify({id,v:D[id]||''})})}
g.onclick=async e=>{const b=e.target.closest('button');if(!b)return;await set(b.dataset.id,b.dataset.v);draw()};
document.getElementById('ka').onclick=async()=>{const ids=[...g.querySelectorAll('.c:not(.keep):not(.redo) button[data-v=keep]')].map(b=>b.dataset.id);
 await fetch('/decide',{method:'POST',body:JSON.stringify({ids,v:'keep'})});await load()};
load()</script>"""


ONE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>AI picture review</title><style>
html,body{height:100%}body{font:15px system-ui,sans-serif;background:#1c1c1e;color:#eee;margin:0;display:flex;flex-direction:column}
header{background:#111;padding:8px 12px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
button,select{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid #555;background:#333;color:#eee;cursor:pointer}
button:disabled{opacity:.4;cursor:default}
#keep{background:#1a5;border-color:#2d7;color:#fff}#redo{background:#b32;border-color:#e53;color:#fff}
#keep.on{outline:3px solid #fff}#redo.on{outline:3px solid #fff}
main{flex:1;display:flex;flex-direction:column;min-height:0;padding:10px 14px;gap:8px}
h1{margin:0;font-size:24px}.st{font-size:13px;color:#aaa}.p{font-size:12px;color:#999}
.pair{flex:1;display:flex;gap:12px;min-height:0}.pair figure{margin:0;flex:1;display:flex;flex-direction:column;min-width:0;min-height:0}
.pair img{flex:1;min-height:0;width:100%;object-fit:contain;background:#999;border-radius:8px}
figcaption{text-align:center;color:#aaa;font-size:13px;padding-top:4px}
.bar{display:flex;gap:10px;justify-content:center}.bar button{min-width:120px;font-size:17px}
a{color:#8cf}
</style><header><b>AI pictures</b>
<select id=k><option value="">covers and foods</option><option value=cover>covers</option><option value=item>foods</option></select>
<select id=s><option value=undecided>undecided</option><option value="">all</option><option>keep</option><option>redo</option></select>
<span id=n class=st></span><span style="flex:1"></span><a href="/grid">grid view</a></header>
<main><div><h1 id=t></h1><div id=sub class=st></div></div>
<div class=pair><figure id=of><img id=oi><figcaption>current picture</figcaption></figure><figure><img id=ai><figcaption id=ac>AI picture</figcaption></figure></div>
<div id=pr class=p></div>
<div class=bar><button id=back>&larr; Back</button><button id=keep>Keep (K)</button><button id=redo>Redo (R)</button><button id=skip>Skip &rarr;</button></div></main>
<script>
let D={},M={},L=[],i=0,hist=[];const $=x=>document.getElementById(x);
async function load(){M=await (await fetch('/manifest')).json();D=await (await fetch('/decisions')).json();list()}
function list(){const k=$('k').value,s=$('s').value;
 L=Object.keys(M).filter(id=>{const d=D[id]||'';return (!k||M[id].kind===k)&&(s==='undecided'?!d:!s||d===s)});
 if(s==='undecided')L.sort((a,b)=>used(b)-used(a));i=0;hist=[];show()}
function used(id){return M[id].photo_ids.length?1:0}
function count(){let c={keep:0,redo:0};for(const id in D)c[D[id]]=(c[D[id]]||0)+1;
 const left=Object.keys(M).filter(id=>!D[id]);
 $('n').textContent=`${Object.keys(M).length} pictures · ${c.keep} keep · ${c.redo} redo · ${left.length} undecided · ${left.filter(used).length} in use left`}
function show(){count();$('back').disabled=!hist.length;
 if(i>=L.length){$('t').textContent=L.length?'All done in this list':'Nothing in this list';$('sub').textContent='Pick another list above, or Back to check the last one.';
  $('of').style.display='none';$('ai').removeAttribute('src');$('ac').textContent='';$('pr').textContent='';$('keep').disabled=$('redo').disabled=$('skip').disabled=true;return}
 const id=L[i],j=M[id],d=D[id]||'';$('keep').disabled=$('redo').disabled=$('skip').disabled=false;
 $('t').textContent=j.title;
 $('sub').textContent=`${j.kind==='cover'?'Recipe cover':'Single food'} · ${id} · ${j.photo_ids.length?j.photo_ids.length+' photo row(s) use it':'new, for the library only'} · ${i+1} of ${L.length} in this list`+(d?` · marked ${d}`:'');
 $('of').style.display=j.old?'':'none';if(j.old)$('oi').src='/old/'+j.old;
 $('ai').src='/img/'+id+'.jpg?'+(j.attempt||0);$('ac').textContent=`AI picture · seed ${j.seed}`;$('pr').textContent=j.prompt;
 $('keep').className=d==='keep'?'on':'';$('redo').className=d==='redo'?'on':'';
 if(L[i+1]){new Image().src='/img/'+L[i+1]+'.jpg?'+(M[L[i+1]].attempt||0);if(M[L[i+1]].old)new Image().src='/old/'+M[L[i+1]].old}}
async function decide(v){if(i>=L.length)return;const id=L[i];D[id]=v;
 await fetch('/decide',{method:'POST',body:JSON.stringify({id,v})});hist.push(i);i++;show()}
function skip(){if(i<L.length){hist.push(i);i++;show()}}
function back(){if(hist.length){i=hist.pop();show()}}
$('keep').onclick=()=>decide('keep');$('redo').onclick=()=>decide('redo');$('skip').onclick=skip;$('back').onclick=back;
$('k').onchange=$('s').onchange=list;
document.onkeydown=e=>{if(e.target.tagName==='SELECT')return;const k=e.key.toLowerCase();
 if(k==='k')decide('keep');else if(k==='r')decide('redo');else if(k==='arrowleft'||k==='backspace'){e.preventDefault();back()}else if(k==='arrowright')skip()};
load()</script>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/":
            return self.send(ONE, "text/html; charset=utf-8")
        if p == "/grid":
            return self.send(GRID, "text/html; charset=utf-8")
        if p == "/manifest":
            return self.send(json.dumps(jload(OUT / "manifest.json", {})))
        if p == "/decisions":
            return self.send(json.dumps(jload(DEC, {})))
        f = None
        if p.startswith("/img/"):
            f = OUT / "img" / Path(p[5:]).name
        elif p.startswith("/old/"):
            f = DATA / "photos" / Path(p[5:]).name
        if f and f.is_file():
            return self.send(f.read_bytes(), "image/png" if f.suffix == ".png" else "image/jpeg")
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        with locked(DEC):  # other clicks, and gen.py taking a remade picture's mark off
            d = jload(DEC, {})
            for i in b.get("ids") or [b.get("id")]:
                if not i:
                    continue
                if b.get("v"):
                    d[i] = b["v"]
                else:
                    d.pop(i, None)
            write_json(DEC, d)
        self.send("{}")


if __name__ == "__main__":
    print("Review page: http://127.0.0.1:8772/  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", 8772), H).serve_forever()
