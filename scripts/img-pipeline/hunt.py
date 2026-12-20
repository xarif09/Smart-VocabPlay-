"""New-photo hunt for words whose photo cannot be framed 3:4 (frame_report fits:false).

  hunt.py search KEYS [--q tpl ...]      Commons list=search -> imageinfo (batched) -> cands file + thumbs
  hunt.py eval KEYS OUTDIR               CLIP rank + framing on thumbs -> candidate sheets (3:4 crop previews)
  hunt.py apply PICKSFILE                lines "cat|WORD=File:..." -> large, frame, write jpg + wordImages + frame_report + overrides
KEYS = comma list or @file
"""
import json, os, re, sys, time
PIPE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PIPE)
from common import CACHE, COMMONS_API, _get, h, SMALL_W, fetch_thumb, HERE, download
from fetch import BAD_NAME, to_cand
import words as W
import meta

SRCH = os.path.join(CACHE, "srch"); os.makedirs(SRCH, exist_ok=True)
NOUN = {"BIKE": "bicycle", "JET": "jet aircraft", "PLANE": "airliner", "TV": "television", "SKYTRAIN": "BTS Skytrain",
        "TSHIRT": "t-shirt", "FIRETRUCK": "fire engine", "MATH": "mathematics", "CHICKEN RICE": "Hainanese chicken rice"}
TPL = {
    "animals": ["{w} full body", "{w} standing"],
    "vehicles": ["{w} front view", "{w} three-quarter view"],
    "food": ["{w} isolated", "{w} white background"],
    "fruits": ["{w} isolated", "{w} white background"],
    "vegetables": ["{w} isolated", "{w} white background"],
}
DEF = ["{w} isolated", "{w} white background"]


def keys_arg(s):
    if s.startswith("@"): return [l.strip() for l in open(s[1:]) if l.strip()]
    return s.split(",")


def search(q, limit=30):
    f = os.path.join(SRCH, h(q + str(limit)) + ".json")
    if os.path.exists(f): return json.load(open(f))
    for i in range(3):
        r = _get(COMMONS_API, dict(action="query", list="search", srsearch=q + " filetype:bitmap", srnamespace="6",
                                   srlimit=str(limit), srprop="", format="json", formatversion="2"))
        if r is None: return []
        try: j = r.json()
        except Exception: time.sleep(20); continue
        if "error" in j:
            print("   search err", j["error"].get("code"), q, file=sys.stderr, flush=True); time.sleep(40); continue
        res = [p["title"] for p in j.get("query", {}).get("search", [])]
        json.dump(res, open(f, "w")); return res
    return []


def get_thumb(c):
    p = os.path.join(CACHE, "thumbs", h(c["title"]) + ".jpg")
    if c.get("small") and download(c["small"], p): return True
    return fetch_thumb(c["title"], SMALL_W, p)


def get_large(c):
    p = os.path.join(CACHE, "large", h(c["title"]) + ".jpg")
    if os.path.exists(p): return True
    from common import _img_lock, _img_last
    for u in [c.get("large"), (c.get("large") or "").replace("/1280px-", "/960px-")] * 2:
        if not u: continue
        r = _get(u, lock=_img_lock, last=_img_last, interval=3, tries=10)
        if r is not None and r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            open(p, "wb").write(r.content); return True
    return False


