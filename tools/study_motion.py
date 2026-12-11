"""study_motion: MEASURE the motion in a reference clip, so a style is learned from numbers, not from looking at stills.

Video models cannot read speed from frames (they see pictures, not the change between them). This tool reads every
frame pair with computer vision and writes the motion down:

    python3 tools/study_motion.py <video> [--start F] [--end F] [--out DIR] [--name N] [--width 640]
                                          [--crop x0,y0,x1,y1 (fractions: study one area)] [--camera-only]
        (needs numpy, opencv, pillow: tools/requirements.txt; frames are the clip's own, from 0 or --start)

Writes DIR/<name>.motion.json and DIR/<name>.sheet.png (filmstrip + speed graphs to confirm by eye), prints a summary.

What it measures, per shot (cuts are found first):
- camera: every frame's zoom, pan and rotation of the dominant layer (sparse point tracking + RANSAC similarity),
  a second layer when one moves differently (parallax ratio), moves = stretches of motion with their start/end,
  every speed peak, peak/average speed, total zoom/pan, 90 %-done frame, and the fitted CSS cubic-bezier.
- elements: what changes once the camera is removed (entrances, exits, wipes), with first/last frame, duration,
  fastest frame, fitted bezier, whether it slides (direction, distance) or changes in place (fade or wipe/scale),
  and staggered groups (words or items entering N frames apart).
Units: distances are fractions of the frame WIDTH (0.10 = 10 % of the width); frames at the clip's fps.
"""
import sys, os, json, subprocess, math, tempfile, shutil
import numpy as np
import cv2
from PIL import Image, ImageDraw

FF = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FP = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"


