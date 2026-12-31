#!/usr/bin/env python3
"""Supersampled delivery render: crisp text and edges at any frame size.

Makes a scratch copy of SCENE whose page is 2x its own size (read from the root's data-width/data-height) with the whole
layout inside a scale(2) wrapper, renders it as ProRes 4444, then shrinks it to 1x with lanczos into
renders/<out>.mov (ProRes 4444, full-resolution colour, alpha kept). The scene's own index.html is not touched.
Why: a plain 1x render stair-steps diagonals (they crawl under zooms) and H.264 4:2:0 fringes coloured edges.

Sound: the timeline's own audio under the scene's span is added by default once the project has
timeline_audio.json and the scene's plan.json has "at" (tools/timeline_audio.py). --no-audio leaves it silent,
--audio asks for it even when the project default is off.

A scene in a video's own folder (docs/FILES.md) is given by its full path. Leave OUT_BASENAME out there: the render
goes to that video's Renders folder as <scene>_r1, _r2 ...

usage: ss_render.py SCENE [OUT_BASENAME] [--fps 30000/1001] [--work DIR] [--audio | --no-audio]
"""
import argparse, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("scene"); ap.add_argument("out", nargs="?")
ap.add_argument("--fps", default="30000/1001")
ap.add_argument("--work", help="scratch folder")
ap.add_argument("--audio", dest="audio", action="store_true", default=None, help="add the timeline audio")
ap.add_argument("--no-audio", dest="audio", action="store_false", help="leave the render silent")
a = ap.parse_args()

src = (HERE / a.scene).resolve()                          # a full path stays as it is
if src in (HERE, *HERE.parents) or not (src / "index.html").is_file():
    ap.error("Give a scene folder that has an index.html.")
sys.path.insert(0, str(HERE.parent / "tools")); import check_scene, project_files             # RULE GATE: no delivery before PASS
ok, msg = check_scene.gate(str(src))
if not ok:
    print("RENDER REFUSED:", msg); sys.exit(3)
try:
    cli = check_scene.hyperframes()
except RuntimeError as exc:
    sys.exit(str(exc))
video = project_files.scene_video(src)
try:
    out = project_files.output(src, a.out)
except ValueError as exc:
    ap.error(str(exc))
if not out:
    if not a.out or Path(a.out).name != a.out:
        ap.error("Give the output a name without a path.")
    out = HERE / "renders" / (a.out + ".mov")
    out.parent.mkdir(exist_ok=True)
scratch = Path(a.work or (video.work if video else HERE / "_ss")).resolve()
if scratch == src or src in scratch.parents:
    ap.error("The scratch folder must be separate from the scene.")
scratch.mkdir(parents=True, exist_ok=True)
job = tempfile.TemporaryDirectory(dir=scratch)
work = Path(job.name) / src.name
shutil.copytree(src, work, ignore=shutil.ignore_patterns("node_modules", ".hyperframes", "renders"))

p = work / "index.html"
s = p.read_text()
m = re.search(r'<div id="root"[^>]*>', s)
assert m, "no <div id=\"root\">"
W = int(re.search(r'data-width="(\d+)"', m.group(0)).group(1)); H = int(re.search(r'data-height="(\d+)"', m.group(0)).group(1))
s = re.sub(r' data-resolution="[^"]*"', "", s)
s = re.sub(r'content="width=\d+, height=\d+"', f'content="width={2*W}, height={2*H}"', s)
css = (f"<style>html,body{{width:{2*W}px!important;height:{2*H}px!important}}"
       f"#root{{width:{2*W}px!important;height:{2*H}px!important}}"
       f"#ss{{position:absolute;left:0;top:0;width:{W}px;height:{H}px;overflow:hidden;transform:scale(2);transform-origin:0 0}}</style>\n  </head>")
s = s.replace("</head>", css, 1)
m = re.search(r'<div id="root"[^>]*>', s)
tag = m.group(0).replace(f'data-width="{W}"', f'data-width="{2*W}"').replace(f'data-height="{H}"', f'data-height="{2*H}"')
body_script = s.index("<script>", m.end())
close = s.rindex("</div>", m.end(), body_script)          # the root's closing tag = last </div> before the body script
s = s[:m.start()] + tag + '<div id="ss">' + s[m.end():close] + "</div></div>" + s[close + 6:]
p.write_text(s)

raw = work / "raw_2x.mov"
r = subprocess.run([cli, "render", str(work), "-f", a.fps, "-q", "delivery", "--format", "mov",
                    "-o", str(raw)], cwd=HERE, capture_output=True, text=True)
if r.returncode != 0 or not raw.exists():
    print(r.stdout[-3000:], r.stderr[-3000:]); sys.exit(1)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw),
                "-vf", f"scale={W}:{H}:flags=lanczos+accurate_rnd+full_chroma_int",
                "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0", str(out)], check=True)
n = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_frames", "-show_entries",
                    "stream=nb_read_frames,width,height", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
job.cleanup()
import timeline_audio
snd = timeline_audio.apply(str(out), str(src), want=a.audio, log=lambda m: None)
project_files.record(src, out, "project/ss_render.py",
                     ["--fps", a.fps] + ([] if a.audio is None else ["--audio" if a.audio else "--no-audio"]))
print(f"{src.name} -> {out}: {n}  {snd}")