def do_search(keys, qs_over=None, per=int(os.environ.get("PER", "10"))):
    words = {w["key"]: w for w in W.load_words()}
    allq = {}
    for k in keys:
        w = words[k]; word = NOUN.get(w["word"], w["word"].lower())
        qs = qs_over.get(k) if isinstance(qs_over, dict) else qs_over
        qs = (qs or TPL.get(w["cat"], DEF))[:int(os.environ.get("NQ", "1"))]
        titles = []
        for q in qs:
            for t in search(q.format(w=word)):
                if t in titles or BAD_NAME.search(t) or not re.search(r"\.(jpe?g|png|webp)$", t, re.I): continue
                titles.append(t)
        allq[k] = titles
        print(f"  {k}: {len(titles)} titles", flush=True)
    meta.ensure([t for ts in allq.values() for t in ts])
    for k, titles in allq.items():
        cf = os.path.join(CACHE, "cands", h(k) + ".json")
        cands = json.load(open(cf)) if os.path.exists(cf) else []
        seen = {c["title"] for c in cands}
        n = 0
        good = []
        for t in titles:
            if t in seen: continue
            c = meta.complete(dict(title=t, origin="hunt", src="https://commons.wikimedia.org/wiki/" + t.replace(" ", "_")))
            if not c or c["w"] / c["h"] > 1.6: continue
            good.append(c)
        good = sorted(good[:12], key=lambda c: c["w"] / c["h"] > 1.4)   # search order; very wide ones last
        for c in good[:per]:
            cands.append(c); seen.add(c["title"]); n += 1
        hunt = [c for c in cands if c.get("origin") == "hunt"]
        cands = [c for c in cands if c.get("origin") != "hunt"] + hunt
        json.dump(cands, open(cf, "w"), ensure_ascii=False)
        ok = sum(1 for c in cands[-per:] if c.get("origin") == "hunt" and get_thumb(c))
        print(f"  {k}: +{n} cands, {ok}/{len(cands)} thumbs", flush=True)


def do_eval(keys, out):
    from PIL import Image, ImageDraw, ImageFont
    import rank, recrop, frame
    from spec import spec_for
    words = {w["key"]: w for w in W.load_words()}
    ws = [words[k] for k in keys]
    rank.main(ws)
    scores = json.load(open(os.path.join(CACHE, "scores.json")))
    wi = json.load(open(os.path.join(PIPE, "..", "..", "src", "wordImages.json")))
    frep = json.load(open(os.path.join(HERE, "frame_report.json")))
    os.makedirs(out, exist_ok=True)
    fnt = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11) if os.path.exists("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") else ImageFont.load_default()
    TW, TH, LH, N = 120, 160, 26, 12
    rows, idx = [], {}
    for k in keys:
        w = words[k]; sp = spec_for(w)
        cands = {c["title"]: c for c in json.load(open(os.path.join(CACHE, "cands", h(k) + ".json")))}
        cur = (frep.get(k) or {}).get("title")
        res = []
        for s in scores.get(k, []):
            t = s["title"]
            if t == cur or t not in cands or not cands[t].get("license"): continue
            if s["p"] < 0.25 or s["photo"] < 0.4 or s["unsafe"] > 0.4: continue
            th = recrop.thumb(t)
            if th is None: continue
            raw = recrop.raw_for(t, th, "T")
            crop, info = recrop.frame_image(th, raw, sp, {}, w["cat"])
            if not info.get("fits", True) or info.get("kind") == "full": continue
            fs = frame.score(info)
            res.append((s["p"] * 0.6 + fs * 0.4, t, s, info, crop, th))
        res.sort(key=lambda x: -x[0])
        res = res[:N - 1]
        idx[k] = [r[1] for r in res]
        cells = [(Image.open(os.path.join(os.path.join(PIPE, "..", "..", "public", "img"), wi[k]["file"])).convert("RGB"), "NOW " + w["word"][:12])]
        for i, (sc, t, s, info, crop, th) in enumerate(res):
            im = th.crop(tuple(round(v) for v in crop))
            cells.append((im, f"{i} p{s['p']:.2f} f{info.get('fill') or 0:.2f}{' E' + info['src_edges'] if info.get('src_edges') else ''}"))
        rows.append(cells)
        print(f"  {k}: {len(res)} fitting", flush=True)
    recrop.dump_json(recrop.dets, recrop.DET)
    json.dump(idx, open(os.path.join(out, "idx.json"), "w"), ensure_ascii=False, indent=0)
    for p in range(0, len(rows), 8):
        chunk = rows[p:p + 8]
        sheet = Image.new("RGB", (N * TW, len(chunk) * (TH + LH)), "white"); d = ImageDraw.Draw(sheet)
        for r, cells in enumerate(chunk):
            for c, (im, lab) in enumerate(cells):
                im = im.resize((TW - 4, TH - 4)); x, y = c * TW, r * (TH + LH)
                sheet.paste(im, (x + 2, y + 2)); d.text((x + 2, y + TH), lab, fill="red" if c == 0 else "black", font=fnt)
        fn = os.path.join(out, f"cands_{p // 8 + 1}.jpg"); sheet.save(fn, quality=85); print(fn)