# ----------------------------------------------------------------------------------------------- input
def probe(path):
    r = subprocess.run([FP, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                        "stream=width,height,r_frame_rate,nb_read_packets", "-of", "json", path], capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"][0]
    a, b = s["r_frame_rate"].split("/")
    return int(s["width"]), int(s["height"]), float(a) / float(b), int(s.get("nb_read_packets") or 0)


def _crop(crop):
    return f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else ""


def decode(path, fps, start, n, w, h, crop=None):
    base = max(0, start - 2)                                # seek close, then count frames exactly (fast on long videos)
    vf = f"select='gte(n\\,{start - base})',{_crop(crop)}scale={w}:{h}:flags=area,format=gray"
    cmd = [FF, "-v", "error", "-ss", f"{base / fps:.5f}", "-i", path, "-vf", vf, "-fps_mode", "passthrough", "-frames:v", str(n), "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    k = len(raw) // (w * h)
    return np.frombuffer(raw[:k * w * h], np.uint8).reshape(k, h, w)


def thumbs(path, start, frames, tw, crop=None, fps=30.0):
    d = tempfile.mkdtemp(); base = max(0, start - 2)
    sel = "+".join(f"eq(n\\,{start - base + f})" for f in frames)
    subprocess.run([FF, "-v", "error", "-ss", f"{base / fps:.5f}", "-i", path, "-vf", f"select='{sel}',{_crop(crop)}scale={tw}:-2", "-fps_mode", "passthrough",
                    os.path.join(d, "t_%03d.png")], check=True)
    out = [Image.open(os.path.join(d, f)).convert("RGB") for f in sorted(os.listdir(d))]
    shutil.rmtree(d); return out


# ----------------------------------------------------------------------------------------------- curves
def bez_xy(c, u):
    x1, y1, x2, y2 = c
    a, b = 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u ** 2
    return a * x1 + b * x2 + u ** 3, a * y1 + b * y2 + u ** 3


U = np.linspace(0, 1, 240)


def bez_eval(c, xs):
    bx, by = bez_xy(c, U)
    return np.interp(xs, np.maximum.accumulate(bx), by)


def fit_bezier(p):
    """least-squares CSS cubic-bezier for a 0..1 progress curve sampled on equal steps"""
    n = len(p)
    if n < 4: return None, None
    xs = np.linspace(0, 1, n); p = (p - p[0]) / max(p[-1] - p[0], 1e-9)
    best, err = None, 1e9
    gx = np.linspace(0, 1, 11); gy = np.array([-0.3, -0.1, 0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0, 1.1, 1.3])
    for x1 in gx:
        for x2 in gx:
            for y1 in gy:
                for y2 in gy:
                    e = float(np.mean((bez_eval((x1, y1, x2, y2), xs) - p) ** 2))
                    if e < err: best, err = (x1, y1, x2, y2), e
    rng = np.random.default_rng(1); step = 0.08
    for i in range(1500):
        c = np.array(best) + rng.normal(0, step, 4); c[0] = min(max(c[0], 0), 1); c[2] = min(max(c[2], 0), 1)
        e = float(np.mean((bez_eval(c, xs) - p) ** 2))
        if e < err: best, err = tuple(c), e
        if i % 300 == 299: step *= 0.5
    return [round(float(v), 3) for v in best], round(math.sqrt(err), 4)


def shape(v, f0):
    """speed list -> peak frames, peak/avg, progress milestones"""
    v = np.asarray(v, float); tot = v.sum()
    if tot <= 0: return {}
    p = np.cumsum(v) / tot
    pk = int(np.argmax(v))
    peaks = [i for i in range(1, len(v) - 1) if v[i] >= v[i - 1] and v[i] > v[i + 1] and v[i] > 0.35 * v.max()]
    if v[0] > v[1] and v[0] > 0.35 * v.max(): peaks = [0] + peaks
    keep = []
    for i in sorted(peaks, key=lambda i: -v[i]):
        if all(abs(i - j) >= 8 for j in keep): keep.append(i)
    return {"fastest": int(f0 + pk), "peaks": sorted(int(f0 + i) for i in keep), "peak_over_avg": round(float(v.max() / v.mean()), 2),
            "peak_at": round(pk / max(len(v) - 1, 1), 3),
            "half_done": int(f0 + np.searchsorted(p, 0.5)), "done_90": int(f0 + np.searchsorted(p, 0.9))}


def segments(v, thr, rel=0.03, gap=3, minlen=4):
    """stretches where v > thr, widened while v > rel * local peak, merged across short gaps"""
    on = np.where(v > thr)[0]
    if not len(on): return []
    segs = [[on[0], on[0]]]
    for i in on[1:]:
        if i - segs[-1][1] <= gap: segs[-1][1] = i
        else: segs.append([i, i])
    out = []
    for a, b in segs:
        pk = v[a:b + 1].max()
        while a > 0 and v[a - 1] > rel * pk: a -= 1
        while b < len(v) - 1 and v[b + 1] > rel * pk: b += 1
        if b - a + 1 >= minlen:
            if out and a <= out[-1][1] + 1: out[-1][1] = max(out[-1][1], b)
            else: out.append([a, b])
    return out


def split_peaks(v, f0, f1, minrel=0.12, dip=0.6, mingap=8):
    """one stretch of motion can hold several overlapping moves: split it at the slowest frame between distinct peaks
    (each peak >= minrel of the stretch's top speed, the valley between two peaks < dip x the smaller one)"""
    sp = np.convolve(v[f0 + 1:f1 + 1], np.ones(3) / 3, mode="same")
    if len(sp) < 2 * mingap: return [(f0, f1, False)]
    top = sp.max()
    pk = [i for i in range(1, len(sp) - 1) if sp[i] >= sp[i - 1] and sp[i] >= sp[i + 1] and sp[i] > minrel * top]
    if len(sp) > 1 and sp[0] > sp[1] and sp[0] > minrel * top: pk = [0] + pk
    keep = []
    for i in sorted(pk, key=lambda i: -sp[i]):
        if all(abs(i - j) >= mingap for j in keep): keep.append(i)
    keep.sort(); cuts = []
    for i, j in zip(keep, keep[1:]):
        k = i + int(np.argmin(sp[i:j + 1]))
        if sp[k] < dip * min(sp[i], sp[j]): cuts.append(k)
    out, s0 = [], f0
    for k in cuts:
        out.append((s0, f0 + 1 + k, len(out) > 0)); s0 = f0 + 1 + k
    out.append((s0, f1, len(out) > 0))
    return out


def track_profile(G, f0, f1, minlife=0.9):
    """speed SHAPE of one move from points tracked through the whole move: each point's per-frame displacement is
    divided by its own total, then the median is taken. Depth (parallax) only scales a point's displacement, so every
    layer gives the same shape, and elements that appear mid-move are not in the set. None if too few points survive."""
    g = cv2.GaussianBlur(G[f0], (3, 3), 0)
    p = cv2.goodFeaturesToTrack(g, 1500, 0.005, 5, blockSize=5)
    if p is None or len(p) < 12: return None
    pts = [p[:, 0].copy()]; alive = np.ones(len(p), bool); prev = g
    for f in range(f0 + 1, f1 + 1):
        nxt = cv2.GaussianBlur(G[f], (3, 3), 0)
        q, st, _ = cv2.calcOpticalFlowPyrLK(prev, nxt, pts[-1].reshape(-1, 1, 2).astype(np.float32), None, winSize=(21, 21), maxLevel=4)
        qb, st2, _ = cv2.calcOpticalFlowPyrLK(nxt, prev, q, None, winSize=(21, 21), maxLevel=4)
        ok = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm((qb - pts[-1].reshape(-1, 1, 2))[:, 0], axis=1) < 0.5)
        alive &= ok; pts.append(q[:, 0]); prev = nxt
    P = np.stack(pts)[:, alive]                      # frames x points x 2
    if P.shape[1] < 12: return None
    d = np.linalg.norm(np.diff(P, axis=0), axis=2)   # (frames-1) x points
    tot = d.sum(0); use = tot > 1.0                  # points that really travel (> 1 px over the move)
    if use.sum() < 12: return None
    return np.median(d[:, use] / tot[use], axis=1)


# ----------------------------------------------------------------------------------------------- camera
def pair_motion(g0, g1):
    """dominant similarity transform g0 -> g1 (2x3), second layer if present, inlier counts"""
    p0 = cv2.goodFeaturesToTrack(g0, 1200, 0.005, 5, blockSize=5)
    if p0 is None or len(p0) < 8: return None, None, 0
    p1, st, _ = cv2.calcOpticalFlowPyrLK(g0, g1, p0, None, winSize=(21, 21), maxLevel=4)
    pb, st2, _ = cv2.calcOpticalFlowPyrLK(g1, g0, p1, None, winSize=(21, 21), maxLevel=4)
    ok = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm((pb - p0)[:, 0], axis=1) < 0.5)
    a, b = p0[ok, 0], p1[ok, 0]
    if len(a) < 30:                                   # too few corners (flat frames): align the whole image instead,
        if float(np.mean(np.abs(cv2.Laplacian(g1, cv2.CV_32F)))) < 1.5:   # unless there is no texture to align at all
            return None, None, len(a)
        M = ecc(g0, g1)
        return M, None, (-1 if M is not None else len(a))
    M, inl = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=0.75, maxIters=4000, confidence=0.999)
    if M is None: return None, None, len(a)
    inl = inl[:, 0].astype(bool); M2 = None
    if (~inl).sum() >= max(25, 0.15 * len(a)):
        M2, in2 = cv2.estimateAffinePartial2D(a[~inl], b[~inl], method=cv2.RANSAC, ransacReprojThreshold=0.75)
        if M2 is not None and in2.sum() < max(20, 0.1 * len(a)): M2 = None
    return M, M2, int(inl.sum())


