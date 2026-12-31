#!/usr/bin/env python3
"""Rule checker for one scene (Bloodshot, HyperFrames or Blender). Renders refuse to run until it passes.

    python3 tools/check_scene.py <scene folder> [--approve]

Scene folder: <video folder>/Motion Graphics/Project Files/Scenes/<scene> (docs/FILES.md), or project/<scene> in the
kit. HyperFrames has index.html, Blender <scene>.blend + report.json written by mg3d finish(). Needs <scene>/plan.json (see docs/REVIEW_WORKFLOW.md):

    {"length": 120,                                   frames
     "events": {"start": 0, "card": 12, "quote": 70}, on-screen events (first frame it appears) from the VO
     "camera": [{"name": "zoom", "peak_on": "card", "targets": ["#Lfg > .m", "#Lbg > .m"]}],   every camera move;
                                                      targets = the HyperFrames elements (depth layers) it animates;
                                                      Blender: name = the move name (land, push, ...)
     "allow_camera_change": false,                    true only when the user's note asks for a camera change
     "waive": [{"rule": "SAFE", "why": "user asked the title to bleed off"}]}   only with the user's words

General rules (every style): PLAN, LINT, PEAK (each move fastest on its event), UNPLANNED (no camera move missing
from the plan), STILL (no still frame), SAFE (title safe on every 2nd frame), APPROVED (an approved camera stays
exactly as approved unless the note asks), FILES (a scene in a video folder uses nothing from outside that folder or
from its Renders, so it can always be made again). Style rules come from style/checks.json and are only checked once the
style sets them: ENTRANCE (entrance lengths per role), TEXTMODE (which text enters block / word by word), MAXMOVES.

Writes <scene>/check.json (result + the input files' times, so any later edit makes it stale) and exits 0 on PASS.
--approve (only when the user approves the scene): stores the camera as approved_camera.json.
"""
import json, os, re, subprocess, sys, time

import project_files

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.join(ROOT, "project")


def load(p, default=None):
    if not os.path.exists(p):
        return default
    with open(p) as stream:
        return json.load(stream)


def hyperframes():
    """Use the same local CLI for checks and delivery, regardless of the host agent."""
    deps = load(os.path.join(PROJECT, "package.json"))["dependencies"]
    modules = os.path.join(PROJECT, "node_modules")
    for pkg in ("hyperframes", "gsap"):
        installed = load(os.path.join(modules, pkg, "package.json"), {}).get("version")
        if installed != deps[pkg]:
            raise RuntimeError(f"{pkg} requires {deps[pkg]}, found {installed or 'no install'}. "
                               "Follow the setup guide in docs/SETUP.md.")
    return os.path.join(modules, ".bin", "hyperframes")


def check_hyperframes(d):
    try:
        r = subprocess.run([hyperframes(), "check", d, "--at-transitions", "--json"],
                           cwd=PROJECT, capture_output=True, text=True)
    except (OSError, RuntimeError) as exc:
        return False, str(exc)
    try:
        report = json.loads(r.stdout)
    except ValueError:
        return False, (r.stdout or r.stderr or "No HyperFrames report")[-900:]
    layout = report.get("layout", {})
    samples = len(layout.get("samples", []))
    contrast = report.get("contrast", {})
    notes = [f"{samples} layout samples including transitions"]
    if contrast.get("checked"):
        notes.append(f"{contrast['passed']}/{contrast['checked']} contrast checks")
    else:
        notes.append("no automated contrast samples, verify text visually")
    if layout.get("transitionSamplesDropped"):
        notes.append(f"{layout['transitionSamplesDropped']} transition samples skipped")
    for section in report.values():
        if isinstance(section, dict):
            for item in section.get("findings", []):
                if item.get("severity") in ("warning", "error"):
                    notes.append(f"{item.get('code')} {item.get('message')}")
    ok = r.returncode == 0 and report.get("ok") and not report.get("browserSkipped") and samples > 0
    if not ok and not samples:
        notes.insert(0, str(report.get("error") or r.stderr[-500:] or "Browser check did not run"))
    return ok, " | ".join(notes[:9])


def kind_of(d):
    if (os.path.isfile(os.path.join(d, "bloodshot.json"))
            or (load(os.path.join(d, "plan.json")) or {}).get("engine") == "bloodshot"):
        return "bloodshot"
    if os.path.exists(os.path.join(d, "index.html")):
        return "hf"
    n = os.path.basename(os.path.normpath(d))
    if os.path.exists(os.path.join(d, n + ".blend")) or os.path.exists(os.path.join(d, "build.py")):
        return "blender"
    return None


