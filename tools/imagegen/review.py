"""Review page for the AI pictures: keep / redo per picture. Local only (127.0.0.1:8772).

  .venv\\Scripts\\python.exe review.py      then open http://127.0.0.1:8772/
Decisions are saved to data/aigen/decisions.json. "Redo" ones are remade by `gen.py --redo-marked`.
Nothing here touches the live database; swap.py does that after you are done.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "aigen"
DEC = OUT / "decisions.json"


def jload(p, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return d


PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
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
 for(const[id,j] of Object.entries(M)){const d=D[id]||'';if(k&&j.kind!=k)continue;if(s==='undecided'?d:s&&d!==s)continue;
  if(++n>300)continue;const c=document.createElement('div');c.className='c '+j.kind+' '+d;
  c.innerHTML=`<div class=pair>${j.old?`<figure><img loading=lazy src="/old/${j.old}"><figcaption>current</figcaption></figure>`:''}<figure class="${j.old?'':'only'}"><img loading=lazy src="/img/${id}.jpg"><figcaption>AI · seed ${j.seed}</figcaption></figure></div>
  <div class=t>${j.title}${j.photo_ids.length?'':' <small>(new)</small>'}</div><div class=p>${j.prompt}</div>
  <div class=row><button class="${d==='keep'?'on':''}" data-id=${id} data-v=keep>Keep</button><button class="red ${d==='redo'?'on':''}" data-id=${id} data-v=redo>Redo</button></div>`;g.appendChild(c)}
 document.getElementById('n').textContent=`${Object.keys(M).length} made · ${cnt.keep||0} keep · ${cnt.redo||0} redo · showing ${Math.min(n,300)} of ${n}`}
const kk=document.getElementById('k'),ss=document.getElementById('s');kk.onchange=ss.onchange=draw;
async function set(id,v){D[id]=D[id]===v?'':v;if(!D[id])delete D[id];await fetch('/decide',{method:'POST',body:JSON.stringify({id,v:D[id]||''})})}
g.onclick=async e=>{const b=e.target.closest('button');if(!b)return;await set(b.dataset.id,b.dataset.v);draw()};
document.getElementById('ka').onclick=async()=>{const ids=[...g.querySelectorAll('.c:not(.keep):not(.redo) button[data-v=keep]')].map(b=>b.dataset.id);
 await fetch('/decide',{method:'POST',body:JSON.stringify({ids,v:'keep'})});await load()};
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
            return self.send(PAGE, "text/html; charset=utf-8")
        if p == "/manifest":
            return self.send(json.dumps(jload(OUT / "manifest.json", {})))
        if p == "/decisions":
            return self.send(json.dumps(jload(DEC, {})))
        f = None
        if p.startswith("/img/"):
            f = OUT / "img" / Path(p[5:]).name
        elif p.startswith("/old/"):
            f = ROOT / "data" / "photos" / Path(p[5:]).name
        if f and f.is_file():
            return self.send(f.read_bytes(), "image/png" if f.suffix == ".png" else "image/jpeg")
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        d = jload(DEC, {})
        for i in b.get("ids") or [b.get("id")]:
            if not i:
                continue
            if b.get("v"):
                d[i] = b["v"]
            else:
                d.pop(i, None)
        DEC.write_text(json.dumps(d, indent=1), encoding="utf-8")
        self.send("{}")


if __name__ == "__main__":
    print("Review page: http://127.0.0.1:8772/  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", 8772), H).serve_forever()