def ecc(g0, g1):
    """intensity alignment g0 -> g1 (affine, coarse-to-fine); None if it does not converge"""
    try:
        M = np.eye(2, 3, dtype=np.float32)
        crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-6)
        _, M = cv2.findTransformECC(g1.astype(np.float32), g0.astype(np.float32), M, cv2.MOTION_AFFINE, crit, None, 5)
        A = cv2.invertAffineTransform(M).astype(np.float64)
    except cv2.error:
        return None
    # keep it only if it EXPLAINS the change: a camera move does, new pixels (a line drawing on, a pop-in) do not
    h, w = g0.shape
    e_id = float(np.mean(cv2.absdiff(g1, g0)))
    e_m = float(np.mean(cv2.absdiff(g1, cv2.warpAffine(g0, A.astype(np.float32), (w, h), borderMode=cv2.BORDER_REPLICATE))))
    return A if e_id > 0.05 and e_m < 0.6 * e_id else None


def despike(v):
    """camera moves are smooth: a single frame far above both neighbours is a measuring glitch"""
    v = np.asarray(v, float).copy()
    for i in range(1, len(v) - 1):
        nb = max(v[i - 1], v[i + 1])
        if nb > 0 and v[i] > 3 * nb and v[i] - nb > 0.002: v[i] = (v[i - 1] + v[i + 1]) / 2
    return v


def h3(M):
    return np.vstack([M, [0, 0, 1]]) if M is not None else np.eye(3)


def disp(M, w, h):
    """RMS displacement of corners + centre under M, in fractions of the width (a speed for any move)"""
    if M is None: return 0.0
    pts = np.array([[0, 0], [w, 0], [0, h], [w, h], [w / 2, h / 2]], float)
    q = pts @ M[:, :2].T + M[:, 2]
    return float(np.sqrt(((q - pts) ** 2).sum(1).mean()) / w)


def decompose(M, w, h):
    s = math.hypot(M[0, 0], M[1, 0]); rot = math.degrees(math.atan2(M[1, 0], M[0, 0]))
    c = np.array([w / 2, h / 2]); c2 = M[:, :2] @ c + M[:, 2]
    return s, rot, (c2[0] - c[0]) / w, (c2[1] - c[1]) / w


