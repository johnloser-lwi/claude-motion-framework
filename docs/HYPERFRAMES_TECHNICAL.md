# HyperFrames technical guide

**For a video** make the scene with `python3 tools/project_files.py scene "<video folder>" <scene> --engine html` and give
`check_scene.py`, `sync.sh` and `ss_render.py` its full path, without an output name ([file guide](FILES.md)). The `project/`
paths below describe tests inside the kit.

HyperFrames renders a local HTML page with a seekable GSAP timeline. [Setup](SETUP.md) selects current stable
releases and tests them. The kit's `project/package.json` and lockfile record its actual renderer versions.

Trade-offs to state when proposing it: the result is a flat clip (no keyframe tweaks in the NLE), plugins can only be
imitated, and every change goes through code.

## 1. Layout

```
engine/        core.js (global K) + base.css. Style-neutral. Shared by every style.
style/         the learned style pack (tokens, fonts, eases, PNGs). See STYLE_LEARNING.md.
project/
  package.json   HyperFrames and GSAP versions selected by tools/setup.py
  _template/     hyperframes.json
  _starter/      index.html that every new scene starts from
  mk.sh NAME     new scene folder; copies engine/ -> assets/engine, style/ -> assets/style
  sync.sh [S..]  re-copy engine/ and style/ into scenes after editing them
  ss_render.py   supersampled delivery render (section 6)
  ss_all.sh      delivery render of every scene
  sheet.sh V P   contact sheet + still-frame count of a video
  renders/       delivered .mov files
  <scene>/       one scene = one composition
```

A scene only sees its own `assets/` copy: after editing `engine/` or `style/`, run `./sync.sh`.

## 2. Composition contract

```html
<html lang="en" data-fps="29.97">
<head>
  <meta name="viewport" content="width=2560, height=1440" />
  <script src="assets/engine/gsap.min.js"></script>
  <link rel="stylesheet" href="assets/engine/base.css" />
  <link rel="stylesheet" href="assets/style/style.css" />
  <script src="assets/engine/core.js"></script>
  <script src="assets/style/style.js"></script>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="4.004" data-width="2560" data-height="1440">
    ... layers ...
  </div>
  <script>
    K.setup();
    const tl = gsap.timeline({ paused: true });
    ... tweens positioned with K.f(frame) ...
    window.__timelines = window.__timelines || {};
    window.__timelines["main"] = tl;
    tl.seek(0);
  </script>
</body></html>
```

- `data-duration` (seconds) = frames / fps. Work in frames; `K.f(n)` converts.
- Another frame size: change `data-width/height`, the viewport meta and `--W/--H` in style.css together.
- Every `<video>` with `data-start` needs an `id` and class `clip`, or it freezes.
- Don't nest timed media inside another element with `data-start`. Keep timed media directly under `#root`.
- One paused root timeline on `window.__timelines["main"]`. Deterministic only: no `Math.random()`, `Date.now()`,
  fetches.
- Paint order = DOM order / z-index.
- The delivery .mov keeps **alpha**: the page/body background does not render. Paint the ground with
  `<div class="ground">` (or a background video) as the first layer; leave it out for overlays over A-roll.
- One root composition per folder. Backups go in `project/_v1/`, not the scene folder.

## 3. Engine (`K`)

| Helper | Does |
|---|---|
| `K.f(n)`, `K.FPS`, `K.bez(x1,y1,x2,y2)` | frames to seconds; CSS cubic-bezier as an ease |
| `K.RISE / WORD / CAM / DRAW` | eases (the style overrides them) |
| `K.rise(tl, el, at, {dy,n,s0,ease})` | element rises + fades in |
| `K.block(tl, el, at, ...)` | label text, whole block at once |
| `K.words(tl, sel, at, {dy,n,st})` | quote words rise in turn |
| `K.span(tl, el, from, to, startF, endF, peakF)` | THE camera move: keyed on two frames, fastest at `peakF` |
| `K.peakEase(tp)` | the ease behind span |
| `K.cam(tl, el, from, to, peak, n)` | windowed S-curve centred on `peak` (sliced if it would start before 0) |
| `K.steady(tl, el, from, to, a, b)` | constant-speed drift |
| `K.originFor(c, t, s)` | transform-origin for red-box framing |
| `K.taperCross` / `K.drawCross` | tapered strike cross (colour `--strike`), `.tx[data-w][data-h]` auto-built |
| `K.placeChar` / `[data-char]` | character by head position and height (geometry in `K.CH`, PNG in style/) |
| `K.setup()` | wires `[data-char]`, `.sil[data-src]`, `.tx[data-w]` |

## 4. Check

```bash
python3 tools/check_scene.py project/my_scene
```
The checker runs the local CLI with `check --at-transitions --json`, verifies browser sampling and compares the
page duration in frames to the edit plan. Inspect any warnings and any text the contrast pass could not sample.
For a detailed report run `./node_modules/.bin/hyperframes check my_scene --at-transitions` inside `project/`.
After syncing assets, run the checker again.

