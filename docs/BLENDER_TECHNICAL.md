# Blender (real 3D) MG technical guide

The second way this kit builds MGs: real 3D scenes in Blender where everything is **fixed in space and only the
camera moves**, so every camera move has true parallax. Rendered flat (emission only, no lights) with EEVEE on the
GPU. It holds no look: colours, fonts, sizes, depths, camera curves and camera habits are learned from the references
into `style/blender.json` and STYLE.md. The values shipped there are neutral placeholders so the tools run.

Use it when the user asks for an MG "in 3D", "in Blender", "with parallax", or when the learned style says so. The
HyperFrames rules in ANIMATION_FUNDAMENTALS.md still hold (event peaks, every frame moves, text modes, joins).

## 1. Layout

```
blender/
  mg3d.py            the library (Scene: views, depth placement, images, text, bullets, camera rig, checks, output)
  rf.py              final render of one saved .blend (GPU only, resolution x scale, pixel compositor values scaled)
  render_parallel.py final render of many scenes, N Blender processes at once, ProRes + verification
style/blender.json   the learned 3D values (palette, fonts, depths, curves, shadows, entrance, safe margins)
In the video's own folder, under Motion Graphics (docs/FILES.md):
Project Files/Scenes/<scene>/build.py -> <scene>.blend (pictures and fonts packed inside), report.json
Renders/Previews/<scene>_r1.mp4                       review previews (H.264, Rec.709 tags)
Renders/<scene>_r1.mov                                deliveries (ProRes 422 HQ)
Renders/_work/                                        frames, contact strip, shadow cache (temporary)
```

Make the folder with `python3 tools/project_files.py scene "<video folder>" <scene> --engine blender`. A test inside the kit
uses `project/blender/<scene>/`, `project/blender/previews/` and `--out project/renders` instead.

Needs Blender 4.2+ (tested on 5.3), ffmpeg/ffprobe, python3. macOS path:
`/Applications/Blender.app/Contents/MacOS/Blender`. If Blender is missing, say so in one plain sentence and ask
before installing.

## 2. Coordinates and scale

- **Design space = the timeline frame in px** (W x H from style/blender.json, y down). Every size and position you
  pass is in that space, **as seen from a view** at the settled framing.
- Camera: 24 mm lens, 36 mm sensor, horizontal fit. Reference distance `D = W / 150` units, where the frame is
  `W / 100` units wide: **100 px = 1 unit at z = 0**.
- A view is `(x, y, camz)`; `s.view(x, y, zoom)` gives `camz = D / zoom`. `s.frame_view(px, py, z, view, zoom)` is the
  view that centres a given screen point; `s.onscreen(z, view, other)` is how much bigger something looks from
  another view (to hit a target size at the settled framing: `size = target / onscreen`).
- Pixels per unit at depth z: `ppu = 100 * D / (camz - z)`. `world(px, py, z, view)` places a point so it is seen at
  (px, py) from `view`, and elements further back are scaled up so they read at the size you pass. So **always pass
  on-screen sizes** and let depth do the scaling.
- Blender font size = `size_px * txt_scale * k` (`txt_scale` 1.3 was measured for Roboto; check a new font with
  `s.text_w()` against a rendered frame and store the value in blender.json).

## 3. Depth = composition

- Each element sits at its own depth (`depth` roles in blender.json: hero, text, quote, group_back, front, icon, bg).
  The values are learned per style; measure them from 3D references by comparing how far near and far elements
  travel during a camera move (parallax ratio = (camz - z_far) / (camz - z_near)).
- The background sits far back and is **fixed to the camera** at `finish()`; give it its own depth if the style's
  background does move.
- Paint order follows depth: put "behind" things behind.
- A group of characters meant to move together goes on one depth (or offsets <= ~0.2): "behind" then reads through
  colour, size and overlap.
- The more depth between two elements, the more they separate on a camera move: pick depths that keep related
  elements together through the style's typical move.

## 4. Camera rig

- `s.start(view)` creates `CAM_00_base`; every `s.move(name, peak, to_view, n, curve)` adds one child empty
  (`CAM_01_<name>` > `CAM_02_...` > `CAM`), so the rig reads like a stack of transform nodes. Moves chain from where
  the previous one left the camera and may overlap.
- Curves are CSS cubic-beziers **baked per frame** (LINEAR keys between): Blender flattens handles this steep.
  `mg3d.peak_frac(curve)` = where it is fastest (0-1), `mg3d.peak_speed(curve)` = peak / average speed (under ~2.5x
  reads as linear). `move()` starts the move `peak_frac * n` before the peak, so **the peak lands on the frame you give**.