# ----------------------------------------------------------------------------------------------- main
def study(path, start=0, end=None, out=None, name=None, width=640, crop=None, with_elements=True, quiet=False):
    """crop: (x0, y0, x1, y1) as fractions of the frame: study only that area (a graphic on top of A-roll)."""
    W, H, fps, total = probe(path)
    if crop:
        x0, y0 = int(crop[0] * W) // 2 * 2, int(crop[1] * H) // 2 * 2
        crop = (x0, y0, (int(crop[2] * W) - x0) // 2 * 2, (int(crop[3] * H) - y0) // 2 * 2); W, H = crop[2], crop[3]
    end = min(end if end is not None else total - 1, total - 1 if total else 10 ** 9)
    n = end - start + 1
    if n > 3600:
        raise SystemExit(f"{n} frames is too long for one pass (memory): study up to 3600 frames at a time with --start/--end")
    w = width; h = int(round(H * w / W / 2) * 2)
    G = decode(path, fps, start, n, w, h, crop); n = len(G)
    if n < 3: raise SystemExit("too few frames decoded")
    Gb = [cv2.GaussianBlur(g, (3, 3), 0) for g in G]

    # cuts: big change that is not explained by the camera, with a histogram jump
    diff = np.array([0.0] + [float(np.mean(cv2.absdiff(G[i], G[i - 1]))) for i in range(1, n)])
    hist = [cv2.calcHist([g], [0], None, [32], [0, 256]) for g in G]
    hd = np.array([0.0] + [1 - cv2.compareHist(hist[i], hist[i - 1], cv2.HISTCMP_CORREL) for i in range(1, n)])
    med = np.median(diff[1:]) + 1e-3
    cuts = [i for i in range(1, n) if diff[i] > max(18, 8 * med) and hd[i] > 0.25]

    # camera, pair by pair
    Ms, M2s, v, v2, inc, inl = [None], [None], [0.0], [0.0], [(0.0, 0.0, 0.0, 0.0)], [0]
    for i in range(1, n):
        if i in cuts:
            M, M2, k = None, None, 0
        else:
            M, M2, k = pair_motion(Gb[i - 1], Gb[i])
        Ms.append(M); M2s.append(M2); inl.append(k)
        v.append(disp(M, w, h)); v2.append(disp(M2, w, h))
        s_, r_, dx_, dy_ = decompose(M, w, h) if M is not None else (1, 0, 0, 0)
        inc.append((math.log(s_), r_, dx_, dy_))
    raw = np.array(v); v = despike(v); v2 = despike(v2)
    inc = np.array(inc)
    for i in np.where(np.abs(raw - v) > 1e-12)[0]:     # glitch frames: neighbours' motion, also in the totals
        inc[i] = (inc[i - 1] + inc[min(i + 1, n - 1)]) / 2; Ms[i] = None
    for c in cuts: inc[c] = 0
    zs = list(np.exp(np.cumsum(inc[:, 0]))); rs = list(np.cumsum(inc[:, 1])); px = list(np.cumsum(inc[:, 2])); py = list(np.cumsum(inc[:, 3]))
    for c in cuts:                                     # zoom restarts at 1 after a cut
        k = zs[c]; zs[c:] = [z / k for z in zs[c:]]
    noise = float(np.median(v[v > 0])) if (v > 0).any() else 0.0
    thr = max(0.0006, 2.5 * min(noise, 0.0008))

    shots = []; bounds = [0] + cuts + [n]
    for si in range(len(bounds) - 1):
        a, b = bounds[si], bounds[si + 1] - 1
        moves = []
        parts = []
        for s0, s1 in segments(v[a + 1:b + 1], thr):
            parts += split_peaks(v, int(a + s0), int(a + 1 + s1))
        for f0, f1, overl in parts:                       # a move starts on the frame before its first changed pair
            sp = v[f0 + 1:f1 + 1]
            if len(sp) < 3: continue
            prof = track_profile(G, f0, f1)
            src = "tracked points (median per-point speed shape)" if prof is not None else "dominant layer"
            if prof is not None and prof.sum() > 0: sp = despike(prof)
            # speed AT each frame = mean of the change into it and out of it (the checker's convention); a move that
            # starts on the clip's first frame counts its first change on that frame
            prev = sp[0] if f0 == a else 0.0
            fsp = (np.concatenate([[prev], sp]) + np.concatenate([sp, [0.0]])) / 2
            m = {"start": f0, "end": f1, "frames": f1 - f0, **shape(fsp, f0), "timing_from": src}
            lowc = [i for i in range(f0 + 1, f1 + 1) if 0 <= inl[i] < 30]
            if inl[f0 + 1:f1 + 1].count(-1) or lowc:
                m["confidence"] = "low: few trackable corners" + (f" on {len(lowc)} frames" if lowc else "") + \
                                  (f"; whole-image alignment used on {inl[f0 + 1:f1 + 1].count(-1)} frames" if inl[f0 + 1:f1 + 1].count(-1) else "")
            if overl: m["overlaps"] = "starts before the previous move ends: start/end and bezier are approximate (split at the slowest frame between them)"
            z = zs[f1] / max(zs[f0], 1e-9); m["zoom"] = round(z, 4)
            m["pan_x"] = round(px[f1] - px[f0], 4); m["pan_y"] = round(py[f1] - py[f0], 4); m["rotate_deg"] = round(rs[f1] - rs[f0], 2)
            m["kind"] = ("push-in" if z > 1.004 else "pull-out" if z < 0.996 else "") + \
                        (" + " if abs(z - 1) > 0.004 and math.hypot(m["pan_x"], m["pan_y"]) > 0.01 else "") + \
                        ("pan " + ("right" if m["pan_x"] < 0 else "left") + "/" + ("down" if m["pan_y"] < 0 else "up")
                         if math.hypot(m["pan_x"], m["pan_y"]) > 0.01 else "")
            m["kind"] = m["kind"] or "drift"
            m["minor"] = bool(abs(z - 1) < 0.004 and math.hypot(m["pan_x"], m["pan_y"]) < 0.006 and abs(m["rotate_deg"]) < 0.3)
            m["bezier"], m["bezier_rms"] = fit_bezier(np.concatenate([[0], np.cumsum(sp)]))
            lay2 = v2[f0 + 1:f1 + 1]
            if (lay2 > 0).sum() > 0.5 * len(lay2) and sp.sum() > 0:
                m["second_layer_speed_ratio"] = round(float(lay2.sum() / sp.sum()), 2)
            moves.append(m)
        els = elements(G, Ms, M2s, a, b, w, h, moves) if with_elements else []
        shots.append({"start": a, "end": b, "frames": b - a + 1, "camera_moves": moves, "elements": els,
                      "camera_still_frames": int(sum(1 for i in range(a + 1, b + 1) if v[i] <= thr))})

    res = {"video": os.path.abspath(path), "fps": round(fps, 3), "size": [W, H], "analysed_at": [w, h], "crop_px": crop,
           "start": start, "end": start + n - 1, "frames": n, "cuts": cuts, "noise_speed": round(noise, 6),
           "move_threshold": round(thr, 6), "shots": shots,
           "per_frame": {"camera_speed": [round(float(x), 6) for x in v], "second_layer_speed": [round(float(x), 6) for x in v2],
                         "zoom": [round(float(z), 5) for z in zs], "pan_x": [round(float(x), 5) for x in px], "pan_y": [round(float(y), 5) for y in py],
                         "rotate_deg": [round(float(r), 3) for r in rs], "tracked_points": inl}}
    res["summary"] = summarise(res)
    name = name or os.path.splitext(os.path.basename(path))[0] + (f"_{start}-{start + n - 1}" if start or end else "")
    out = out or os.path.dirname(os.path.abspath(path))
    os.makedirs(out, exist_ok=True)
    jp = os.path.join(out, name + ".motion.json"); json.dump(res, open(jp, "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    sp = os.path.join(out, name + ".sheet.png"); sheet(path, res, sp)
    if not quiet: print("\n".join(res["summary"])); print("MOTION_JSON", jp); print("MOTION_SHEET", sp)
    return res


def to_frame(T, f, C):
    """3x3 map from frame f coords to frame T coords (C[i] = frame 0 -> frame i)"""
    return C[T] @ np.linalg.inv(C[f])


def elements(G, Ms, M2s, a, b, w, h, moves):
    """things that change once the camera (and a second parallax layer) is removed"""
    C = [np.eye(3)]
    for i in range(1, len(G)): C.append(h3(Ms[i]) @ C[-1] if i > a else np.eye(3))
    act = []
    for i in range(a + 1, b + 1):
        w1 = cv2.warpAffine(G[i - 1], (Ms[i] if Ms[i] is not None else np.float32([[1, 0, 0], [0, 1, 0]])).astype(np.float32), (w, h), borderMode=cv2.BORDER_REPLICATE)
        r = cv2.absdiff(G[i], w1)
        if M2s[i] is not None:
            r = np.minimum(r, cv2.absdiff(G[i], cv2.warpAffine(G[i - 1], M2s[i].astype(np.float32), (w, h), borderMode=cv2.BORDER_REPLICATE)))
        m = (r > max(10, 4 * float(np.median(r)) + 2)).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)); m = cv2.dilate(m, np.ones((5, 5), np.uint8))
        k, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        act.append([(i, tuple(st[j, :4])) for j in range(1, k) if st[j, 4] > 0.0015 * w * h])
    tracks = []
    for comps in act:
        for (i, (x, y, bw, bh)) in comps:
            box = (x, y, x + bw, y + bh); best = None
            for t in tracks:
                if i - t["last"] > 3: continue
                ux0, uy0, ux1, uy1 = t["box"]
                ix = max(0, min(ux1, box[2]) - max(ux0, box[0])); iy = max(0, min(uy1, box[3]) - max(uy0, box[1]))
                if ix * iy > 0.3 * min(bw * bh, (ux1 - ux0) * (uy1 - uy0)): best = t; break
            if best is None:
                tracks.append({"first": i, "last": i, "box": box, "n": 1})
            else:
                ux0, uy0, ux1, uy1 = best["box"]
                best["box"] = (min(ux0, box[0]), min(uy0, box[1]), max(ux1, box[2]), max(uy1, box[3])); best["last"] = i; best["n"] += 1
    # merge tracks that ended up overlapping in space and time
    merged = True
    while merged:
        merged = False
        for t in tracks:
            for u in tracks:
                if t is u or u["first"] > t["last"] + 3 or t["first"] > u["last"] + 3: continue
                ix = max(0, min(t["box"][2], u["box"][2]) - max(t["box"][0], u["box"][0]))
                iy = max(0, min(t["box"][3], u["box"][3]) - max(t["box"][1], u["box"][1]))
                at = (t["box"][2] - t["box"][0]) * (t["box"][3] - t["box"][1]); au = (u["box"][2] - u["box"][0]) * (u["box"][3] - u["box"][1])
                if ix * iy > 0.5 * min(at, au):
                    t["box"] = (min(t["box"][0], u["box"][0]), min(t["box"][1], u["box"][1]), max(t["box"][2], u["box"][2]), max(t["box"][3], u["box"][3]))
                    t["first"] = min(t["first"], u["first"]); t["last"] = max(t["last"], u["last"]); t["n"] += u["n"]
                    tracks.remove(u); merged = True; break
            if merged: break
    out = []
    for t in sorted(tracks, key=lambda t: t["first"]):
        if t["last"] - t["first"] < 2 or t["n"] < 3: continue
        f0, f1 = max(a, t["first"] - 1), min(b, t["last"] + 1)
        x0, y0, x1, y1 = t["box"]; area = (x1 - x0) * (y1 - y0) / (w * h)
        # follow slow ease-out tails the residual threshold misses: keep going while the box still changes a little
        while f1 < b:
            A = to_frame(f1 + 1, f1, C)[:2].astype(np.float32)
            g = cv2.warpAffine(G[f1], A, (w, h), borderMode=cv2.BORDER_REPLICATE)
            if float(np.mean(cv2.absdiff(g[y0:y1, x0:x1], G[f1 + 1][y0:y1, x0:x1]))) < 0.15: break
            f1 += 1
        # progress toward the final look, in the LAST frame's coordinates (camera removed)
        D = []
        ref = G[f1].astype(np.float32)[y0:y1, x0:x1]
        warped = []
        for f in range(f0, f1 + 1):
            A = to_frame(f1, f, C)[:2].astype(np.float32)
            g = cv2.warpAffine(G[f], A, (w, h), borderMode=cv2.BORDER_REPLICATE).astype(np.float32)[y0:y1, x0:x1]
            warped.append(g); D.append(float(np.mean(np.abs(g - ref))))
        D = np.array(D)
        if D[0] < 3: continue
        p = 1 - D / D[0]; p = np.maximum.accumulate(np.clip(p, 0, 1))
        sp = np.diff(p)
        if sp.sum() <= 0: continue
        i0 = int(np.argmax(p > 0.02)); i1 = int(np.argmax(p > 0.98)) if (p > 0.98).any() else len(p) - 1
        e = {"start": f0 + i0, "end": f0 + i1, "frames": i1 - i0, "box": None,
             "area": round(area, 4)}
        e.update(shape(sp, f0 + 1))
        e["bezier"], e["bezier_rms"] = fit_bezier(p[max(0, i0 - 1):i1 + 1])
        # appear / disappear: detail (edges) before vs after
        ed = lambda g: float(np.mean(np.abs(cv2.Laplacian(g, cv2.CV_32F))))
        e0, e1 = ed(warped[0]), ed(warped[-1])
        e["kind"] = "enters" if e1 > 1.3 * e0 + 0.5 else "exits" if e0 > 1.3 * e1 + 0.5 else "changes"
        # slide: where does the final look sit in each earlier frame?
        # template = where the final look differs from before the change (the element itself, not the path it took)
        ch = (np.abs(warped[-1] - warped[0]) > 25).astype(np.uint8)
        ys, xs = np.nonzero(cv2.morphologyEx(ch, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
        tx0, ty0, tx1, ty1 = (x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1) if len(xs) > 20 else (x0, y0, x1, y1)
        e["box"] = [round(float(v), 3) for v in (tx0 / w, ty0 / h, tx1 / w, ty1 / h)]
        big = G[f1]; tpl = big[ty0:ty1, tx0:tx1]
        path = []
        if tpl.shape[0] >= 8 and tpl.shape[1] >= 8 and area < 0.5:
            for k, f in enumerate(range(f0 + i0, f1 + 1)):
                A = to_frame(f1, f, C)[:2].astype(np.float32)
                g = cv2.warpAffine(G[f], A, (w, h), borderMode=cv2.BORDER_REPLICATE)
                mx, my = int(0.25 * w), int(0.25 * h)
                sx0, sy0 = max(0, tx0 - mx), max(0, ty0 - my)
                pad = cv2.copyMakeBorder(g, my, my, mx, mx, cv2.BORDER_REPLICATE)
                win = pad[ty0:ty1 + 2 * my, tx0:tx1 + 2 * mx]
                if win.shape[0] < tpl.shape[0] or win.shape[1] < tpl.shape[1]: continue
                r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED); _, mv, _, ml = cv2.minMaxLoc(r)
                if mv > 0.5: path.append((f, (ml[0] - mx) / w, (ml[1] - my) / w))
        if len(path) >= 3 and math.hypot(path[0][1], path[0][2]) > 0.01:
            dx, dy = path[0][1], path[0][2]
            e["slide_from"] = {"dx": round(dx, 3), "dy": round(dy, 3),
                               "side": ("below" if dy > abs(dx) else "above" if -dy > abs(dx) else "right" if dx > 0 else "left"),
                               "note": "offset at the first VISIBLE frame; a fade-in hides the first part of the travel"}
            dist = np.array([math.hypot(x, y) for _, x, y in path]); fr = [f for f, _, _ in path]
            done = int(np.argmax(dist < 0.0008)) if (dist < 0.0008).any() else len(dist) - 1
            prog = 1 - dist[:done + 1] / dist[0]
            e["slide_frames_visible"] = int(fr[done] - fr[0])
            e["slide_end"] = int(fr[done])
            sp2 = np.diff(np.maximum.accumulate(prog))
            if len(sp2) >= 3:
                e["slide_fastest"] = int(fr[0] + 1 + int(np.argmax(sp2)))
                e["slide_bezier"], e["slide_bezier_rms"] = fit_bezier(np.maximum.accumulate(prog))
        # fade vs wipe/scale: at mid-progress do all pixels sit at the same mix of before/after?
        mid = int(np.argmax(p > 0.5)); g0, g1, gm = warped[0], warped[-1], warped[mid]
        sel = np.abs(g1 - g0) > 30
        if sel.sum() > 30:
            rr = ((gm - g0) / (g1 - g0 + 1e-6))[sel]
            q1, q2, q3 = np.percentile(rr, [25, 50, 75])
            e["in_place"] = "fade" if 0.1 < q2 < 0.9 and q3 - q1 < 0.45 else "wipe/scale/reveal"
        # the first detected change is the true start (a slide first shows up away from its final spot);
        # the end is whichever finishes last, the look or the travel
        e["start"] = int(min(e["start"], t["first"])); e["end"] = int(max(e["end"], e.get("slide_end", e["end"])))
        e["frames"] = e["end"] - e["start"]
        span = range(e["start"], e["end"] + 1)
        ov = sum(1 for f in span if any(mv["start"] <= f <= mv["end"] for mv in moves)) / max(len(span), 1)
        if ov > 0.6 and (area > 0.35 or e["kind"] == "changes" or e["frames"] > 90):
            e["note"] = "changes mostly while the camera moves: probably a layer at another depth (parallax), not an element entrance"
        out.append(e)
    # staggered groups: rows of elements entering a steady number of frames apart
    ent = [e for e in out if e["kind"] == "enters"]
    groups = []
    for e in ent:
        cy = (e["box"][1] + e["box"][3]) / 2
        g = next((g for g in groups if abs(g["cy"] - cy) < 0.04 and 0 < e["start"] - g["items"][-1]["start"] <= 30), None)
        if g: g["items"].append(e)
        else: groups.append({"cy": cy, "items": [e]})
    for gi, g in enumerate(groups):
        if len(g["items"]) >= 2:
            st = np.diff([x["start"] for x in g["items"]])
            for x in g["items"]: x["stagger_group"] = gi; x["stagger_frames"] = int(np.median(st))
    return out


def summarise(r):
    L = [f"{os.path.basename(r['video'])}: frames {r['start']}-{r['end']} ({r['frames']} f at {r['fps']} fps), cuts at {r['cuts'] or 'none'}"]
    for s in r["shots"]:
        L.append(f"SHOT f{s['start']}-{s['end']} ({s['frames']} f); camera still on {s['camera_still_frames']} frames")
        minor = [m for m in s["camera_moves"] if m.get("minor")]
        if minor:
            L.append(f"  ({len(minor)} minor drifts under 0.4 % zoom / 0.6 % pan: subject motion, handheld or noise; in the JSON)")
        for m in s["camera_moves"]:
            if m.get("minor"): continue
            L.append(f"  CAMERA {m['kind']}: f{m['start']}-{m['end']} ({m['frames']} f), fastest f{m['fastest']} "
                     f"(peaks {m['peaks']}), peak {m['peak_over_avg']}x avg, 90 % done f{m['done_90']}, zoom x{m['zoom']}, "
                     f"pan {m['pan_x']:+.3f},{m['pan_y']:+.3f} W, bezier {m['bezier']} (rms {m['bezier_rms']})"
                     + (f", 2nd layer {m['second_layer_speed_ratio']}x" if "second_layer_speed_ratio" in m else ""))
        par = [e for e in s["elements"] if "note" in e or e["frames"] < 3]
        if par:
            L.append(f"  ({len(par)} changes that are probably parallax layers or flicker; in the JSON)")
        for e in s["elements"]:
            if "note" in e or e["frames"] < 3: continue
            L.append(f"  ELEMENT {e['kind']} at {e['box']}: f{e['start']}-{e['end']} ({e['frames']} f), fastest f{e.get('fastest')}, "
                     f"90 % f{e.get('done_90')}, bezier {e['bezier']}"
                     + (f", slides in from {e['slide_from']['side']} (>= {e['slide_from']['dx']:+.3f},{e['slide_from']['dy']:+.3f} W) until f{e.get('slide_end')}, fastest f{e.get('slide_fastest')}, slide bezier {e.get('slide_bezier')}" if "slide_from" in e else "")
                     + (f", {e['in_place']}" if "in_place" in e else "")
                     + (f", stagger {e['stagger_frames']} f (group {e['stagger_group']})" if "stagger_group" in e else "")
                     + (f"  [{e['note']}]" if "note" in e else ""))
    return L


# ----------------------------------------------------------------------------------------------- sheet
def sheet(path, r, out_png):
    n = r["frames"]; k = min(12, n); idx = sorted(set(int(round(i * (n - 1) / (k - 1))) for i in range(k)))
    try: th = thumbs(path, r["start"], idx, 200, r.get("crop_px"), r["fps"])
    except Exception: th = []
    Wd = 1800; ph = 150; tw = 200; thh = th[0].size[1] if th else 112
    rows = ["camera speed", "zoom", "pan x / y", "elements"]
    img = Image.new("RGB", (Wd, thh + 40 + len(rows) * (ph + 20) + 30), (24, 24, 24)); d = ImageDraw.Draw(img)
    for i, (f, t) in enumerate(zip(idx, th)):
        x = 10 + i * (Wd - 20) // len(idx); img.paste(t.resize((min(tw, (Wd - 20) // len(idx) - 6), int(thh * min(tw, (Wd - 20) // len(idx) - 6) / tw))), (x, 10))
        d.text((x + 3, 12), f"f{f}", fill=(255, 230, 0))
    X = lambda f: 60 + (Wd - 80) * f / max(n - 1, 1)
    y0 = thh + 30
    pf = r["per_frame"]
    def plot(row, series, cols, label, lo=None, hi=None):
        top = y0 + row * (ph + 20); d.rectangle([60, top, Wd - 20, top + ph], outline=(80, 80, 80)); d.text((4, top + 2), label, fill=(200, 200, 200))
        for f in range(0, n, 10): d.line([X(f), top + ph, X(f), top + ph + 4], fill=(120, 120, 120))
        for c in r["cuts"]: d.line([X(c), top, X(c), top + ph], fill=(230, 60, 60), width=2)
        for f in range(0, n, 30): d.text((X(f) - 6, top + ph + 5), str(f), fill=(140, 140, 140))
        allv = np.concatenate([np.asarray(s, float) for s in series]); a = lo if lo is not None else allv.min(); b = hi if hi is not None else allv.max()
        if b - a < 1e-9: b = a + 1e-9
        for s, c in zip(series, cols):
            pts = [(X(i), top + ph - (ph - 4) * (float(s[i]) - a) / (b - a) - 2) for i in range(n)]
            d.line(pts, fill=c, width=2)
        return top
    top = plot(0, [pf["camera_speed"], pf["second_layer_speed"]], [(80, 200, 255), (255, 140, 60)], "camera speed\n(blue main,\norange 2nd layer)", lo=0)
    for s in r["shots"]:
        for m in s["camera_moves"]:
            if m.get("minor"): continue
            d.rectangle([X(m["start"]), top + 1, X(m["end"]), top + 10], fill=(40, 90, 120))
            for p in m["peaks"]: d.line([X(p), top, X(p), top + ph], fill=(255, 230, 0)); d.text((X(p) + 2, top + 12), f"f{p}", fill=(255, 230, 0))
    plot(1, [pf["zoom"]], [(120, 255, 120)], "zoom")
    plot(2, [pf["pan_x"], pf["pan_y"]], [(255, 120, 200), (200, 200, 255)], "pan x (pink)\npan y (lilac)\n(x width)")
    top = y0 + 3 * (ph + 20); d.rectangle([60, top, Wd - 20, top + ph], outline=(80, 80, 80)); d.text((4, top + 2), "elements", fill=(200, 200, 200))
    els = [e for s in r["shots"] for e in s["elements"] if "note" not in e and e["frames"] >= 3]
    for i, e in enumerate(els[:14]):
        yy = top + 6 + i * ((ph - 10) // max(len(els[:14]), 1)); col = (120, 220, 120) if e["kind"] == "enters" else (230, 120, 120) if e["kind"] == "exits" else (180, 180, 180)
        d.rectangle([X(e["start"]), yy, X(max(e["end"], e["start"] + 1)), yy + 6], fill=col)
        if e.get("fastest") is not None: d.line([X(e["fastest"]), yy - 2, X(e["fastest"]), yy + 8], fill=(255, 230, 0), width=2)
        d.text((X(max(e["end"], e["start"] + 1)) + 4, yy - 3), f"{e['kind']} {e['frames']}f" + (f" {e['slide_from']['side']}" if "slide_from" in e else ""), fill=col)
    img.save(out_png)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    o = {"start": 0, "end": None, "out": None, "name": None, "width": 640}; vid = None; i = 0
    while i < len(a):
        if a[i] in ("--start", "--end", "--width"): o[a[i][2:]] = int(a[i + 1]); i += 2
        elif a[i] == "--crop": o["crop"] = [float(x) for x in a[i + 1].split(",")]; i += 2
        elif a[i] == "--camera-only": o["with_elements"] = False; i += 1
        elif a[i] in ("--out", "--name"): o[a[i][2:]] = a[i + 1]; i += 2
        else: vid = a[i]; i += 1
    study(vid, **o)


if __name__ == "__main__":
    main()
