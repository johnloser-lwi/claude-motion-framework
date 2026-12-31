---
name: cinema-shot
description: Build a CINEMATIC Blender shot (lit 3D scene, Cycles, depth of field, haze, a moving camera) for a video in this framework - documentary b-roll, a hero object with callouts, a desk / evidence board, a UI widget, a map or data shot, a title card. Use when the user asks for a "cinematic shot", "cinema shot", "Blender shot", "3D b-roll", "make it look filmed", or names a recipe below. Flat MGs that only need parallax use make-mg + Bloodshot instead.
---

# Cinema shot

Choose the best true 3D renderer per [shot requirements](../../../docs/BLOODSHOT.md). The steps below apply when Blender is selected.

A shot = one idea, a lit scene, a camera that always moves. Method: **agree on a picture, build to that picture,
prove it with one still, then render.** The design craft comes from the cinema-skill library in `references/`; the
build, checks and rendering are this framework's (`blender/cine.py`, `tools/check_scene.py`, `blender/render_parallel.py`).

## 0. Read first
- Make the shot folder in the video's own project folder ([where files go](../../../docs/FILES.md)):
  `python3 tools/project_files.py scene "<video folder>" <shot> --engine blender`. It is `<shot folder>` and `D` below.
- `style/STYLE.md` + `style/blender.json`: the style pack decides palette, fonts, camera curves, format (W x H, fps).
  Recipes and the reference frame decide the subject, light and finish; the style pack wins on colour and type.
- `docs/BLENDER_TECHNICAL.md` §10 (cinema shots: rig, API, checks, render numbers).
- The matching recipe (table in step 2) and `references/blender-playbook.md` before the first Blender call.
  `references/craft-and-techniques.md` for lens, light, timing, loops, vertical, physics, footage in a shot.

## 1. Brief and reference picture
- Get: the line it illustrates (and its frame length), what is on screen, every word of on-screen text.
- Reference picture: the user's own image or screenshots first. A generated frame (Magnific or another image tool)
  costs credits: **ask before generating**, one image per ask. No image tool: describe the planned frame in a few
  lines and get a yes on that.
- Never model a hero person, animal or hand from scratch: ask for a model (.blend/.fbx/.glb) or agree a treatment
  that hides it (silhouette, faceted statue). Props, rooms, paper, panels are fine to build.

## 2. Shot brief (write it before Blender) + plan.json
```
Shot: <name>, <frames> f at the style fps, style W x H, Cycles (GPU)
Design: what is where; all on-screen text in quotes
Animation: each beat with its FRAME (the first frame of the word it illustrates)
Camera: each move, which beat it peaks on (push / orbit / truck)
Lighting: key, rim, fill, practicals, haze      Finish: grade, bloom, grain (very low), vignette
```
`<shot folder>/plan.json` holds the same timing: `{"length": L, "events": {...}, "camera": [{"name": "in", "peak_on": "<event>"}]}`.

| The user wants | Read |
|---|---|
| hero object with callouts, see-through anatomy, globe / map highlight | `references/recipes-documentary.md` |
| desk / evidence board, page reveal, floating displays, giant set + tiny figures, price callout, magazines, light table, title card | `references/recipes-case-file-series.md` |
| drifting figure + glowing text, collectible card, puppet strings, callout following a subject | `references/recipes-astronaut-and-puppet.md` |
| 3 s UI widget (scan, map, code entry, lock) | `references/recipes-ui-widgets.md` |
| route on a map, bar / line chart, timeline, stat as people, comparison | `references/recipes-maps-and-data.md` |
| product hero, exploded view, logo reveal, moving type / quote, lower third, phone screen | `references/recipes-product-and-brand.md` |
| old photo with depth, headline, footage on a period TV, battle table, terrain flight | `references/recipes-archive-and-history.md` |
| night city, node network, DNA, dominoes, money stacks, miniature room, loop bg | `references/recipes-worlds-and-metaphors.md` |

The first four were rendered and fixed until they worked; the last four are untested (expect one more fix round).
Nothing fits: `references/rescue-guide.md` (shot-structure table + seven questions).