| Finding | Fix |
|---|---|
| `media_missing_id` | add `id` to the `<video>` |
| StaticGuard nested `data-start` | move the video out of the timed wrapper |
| `multiple_root_compositions` | move backup html out of the scene folder |
| `content_overlap` on a deliberate overlap | `data-layout-ignore` on the container |
| `page_error: K is not defined` | scene doesn't load `assets/engine/core.js` (run `./sync.sh <scene>`) |
| `first_frame_empty` (warning) | fine when the scene rises in from the background |

Look at frames, not just the check:
- Draft from `project/` at the edit's actual frame rate, e.g. `./node_modules/.bin/hyperframes render my_scene -q draft -f 24 -o /tmp/x.mp4`.
- Exact frames: `ffmpeg -i X.mov -vf "select=eq(n\,30)+eq(n\,119),scale=960:-2,tile=1x2" -frames:v 1 out.png`.
- Check the first frame of each reveal, the frames the user flagged, and the last frame.
- macOS Homebrew ffmpeg may lack drawtext: label frames with PIL. libx264 needs even sizes.

## 5. Verify camera peaks

`python3 tools/check_scene.py <scene>` measures every planned camera move in headless Chrome and checks its fastest
frame against the event in plan.json (also still frames, title safe, entrances). The snippet below is a quick test of
a curve on its own.

```bash
node -e 'global.window={};global.document={documentElement:{dataset:{}},querySelectorAll:()=>[]};
require("./engine/core.js");const K=window.K;const L=111,P=26,e=K.peakEase(P/L);let b=0,bf=0;
for(let fr=1;fr<L;fr++){const s=e((fr+.01)/L)-e((fr-.01)/L);if(s>b){b=s;bf=fr}}console.log("fastest frame",bf)'
```
Run from the framework root. The fastest frame must equal the event frame. (Use the instantaneous speed as here: a
±0.5-frame average can tip one frame late on an asymmetric curve.)

## 6. Delivery render (2x supersample, ProRes 4444)

Plain 1x renders stair-step diagonals (they crawl under zooms), and H.264 4:2:0 fringes saturated edges.

```bash
cd project && python3 ss_render.py <scene> <OutName> [--fps 30000/1001]   # -> renders/<OutName>.mov
./ss_all.sh
```
It copies the scene to a temporary folder (`Renders/_work`, or `_ss/` in the kit), doubles the page (read from the root's `data-width/height`) with the layout inside a
`scale(2)` wrapper, renders ProRes 4444, then lanczos-downscales to ProRes 4444 `yuva444p10le` (alpha kept). The
scene's own index.html is not touched. Never deliver a 1x H.264 render; drafts are for layout only. Renders run one at
a time; run long batches in the background.

### Sound in renders (on by default)

Every render (ss_render.py, render_parallel.py, mg3d previews) gets the edit's own sound under the scene's span, so
the user can judge timing by ear on the review page: `tools/timeline_audio.py` cuts the project's timeline WAV from
the scene's `at` frame (plan.json) for exactly the render's length (silence after the WAV ends) and muxes it without
touching the picture (PCM in .mov, AAC in .mp4). Setup once per project: export the timeline's full mix as a WAV
from its first frame into the video's `Project Files/Audio/`, then write `Project Files/timeline_audio.json`:
`{"file": "Audio/timeline.wav", "fps": 29.97, "file_starts_at": 0, "default": true}`. Re-export the WAV after the
edit changes. Per render: `--no-audio` leaves it silent, `--audio` forces it when the default is off. Add or remove
the sound on an existing file: `python3 tools/timeline_audio.py <video> [--at FRAME] [--strip]`. A render that can't
get its sound (no config, no `at`) is still delivered, silent, and the render line says why.

## 7. Placing in DaVinci Resolve (if the user edits in Resolve)

- Renders carry the timeline's own sound: place the PICTURE only, or the voice-over plays twice:
  `mp.AppendToTimeline([{"mediaPoolItem": mpi, "trackIndex": t, "recordFrame": f, "mediaType": 1}])` (1 = video
  only). After any placement or ReplaceClip, check no new item appeared on the audio tracks
  (`tl.GetItemListInTrack("audio", n)` before / after); delete only an item you just added.

- Import into a sub-bin of your own (e.g. `Claude MG <project>`), not the user's bins.
- Place at the marker frame on a track above the A-roll; name clips `C<frame> <Name> HyperFrames (Claude)`.
- Timeline looks (texture, grain, glow) stay the user's bin clips on tracks above; never bake them.
- Update after a revision (same path, same length):
  ```python
  HOME = tl.GetCurrentTimecode()
  mpi = item.GetMediaPoolItem(); mpi.ReplaceClip(mpi.GetClipProperty("File Path"))
  if item.GetName() != name: item.SetName(name)     # ReplaceClip resets the name
  tl.SetCurrentTimecode(HOME)
  ```
- Verify with `get_image(frame_offset = item.GetStart() - tl.GetStartFrame() + n)`, `n` inside the clip.
- Don't save the project, switch pages, select clips, or touch clips the user edited by hand, unless asked.
