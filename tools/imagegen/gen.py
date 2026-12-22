"""Local FLUX.1-schnell image generator (NF4, fits 8 GB). Run with tools/imagegen/.venv.

  python gen.py                 # everything not yet made (resumes where it stopped)
  python gen.py --limit 20      # at most 20 new pictures (a batch)
  python gen.py --redo-marked   # remake the pictures marked "redo" in the review page (new seed)
  python gen.py --only cover-2 item-turkey --redo   # remake specific pictures
  python gen.py --remote USER@HOST   # make them on a shared GPU box instead (its imagegen-mcp, model schnell)
--remote talks to `imagegen-mcp` over ssh (key: --key, default ~/.ssh/imagegen_key; USER@HOST can also come from
the IMAGEGEN_HOST environment variable). It always asks for model "schnell" (Apache 2.0) and stops if the box
answers with any other model. Text-to-image only: never touch shipped pictures with the box's edit_image.
Outputs go to data/aigen/ (git-ignored): img/<id>.jpg, manifest.json. data/aigen/overrides.json
({id: prompt}) replaces a prompt. Needs data/aigen/ingredients_raw.json (TheMealDB's name list, fetched once).
"""
import argparse, io, json, os, re, sqlite3, subprocess, time, urllib.parse, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "aigen"
IMG = OUT / "img"
MANIFEST = OUT / "manifest.json"
DECISIONS = OUT / "decisions.json"
OVERRIDES = OUT / "overrides.json"
MODEL = "unsloth/FLUX.1-schnell"  # ungated mirror of black-forest-labs/FLUX.1-schnell (Apache 2.0)

STAPLES = re.compile(r"\b(salt|pepper|water|oil|sugar|flour|butter|spray|seasoning|broth|stock|vinegar|cornstarch|baking|vanilla|optional)\b", re.I)
COVER_STYLE = ("{dish}, made at home, served on a plate on a plain wooden table, natural window light, "
               "slightly overhead angle, shallow depth of field, realistic amateur food photo, true-to-life colors")
ITEM_STYLE = ("{what}, centered, on a plain light grey background, soft even daylight, "
              "realistic product photo, true-to-life colors, no text, no writing, no logo, no props")

FIX = {"Gruy\ufffdre": "Gruyère", "Pre-fried Teque\ufffdos": "Pre-fried Tequeños", "Sirop De Li\ufffdge": "Sirop de Liège",
       "Smoky A\ufffdoli": "Smoky Aioli", "jam\ufffdn ib\ufffdrico": "jamón ibérico", "v\ufffdsterbottensost cheese": "Västerbottensost cheese"}
SKIP = {"Water", "Boiling Water", "Cold Water", "Warm Water", "Hail", "Ice Cubes"}
SPECIFIC = {  # names that FLUX draws as the wrong thing (a live turkey...) -> what to show
    "Turkey": "a few slices of roast turkey breast", "Turkey Ham": "a few slices of turkey ham",
    "Turkey Mince": "a heap of raw minced turkey meat", "Turkey Neck": "a raw turkey neck piece, skinned",
    "Smoked Turkey Neck": "a smoked turkey neck piece", "Chicken": "a raw whole chicken, plucked, as sold in a shop",
    "Duck": "a raw whole duck, plucked, as sold in a butcher shop", "Duck Legs": "two raw duck legs",
    "Lamb": "a raw lamb shoulder cut", "Goat Meat": "a pile of raw cubed goat meat", "Pork": "a raw pork loin cut",
    "Beef": "a raw beef steak cut", "Veal": "a raw veal cutlet", "Doner Meat": "sliced doner kebab meat",
    "Shredded Meat": "a heap of shredded cooked meat", "Egg": "a single brown egg", "Eggs": "three brown eggs",
    "Cheese": "a block of yellow cheese with a slice cut off", "Fries": "a heap of french fries",
    "Toast": "two slices of toast", "Rice": "a small heap of uncooked white rice", "Oil": "a bottle of cooking oil",
    "Salt": "a small heap of table salt", "Pepper": "a small heap of ground black pepper",
    "Seeds": "a small heap of mixed seeds", "Raw Vegetables": "a few mixed raw vegetables",
    "Vegetables": "a few mixed vegetables", "Seasoning": "a small heap of seasoning mix", "Water": "a clear glass of water", "Boiling Water": "a clear glass of water",
    "Cold Water": "a clear glass of water", "Warm Water": "a clear glass of water", "Ice Cubes": "a small heap of ice cubes", "Hail": "a small heap of ice cubes",
}
BOWL = re.compile(r"(powder|spice|flour|sugar|seasoning|paste|sauce|extract|essence|stock|gravy|jam|honey|syrup|mustard|"
                  r"molasses|treacle|dip|salsa|relish|curry|masala|dressing|brine|puree|pulp|custard|cream|yogurt|yoghurt|"
                  r"salt|spices|colouring|crumbs|cocoa|starch|semolina|cornmeal|grits|oats|yeast|gelatin|gelatine|tahini|nutella)$", re.I)