def inputs_of(d, kind):
    if kind == "bloodshot":
        import bloodshot_scene
        return bloodshot_scene.inputs(d)
    n = os.path.basename(os.path.normpath(d))
    fs = ["plan.json"] + (["index.html"] if kind == "hf" else [n + ".blend", "build.py", "report.json"])
    if kind == "hf":
        # Recheck after sync.sh, package updates or changes to style rules.
        for base, _, names in os.walk(os.path.join(d, "assets")):
            fs.extend(os.path.relpath(os.path.join(base, f), d) for f in names if not f.startswith("."))
        fs += [os.path.relpath(path, d) for path in (os.path.join(project_files.style_dir(d), "checks.json"),
                                                    os.path.join(PROJECT, "package-lock.json"))]
    return {f: round(os.path.getmtime(os.path.join(d, f)), 3) for f in fs if os.path.exists(os.path.join(d, f))}


def gate(d):
    """(ok, message) for renders and hooks: check.json must be PASS and newer than every input"""
    d = os.path.abspath(d); k = kind_of(d)
    c = load(os.path.join(d, "check.json"))
    name = os.path.basename(d)
    if c is None:
        return False, f"{name}: never checked. Run: python3 tools/check_scene.py {d}"
    if c.get("inputs") != inputs_of(d, k):
        return False, f"{name}: changed since its last check. Run: python3 tools/check_scene.py {d}"
    if c.get("result") != "PASS":
        bad = "; ".join(r["id"] + ": " + r["detail"] for r in c["rules"] if r["status"] == "FAIL")
        return False, f"{name}: check FAILED ({bad}). Fix the scene (or the plan), then re-run the check."
    return True, f"{name}: check PASS"


def speed(track):
    """central-difference speed per frame of a list of points/rects (None = missing)"""
    out = []
    n = len(track)
    for i in range(n):
        a, b = track[max(i - 1, 0)], track[min(i + 1, n - 1)]
        if a is None or b is None:
            out.append(0.0); continue
        out.append(sum(abs(x - y) for x, y in zip(a, b)) / len(a))
    return out


