"""Static contact sheet: old picture beside new, with prompt + seed. Writes data/aigen/sheet.html."""
import html, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "aigen"
man = json.loads((OUT / "manifest.json").read_text())
cells = []
for k, j in man.items():
    old = (ROOT / "data" / "photos" / j["old"]).as_uri()
    new = (OUT / f"{k}.png").as_uri()
    cells.append(f"<div class=c><h3>{html.escape(j['title'])} <small>{k}</small></h3><div class=r><figure><img src='{old}'><figcaption>current</figcaption></figure>"
                 f"<figure><img src='{new}'><figcaption>AI · seed {j['seed']} · {j['secs']}s</figcaption></figure></div><p>{html.escape(j['prompt'])}</p></div>")
(OUT / "sheet.html").write_text("<meta charset=utf-8><style>body{font:14px sans-serif;background:#222;color:#eee;margin:16px}.c{display:inline-block;vertical-align:top;margin:8px;padding:8px;background:#333;border-radius:8px;max-width:560px}.r{display:flex;gap:8px}figure{margin:0}img{max-width:270px;max-height:270px;border-radius:6px;background:#888}p{font-size:11px;color:#aaa}small{color:#888}</style><h2>AI picture test</h2>" + "".join(cells))
print(OUT / "sheet.html")