LIQUID = re.compile(r"(oil|juice|milk|vinegar|wine|beer|rum|cider|brandy|sherry|sake|mirin|stout|water|cordial|marnier|millk)$", re.I)


def db():
    return sqlite3.connect(f"file:{ROOT/'data'/'mealprep.db'}?mode=ro", uri=True)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "x"


def cover_prompt(title, ings):
    keep = []
    for i in ings:
        i = re.sub(r"\(.*?\)", "", i).strip().lower()
        if i and not STAPLES.search(i) and i not in keep:
            keep.append(i)
    main = ", ".join(keep[:4])
    return COVER_STYLE.format(dish=f"{title} ({main})" if main else title)


def item_prompt(name):
    name = FIX.get(name, name)
    if name in SPECIFIC:
        what = SPECIFIC[name]
    elif LIQUID.search(name):
        what = f"a plain clear glass bottle of {name.lower()}, no label"
    elif BOWL.search(name):
        what = f"a small plain white bowl of {name.lower()}"
    else:
        what = f"a single {name.lower()}"
    return ITEM_STYLE.format(what=what)


def build_jobs():
    c = db()
    jobs = []
    for pid, rid, title, fn in c.execute(
            "select p.id,r.id,r.title,p.filename from photos p join recipes r on r.id=p.recipe_id "
            "where p.source_url like '%themealdb%' and coalesce(p.item_key,'')='' order by p.id").fetchall():
        ings = [r[0] for r in c.execute("select item from ingredients where recipe_id=? and coalesce(is_alt,0)=0", (rid,))]
        jobs.append(dict(id=f"cover-{pid}", kind="cover", photo_ids=[pid], old=fn, w=1024, h=576, title=title,
                         prompt=cover_prompt(title, ings)))
    rows = {}  # ingredient name -> photo rows using it
    for pid, url, fn in c.execute("select id,source_url,filename from photos where source_url like '%themealdb.com/images/ingredients%'"):
        n = urllib.parse.unquote(url.rsplit("/", 1)[-1]).replace("-Small.png", "").strip()
        rows.setdefault(n, []).append((pid, fn))
    names = [m["strIngredient"].strip() for m in json.load(open(OUT / "ingredients_raw.json", encoding="utf-8"))["meals"] if m.get("strIngredient")]
    by_slug = {}  # names that differ only by case/punctuation share one picture
    for n in sorted(set(names) | set(rows), key=lambda n: (n not in rows, n.lower())):  # foods in use first
        if n in rows or n not in SKIP:
            by_slug.setdefault(slug(n), []).append(n)
    for sl, group in by_slug.items():
        n = group[0]
        r = [x for g in group for x in rows.get(g, [])]
        jobs.append(dict(id=f"item-{sl}", kind="item", name=FIX.get(n, n), src_names=group, photo_ids=[p for p, _ in r],
                         old=r[0][1] if r else "", w=640, h=640, title=FIX.get(n, n), prompt=item_prompt(n)))
    return jobs


