"""study_video: learn from WHOLE finished videos. Finds every cut, sorts the shots (A-roll, B-roll, graphics, A-roll
with a graphic on top), saves clean stills of the graphics, and measures the motion only where the style lives.

    python3 tools/study_video.py shots  <video> [--out DIR]                 # 1. cuts + shot types + review sheet (fast)
    python3 tools/study_video.py study  <video> [--out DIR] [--fix 12=graphics,40=aroll]   # 2. stills + motion
                                 [--jobs N (parallel processes)] [--width 640] [--broll-elements (also B-roll entrances)]
    python3 tools/study_video.py strips <video> [--out DIR]                 # 3. a filmstrip of every shot (fast)
    python3 tools/study_video.py        <video> [--out DIR]                 # shots + study

Stage 1 writes DIR/<name>/shots.json and shots.png: one thumbnail per shot with its number, time and type. LOOK at
the sheet (judging what a picture is, is something you are good at) and correct wrong types with --fix in stage 2
(types: aroll, broll, graphics, overlay = A-roll with a graphic on top, skip).
Stage 2 writes, per video folder:
  stills/        settled full-resolution frames of every graphics / overlay / B-roll shot (+ one per A-roll setup)
  motion/        study_motion.py results for each graphics or B-roll section (consecutive shots together) and the
                 graphic area of each overlay shot (camera, element entrances, eases, staggers)
  rhythm.json    shot lengths per type, share of runtime, A-roll punch-ins (zoom between and within A-roll shots)
  SUMMARY.md     everything above in words, for writing the style pack
Stage 3 (strips, after shots; uses the corrected types if study ran) writes strips/<id>_<type>.jpg: 4-12 frames
across every shot (one per ~2.5 s, timecodes on each) so the study tracks can SEE what happens inside a shot:
captions and graphics on A-roll, how a long graphic builds. Look at strips, not only at the one still.
Frames are the video's own (0-based). Needs numpy, opencv, pillow (tools/requirements.txt).
"""
import sys, os, json, subprocess, math, shutil
import numpy as np
import cv2
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import study_motion as sm

TW, TH = 160, 90          # analysis size of the full pass
TYPES = ("aroll", "broll", "graphics", "overlay", "skip")


def tc(f, fps):
    s = f / fps
    return f"{int(s // 60):02d}:{int(s % 60):02d}.{int(round((s % 1) * fps)):02d}"