def argmax(v):
    return max(range(len(v)), key=lambda i: v[i]) if v and max(v) > 1e-6 else None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    approve = "--approve" in sys.argv
    if not args:
        print(__doc__); sys.exit(2)
    d = os.path.abspath(args[0]); name = os.path.basename(d); k = kind_of(d)
    if k is None:
        print(f"{d}: not a scene folder (no index.html, .blend or build.py)"); sys.exit(2)
    checks = load(os.path.join(project_files.style_dir(d), "checks.json"), {})
    plan = load(os.path.join(d, "plan.json"))
    rules = []

    def rule(rid, ok, detail, style=False):
        waived = [w for w in (plan or {}).get("waive", []) if w.get("rule") == rid]
        st = "PASS" if ok else ("WAIVED" if waived else "FAIL")
        rules.append({"id": rid, "status": st, "detail": detail + (f" (waived: {waived[0].get('why')})" if waived and not ok else ""),
                      "style": style})

    # ---------------------------------------------------------------- PLAN
    perr = []
    if plan is None:
        perr.append("no plan.json: write the plan first (events from the VO, which event each camera move peaks on)")
    else:
        if type(plan.get("length")) is not int or plan["length"] < 1: perr.append("length must be a positive frame count")
        ev = plan.get("events")
        if not isinstance(ev, dict) or not ev: perr.append("events missing")
        for c in plan.get("camera", []):
            if c.get("peak_on") not in (ev or {}): perr.append(f"camera move {c.get('name')}: peak_on '{c.get('peak_on')}' is not an event")
            if k == "hf" and not (c.get("target") or c.get("targets")): perr.append(f"camera move {c.get('name')}: target selector missing")
    if k == "bloodshot" and plan:
        # "over_aroll": true = a graphic over the speaker's footage: it may hold still, the editor adds the zooms
        if plan.get("engine") != "bloodshot" or not (plan.get("camera") or plan.get("over_aroll") is True):
            perr.append("Bloodshot requires engine and camera (or over_aroll) in plan.json")
        if not perr and any(type(f) is not int or not 0 <= f < plan["length"] for f in ev.values()):
            perr.append("event outside cut")
    if perr:
        rule("PLAN", False, "; ".join(perr))
        if k == "bloodshot":
            rules[-1]["status"] = "FAIL"
        return finish(d, k, name, rules, None, approve)
    ev = plan["events"]; tol = checks.get("peak_tolerance", [0, 1])

    # ---------------------------------------------------------------- measure
    if k == "bloodshot":
        import bloodshot_scene
        try:
            scene = bloodshot_scene.Scene(d)
            still, unsafe = scene.measure(checks.get("safe", .1))
            L, peaks, ents = scene.n, scene.peaks, scene.entrances
            cam_fp = dict(rate=scene.doc["rate"], tracks=scene.tracks)
            unplanned = sorted(set(peaks)-{m["name"] for m in plan.get("camera", [])})
            rule("LINT", True, "native project matches source and passed preflight")
        except Exception as exc:
            rule("LINT", False, str(exc))
            rules[-1]["status"] = "FAIL"
            return finish(d, k, name, rules, None, False)
    elif k == "hf":
        passed, summary = check_hyperframes(d)
        rule("LINT", passed, summary)
        if not passed and rules[-1]["status"] == "FAIL":
            return finish(d, k, name, rules, None, approve)
        mpath = os.path.join(d, ".measure.json")
        r = subprocess.run(["node", os.path.join(ROOT, "tools", "measure_hf.cjs"), d, mpath, os.path.join(d, "plan.json"),
                            os.path.join(project_files.style_dir(d), "checks.json")], capture_output=True, text=True)
        if r.returncode != 0:
            rule("LINT", False, "could not measure the scene: " + (r.stderr or r.stdout)[-600:])
            return finish(d, k, name, rules, None, approve)
        m = json.load(open(mpath)); os.remove(mpath)
        if m["page_errors"]:
            rule("LINT", False, "page errors: " + "; ".join(m["page_errors"])[:400])
        L = m["L"]
        if L != plan["length"]:
            rule("PLAN", False, f"plan length {plan['length']} f but the scene is {L} f at {m['FPS']:g} fps")
            return finish(d, k, name, rules, None, approve)
        tg = lambda c: c.get("targets") or [c["target"]]         # one move may drive several depth layers
        peaks = {}
        for c in plan.get("camera", []):
            ps = [argmax(speed(m["cam"].get(t) or [])) for t in tg(c)]
            peaks[c["name"]] = max(ps, key=lambda p: abs((p if p is not None else 10 ** 6) - ev[c["peak_on"]]))
        still = [i + 1 for i, c in enumerate(m["change"]) if c < 0.01]
        unsafe = m["unsafe"]; ents = m["entrances"]
        cam_fp = {c["name"]: [m["cam"].get(t) for t in tg(c)] for c in plan.get("camera", [])}
        unplanned = []
    else:
        rep = load(os.path.join(d, "report.json"))
        blend = os.path.join(d, name + ".blend")
        if rep is None or (os.path.exists(blend) and os.path.getmtime(os.path.join(d, "report.json")) < os.path.getmtime(blend) - 1):
            rule("LINT", False, "report.json missing or older than the .blend: re-run build.py (mg3d finish() writes it)")
            return finish(d, k, name, rules, None, approve)
        L = rep["L"]; mp = rep.get("measured_peaks", {})
        keys = {}
        for mv in rep.get("moves", []):
            nm = mv[0]
            key = "CAM_00_base" if nm == "land" else next((x for x in mp if re.fullmatch(r"CAM_\d\d_" + re.escape(nm), x) or x == "SLIDE_" + nm.replace("slide_", "")), None)
            keys[nm] = key
        peaks = {c["name"]: mp.get(keys.get(c["name"]) or "", None) for c in plan.get("camera", [])}
        planned = {c["name"] for c in plan.get("camera", [])}
        unplanned = [nm for nm, key in keys.items() if nm not in planned and mp.get(key) is not None]
        missing = [c["name"] for c in plan.get("camera", []) if c["name"] not in keys]
        if missing:
            rule("PLAN", False, "planned camera moves not in the scene: " + ", ".join(missing))
        still = rep.get("still_frames", [])
        unsafe = [{"el": v[0], "frame": v[1]} for v in rep.get("safe_violations", [])]
        ents = rep.get("entrances", [])
        cam_fp = {"CAM": rep.get("camera_world")}

    # ---------------------------------------------------------------- general rules
    if plan["length"] != L:
        rule("PLAN", False, f"plan length {plan['length']} f but the scene is {L} f")
    else:
        rule("PLAN", True, f"{L} f, {len(ev)} events, {len(plan.get('camera', []))} camera moves")
    bad = []
    for c in plan.get("camera", []):
        p, e = peaks.get(c["name"]), ev[c["peak_on"]]
        if p is None or not (tol[0] <= p - e <= tol[1]):
            bad.append(f"{c['name']} fastest on f{p}, event '{c['peak_on']}' is f{e}")
    rule("PEAK", not bad, "; ".join(bad) or f"every move fastest on its event (allowed {tol[0]}..{tol[1]} f after)")
    if k in ("blender", "bloodshot"):
        rule("UNPLANNED", not unplanned, ("camera moves not in the plan: " + ", ".join(unplanned)) if unplanned else "no unplanned camera moves")
    if k == "bloodshot" and plan.get("over_aroll") is True:
        still = []
    rule("STILL", not still, (f"{len(still)} still frames, first: {still[:8]}") if still else
         ("over the A-roll: holds allowed" if k == "bloodshot" and plan.get("over_aroll") is True else "every frame moves"))
    rule("SAFE", not unsafe, (f"{len(unsafe)} title-safe violations, first: " + ", ".join(f"{u['el']} f{u['frame']}" for u in unsafe[:5])) if unsafe else "inside title safe on every checked frame")
    if project_files.scene_video(d):
        bad = project_files.outside_files(d)
        rule("FILES", not bad, ("copy these into the scene folder: " + "; ".join(bad[:6])) if bad else
             "everything it uses is kept with the video")
    appr = load(os.path.join(d, "approved_camera.json"))
    if appr is not None:
        same = appr.get("camera") == cam_fp
        if not same and k == "blender" and appr.get("camera", {}).get("CAM") and cam_fp.get("CAM"):
            a, b = appr["camera"]["CAM"], cam_fp["CAM"]
            same = len(a) == len(b) and all(abs(x - y) < 1e-4 for p, q in zip(a, b) for x, y in zip(p, q))
        ok = same or plan.get("allow_camera_change") is True
        rule("APPROVED", ok, "camera identical to the approved one" if same else
             ("camera changed, allowed by the plan (the note asks for it)" if ok else
              "camera differs from the approved version and the note did not ask for a camera change: restore it "
              "(or set allow_camera_change only if the user's note asks for it)"))

    # ---------------------------------------------------------------- style rules (only once learned)
    er = checks.get("entrance_frames") or {}
    if er:
        bad = []
        for e in ents:
            roles = [e.get("role")] + e.get("classes", [])
            rng = next((er[r] for r in roles if r in er), er.get("*"))
            if rng and not (rng[0] <= e["frames"] <= rng[1]):
                bad.append(f"{e['el']} {e['frames']} f (style {rng[0]}-{rng[1]})")
        rule("ENTRANCE", not bad, "; ".join(bad[:6]) or "entrance lengths match the style", style=True)
    tm = checks.get("text_modes") or {}
    if tm:
        bad = []
        for e in ents:
            for r in [e.get("role")] + e.get("classes", []):
                if r in tm and e["mode"] != tm[r]:
                    bad.append(f"{e['el']} enters '{e['mode']}', style says '{tm[r]}' for {r}")
        rule("TEXTMODE", not bad, "; ".join(bad[:6]) or "text entrances match the style", style=True)
    mx = checks.get("max_event_moves")
    if mx is not None:
        n = len([c for c in plan.get("camera", []) if c["name"] != "land"])
        rule("MAXMOVES", n <= mx, f"{n} event moves (style max {mx})", style=True)
    return finish(d, k, name, rules, cam_fp, approve)


def finish(d, k, name, rules, cam_fp, approve):
    ok = all(r["status"] != "FAIL" for r in rules)
    res = {"scene": name, "kind": k, "checked": time.strftime("%Y-%m-%d %H:%M:%S"), "result": "PASS" if ok else "FAIL",
           "rules": rules, "inputs": inputs_of(d, k)}
    json.dump(res, open(os.path.join(d, "check.json"), "w"), indent=1)
    for r in rules:
        print(f"  {r['status']:6} {r['id']:9} {r['detail']}")
    print(f"{name}: {res['result']}")
    if approve:
        if not ok:
            print("not approved: the check must pass first"); sys.exit(1)
        json.dump({"approved": res["checked"], "camera": cam_fp}, open(os.path.join(d, "approved_camera.json"), "w"))
        res["inputs"] = inputs_of(d, k); json.dump(res, open(os.path.join(d, "check.json"), "w"), indent=1)
        print(f"{name}: camera stored as approved")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