def load_pipe():
    import torch
    from diffusers import FluxPipeline, FluxTransformer2DModel, BitsAndBytesConfig as DBnB
    from transformers import T5EncoderModel, BitsAndBytesConfig as TBnB
    q = dict(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
    tr = FluxTransformer2DModel.from_pretrained(MODEL, subfolder="transformer", quantization_config=DBnB(**q), torch_dtype=torch.bfloat16)
    t5 = T5EncoderModel.from_pretrained(MODEL, subfolder="text_encoder_2", quantization_config=TBnB(**q), torch_dtype=torch.bfloat16)
    pipe = FluxPipeline.from_pretrained(MODEL, transformer=tr, text_encoder_2=t5, torch_dtype=torch.bfloat16)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    return pipe


class Remote:
    """One imagegen-mcp session over ssh (stdio MCP), asked for one picture at a time."""
    def __init__(self, host, key):
        self.ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30", "-i", key, host, "imagegen-mcp"]
        self.p = subprocess.Popen(self.ssh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.n = 0
        self.call("initialize", dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="meal-prep-gen", version="1")))
        self.p.stdin.write(json.dumps(dict(jsonrpc="2.0", method="notifications/initialized", params={})) + "\n"); self.p.stdin.flush()

    def call(self, method, params):
        self.n += 1
        self.p.stdin.write(json.dumps(dict(jsonrpc="2.0", id=self.n, method=method, params=params)) + "\n"); self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("the imagegen box closed the connection")
            m = json.loads(line) if line.strip() else {}
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"].get("message", m["error"]))
                return m["result"]

    def make(self, prompt, w, h, seed):
        r = self.call("tools/call", dict(name="generate_image", arguments=dict(
            prompt=prompt, model="schnell", width=w, height=h, seed=seed, count=1)))
        text = next((c["text"] for c in r.get("content", []) if c.get("type") == "text"), "")
        if r.get("isError"):
            raise RuntimeError(text[:300] or "generate_image failed")
        info = json.loads(text)
        if info["settings"]["model"] != "schnell":  # anything else isn't licensed for the paid app
            raise SystemExit(f"stopped: the box made it with {info['settings']['model']!r}, not schnell")
        iid = info["images"][0]["image_id"]
        png = subprocess.run(self.ssh + ["fetch", iid], capture_output=True, check=True).stdout  # full-size PNG
        from PIL import Image
        return Image.open(io.BytesIO(png))

    def close(self):
        self.p.kill()


def jload(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--redo-marked", action="store_true")
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--redo", action="store_true", help="with --only: remake even if it exists")
    ap.add_argument("--remote", nargs="?", const=os.environ.get("IMAGEGEN_HOST", ""), default=None, metavar="USER@HOST",
                    help="make the pictures on a shared GPU box's imagegen-mcp (model schnell) instead of this PC")
    ap.add_argument("--key", default=str(Path.home() / ".ssh" / "imagegen_key"), help="ssh key for --remote")
    a = ap.parse_args()
    if a.remote == "":
        ap.error("--remote needs USER@HOST (or set IMAGEGEN_HOST)")
    IMG.mkdir(parents=True, exist_ok=True)
    man, dec, ovr = jload(MANIFEST, {}), jload(DECISIONS, {}), jload(OVERRIDES, {})
    redo = {k for k, v in dec.items() if v == "redo"} if a.redo_marked else (set(a.only) if a.redo else set())
    todo = []
    for j in build_jobs():
        if a.only and j["id"] not in a.only:
            continue
        if a.redo_marked and j["id"] not in redo:
            continue
        if j["id"] in redo or not (IMG / f"{j['id']}.jpg").exists():
            todo.append(j)
    if a.limit:
        todo = todo[:a.limit]
    print(len(todo), "to make", flush=True)
    if not todo:
        return
    if a.remote:
        box = Remote(a.remote, a.key)
    else:
        import torch
        pipe = load_pipe()
    for n, j in enumerate(todo, 1):
        attempt = man.get(j["id"], {}).get("attempt", 0) + 1 if j["id"] in redo else 0
        seed = (zlib.crc32(j["id"].encode()) + attempt * 1000) % 2**31
        prompt = ovr.get(j["id"], j["prompt"])
        t = time.time()
        if a.remote:
            for tries in range(5):  # the box is shared: a full queue or a dropped link waits and tries again
                try:
                    img = box.make(prompt, j["w"], j["h"], seed); break
                except (RuntimeError, subprocess.CalledProcessError, OSError) as e:
                    if tries == 4:
                        raise
                    print(f"  {j['id']}: {e}; trying again in {30 * (tries + 1)} s", flush=True)
                    time.sleep(30 * (tries + 1))
                    try:
                        box.close(); box = Remote(a.remote, a.key)
                    except Exception:
                        pass
        else:
            img = pipe(prompt, width=j["w"], height=j["h"], num_inference_steps=4, guidance_scale=0.0, max_sequence_length=128,
                       generator=torch.Generator("cpu").manual_seed(seed)).images[0]
        img.convert("RGB").save(IMG / f"{j['id']}.jpg", quality=90)
        man[j["id"]] = dict(j, prompt=prompt, seed=seed, attempt=attempt, secs=round(time.time() - t, 1),
                            made_on="remote" if a.remote else "pc")
        MANIFEST.write_text(json.dumps(man, indent=1), encoding="utf-8")
        if j["id"] in redo and dec.get(j["id"]) == "redo":
            dec.pop(j["id"]); DECISIONS.write_text(json.dumps(dec, indent=1), encoding="utf-8")
        print(f"[{n}/{len(todo)}] {j['id']} {man[j['id']]['secs']}s", flush=True)
    if a.remote:
        box.close()


if __name__ == "__main__":
    main()