- `s.land()` = an optional opening move from `land_zoom` closer, LANDING curve; whether a style uses one is learned.
- `s.slide(obj, peak, dx, dy, z, view)` = the rare content move, on its own empty.
- `report.json` → `measured_peaks` gives each move's measured fastest frame (speed index i = frame i to i+1, so
  expect the peak frame or one less). Check every one against its event before rendering.
- Curves in blender.json are named roles (LANDING, S, PUSH, REVEAL, SLIDE) holding plain placeholder eases. For a
  style, measure its real curves from its comps (keyframes in templates, or the per-frame motion of a reference
  video): where it is fastest and how steep, and store them.

## 5. Elements

- `s.bg()` the style background (image or video from style/, or the ground colour).
- `s.image(name, cx, cy, z, view, h_px=..)` PNG silhouette recoloured by a palette token (or full colour), with a
  pre-blurred soft drop shadow (cached). `enter=frame` = the style's entrance (rise + fade, values from blender.json).
- `s.icon(name, cx, cy, size, ...)` same box size for all icons of a kind.
- `s.text(lines, x, cy, z, view, size, face, mode="block"|"words", at, out)` `block` = the whole text fades up at
  once, `words` = words rise in turn (`stagger` f apart); which text uses which mode is style (STYLE.md). `face` = a key of `fonts` in blender.json.
- `s.bullets([(text, at), ...])` dot + text as ONE object (same frame, rise, ease). One line per bullet.
- `s.fit(text, max_w, max_size)` the largest size that fits a width (fitted titles); `s.text_w()` real metrics.
- Text shadows become **real blurred drop shadows** at `finish()` (glyphs rasterised and Gaussian-blurred; big text
  gets an offset that grows with size). Stacked hard copies read as a stepped outline: never fake shadows.
- Elements never change position after their entrance (only the camera moves). Exits are fades.

## 6. Build and check (every scene, before showing anything)

1. `build.py` per scene: content, then composition at the settled view, then camera, then `s.finish()`.
   Run `Blender -b --python build.py > build.log 2>&1`.
2. Write `plan.json` first (events + every camera move by name, incl. `land`), then after the build run
   `python3 tools/check_scene.py "<scene folder>"`: it reads report.json (measured peaks, still frames from
   every keyed value, title safe, entrances) and must PASS. Also read `warnings` in report.json (placeholder fonts,
   a move before frame 0).
3. Look at `<scene>_strip.jpg` and at frames around every event. **Measure** composition on rendered frames
   (centres, gaps, widths); balance is checked by measuring, not by eye.
4. A new review round = a new file name (`_b2`, `_b3`): an NLE may keep playing a cached old file.

## 7. Rendering

**Previews (revision rounds):** at `preview_scale` (0.5 = 1280x720 for a 2560x1440 timeline), EEVEE
`preview_samples` (16), H.264 CRF 18 with Rec.709 tags (`mg3d.ENC_H264`). Without the tags many players show a
colour shift (green tint).

**Finals (only after the user approves all the animation):** render from the **saved .blend files**, never rebuild.

```bash
python3 blender/render_parallel.py "<video folder>/Motion Graphics/Project Files/Scenes" --procs 6 --fps <edit rate>
```

- `rf.py` multiplies `resolution_percentage` by `--scale` (2 from a 50 % preview; same framing as approved; building
  at full res instead gave a different crop). Pixel-sized compositor values (Blur size, Translate X/Y, keyed or
  not) are multiplied too, otherwise blurs look half as strong.
- **GPU only, hard rule**: whenever a GPU exists nothing renders or denoises on the CPU. Cycles: compute device
  METAL/OPTIX/CUDA/HIP, only non-CPU devices enabled, `cycles.device = GPU`, `denoising_use_gpu = True` (CPU denoise
  was 4 of 5 s per frame), persistent data on. rf.py asserts it and logs the devices; render_parallel fails a scene
  whose log shows no GPU. EEVEE always runs on the GPU.
- **Samples**: flat EEVEE MGs 4 (no visible difference from 16); Cycles shots 8 + GPU denoise (identical to 64 in
  1:1 crops on flat-shaded scenes). Lighter denoiser settings didn't save time.
- **Parallel processes**: one Blender process leaves the GPU idle while one CPU core evaluates the scene and writes
  the PNG between frames. Measured, flat EEVEE MGs at 2560x1440 on a 40-core Apple GPU:

| Processes | 10 scenes, 1,834 f | s/frame | GPU busy | Speed-up |
|---|---|---|---|---|
| 1 | 4.08 min | 0.134 | 57 % | 1x |
| 4 | 1.31 min | 0.043 | 80 % | 3.1x |
| 6 | 1.16 min | 0.038 | 82 % | 3.5x |
| 8 | 1.19 min | 0.039 | 81 % | 3.5x (GPU-bound) |

  Full set: 51 scenes / 10,568 frames, 27 min with 1 process, **7.8 min with 6**. The drive was not the limit
  (~40 MB/s of PNG writes on a USB SSD). Heavy Cycles scenes already fill the GPU: 1-2 processes. On a new machine
  run `render_parallel.py <scenes> --bench` once and use the knee.
