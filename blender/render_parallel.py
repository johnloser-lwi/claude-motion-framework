"""Final render of many saved .blend scenes, several Blender processes at once, then ProRes.

    python3 render_parallel.py <scene.blend | folder> ... [--procs 6] [--scale 2] [--cycles N] [--eevee N] [--fps F] [--keep-frames]
                               [--audio | --no-audio] [--out DIR, only outside a video folder]

A scene in a video's own folder (docs/FILES.md) goes to that video's Renders folder as <scene>_r1.mov, _r2 ... and its
frames to Renders/_work. Any other scene uses --out:

A folder means every <name>/<name>.blend inside it. Each scene renders through rf.py (GPU only) to
<out>/<name>_frames/f_####.png, is checked (frame count = the scene's), encoded to <out>/<name>_full.mov
(ProRes 422 HQ, Rec.709 tags, hardware encoder when present) and verified; then the PNGs are deleted.
The timeline's own audio under the scene is muxed in by default (tools/timeline_audio.py: needs the project's
timeline_audio.json and "at" in the scene's report.json / plan.json); --no-audio leaves the files silent.

Why parallel: one Blender process leaves the GPU idle while one CPU core evaluates the scene and saves the PNG.
Measured on flat EEVEE MGs (40-core Apple GPU, 1440p): 1 proc 0.134 s/frame (GPU 57 % busy), 4 procs 3.1x faster,
6 procs 3.5x (GPU 82 %), 8 procs no better (GPU-bound). Heavy Cycles scenes already fill the GPU: use 1-2.
Find the knee on a new machine with --bench (renders the first 10 scenes at 1, 4, 6, 8 procs, deletes the frames).
"""
import os, sys, json, time, re, shutil, subprocess, threading, platform
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import project_files, timeline_audio
BLENDER = os.environ.get("BLENDER") or next((p for p in ("/Applications/Blender.app/Contents/MacOS/Blender",
                                                          shutil.which("blender") or "") if p and os.path.exists(p)), "blender")
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
VF = ("scale=out_color_matrix=bt709:out_range=tv,format=p210le,"
      "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")   # without setparams trc = sRGB


def args():
    a = sys.argv[1:]; o = {"procs": 6, "scale": 2.0, "out": None, "keep": False, "bench": False, "fps": "30", "audio": None, "name": None}
    files = []; i = 0
    while i < len(a):
        if a[i] == "--procs": o["procs"] = int(a[i + 1]); i += 2
        elif a[i] == "--scale": o["scale"] = float(a[i + 1]); i += 2
        elif a[i] == "--out": o["out"] = a[i + 1]; i += 2
        elif a[i] == "--name": o["name"] = a[i + 1]; i += 2      # make a deleted round again (tools/project_files.py)
        elif a[i] == "--fps": o["fps"] = a[i + 1]; i += 2
        elif a[i] in ("--cycles", "--eevee"): o.setdefault("samples", []).extend([a[i], a[i + 1]]); i += 2
        elif a[i] == "--keep-frames": o["keep"] = True; i += 1
        elif a[i] in ("--audio", "--no-audio"): o["audio"] = a[i] == "--audio"; i += 1
        elif a[i] == "--bench": o["bench"] = True; i += 1
        else: files.append(a[i]); i += 1
    blends = []
    for f in files:
        if os.path.isdir(f):
            for d in sorted(os.listdir(f)):
                b = os.path.join(f, d, d + ".blend")
                if os.path.exists(b): blends.append(b)
        else:
            blends.append(f)
    return blends, o


def encoder():
    enc = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return ["-c:v", "prores_videotoolbox", "-profile:v", "hq"] if "prores_videotoolbox" in enc else \
           ["-c:v", "prores_ks", "-profile:v", "3"]


def gpu_sampler(store, stop):
    if platform.system() != "Darwin":
        return
    while not stop.is_set():
        s = subprocess.run(["ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"], capture_output=True, text=True).stdout
        m = re.search(r'"Device Utilization %"=(\d+)', s)
        if m: store.append(int(m.group(1)))
        time.sleep(1)


