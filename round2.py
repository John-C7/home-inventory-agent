import pathlib
src = pathlib.Path("boot.py").read_text()
head, tail = src.split("u2 = vision.session(M")
head = head.replace('prompts = [x[-1] for k in ("types", "patterns", "other") for x in L[k]]', 'prompts = [x[-1] for k in vision.KINDS for x in L[k]]').replace('"vision_model", "vision_model_quantized", "vision_model_int8", "vision_model_q4", "vision_model_q4f16", "text_model"','"vision_model_q4", "text_model"').replace('C = bank([f"{c} clothing" for c in cols])','C = V[-len(cols):]')
exec(head)
u2 = vision.session(M / "u2netp.onnx"); s = vision.session(M / "vision_model_q4.onnx")
from collections import Counter
rng = np.random.default_rng(3)
cuts = []
for key, col, im in data:
    try: cuts.append((key, col, closet.cut(im, closet.tidy(vision.outline(u2, im)))))
    except ValueError: pass
def bg(kind, n=900):
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    if kind == "wall": b = np.array([214, 206, 192]) + (y / n * 22)[..., None] - (x / n * 14)[..., None] + rng.normal(0, 3, (n, n, 1))
    if kind == "sheet": 
        f = sum(np.sin((x * a + y * c) / 60 + d) for a, c, d in rng.uniform(-1.5, 1.5, (5, 3))); b = np.array([232, 230, 226]) + (f * 7)[..., None] + rng.normal(0, 3, (n, n, 1))
    if kind == "wood": 
        f = np.sin(y / 7 + 3 * np.sin(x / 130)) * 9 + np.sin(y / 31) * 8 - 38 * ((y % 150) < 3); b = np.array([150, 108, 70]) + f[..., None] + rng.normal(0, 5, (n, n, 1))
    if kind == "bedspread":
        c = (((x // 60).astype(int) + (y // 60).astype(int)) % 3); pal = np.array([[180, 70, 70], [235, 225, 205], [70, 90, 130]]); b = pal[c] + rng.normal(0, 5, (n, n, 1))
    return Image.fromarray(np.clip(b, 0, 255).astype(np.uint8))
def scene(c, kind, ang=None, light=None, sc=None):
    n = 900; b = bg(kind); g = c.rotate(rng.uniform(-9, 9) if ang is None else ang, resample=Image.BICUBIC, expand=True); w = int(n * (rng.uniform(.6, .85) if sc is None else sc)); g = g.resize((w, w), Image.LANCZOS)
    a = g.getchannel("A"); px = (n - w) // 2 + int(rng.integers(-30, 30)); py = (n - w) // 2 + int(rng.integers(-30, 30))
    sh = Image.new("L", (n, n)); sh.paste(a, (px + 10, py + 14)); from PIL import ImageFilter; sh = sh.filter(ImageFilter.GaussianBlur(12)).point(lambda v: int(v * .35))
    b.paste((20, 18, 15), (0, 0), sh); b.paste(g, (px, py), g)
    t = Image.new("L", (n, n)); t.paste(a, (px, py)); l = rng.uniform(.72, 1.08) if light is None else light
    return Image.fromarray(np.clip(np.asarray(b, np.float32) * l, 0, 255).astype(np.uint8)), np.asarray(t.resize((256, 256))) > 127
def iou(m, t):
    m = np.asarray(Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8)).resize((256, 256))) > 127; return (m & t).sum() / max(1, (m | t).sum())
skin = {"Tshirts", "Shirts", "Tops", "Kurtas", "Sarees", "Dresses"}
pick = cuts[::2][:110]; res = {}; tiles = []
for kind in ("wall", "sheet", "wood", "bedspread"):
    pl, ai, cat, none = [], [], 0, 0
    for i, (key, col, c) in enumerate(pick):
        im, t = scene(c, kind); p = closet.plain_mask(im); none += p is None
        if p is not None: pl.append(iou(p, t))
        m = closet.tidy(vision.outline(u2, im)); ai.append(iou(m, t))
        try: cc = closet.cut(im, m)
        except ValueError: continue
        d = vision.describe(vision.embed(s, cc), L, V.astype(np.float32)); cat += (d["category"] if d["garment"] else "other") == T[key][0]
        if i % 14 == 0: tiles.append((im, cc, closet.cut(im, p) if p is not None else None))
    res[kind] = {"n": len(pick), "plain_refused": none, "plain_iou_med": float(np.median(pl)) if pl else None, "plain_bad": int(sum(v < .85 for v in pl)), "ai_iou_med": float(np.median(ai)), "ai_bad": int(sum(v < .85 for v in ai)), "category": cat / len(pick)}
sheet = Image.new("RGB", (4 * 372, 8 * 124), (235, 230, 220))
for k, (a, b, c) in enumerate(tiles[:32]):
    x, y = (k // 8) * 372, (k % 8) * 124; sheet.paste(a.resize((120, 120)), (x + 2, y + 2)); b = b.resize((120, 120)); sheet.paste(b, (x + 124, y + 2), b)
    if c: c = c.resize((120, 120)); sheet.paste(c, (x + 246, y + 2), c)
sheet.save(OUT / "scenes.jpg", quality=82)
# colour
hit = Counter(); n = 0; conf = Counter(); E = {}
for i, (key, col, c) in enumerate(cuts):
    v = vision.embed(s, c); E[i] = v; g = col.lower().replace("navy blue", "navy").replace("off white", "cream").replace("grey melange", "grey")
    if g not in cols: continue
    d = vision.describe(v, L, V.astype(np.float32)); n += 1; px = closet.colour_shares(c)
    hit["pixels"] += cols[int(px.argmax())] == g; hit["model"] += cols[int(d["colours"].argmax())] == g
    for fl in (.02, .05, .15, .4): hit[f"mix{fl}"] += cols[int(((px + fl) * d["colours"]).argmax())] == g
    q = closet.colour_of(c, d["colours"])
    if q != g: conf[f"{g}->{q}"] += 1
res["colour"] = {"n": n, **{k: v / n for k, v in hit.items()}, "miss": conf.most_common(25)}
# same garment twice, against different garments of the same colour name
same, look = [], []
for i, (key, col, c) in list(enumerate(cuts))[::3][:90]:
    im, _ = scene(c, "wall"); 
    try: cc = closet.cut(im, closet.tidy(vision.outline(u2, im)))
    except ValueError: continue
    same.append(float(vision.embed(s, cc) @ E[i])); look.append(float(np.linalg.norm(closet.fingerprint(cc) - closet.fingerprint(c), axis=1).mean()))
diff, top = [], []
for i in E:
    sims = [float(E[i] @ E[j]) for j in E if j != i and cuts[j][1] == cuts[i][1]]; diff += sims
    if sims: top.append(max(sims))
res["same"] = {q: float(np.percentile(same, q)) for q in (5, 10, 25, 50, 75)}; res["nearest_other"] = {q: float(np.percentile(top, q)) for q in (50, 75, 90, 95, 99)}
res["print_same"] = {q: float(np.percentile(look, q)) for q in (50, 90)}
for th in (.8, .85, .88, .9, .92, .94, .96): res[f"th{th}"] = [float(np.mean(np.array(same) > th)), float(np.mean(np.array(top) > th))]
(OUT / "round2.json").write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