- Frames: PNG 8-bit RGB, compression 15. Encode: ProRes 422 HQ (`prores_videotoolbox` when present, else
  `prores_ks`), filter `scale=out_color_matrix=bt709:out_range=tv,format=p210le,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv`
  (without `setparams` the transfer is tagged sRGB). Each .mov is verified (size and frame count) before its PNGs are
  deleted (a 58-scene video left 24 GB of frames).
- Before a long final run, render one full-res still per scene (`rf.py ... --frame N`) and compare it, downscaled,
  with the approved preview frame (> ~35 dB PSNR = same picture).

## 8. Blender API gotchas (5.x)

- The compositor tree is `scene.compositing_node_group` (not `scene.node_tree`); keyed values live in
  `action.layers[].strips[].channelbags[].fcurves` (slotted actions), not `action.fcurves`.
- Save with absolute paths (`bpy.ops.file.make_paths_absolute()`, `save_as_mainfile(relative_remap=False)`):
  relative paths break when project folders move. `finish()` does both.
- `render.render(write_still=True)` writes `<prefix>.png` (no frame number).
- A script folder must not contain files named like Python modules (`queue.py` shadowed the stdlib and broke
  `concurrent.futures`).
- Paths with spaces or apostrophes: always quote them in shell; pass file lists through files, not `printf %q`.
- Large text objects: `calc_loop_triangles()` on the evaluated mesh gives the glyph triangles (used for shadows and
  for title-safe measurement).

## 9. Placing in the NLE

Same as HYPERFRAMES_TECHNICAL.md section 7 (place the picture only: renders carry the timeline's sound). Keep the user's trims (left offset) when swapping a preview for the
final, copy the clip colour, and re-time sound effects if a scene's start or length changed. Looks the editor adds on
the timeline (textures, overlays) are not baked; before a final render check the overlays' own ranges are intact.

## 10. Cinematic shots (blender/cine.py, skill cinema-shot)

Flat MGs (sections 1-7) are emission planes in EEVEE where only the camera moves. A cinematic shot is a lit scene:
Cycles, real materials, depth of field, haze, objects that animate. Same folder layout (`Scenes/<shot>/`
with plan.json, build.py, <shot>.blend, report.json, stills/), same checker, same final render.

- **Units:** metres, not design pixels. Build the set at real size (a page 0.21 x 0.297, or scaled up x10 for
  easier numbers: be consistent).
- **Shot(key, L, out_dir, view="AgX")**: factory-empty scene, Cycles, style W x H x preview_scale, 16 spp, adaptive,
  GPU denoise, persistent data, GPU-only devices (warns if none). `view="Standard"` keeps palette hexes exact when the
  shot must cut with flat MGs; AgX rolls highlights off like film.
- **Camera rig:** `camera(loc, target, lens, fstop)` makes `CAM_00_base > CAM` aiming at `CAM_TARGET` (Track To; it is
  also the focus object). Each move adds an empty to the chain, named `CAM_NN_<name>` so the checker matches it to
  plan.json: `push(name, peak, delta)` (dolly; `move_target=True` slides the aim too), `orbit(name, peak, degrees)`
  (pivot on the target; add after pushes that move the target). Moves are CSS beziers from the style's curves,
  baked per frame, fastest on `peak`. A move may start before frame 0: then frame 0 is already moving.
- **Elements:** `pop(ob, at)` (back-out overshoot), `exit(ob, at)`, `show_from(ob, f)`, `draw_on(curve, at)` (bevel end
  0 -> 1), `bake(idb, attr, f0, f1, fn)` for anything else (also `idb['prop']`).
- **Look helpers:** `backdrop(m, wall_y, floor_z)` seamless cyc (keep floor_z under the set or it hides the set),
  `haze(density)`, `glass_mat` (shadow rays pass), `mat(noise_bump=...)` surface breakup, `hand_circle` pen loop.
- **report.json** (`cine.measure`, works on any scene): measured fastest frame of every animated camera-chain empty
  (own local motion, so a child does not inherit its parent's peak), still frames, title safe of text and of objects
  with `ob["safe"] = True`, camera world path (approval fingerprint).
- **Rendering:** previews `finish(render_preview=True)`; finals `render_parallel.py <blend> --procs 1-2 --cycles N`.
  Test shot (desk, page, circle, card; 1280x720, 16 spp, AgX): 0.23 s/frame with 2 processes, GPU 84 %.
  Heavy shots (volumes, glass, many lights) take 10-60 s/frame at 1440p: time one frame first.