## 3. Build: `<shot folder>/build.py`
```python
import sys, os; sys.path.insert(0, "<framework>/blender"); import cine
D = os.path.dirname(os.path.abspath(__file__))
sh = cine.Shot("<shot>", L=150, out_dir=D)          # preview size = style W x H x preview_scale, 16 spp + GPU denoise
sh.world("ground", 0.12); sh.backdrop(sh.mat("cyc", "ground", rough=0.9), floor_z=-0.1)
...  sh.mat / emit_mat / glass_mat / haze / box / text / curve / hand_circle / area_light
sh.camera((0, -6, 3), (0, 0, 0.3), lens=50, fstop=2.8)   # aims at CAM_TARGET, focus on it
sh.push("in", peak=40, delta=(0, 1.5, -0.6))             # fastest on frame 40 (the event)
sh.orbit("turn", peak=100, degrees=15)                   # around the target; put after pushes
sh.draw_on(line, at=40); sh.pop(card, at=80); sh.show_from(ob, 60)
sh.finish(still_frame=<hero frame>)                      # .blend + report.json + a still in Renders/Previews
```
Run: `/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P "<shot folder>/build.py"`.
Build in order: assets and layout, materials, light, camera, element animation, finish. Every move is keyed on the
timeline (scrubbable). Text objects are kept inside title safe by the checker; mark other must-read objects `ob["safe"] = True`.

## 4. Check, then one still
1. `python3 tools/check_scene.py "<shot folder>"` until PASS (plan, every move fastest on its event, nothing
   still, title safe, no unplanned moves).
2. Look at the still yourself next to the reference, point by point: layout, every word, light direction and each
   named light, finish (grain low, bloom soft, no fireflies, no strips). Big change in the shot (wide -> pushed in,
   page reveal): render a still of each state (`Blender -b <shot>.blend --python-expr` frame_set + write_still).
3. Show the user the still(s). Full render only after a yes.

## 5. Render (GPU only)
- Time one frame at final settings first; tell the user the estimate. Over ~3 h: lower samples, thin volumes,
  fewer bounces; resolution last and only with the user's OK.
- Preview animation: `sh.finish(still_frame=N, render_preview=True)` -> the video's `Renders/Previews/<shot>_r1.mp4`.
- Final: `python3 blender/render_parallel.py "<shot folder>/<shot>.blend" --procs 1 --cycles <spp>`
  (heavy Cycles already fills the GPU: 1-2 processes; light shots 2). It refuses unchecked or changed scenes,
  enables only GPU devices, encodes ProRes 422 HQ and deletes the frames. Never `blender -b x.blend -a`.
- Report every file's full path, the render time, and anything that differs from the approved still.

## House rules (craft; the style pack overrides colour and type)
- One idea per shot; reveal elements one after another. Cinematic 4-6 s, widgets 3 s, slow reveals 8 s (or the line's length).
- The camera always moves, slowly, with parallax: a push, a drift, an orbit of 10-40 degrees.
- Looks filmed, not a 3D demo on black: lit backdrop (`backdrop`), one clear key, thin haze (`haze`).
- Grain very low. No flat outer glow: a thin bright edge plus layered haze. Soft bloom (compositor Glare) on bright parts.
- Texture and light over clean surfaces: `noise_bump` on paper, wood, metal; smudges on glass (`glass_mat` lets shadows through).
- Key + rim + a little fill; a dark shot must still read.
- Callouts: thin line from a point on the subject to a label (bold line + lighter sub-line); `draw_on` the line.
- Text steady, readable, inside the frame the whole move; cards square to the camera in orbits (Copy Rotation from CAM).
- Floating displays are real objects at different depths, never a flat overlay.
- Design both sides of anything that turns. Handwriting looks handwritten (a script font or an image), never typed.
- Every logo, title, card and name is original; take a reference's style, not its specifics.
- Shots are silent.

## Mistakes already made (do not repeat)
Heavy grain -> keep it very low. Dial behind glass dark -> shadow rays through glass. Hand-built animal childish ->
supplied model. 3D demo on black -> lit backdrop, key, mist. Cheap flat glow -> thin edge + haze. Page flip with
objects on it -> slide the page off. Flat interface overlay -> panels at depths. Stiff walking figures -> stand and
look around, light leads. Invisible beams -> thin haze. Callout drifting off frame -> checker SAFE. Missing planned
light -> check each light in the still. Backdrop floor hiding the set -> `backdrop(floor_z=...)` under the desk,
`wall_y` behind the subject. Render too long -> time one frame first.
