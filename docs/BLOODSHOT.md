# Bloodshot workflow

[Bloodshot source and examples on the dev branch](https://github.com/anomalyco/bloodshot/tree/dev)

Use Bloodshot first for new 2D work, including parallax, silhouettes, kinetic quotes, icon grids and charts.
An explicit renderer request takes priority. Keep approved and in-progress scenes in their existing engine unless
the editor asks for a migration. Use HyperFrames for HTML-specific features or when Bloodshot cannot meet a
verified requirement. Explain any fallback and record the choice in the project log.

For true 3D compare rig reuse, anatomy, camera movement, lights, shadows, asset conversion, render time
and effort per revision. Test a representative frame first. A static mesh test does not establish animated
FBX support. Use the [Blender workflow](BLENDER_TECHNICAL.md) when its tools fit. The compiler below covers
2D layers at different depths. Only deliver through an engine with verified checks and output.

## Runtime

From the kit root run `python3 tools/bloodshot_render.py --verify`. This checks HarfBuzz, native preflight, Metal
rendering, ProRes conversion, frame timing, Rec. 709 tags and decoded transparency. Requires macOS, Python 3.9+,
Bloodshot, hb-shape, FFmpeg and ffprobe.

The tested Mac used the Homebrew CLI 0.1.1 and the
[SDK at ac8069b](https://github.com/anomalyco/bloodshot/tree/ac8069bf77b0170f6466c7a34c805a3b1c2de61f).
The CLI alone lacked the project renderer. From a compatible SDK checkout with its build prerequisites,
run `./scripts/bloodshot warmup` and set `BLOODSHOT_PROJECT_RENDER` to the absolute path of
`target/project_render`. Alternatively install the verified executable once at
`~/Library/Application Support/Motion Kit/Bloodshot/project_render`. The environment variable takes priority.
Keep SDKs and binaries outside client kits. Recheck after upgrades. The moving dev branch is a reference,
not a requirement to update a working kit.

## Start a scene

Work in a client copy. Follow [planning and review](REVIEW_WORKFLOW.md), learn the style and measure cues.
Make the scene with `python3 tools/project_files.py scene "<video folder>" <scene>` ([file guide](FILES.md)), then
fill in `plan.json` and `scene.json`. Keep client material out of the shared master.
Here is a self-contained timing test. Replace test settings with the actual edit and learned style for production.

```json
{"engine":"bloodshot","length":90,"at":null,"events":{"open":0,"trace":8},
 "camera":[{"name":"pull","peak_on":"open"}]}
```

```json
{
  "size":[960,540],"rate":"30","shutter_deg":180,"shutter_samples":4,
  "distance":10,"initial":9,"depths":{"plot":0},
  "moves":[{"name":"pull","start":0,"duration":120,"delta":1,"curve":"out"}],
  "tokens":{"ink":"#eeeeee"},
  "layers":[
    {"id":"back","src":{"type":"solid","color":"#151515"},"rect":[0,0,960,540]},
    {"id":"origin","src":{"type":"solid","color":"$ink","radius":8},"parent":"plot","rect":[192,332,16,16]},
    {"kind":"graph","id":"trace","parent":"plot","points":[[200,340],[400,240],[550,300],[740,160]],
     "width":5,"color":"$ink","at":"$trace","frames":45,"curve":"out","dots":[[16,"$ink",null]]}
  ],
  "decorative":["back"]
}
```

For a graphic over the speaker's footage set `"over_aroll": true` in the plan. It may then have no camera move
(`"camera": []`, `"moves": []`) and may hold still. Full-screen graphics still need a camera move.

Use the edit rate as an exact string, including fractions when supported. Set `at` to the start frame
relative to the first frame of the edit. Use null only for standalone work. Configure
`Project Files/timeline_audio.json` per [timeline audio](../tools/timeline_audio.py) with the current edit mix.
A missing mix or rate mismatch blocks a timed render by default. Use `--no-audio` for intentional silence.

## Build, review and revise

```sh
python3 tools/bloodshot_scene.py "<scene folder>"
python3 tools/check_scene.py "<scene folder>"
python3 tools/bloodshot_render.py "<scene folder>" --preview     # Renders/Previews/<scene>_r1.mp4
python3 tools/bloodshot_render.py "<scene folder>"               # Renders/<scene>_r1.mov
```

The generated `bloodshot.json` is a native project. Keep the input JSON as the source of truth.
The generator refuses to overwrite unrecognized native edits. Preserve those in a separate folder and
reconcile the source first. A changed plan, source, native document, asset, font, approval, mix or
renderer requires a fresh check. Check every move peak and view frames at each entrance, transition,
overlap and the cut. Layout checks use projected rectangles and font advances. Inspect overhangs, shadows,
masks, blur and actual readability in decoded frames.

Publish one completed batch through [Motion Review](TIMELINE_REVIEW.md). A clip needs no full cut.
Inspect the selected version and listen to the cue. Read notes and Script Sync flags before revising.
Only after explicit approval run `python3 tools/check_scene.py "<scene folder>" --approve`.
Keep the lock during revisions. Preserve the move list and depths for copy edits.
Rebuild, check and render again. The next round number is chosen for you.

For approved delivery at twice the design dimensions use
`python3 tools/bloodshot_render.py "<scene folder>" --scale 2`.
Use scale 1 for a full-size design. MOV is Rec. 709 ProRes 422 HQ, or 4444 with `--alpha` and transparent
artwork. MP4 is review only. Verify the actual size, rate, color, alpha and mix against the edit.
Jobs run in `Renders/_work` and are removed after success. A scene outside a video folder needs an output file
on the same volume and keeps failed jobs in its hidden `.bloodshot` folder. Never render directly over a reviewed version.

## Color and transparency

Flat colors keep the exact values of the design. `--verify` renders swatches and fails if any channel shifts.

See-through color needs one extra step. Web pages, design tools and Resolve mix screen values. Bloodshot mixes
light, so 14% cyan on a navy card comes out visibly different. Changing only the opacity fixes one color channel
and leaves the others off. Add `over` with the color of the surface underneath, or several shades for a gradient:

```json
{"id":"area","src":{"type":"path","viewbox":[1920,1080],"fill":"$accent","commands":[["M",300,700],["L",900,400],["L",900,700],["Z"]]},
 "rect":[0,0,1920,1080],"at":"$gain","transform":{"opacity":0.14},"entrance":[24,0,"out","fill","block"],
 "over":["#122F45","#102B3F","#0F2739"]}
```

Write the color and opacity as designed. The compiler finds the fill and opacity that look the same, including
during the fade. It works for layers with one flat color or a tint, and for quotes. Per-frame opacity keys also
work. Without `over` an entrance replaces the layer's own opacity, with `over` it fades up to it.

- Use it for anything see-through or fading on a card or background drawn in the same scene.
- Leave it out over empty ground in an `--alpha` render. Resolve does that mix and already matches the design.
- Shadows follow the same split. Over empty ground use the design's opacity and blur. On a surface in the scene
  the same shadow looks too weak. Start near `1-(1-opacity)^3` with 1.2 times the blur, then compare a test frame.
  A CSS `drop-shadow()` filter blurs twice as wide as `box-shadow` with the same number.
- Use 16 `shutter_samples` for fast small elements. With 4 they leave separate ghost copies.

When rebuilding an older scene, render both and compare the same frames before replacing it.

## Layer recipes

Use `style/bloodshot.json` in the client kit (each video builds from its own copy in `Project Files/Style`) for a flat map of named values such as ink, font, easing
and entrance lengths. Scene tokens override style values. Event names take precedence over both.
A string like `"$trace"` resolves to the event frame. Paths are relative to the scene. Curves accept
`linear`, `out`, `expo`, `smooth`, `cubic` or four cubic Bézier coordinates.
Each move adds a distance delta to the shared camera. At depth z the group scale is
`(distance - z) / (camera - z)`. Extend motion through the cut. The checker measures peak speed
of each component and checks visible group motion and projected bounds on each frame.

Layers paint in list order. Declare file sources in `media` by name. Set `decorative` only for intentional
bleed such as full-frame backgrounds. For silhouettes use a media name, a rectangle, optional tint,
shadow and an entrance. Shadow values are horizontal offset, vertical offset, radius and opacity.
Entrance values are duration, vertical travel, curve, role and text mode. For example, these fragments
assume named media, depth groups, events and style tokens are already defined.

```json
[
  {"id":"speaker","src":"silhouette","parent":"front","rect":[120,110,180,310],
   "tint":"$ink","shade":[3,4,8,0.4],"entrance":[24,30,"out","sil","block"]},
  {"kind":"quote","id":"copy","parent":"type","text":"A short line of copy",
   "font":"$font","size":32,"center":[580,220],"width":410,"leading":44,
   "color":"$ink","at":"$speech","stride":3,"entrance":[18,10,"expo","quote","words"]},
  {"kind":"grid","id":"units","src":"icon","parent":"rear","origin":[350,340],
   "count":[3,2],"step":[60,52],"size":[36,36],"scale":1,"at":"$units","stagger":[2,3],
   "tint":"$ink","shade":[2,3,6,0.35],"entrance":[12,8,"out","icon","block"],
   "change":{"column":1,"at":"$split","step":[1,2],"color":"$accent","frames":10,"curve":"smooth"}},
  {"kind":"defocus","id":"transition","parent":"rear","at":"$fade","frames":18,
   "opacity":0.12,"radius":24,"curve":"cubic"}
]
```

Quotes wrap using the actual font's HarfBuzz advances and a constant space width. Word timing continues
across lines. Grid coordinates and counts are horizontal then vertical. The change starts at a zero-based
column and extends to the right. Defocus dims its parent and blurs all preceding layers. Put sharp axes,
paths and captions after it. Graph points are absolute design pixels. Each dot uses diameter, fill and
optional shadow. The trim and all dots use the same cumulative path distance.

Text can also type, count and scale. These need no special recipe:

- Typing: give a text source an `animator`, such as `{"ty":38,"opacity":0,"selector":{"basis":"characters",
  "shape":"ramp_up","start":0,"end":0.35,"offset":[{"at":0,"value":-0.35},{"at":36,"value":1}]}}`. Here the line takes 36 frames.
- Counting numbers: one text layer per value, each with `at` and `end` for the frames it shows. Generate them with a short script.
- Drawn ticks and lines: a path source with keyed `trim_end` from 0 to 100.
- Filled shapes: a path source with `fill` and commands ending in `["Z"]`. Curves use `["C",x1,y1,x2,y2,x,y]`.

Rectangles need even positions and sizes. Move by fractions with `tx` and `ty`. Test a feature in a small render before
calling it unsupported.
