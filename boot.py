"""Temporary: fetch the two models, make the label vectors, and measure. Runs on GitHub's test machine only."""
import hashlib, io, json, math, re, sys, time, urllib.request, pathlib
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, "backend")
import onnxruntime as ort
from lastseen import closet, vision
OUT = pathlib.Path("out"); OUT.mkdir(exist_ok=True); M = pathlib.Path("m"); M.mkdir(exist_ok=True)
rep = {}
def get(url):
    r = urllib.request.Request(url, headers={"User-Agent": "ci"})
    return urllib.request.urlopen(r, timeout=120).read()
REPO = "Marqo/marqo-fashionSigLIP"
rev = json.loads(get(f"https://huggingface.co/api/models/{REPO}"))["sha"]; rep["rev"] = rev
base = f"https://huggingface.co/{REPO}/resolve/{rev}/"
names = {k: f"onnx/{k}.onnx" for k in ("vision_model", "vision_model_quantized", "vision_model_int8", "vision_model_q4", "vision_model_q4f16", "text_model")}
urls = {k: base + v for k, v in names.items()} | {"u2netp": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"}
rep["files"] = {}
for k, u in urls.items():
    try: b = get(u)
    except Exception as e: rep["files"][k] = str(e); continue
    (M / f"{k}.onnx").write_bytes(b); rep["files"][k] = {"url": u, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
tok = json.loads(get(base + "tokenizer.json"))
rep["tok"] = {k: tok.get(k) for k in ("normalizer", "pre_tokenizer", "post_processor", "padding", "truncation")}
rep["tok_model"] = {k: v for k, v in tok["model"].items() if k != "vocab"}
for f in ("preprocessor_config.json", "tokenizer_config.json", "config.json"):
    try: rep[f] = json.loads(get(base + f)) if f != "tokenizer_config.json" else {k: v for k, v in json.loads(get(base + f)).items() if "token" not in k or k.endswith("_token")}
    except Exception as e: rep[f] = str(e)
vocab = tok["model"]["vocab"]; score = {p: (i, s) for i, (p, s) in enumerate(vocab)}; unk = tok["model"]["unk_id"]
def encode(text, n=64):
    t = re.sub(r"[^\w\s]", "", text.lower()); s = "▁" + "▁".join(t.split())
    best = [(-1e9, 0, 0)] * (len(s) + 1); best[0] = (0, 0, 0)
    for e in range(1, len(s) + 1):
        for b in range(max(0, e - 20), e):
            p = s[b:e]; idx, sc = score.get(p, (unk, -100) if e - b == 1 else (None, None))
            if idx is not None and best[b][0] + sc > best[e][0]: best[e] = (best[b][0] + sc, b, idx)
    ids = []; e = len(s)
    while e: ids.append(best[e][2]); e = best[e][1]
    ids = ids[::-1][: n - 1] + [1]
    return ids + [1] * (n - len(ids))
rep["enc"] = {t: [vocab[i][0] for i in encode(t)[:12]] for t in ("a pair of denim jeans", "a kurta")}
ts = ort.InferenceSession(str(M / "text_model.onnx"))
rep["text_io"] = [[(i.name, i.shape, i.type) for i in ts.get_inputs()], [(o.name, o.shape) for o in ts.get_outputs()]]
def text(p):
    feed = {ts.get_inputs()[0].name: np.array([encode(p)], dtype=np.int64)}
    for i in ts.get_inputs()[1:]: feed[i.name] = np.ones((1, 64), dtype=np.int64)
    v = next(o for o in ts.run(None, feed) if o.ndim == 2)[0]; return v / np.linalg.norm(v)
L = json.loads(vision.LABELS.read_text())
prompts = [x[-1] for k in ("types", "patterns", "other") for x in L[k]]
cols = list(closet.COLOURS)
def bank(ps):
    out = []
    for p in ps:
        v = sum(text(t.format(p)) for t in ("{}", "a photo of {}", "a product photo of {} on a plain background")); out.append(v / np.linalg.norm(v))
    return np.stack(out)
V = bank(prompts); C = bank([f"{c} clothing" for c in cols])
np.save(OUT / "closet_labels.npy", V.astype(np.float16))
nt = len(L["types"]); np_ = len(L["patterns"])
# data
rows = []
for off in range(0, 44000, 2200):
    try:
        d = json.loads(get(f"https://datasets-server.huggingface.co/rows?dataset=Marqo%2FKAGL&config=default&split=data&offset={off}&length=20"))
        rows += [r["row"] for r in d["rows"]]
    except Exception as e: rep.setdefault("rows_err", []).append(str(e))
rep["n_rows"] = len(rows); rep["row0"] = {k: v for k, v in rows[0].items() if k != "image"} if rows else None
T = {"Tshirts": ("tops", "T-shirt"), "Shirts": ("tops", "Shirt"), "Tops": ("tops", "Blouse"), "Kurtas": ("tops", "Kurta"), "Sweaters": ("tops", "Sweater"), "Sweatshirts": ("tops", "Sweatshirt"),
 "Jeans": ("bottoms", "Jeans"), "Trousers": ("bottoms", "Trousers"), "Track Pants": ("bottoms", "Joggers"), "Shorts": ("bottoms", "Shorts"), "Skirts": ("bottoms", "Skirt"), "Leggings": ("bottoms", "Leggings"), "Capris": ("bottoms", None),
 "Jackets": ("outerwear", "Jacket"), "Blazers": ("outerwear", "Blazer"), "Casual Shoes": ("footwear", "Sneakers"), "Sports Shoes": ("footwear", "Running shoes"), "Formal Shoes": ("footwear", "Formal shoes"), "Heels": ("footwear", "Heels"),
 "Sandals": ("footwear", "Sandals"), "Flip Flops": ("footwear", "Flip-flops"), "Flats": ("footwear", None), "Sports Sandals": ("footwear", "Sandals"), "Caps": ("hats-scarves", "Cap"), "Scarves": ("hats-scarves", "Scarf"), "Dresses": ("clothing", "Dress"), "Sarees": ("clothing", "Saree"), "Socks": ("clothing", "Socks"), "Ties": ("clothing", "Tie"), "Belts": ("clothing", "Belt"),
 "Watches": ("other", None), "Handbags": ("other", None), "Backpacks": ("other", None)}
data = []
for r in rows:
    key = next((str(v) for v in r.values() if str(v) in T), None)
    if not key: continue
    try: im = Image.open(io.BytesIO(get(r["image"]["src"]))).convert("RGB")
    except Exception as e: rep.setdefault("img_err", []).append(str(e)[:80]); continue
    data.append((key, str(r.get("baseColour") or r.get("color") or ""), im))
rep["n_eval"] = len(data)
u2 = vision.session(M / "u2netp.onnx")
sheet = Image.new("RGB", (6 * 240, 6 * 130), (239, 235, 227)); cutouts = []; tcut = []
for n, (key, col, im) in enumerate(data):
    t = time.perf_counter(); m = closet.tidy(vision.outline(u2, im)); 
    try: c = closet.cut(im, m)
    except ValueError: c = None
    tcut.append(time.perf_counter() - t); cutouts.append(c)
    if n % max(1, len(data) // 36) == 0 and n // max(1, len(data) // 36) < 36 and c:
        k = n // max(1, len(data) // 36); x, y = (k % 6) * 240, (k // 6) * 130
        a = im.copy(); a.thumbnail((115, 120)); sheet.paste(a, (x + 2, y + 4)); b = c.resize((115, 115)); sheet.paste(b, (x + 120, y + 6), b)
sheet.save(OUT / "sheet.jpg", quality=80); rep["cut_ms_median"] = float(np.median(tcut) * 1000) if tcut else None
def ev(name, src):
    s = vision.session(M / f"{name}.onnx"); ok = {"cat": 0, "type": 0, "type3": 0, "ntype": 0, "conf": []}; tt = []; miss = {}; per = {}
    colhit = [0, 0, 0]
    for (key, col, im), c in zip(data, cutouts):
        if src == "cut" and c is not None: x = Image.new("RGB", c.size, (255, 255, 255)); x.paste(c, (0, 0), c)
        else: x = im; 
        if src == "square": q = max(im.size); x = Image.new("RGB", (q, q), im.getpixel((0, 0))); x.paste(im, ((q - im.width) // 2, (q - im.height) // 2))
        t = time.perf_counter(); v = vision.embed(s, x); tt.append(time.perf_counter() - t)
        sims = 100 * (V @ v); ty = sims[:nt]; ot = sims[nt + np_:]
        want_cat, want = T[key]; order = ty.argsort()[::-1]
        got_cat = "other" if ot.max() > ty.max() else L["types"][order[0]][1]
        ok["cat"] += got_cat == want_cat
        per.setdefault(want_cat, [0, 0]); per[want_cat][1] += 1; per[want_cat][0] += got_cat == want_cat
        if want:
            ok["ntype"] += 1; ok["type"] += L["types"][order[0]][0] == want; ok["type3"] += want in [L["types"][i][0] for i in order[:3]]
            if L["types"][order[0]][0] != want: kk = f"{want}->{L['types'][order[0]][0]}"; miss[kk] = miss.get(kk, 0) + 1
        if col:
            g = col.lower().replace("navy blue", "navy").replace("off white", "cream"); 
            if g in cols:
                colhit[2] += 1; colhit[0] += cols[int((C @ v).argmax())] == g; colhit[1] += (closet.colour_of(c) if c else "") == g
    n = len(data)
    return {"n": n, "category": ok["cat"] / n, "type": ok["type"] / max(1, ok["ntype"]), "type_top3": ok["type3"] / max(1, ok["ntype"]), "per": per, "ms": float(np.median(tt) * 1000), "miss": dict(sorted(miss.items(), key=lambda z: -z[1])[:14]), "colour_model_px_n": colhit}
rep["eval"] = {}
if data:
    for name in ("vision_model", "vision_model_quantized", "vision_model_q4"):
        for src in ("photo", "cut"):
            try: rep["eval"][f"{name}/{src}"] = ev(name, src)
            except Exception as e: rep["eval"][f"{name}/{src}"] = repr(e)[:300]
(OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