def do_apply(picks_file):
    import recrop, frame
    from spec import spec_for
    from select_crop import dump_json, load_json, JSON_OUT, OUT_DIR
    words = {w["key"]: w for w in W.load_words()}
    out = load_json(JSON_OUT, {}); frep = load_json(recrop.FREP, {})
    ovp = os.path.join(HERE, "overrides.json"); ovs = load_json(ovp, {})
    rej = set(load_json(recrop.REJ, []))
    scores = load_json(os.path.join(CACHE, "scores.json"), {})
    for line in open(picks_file):
        line = line.strip()
        if not line or line.startswith("#"): continue
        k, t = line.split("=", 1)
        extra = {}
        if " {" in t: t, js = t.split(" {", 1); extra = json.loads("{" + js)
        if k in rej: print("  REJECTED key, skip", k); continue
        w = words[k]; sp = spec_for(w)
        cands = {c["title"]: c for c in load_json(os.path.join(CACHE, "cands", h(k) + ".json"), [])}
        c = cands.get(t) or meta.complete(dict(title=t, origin="hunt", src="https://commons.wikimedia.org/wiki/" + t.replace(" ", "_")))
        if not c or not c.get("license"): print("  no licence", k, t); continue
        get_large(c); im = recrop.large(t)
        if im is None: print("  no image", k); continue
        ov = {kk: v for kk, v in extra.items()}
        crop, info = recrop.frame_image(im, recrop.raw_for(t, im, "L"), sp, ov, w["cat"])
        info["score"] = round(frame.score(info), 3)
        if not info.get("fits", True): print("  DOES NOT FIT on large", k, info.get("fill")); continue
        fn = W.out_name(w["cat"], w["word"])
        recrop.write(im, crop, os.path.join(OUT_DIR, fn))
        p = next((s["p"] for s in scores.get(k, []) if s["title"] == t), 0.6)
        out[k] = {"file": "w/" + fn, "src": c["src"], "author": c.get("author") or "Wikimedia Commons", "license": c["license"], "score": round(p, 3)}
        info.update(title=t, v=3, src_w=im.size[0], src_h=im.size[1], origin="hunt")
        info["flag"] = recrop.flag_of(info, sp)
        frep[k] = info
        o = ovs.get(k); o = {} if not isinstance(o, dict) else o
        for kk in ("box", "zoom", "dx", "dy", "mode"): o.pop(kk, None)
        o.update(extra); o["file"] = t; ovs[k] = o
        print(f"  {k}: fill {info.get('fill')} {info['flag']}", flush=True)
    recrop.dump_json(recrop.dets, recrop.DET)
    dump_json({k: out[k] for k in sorted(out)}, JSON_OUT, indent=1)
    dump_json(frep, recrop.FREP, indent=1)
    json.dump(ovs, open(ovp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "search":
        qs = None
        if len(sys.argv) > 3:
            a = sys.argv[3]
            qs = json.load(open(a[1:])) if a.startswith("@") else sys.argv[3:]
        do_search(keys_arg(sys.argv[2]), qs)
    elif cmd == "eval": do_eval(keys_arg(sys.argv[2]), sys.argv[3])
    elif cmd == "apply": do_apply(sys.argv[2])