# ----------------------------------------------------------------------------------------------- pass 1: cuts
def scan(path, W, H):
    """Decode the whole video small; per frame: difference, histogram change, a 32x18 thumbnail."""
    fsz = TW * TH * 3
    p = subprocess.Popen([sm.FF, "-v", "error", "-i", path, "-vf", f"scale={TW}:{TH}:flags=area", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=fsz * 64)
    diff, hd, tiny, sharp, prev, ph = [], [], [], [], None, None
    while True:
        b = p.stdout.read(fsz)
        if len(b) < fsz: break
        f = np.frombuffer(b, np.uint8).reshape(TH, TW, 3)
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
        h = cv2.calcHist([f], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3); cv2.normalize(h, h)
        diff.append(0.0 if prev is None else float(np.mean(cv2.absdiff(g, prev))))
        hd.append(0.0 if ph is None else float(1 - cv2.compareHist(h, ph, cv2.HISTCMP_CORREL)))
        tiny.append(cv2.resize(f, (32, 18), interpolation=cv2.INTER_AREA))
        sharp.append(float(cv2.Laplacian(g, cv2.CV_32F).var()))
        prev, ph = g, h
    p.wait()
    return np.array(diff), np.array(hd), np.array(tiny), np.array(sharp)


def find_cuts(diff, hd, tiny):
    n = len(diff)
    med = float(np.median(diff[1:])) + 0.5
    # a cut = one frame pair that changes far more than its neighbours (colours may stay the same: a graphic on the
    # same grey as the A-roll background), or a smaller jump that also changes the colours
    hard = [i for i in range(1, n) if diff[i] > 3 * max(diff[i - 1], diff[min(i + 1, n - 1)], 1.5)
            and (diff[i] > max(10, 4 * med) or (diff[i] > 6 and hd[i] > 0.2))]
    # soft cuts (dissolves, blur joins): the picture 10 frames apart is a different one, with no hard cut between
    soft, g = [], tiny.mean(axis=3)
    i = 10
    while i < n - 10:
        a, b = g[i - 10].ravel(), g[i + 10].ravel()
        c = np.corrcoef(a, b)[0, 1] if a.std() > 1 and b.std() > 1 else (1.0 if abs(a.mean() - b.mean()) < 8 else 0.0)
        steady = max(diff[i - 10:i + 10]) < max(14, 6 * med)
        if c < 0.35 and steady and not any(abs(i - h) < 15 for h in hard) and not any(abs(i - s) < 30 for s in soft):
            j = i - 10 + int(np.argmax(diff[i - 10:i + 10]))
            soft.append(j); i += 30
        else:
            i += 2
    return sorted(hard), sorted(soft)


# ----------------------------------------------------------------------------------------------- shot features
def grab(path, frames, width):
    """Full-quality RGB frames by number. Many frames: one streaming pass; a few: a seek per frame."""
    if not frames: return {}
    fr = sorted(set(frames)); out = {}
    W, H, fps, _ = sm.probe(path)
    h = int(round(H * width / W / 2) * 2); fsz = width * h * 3
    if len(fr) > 40:
        want = set(fr)
        p = subprocess.Popen([sm.FF, "-v", "error", "-i", path, "-vf", f"scale={width}:{h}:flags=area", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=fsz * 16)
        k = 0
        while k <= fr[-1]:
            b = p.stdout.read(fsz)
            if len(b) < fsz: break
            if k in want: out[k] = np.frombuffer(b, np.uint8).reshape(h, width, 3)
            k += 1
        p.stdout.close(); p.kill(); p.wait()
        return out
    for f in fr:
        base = max(0, f - 2)
        raw = subprocess.run([sm.FF, "-v", "error", "-ss", f"{base / fps:.5f}", "-i", path, "-vf",
                              f"select='eq(n\\,{f - base})',scale={width}:{h}:flags=area", "-fps_mode", "passthrough",
                              "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(raw) >= fsz: out[f] = np.frombuffer(raw[:fsz], np.uint8).reshape(h, width, 3)
    return out


def features(img):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = g.shape
    bs = 8; blocks = g[:h // bs * bs, :w // bs * bs].reshape(h // bs, bs, w // bs, bs).std(axis=(1, 3))
    flat = float((blocks < 2.0).mean())
    q = (img // 32).reshape(-1, 3); q = q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]
    cnt = np.bincount(q, minlength=512); top8 = float(np.sort(cnt)[-8:].sum() / cnt.sum())
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV); sat = float(hsv[..., 1].mean() / 255)
    ycc = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
    skin = ((ycc[..., 1] > 135) & (ycc[..., 1] < 175) & (ycc[..., 2] > 85) & (ycc[..., 2] < 130) & (ycc[..., 0] > 60))
    skin_c = float(skin[:, w // 4:3 * w // 4].mean())
    return {"flat": round(flat, 3), "top8": round(top8, 3), "sat": round(sat, 3), "skin": round(skin_c, 3)}


def tiny_sig(img):
    g = cv2.cvtColor(cv2.resize(img, (32, 18), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32)
    g = cv2.GaussianBlur(g, (3, 3), 0).ravel(); g -= g.mean()
    return g / (np.linalg.norm(g) + 1e-6)


def colour_sig(img):
    h = cv2.calcHist([cv2.cvtColor(img, cv2.COLOR_RGB2HSV)], [0, 1], None, [12, 6], [0, 180, 0, 256])
    return cv2.normalize(h, h).ravel()


def same_setup(a, b):
    """0..1: how much two frames look like the same camera setup (tolerates punch-ins)."""
    s = float(np.dot(tiny_sig(a), tiny_sig(b)))
    c = float(cv2.compareHist(colour_sig(a).astype(np.float32), colour_sig(b).astype(np.float32), cv2.HISTCMP_CORREL))
    # a punch-in: compare the centre of the wider one, scaled up
    best = s
    for z in (1.1, 1.2, 1.35):
        hh, ww = a.shape[:2]; ch, cw = int(hh / z), int(ww / z)
        y0, x0 = (hh - ch) // 2, (ww - cw) // 2
        for p, q in ((a, b), (b, a)):
            crop = cv2.resize(p[y0:y0 + ch, x0:x0 + cw], (ww, hh))
            best = max(best, float(np.dot(tiny_sig(crop), tiny_sig(q))))
    return 0.6 * best + 0.4 * c


def overlay_box(img, ref):
    """Where a shot differs from an A-roll frame of the same setup: the graphic on top. None if not an overlay."""
    a = cv2.cvtColor(cv2.resize(img, (64, 36), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32)
    b = cv2.cvtColor(cv2.resize(ref, (64, 36), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32)
    d = np.abs(a - b) > 28
    if d.mean() < 0.02 or d.mean() > 0.5: return None
    d = cv2.morphologyEx(d.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    k, lab, st, _ = cv2.connectedComponentsWithStats(d)
    if k < 2: return None
    big = [s for s in st[1:] if s[4] >= 6]
    if not big: return None
    x0 = min(s[0] for s in big); y0 = min(s[1] for s in big)
    x1 = max(s[0] + s[2] for s in big); y1 = max(s[1] + s[3] for s in big)
    return [round(max(0, x0 - 1) / 64, 3), round(max(0, y0 - 1) / 36, 3), round(min(64, x1 + 1) / 64, 3), round(min(36, y1 + 1) / 36, 3)]


def new_edges(img, refs):
    """Share of the shot's edges that no reference frame has, the densest patch of them, and their box."""
    e = lambda x: cv2.Canny(cv2.cvtColor(x, cv2.COLOR_RGB2GRAY), 60, 150) > 0
    E = e(img); N = np.zeros_like(E)
    for r in refs: N |= e(r)
    new = E & ~(cv2.dilate(N.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0)
    if E.sum() == 0 or new.sum() == 0: return 0.0, 0.0, None
    d = cv2.boxFilter(new.astype(np.float32), -1, (32, 32))
    m = cv2.dilate((d > 0.08).astype(np.uint8), np.ones((9, 9), np.uint8))
    ys, xs = np.nonzero(m); h, w = E.shape
    box = [round(xs.min() / w, 3), round(ys.min() / h, 3), round((xs.max() + 1) / w, 3), round((ys.max() + 1) / h, 3)] if len(xs) else None
    return float(new.sum() / E.sum()), float(d.max()), box


def classify(shots, mids, fps, total):
    """First guess: A-roll = the recurring setup(s) with a person, graphics = flat clean picture, else B-roll."""
    n = len(shots)
    S = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            S[i, j] = S[j, i] = same_setup(mids[i], mids[j])
    # A-roll setups: among shots that show a person (skin in the middle, not a flat graphic), the shot most others
    # resemble is the setup; its members are the shots close to IT (no chaining: graphics on the same grey as the
    # A-roll background would chain in)
    for s in shots: s["type"] = None
    cand = [i for i in range(n) if 0.05 <= shots[i]["features"]["skin"] <= 0.3 and shots[i]["features"]["flat"] < 0.8]
    setups = []
    while cand:
        cnt = [sum(1 for j in cand if S[i, j] > 0.8) for i in cand]
        med = cand[int(np.argmax(cnt))]
        mem = [j for j in cand if S[med, j] > 0.75]
        dur = sum(shots[j]["frames"] for j in mem)
        if not (dur > 0.08 * total or len(mem) >= 4): break
        setups.append(mem)
        for j in mem: shots[j]["type"] = "aroll"; shots[j]["setup"] = len(setups)
        cand = [j for j in cand if j not in mem]
    # a graphic on top of A-roll: sharp edges that neither neighbouring A-roll shot has (strong -> overlay; weaker ->
    # flagged "check" on the sheet, because a big gesture looks the same to a measurement)
    ar = [i for i in range(n) if shots[i]["type"] == "aroll"]
    for k in range(len(ar)):
        i = ar[k]; nb = [ar[j] for j in (k - 1, k + 1) if 0 <= j < len(ar)]
        r, dense, box = new_edges(mids[i], [mids[j] for j in nb])
        if r > 0.35 and dense > 0.3:
            shots[i]["type"] = "overlay"; shots[i]["overlay_box"] = box
        elif r > 0.2 or dense > 0.25:
            shots[i]["check"] = "possible graphic on top"; shots[i]["overlay_box"] = box
    for i, s in enumerate(shots):
        if s["type"]: continue
        f = s["features"]
        # same setup as a neighbouring A-roll shot except one area = a graphic on top of the A-roll
        near = [j for j in range(max(0, i - 3), min(n, i + 4)) if shots[j]["type"] == "aroll" and j != i]
        best = max(near, key=lambda j: S[i, j]) if near else None
        if best is not None and S[i, best] > 0.55 and 0.05 <= f["skin"] <= 0.3 and f["flat"] < 0.75:   # person still there
            box = overlay_box(mids[i], mids[best])
            if box: s["type"] = "overlay"; s["overlay_box"] = box; s["setup"] = shots[best].get("setup"); continue
        graphic = f["flat"] > 0.45 or (f["flat"] > 0.3 and f["top8"] > 0.85)
        s["type"] = "graphics" if graphic else "broll"
    for s in shots: s["guess"] = s["type"]
    return len(setups)


def sheet(shots, thumbs, out_png, title):
    cols, tw = 8, 220; th = int(tw * 9 / 16); lh = 30
    rows = (len(shots) + cols - 1) // cols
    img = Image.new("RGB", (cols * (tw + 8) + 8, 40 + rows * (th + lh + 8)), (24, 24, 24)); d = ImageDraw.Draw(img)
    d.text((8, 12), title, fill=(230, 230, 230))
    colours = {"aroll": (120, 120, 120), "broll": (90, 170, 230), "graphics": (240, 200, 70), "overlay": (230, 120, 200), "skip": (70, 70, 70)}
    for k, s in enumerate(shots):
        x = 8 + (k % cols) * (tw + 8); y = 40 + (k // cols) * (th + lh + 8)
        if k in thumbs: img.paste(Image.fromarray(thumbs[k]).resize((tw, th)), (x, y))
        c = colours.get(s["type"], (200, 200, 200))
        d.rectangle([x, y + th, x + tw, y + th + lh], fill=(36, 36, 36)); d.rectangle([x, y + th, x + 6, y + th + lh], fill=c)
        d.text((x + 10, y + th + 3), f"#{s['id']} {s['type']}" + (f" (set {s['setup']})" if s.get("setup") else "") + ("  CHECK: graphic?" if s.get("check") else ""), fill=(255, 90, 90) if s.get("check") else c)
        d.text((x + 10, y + th + 16), f"{s['tc']}  {s['seconds']}s", fill=(190, 190, 190))
        if s.get("overlay_box"):
            b = s["overlay_box"]; d.rectangle([x + b[0] * tw, y + b[1] * th, x + b[2] * tw, y + b[3] * th], outline=(255, 90, 90) if s.get("check") else c, width=2)
    img.save(out_png)


def stage_shots(path, out):
    name = os.path.splitext(os.path.basename(path))[0]
    od = os.path.join(out, name); os.makedirs(od, exist_ok=True)
    W, H, fps, total = sm.probe(path)
    print(f"scanning {name} ({total} frames, {total / fps / 60:.1f} min) ...", flush=True)
    diff, hd, tiny, sharp = scan(path, W, H); n = len(diff)
    hard, soft = find_cuts(diff, hd, tiny)
    bounds = sorted(set([0] + hard + soft + [n]))
    shots = []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1] - 1
        if b - a < 1 and shots:                             # 1-frame flash: belongs to the shot before
            shots[-1]["end"] = b; continue
        shots.append({"id": len(shots) + 1, "start": a, "end": b, "cut_in": "soft" if a in soft else ("hard" if a else "start")})
    for s in shots:
        s["frames"] = s["end"] - s["start"] + 1; s["seconds"] = round(s["frames"] / fps, 2); s["tc"] = tc(s["start"], fps)
    mid = [s["start"] + s["frames"] // 2 for s in shots]
    fr = grab(path, mid, 320)
    mids = [fr.get(m) for m in mid]
    for s, m in zip(shots, mid):
        s["features"] = features(fr[m])
    nset = classify(shots, mids, fps, n)
    np.save(os.path.join(od, "frame_diff.npy"), diff); np.save(os.path.join(od, "frame_sharp.npy"), sharp)
    rec = {"video": os.path.abspath(path), "name": name, "fps": fps, "width": W, "height": H, "frames": n,
           "hard_cuts": len(hard), "soft_cuts": len(soft), "aroll_setups": nset, "shots": shots}
    json.dump(rec, open(os.path.join(od, "shots.json"), "w"), indent=1)
    sheet(shots, {k: m for k, m in enumerate(mids) if m is not None}, os.path.join(od, "shots.png"),
          f"{name}: {len(shots)} shots, {len(hard)} cuts + {len(soft)} soft joins   grey=A-roll  blue=B-roll  yellow=graphics  pink=A-roll+graphic (box)")
    cnt = {t: sum(1 for s in shots if s["type"] == t) for t in TYPES}
    print(f"{len(shots)} shots ({len(hard)} cuts, {len(soft)} soft joins): " + ", ".join(f"{v} {k}" for k, v in cnt.items() if v))
    print("SHOTS_JSON", os.path.join(od, "shots.json")); print("SHOTS_SHEET", os.path.join(od, "shots.png"))
    return od


# ----------------------------------------------------------------------------------------------- pass 2: study
def settled_frame(diff, sharp, a, b):
    """A calm frame in the last 70 % of a shot with the most detail: everything has entered, nothing is blurred or
    fading out yet, the camera has (nearly) stopped."""
    lo = a + int(0.3 * (b - a)); hi = max(lo, b - 3)
    if hi - lo < 2: return (a + b) // 2
    k = np.convolve(diff[a:b + 1], np.ones(7) / 7, mode="same")[lo - a:hi - a + 1]
    calm = np.where(k <= np.percentile(k, 35) + 0.1)[0]
    sh = sharp[lo:hi + 1][calm]
    good = calm[sh >= 0.97 * sh.max()]
    return int(lo + good[-1])


def similarity(a, b):
    """Scale of b relative to a (same setup), from matched corners; None if unsure."""
    orb = cv2.ORB_create(1500)
    ka, da = orb.detectAndCompute(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), None)
    kb, db = orb.detectAndCompute(cv2.cvtColor(b, cv2.COLOR_RGB2GRAY), None)
    if da is None or db is None or len(ka) < 20 or len(kb) < 20: return None
    mt = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
    if len(mt) < 20: return None
    pa = np.float32([ka[m.queryIdx].pt for m in mt]); pb = np.float32([kb[m.trainIdx].pt for m in mt])
    M, inl = cv2.estimateAffinePartial2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if M is None or inl.sum() < 15: return None
    return float(math.hypot(M[0, 0], M[1, 0]))


def stats(x):
    x = [v for v in x if v is not None]
    if not x: return None
    q = np.percentile(x, [25, 50, 75])
    return {"n": len(x), "median": round(float(q[1]), 4), "p25": round(float(q[0]), 4), "p75": round(float(q[2]), 4)}


def med_bez(bs):
    """One curve for many: average the progress curves (as shapes, over normalised time), then fit a bezier to it.
    (The median of each bezier number separately is not a curve any of them had.)"""
    bs = [b for b in bs if b]
    if not bs: return None
    xs = np.linspace(0, 1, 61); u = np.linspace(0, 1, 2001); ys = []
    for b in bs:
        bx, by = sm.bez_xy(b, u); ys.append(np.interp(xs, bx, by))
    fit, _ = sm.fit_bezier(np.median(np.array(ys), axis=0))
    return [round(float(v), 3) for v in fit] if fit else None


def _worker_init(threads):
    cv2.setNumThreads(threads)


def _run_study(path, kw):
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        r = sm.study(path, **kw)
    return {"shots": r["shots"]}


def stage_study(path, out, fix="", njobs=None, width=640, with_broll_elements=False):
    njobs = njobs or max(1, min(6, (os.cpu_count() or 4) // 3))
    name = os.path.splitext(os.path.basename(path))[0]; od = os.path.join(out, name)
    jp = os.path.join(od, "shots.json")
    if not os.path.exists(jp): raise SystemExit(f"run the shots stage first: {jp} is missing")
    rec = json.load(open(jp)); shots = rec["shots"]; fps = rec["fps"]; byid = {s["id"]: s for s in shots}
    for kv in [x for x in fix.split(",") if x.strip()]:
        k, v = kv.split("="); v = v.strip()
        if v not in TYPES: raise SystemExit(f"--fix {kv}: type must be one of {TYPES}")
        byid[int(k)]["type"] = v; byid[int(k)]["fixed"] = True; byid[int(k)].pop("check", None)
    for s in shots:
        if s["type"] == "overlay" and not s.get("overlay_box"): s["overlay_box"] = [0, 0, 1, 1]
    json.dump(rec, open(jp, "w"), indent=1)
    diff = np.load(os.path.join(od, "frame_diff.npy")); sharp = np.load(os.path.join(od, "frame_sharp.npy"))
    for sub in ("stills", "motion"): shutil.rmtree(os.path.join(od, sub), ignore_errors=True); os.makedirs(os.path.join(od, sub))

    # stills: the settled frame of every non-A-roll shot, plus the longest shot of each A-roll setup
    want = {}
    for s in shots:
        if s["type"] in ("graphics", "overlay", "broll"): want[s["id"]] = settled_frame(diff, sharp, s["start"], s["end"])
    for st in sorted({s.get("setup") for s in shots if s["type"] == "aroll" and s.get("setup")}):
        s = max((x for x in shots if x["type"] == "aroll" and x.get("setup") == st), key=lambda x: x["frames"])
        want[s["id"]] = s["start"] + s["frames"] // 2
    ids = list(want)
    for k in range(0, len(ids), 40):
        part = ids[k:k + 40]; fr = grab(path, [want[i] for i in part], rec["width"])
        for i in part:
            if want[i] in fr:
                s = byid[i]; s["still"] = f"stills/{i:03d}_{s['type']}_{tc(want[i], fps).replace(':', 'm').replace('.', 's')}_f{want[i]}.png"
                Image.fromarray(fr[want[i]]).save(os.path.join(od, s["still"]))
    print(f"{len(want)} stills saved", flush=True)

    # A-roll rhythm: punch-in between A-roll shots (jump cuts) and zoom inside each A-roll shot
    ar = [s for s in shots if s["type"] in ("aroll", "overlay")]
    ends = {}
    for s in ar: ends[s["id"]] = (s["start"] + 1, max(s["start"] + 1, s["end"] - 1))
    fr = grab(path, [f for v in ends.values() for f in v], 480)
    for s in ar:
        f0, f1 = ends[s["id"]]
        z = similarity(fr[f0], fr[f1]) if f0 in fr and f1 in fr and f1 - f0 > 10 else None
        s["zoom_in_shot"] = round(z, 4) if z else None
    for p_, q_ in zip(ar, ar[1:]):
        if q_["start"] == p_["end"] + 1 and q_.get("setup") == p_.get("setup"):     # a jump cut within the A-roll
            z = similarity(fr[ends[p_["id"]][1]], fr[ends[q_["id"]][0]]) if ends[p_["id"]][1] in fr and ends[q_["id"]][0] in fr else None
            q_["zoom_from_prev_cut"] = round(z, 4) if z else None
    # every measurement is a job; jobs run in parallel (each study_motion run is independent)
    jobs, md = [], os.path.join(od, "motion")
    for s in ar:
        if s.get("zoom_in_shot") and abs(s["zoom_in_shot"] - 1) > 0.02 and s["type"] == "aroll":
            jobs.append(("aroll", [s["id"]], dict(start=s["start"], end=s["end"], out=md, name=f"{s['id']:03d}_aroll_zoom",
                                                  width=320, with_elements=False, quiet=True)))
    secs, cur = [], []                                   # consecutive graphics (or B-roll) shots = one section
    for s in shots:
        if s["type"] in ("graphics", "broll") and cur and s["start"] == cur[-1]["end"] + 1 and \
                s["end"] - cur[0]["start"] < 3600 and (s["type"] == cur[0]["type"]):
            cur.append(s)
        else:
            if cur: secs.append(cur)
            cur = [s] if s["type"] in ("graphics", "broll") else []
    if cur: secs.append(cur)
    for sec in secs:
        a, b, t = sec[0]["start"], sec[-1]["end"], sec[0]["type"]
        if b - a < 8: continue
        jobs.append((t, [x["id"] for x in sec], dict(start=a, end=b, out=md, name=f"{sec[0]['id']:03d}-{sec[-1]['id']:03d}_{t}",
                                                      width=width, with_elements=(t == "graphics" or with_broll_elements), quiet=True)))
    for s in shots:                                      # overlay: only the graphic's area
        if s["type"] != "overlay" or s["frames"] < 8: continue
        b = s["overlay_box"]; b = [max(0, b[0] - 0.03), max(0, b[1] - 0.03), min(1, b[2] + 0.03), min(1, b[3] + 0.03)]
        jobs.append(("overlay", [s["id"]], dict(start=s["start"], end=s["end"], out=md, name=f"{s['id']:03d}_overlay",
                                                 width=width, crop=b, quiet=True)))
    print(f"measuring {len(jobs)} parts ({sum(j[2]['end'] - j[2]['start'] + 1 for j in jobs)} frames) with {njobs} processes ...", flush=True)
    from concurrent.futures import ProcessPoolExecutor, as_completed
    results = {}
    with ProcessPoolExecutor(njobs, initializer=_worker_init, initargs=(max(1, (os.cpu_count() or 4) // njobs),)) as ex:
        fut = {ex.submit(_run_study, path, j[2]): k for k, j in enumerate(jobs)}
        for done, f in enumerate(as_completed(fut), 1):
            results[fut[f]] = f.result()
            if done % 10 == 0 or done == len(jobs): print(f"  {done}/{len(jobs)} done", flush=True)
    pushes = []
    cam, ent = {"graphics": [], "broll": [], "overlay": []}, {"graphics": [], "broll": [], "overlay": []}
    for k, (t, ids, kw) in enumerate(jobs):
        r = results[k]
        if t == "aroll":
            mv = [m for sh in r["shots"] for m in sh["camera_moves"] if not m.get("minor")]
            if mv:
                m = max(mv, key=lambda m: abs(math.log(m["zoom"])))
                pushes.append({"shot": ids[0], "start": kw["start"] + m["start"], "frames": m["frames"], "zoom": m["zoom"],
                               "runs_into_cut": bool(kw["start"] + m["end"] >= kw["end"] - 2),
                               "fastest_at": m["fastest"] - m["start"], "peak_over_avg": m["peak_over_avg"], "bezier": m["bezier"]})
            continue
        for i in ids: byid[i]["motion"] = f"motion/{kw['name']}.motion.json"
        for sh in r["shots"]:
            if t != "overlay": cam[t] += [m for m in sh["camera_moves"] if not m.get("minor") and "confidence" not in m]
            ent[t] += [e for e in sh["elements"] if "note" not in e and e["frames"] >= 3]
    json.dump(rec, open(jp, "w"), indent=1)

    # rhythm + motion digest
    total = rec["frames"]; by = {t: [s for s in shots if s["type"] == t] for t in TYPES}
    rh = {"video": rec["video"], "fps": fps, "minutes": round(total / fps / 60, 2),
          "cuts_per_minute": round((len(shots) - 1) / (total / fps / 60), 1),
          "types": {t: {"shots": len(v), "share_of_runtime": round(sum(s["frames"] for s in v) / total, 3),
                        "seconds": stats([s["seconds"] for s in v])} for t, v in by.items() if v},
          "aroll": {"setups": rec["aroll_setups"],
                    "jump_cut_zoom": stats([s.get("zoom_from_prev_cut") for s in shots if s.get("zoom_from_prev_cut") and abs(s["zoom_from_prev_cut"] - 1) > 0.02]),
                    "jump_cuts_without_zoom": sum(1 for s in shots if s.get("zoom_from_prev_cut") and abs(s["zoom_from_prev_cut"] - 1) <= 0.02),
                    "zoom_moves_in_shots": pushes,
                    "zoom_move_frames": stats([p["frames"] for p in pushes]), "zoom_move_amount": stats([p["zoom"] for p in pushes]),
                    "zoom_move_bezier_median": med_bez([p["bezier"] for p in pushes if not p["runs_into_cut"]]),
                    "zoom_moves_running_into_the_cut": sum(1 for p in pushes if p["runs_into_cut"])},
          "motion": {}}
    for t in ("graphics", "broll", "overlay"):
        c, e = cam[t], ent[t]
        if not c and not e: continue
        ins = [x for x in e if x["kind"] == "enters"]
        rh["motion"][t] = {
            "camera_moves": len(c), "camera_move_frames": stats([m["frames"] for m in c]),
            "camera_zoom_push_in": stats([m["zoom"] for m in c if m["zoom"] > 1.004]),
            "camera_zoom_pull_out": stats([m["zoom"] for m in c if m["zoom"] < 0.996]),
            "camera_peak_over_avg": stats([m["peak_over_avg"] for m in c]),
            "camera_peak_position": stats([(m["fastest"] - m["start"]) / max(1, m["frames"]) for m in c]),
            "camera_bezier_median": med_bez([m["bezier"] for m in c]),
            "entrances": len(ins), "entrance_frames": stats([x["frames"] for x in ins]),
            "entrance_bezier_median": med_bez([x.get("bezier") for x in ins]),
            "entrance_kinds": {k: sum(1 for x in ins if (("slide " + x["slide_from"]["side"]) if "slide_from" in x else x.get("in_place", "?")) == k)
                               for k in sorted({("slide " + x["slide_from"]["side"]) if "slide_from" in x else x.get("in_place", "?") for x in ins})},
            "slide_distance_W": stats([math.hypot(x["slide_from"]["dx"], x["slide_from"]["dy"]) for x in ins if "slide_from" in x]),
            "stagger_frames": stats([x["stagger_frames"] for x in ins if x.get("stagger_frames")]),
        }
    json.dump(rh, open(os.path.join(od, "rhythm.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    write_summary(rec, rh, os.path.join(od, "SUMMARY.md"))
    print("SUMMARY", os.path.join(od, "SUMMARY.md"))


def write_summary(rec, rh, path):
    f = lambda s, u="": "n/a" if not s else f"{s['median']}{u} (middle half {s['p25']}-{s['p75']}{u}, n={s['n']})"
    L = [f"# {rec['name']}", "", f"{rh['minutes']} min, {len(rec['shots'])} shots, {rh['cuts_per_minute']} cuts per minute, "
         f"{rec['aroll_setups']} A-roll camera setup(s). Measured by tools/study_video.py; shot types checked on shots.png.", "",
         "## Shot types", "", "| type | shots | share of runtime | shot length (s) |", "|---|---|---|---|"]
    for t, v in rh["types"].items():
        L.append(f"| {t} | {v['shots']} | {round(100 * v['share_of_runtime'])} % | {f(v['seconds'])} |")
    a = rh["aroll"]
    L += ["", "## A-roll", "", f"- Jump cuts with a punch-in/out: zoom {f(a['jump_cut_zoom'], 'x')}; jump cuts without zoom: {a['jump_cuts_without_zoom']}.",
          f"- Zoom moves inside A-roll shots: {len(a['zoom_moves_in_shots'])}; length {f(a['zoom_move_frames'], ' f')}, amount {f(a['zoom_move_amount'], 'x')}, "
          f"median curve cubic-bezier{tuple(a['zoom_move_bezier_median']) if a['zoom_move_bezier_median'] else ' n/a'} "
          f"(from the moves that finish inside the shot; {a['zoom_moves_running_into_the_cut']} still move at the cut)."]
    for t, m in rh["motion"].items():
        L += ["", f"## Motion in {t} shots", "",
              f"- Camera moves: {m['camera_moves']}; length {f(m['camera_move_frames'], ' f')}; push-in {f(m['camera_zoom_push_in'], 'x')}; "
              f"pull-out {f(m['camera_zoom_pull_out'], 'x')}; fastest at {f(m['camera_peak_position'])} of the move; peak/average speed "
              f"{f(m['camera_peak_over_avg'])}; median curve cubic-bezier{tuple(m['camera_bezier_median']) if m['camera_bezier_median'] else ' n/a'}.",
              f"- Entrances: {m['entrances']}; length {f(m['entrance_frames'], ' f')}; kinds {m['entrance_kinds']}; slide distance "
              f"{f(m['slide_distance_W'], ' W')}; stagger {f(m['stagger_frames'], ' f')}; median curve "
              f"cubic-bezier{tuple(m['entrance_bezier_median']) if m['entrance_bezier_median'] else ' n/a'}."]
    L += ["", "## Shots", "", "| # | time | s | type | still | motion |", "|---|---|---|---|---|---|"]
    for s in rec["shots"]:
        L.append(f"| {s['id']} | {s['tc']} | {s['seconds']} | {s['type']}{' (fixed)' if s.get('fixed') else ''}{' CHECK' if s.get('check') else ''} | "
                 f"{s.get('still', '')} | {s.get('motion', '')} |")
    L += ["", "Medians are over every measured example; check a surprising number on the motion sheet before using it. "
          "Moves marked low-confidence, minor drifts and parallax-like changes are left out of the medians."]
    open(path, "w").write("\n".join(L) + "\n")


# ----------------------------------------------------------------------------------------------- CLI
def stage_strips(path, out, width=480):
    name = os.path.splitext(os.path.basename(path))[0]; od = os.path.join(out, name)
    rec = json.load(open(os.path.join(od, "shots.json"))); fps = rec["fps"]
    sd = os.path.join(od, "strips"); os.makedirs(sd, exist_ok=True)
    plan = {}
    for s in rec["shots"]:
        n = max(4, min(12, math.ceil((s["end"] - s["start"] + 1) / fps / 2.5)))
        a, b = s["start"], s["end"]
        plan[s["id"]] = sorted({int(round(a + (b - a) * (k + 0.5) / n)) for k in range(n)})
    imgs = grab(path, [f for v in plan.values() for f in v], width)
    for s in rec["shots"]:
        fr = [f for f in plan[s["id"]] if f in imgs]
        if not fr: continue
        h = imgs[fr[0]].shape[0]; cols = min(4, len(fr)); rows = math.ceil(len(fr) / cols)
        im = Image.new("RGB", (cols * width, rows * (h + 22)), (20, 20, 20)); d = ImageDraw.Draw(im)
        for k, f in enumerate(fr):
            x, y = (k % cols) * width, (k // cols) * (h + 22)
            im.paste(Image.fromarray(imgs[f]), (x, y + 22)); d.text((x + 4, y + 4), f"#{s['id']} {s['type']} {tc(f, fps)}  f{f}", fill=(255, 255, 255))
        im.save(os.path.join(sd, f"{s['id']:03d}_{s['type']}.jpg"), quality=82)
    print(f"{len(rec['shots'])} strips in {sd}")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    stage = a.pop(0) if a[0] in ("shots", "study", "strips") else "both"
    o = {"out": None, "fix": "", "jobs": None, "width": 640, "broll_elements": False}; vids = []; i = 0
    while i < len(a):
        if a[i] in ("--out", "--fix"): o[a[i][2:]] = a[i + 1]; i += 2
        elif a[i] in ("--jobs", "--width"): o[a[i][2:]] = int(a[i + 1]); i += 2
        elif a[i] == "--broll-elements": o["broll_elements"] = True; i += 1
        else: vids.append(a[i]); i += 1
    for v in vids:
        out = o["out"] or os.path.join(os.path.dirname(os.path.abspath(v)), "study")
        if stage in ("shots", "both"): stage_shots(v, out)
        if stage in ("study", "both"): stage_study(v, out, o["fix"], o["jobs"], o["width"], o["broll_elements"])
        if stage == "strips": stage_strips(v, out)


if __name__ == "__main__":
    main()