def render_one(blend, out, o, encode=True):
    name = os.path.splitext(os.path.basename(blend))[0]
    video = project_files.scene_video(os.path.dirname(os.path.abspath(blend))) if encode else None
    fr = os.path.join(video.work if video else out, name + "_frames") + "/"; os.makedirs(fr, exist_ok=True)
    if video:                                                  # frames of a stopped render would spoil the count
        for f in os.listdir(fr): os.remove(fr + f)
    t = time.time()
    r = subprocess.run([BLENDER, "-b", blend, "-P", os.path.join(HERE, "rf.py"), "--", fr + "f_", "--scale", str(o["scale"])] + o.get("samples", []),
                       capture_output=True, text=True)
    info = re.search(r"^RF (\S+) (\d+) (\d+) .*gpus (\[.*?\]) frames (\d+) (\d+)", r.stdout, re.M)
    pngs = sorted(f for f in os.listdir(fr) if f.endswith(".png"))
    res = {"scene": name, "rc": r.returncode, "pngs": len(pngs), "sec": round(time.time() - t, 1)}
    if not info:
        res["error"] = (r.stdout + r.stderr)[-800:]; return res
    eng, W, H, gpus, f0, f1 = info.groups()
    res.update(engine=eng, size=f"{W}x{H}", gpus=gpus, want=int(f1) - int(f0) + 1)
    res["ok"] = r.returncode == 0 and len(pngs) == res["want"] and gpus != "[]"
    if res["ok"] and encode:
        scene = os.path.dirname(os.path.abspath(blend))
        mov = str(project_files.output(scene, o["name"]) or os.path.join(out, f"{name}_full.mov"))
        e = subprocess.run([FFMPEG, "-v", "error", "-y", "-framerate", o["fps"], "-start_number", str(int(f0)),
                            "-i", fr + "f_%04d.png", "-vf", VF] + encoder() + ["-r", o["fps"], mov], capture_output=True, text=True)
        pr = subprocess.run([FFPROBE, "-v", "error", "-count_packets", "-select_streams", "v", "-show_entries",
                             "stream=width,height,nb_read_packets", "-of", "csv=p=0", mov], capture_output=True, text=True).stdout.strip()
        res["mov"] = mov; res["probe"] = pr
        res["ok"] = e.returncode == 0 and pr == f"{W},{H},{res['want']}"
        if res["ok"]:
            res["audio"] = timeline_audio.apply(mov, os.path.dirname(os.path.abspath(blend)), want=o["audio"], log=lambda m: None)
            project_files.record(scene, mov, "blender/render_parallel.py",
                                 ["--procs", o["procs"], "--scale", o["scale"], "--fps", o["fps"], *o.get("samples", [])]
                                 + ([] if o["audio"] is None else ["--audio" if o["audio"] else "--no-audio"]))
        elif video and os.path.exists(mov):
            os.remove(mov)                                     # never leave a broken file under a round's name
        if res["ok"] and not o["keep"]:
            shutil.rmtree(fr)
    return res


def run(blends, o, procs, encode=True):
    util = []; stop = threading.Event()
    th = threading.Thread(target=gpu_sampler, args=(util, stop), daemon=True); th.start()
    t0 = time.time()
    with ThreadPoolExecutor(procs) as ex:
        res = list(ex.map(lambda b: render_one(b, o["out"], o, encode), blends))
    dt = time.time() - t0; stop.set(); th.join()
    frames = sum(r["pngs"] for r in res)
    summ = {"procs": procs, "scenes": len(blends), "frames": frames, "minutes": round(dt / 60, 2),
            "s_per_frame": round(dt / max(frames, 1), 4), "gpu_util_avg": round(sum(util) / len(util), 1) if util else None,
            "failed": [r for r in res if not r.get("ok")]}
    return res, summ


if __name__ == "__main__":
    blends, o = args()
    if not blends:
        print(__doc__); sys.exit(1)
    videos = [project_files.scene_video(os.path.dirname(os.path.abspath(b))) for b in blends]
    if any(videos) and (o["out"] or not all(videos)):
        sys.exit("Scenes in a video folder render to its Renders folder. Leave --out away and render other scenes separately.")
    if o["name"] and (len(blends) != 1 or not videos[0]):
        sys.exit("--name is for making one deleted round of a scene in a video folder again.")
    if videos[0]:
        o["out"] = str(videos[0].work)
    o["out"] = o["out"] or os.path.join(os.path.dirname(os.path.dirname(blends[0])), "full")
    os.makedirs(o["out"], exist_ok=True)
    if o["bench"]:
        o["keep"] = True
        for n in (1, 4, 6, 8):
            bo = dict(o, out=os.path.join(o["out"], f"_bench_{n}"))
            os.makedirs(bo["out"], exist_ok=True)
            _, summ = run(blends[:10], bo, n, encode=False)
            print(json.dumps(summ), flush=True); shutil.rmtree(bo["out"])
        sys.exit(0)
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools")); import check_scene   # RULE GATE
    refused = [m for ok, m in (check_scene.gate(os.path.dirname(os.path.abspath(b))) for b in blends) if not ok]
    if refused:
        print("RENDER REFUSED (every scene must pass tools/check_scene.py first):\n  " + "\n  ".join(refused)); sys.exit(3)
    res, summ = run(blends, o, o["procs"])
    json.dump(res, open(os.path.join(o["out"], "render_log.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))
    sys.exit(1 if summ["failed"] else 0)
