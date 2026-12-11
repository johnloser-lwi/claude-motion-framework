"""compare_plan: score an edit plan written from the words alone against what the editor really did (the held-out
edit test, docs/STYLE_LEARNING.md Stage 4).

    python3 tools/compare_plan.py <plan.json> <edit.json> [--map treatment=type,...]

plan.json: {"segments": [{"start": s, "end": s, "type": "aroll|broll|graphics|overlay", "treatment": "...", ...}]}
           (times in seconds of the reference video; only the planned stretch is scored)
edit.json: tools/study_edit.py output of the same video (its shot types are the truth).

Prints, for the stretch the plan covers:
- type agreement second by second (10 Hz), overall and per type (how much of the editor's graphics time the plan
  also gave to graphics, and the other way round);
- cutaway timing: each real cutaway start matched to the nearest planned one (within 1.5 s): hit share, median
  offset; and the planned cutaways that match nothing;
- cadence: cutaways per minute and median A-roll run, plan vs real.
Read it as: agreement on WHEN to leave A-roll matters most; aroll/broll/graphics confusion matters less than the
cadence. 70 %+ second-by-second agreement and most real cutaways hit is a good plan.
"""
import sys, json
import numpy as np

HZ = 10


def runs(lbl):
    out, cur = [], 0
    for x in lbl:
        if x == "aroll": cur += 1
        else:
            if cur: out.append(cur / HZ)
            cur = 0
    if cur: out.append(cur / HZ)
    return out


def starts(lbl, t0):
    return [t0 + i / HZ for i in range(len(lbl)) if lbl[i] != "aroll" and (i == 0 or lbl[i - 1] == "aroll")]


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    mp = {}
    if "--map" in a:
        for kv in a[a.index("--map") + 1].split(","):
            k, v = kv.split("="); mp[k] = v
    plan = json.load(open(a[0]))["segments"]; ed = json.load(open(a[1]))
    t0 = min(s["start"] for s in plan); t1 = max(s["end"] for s in plan)
    n = int(round((t1 - t0) * HZ))
    P, R = ["aroll"] * n, ["aroll"] * n
    for s in plan:
        ty = mp.get(s.get("type"), s.get("type", "aroll"))
        for i in range(max(0, int((s["start"] - t0) * HZ)), min(n, int((s["end"] - t0) * HZ))): P[i] = ty
    for s in ed["shots"]:
        ty = "aroll" if s["type"] == "skip" else s["type"]
        for i in range(max(0, int((s["start"] - t0) * HZ)), min(n, int((s["end"] - t0) * HZ))): R[i] = ty
    P, R = np.array(P), np.array(R)
    agree = float((P == R).mean())
    vis_agree = float(((P != "aroll") == (R != "aroll")).mean())
    print(f"stretch {t0:.1f}-{t1:.1f} s ({(t1 - t0) / 60:.1f} min)")
    print(f"type agreement: {round(100 * agree)} % of the time; A-roll vs cutaway agreement: {round(100 * vis_agree)} %")
    for ty in sorted(set(R) | set(P)):
        r, p = R == ty, P == ty
        rec = (r & p).sum() / max(r.sum(), 1); prec = (r & p).sum() / max(p.sum(), 1)
        print(f"  {ty:9s} real {r.sum() / HZ:6.1f} s, plan {p.sum() / HZ:6.1f} s; plan covers {round(100 * rec)} % of the real, "
              f"{round(100 * prec)} % of the planned is right")
    rs, ps = starts(list(R), t0), starts(list(P), t0)
    off, used = [], set()
    for x in rs:
        c = [(abs(y - x), j) for j, y in enumerate(ps) if j not in used and abs(y - x) <= 1.5]
        if c:
            d, j = min(c); used.add(j); off.append(ps[j] - x)
    print(f"cutaways: real {len(rs)}, planned {len(ps)}; {len(off)} real ones hit within 1.5 s "
          f"({round(100 * len(off) / max(len(rs), 1))} %), median offset {np.median(off) if off else float('nan'):+.2f} s; "
          f"{len(ps) - len(used)} planned ones match nothing")
    dur_min = (t1 - t0) / 60
    rr, pr = runs(list(R)), runs(list(P))
    print(f"cadence: cutaways per minute real {len(rs) / dur_min:.1f}, plan {len(ps) / dur_min:.1f}; "
          f"median A-roll run real {np.median(rr) if rr else 0:.1f} s, plan {np.median(pr) if pr else 0:.1f} s")
    miss = [x for x in rs if all(abs(ps[j] - x) > 1.5 for j in range(len(ps)))]
    if miss:
        print("real cutaways the plan missed (look at what is said there in TIMELINE.md): " +
              ", ".join(f"{int(x // 60):02d}:{x % 60:05.2f}" for x in miss[:15]))


if __name__ == "__main__":
    main()
