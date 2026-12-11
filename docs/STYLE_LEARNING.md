# Learning a style from references

Goal: turn whatever the user drops in `references/` (stills, screenshots, videos, template exports, fonts, PNG
assets, brand guides) into a **style pack** in `style/`, get it approved on one test scene, then build every MG with
it. The engine and ANIMATION_FUNDAMENTALS.md stay the same; only `style/` changes.

## 0. Inventory

List everything in `references/` (subfolders `stills/ videos/ fonts/ assets/ templates/`, plus `notes.md`, which you write from what
the user tells you in chat; the user was told how to fill the folders in README.md section 3) and sort it:

| Kind | Used for |
|---|---|
| Stills / screenshots of finished MGs | palette, layout, type, shadows, density, framing |
| Videos of finished MGs | all of the above + motion: entrance distance/length/ease, camera moves, stagger |
| Template project exports (Fusion .setting / .comp, AE, Cavalry) | exact eases, sizes, offsets (read the numbers, don't guess) |
| Fonts (.ttf/.otf) | copy into `style/fonts/` and declare with `@font-face` |
| PNG assets (characters, icons, logos) | copy into `style/`; characters get geometry via `tools/char_geometry.py` |
| Brand guide / `notes.md` | hard constraints (colour roles, do/don't), frame size + frame rate, timeline layers |

If something the style obviously needs is missing (the font file, the character PNGs, a video for motion), **ask for
it** before inventing a substitute. If the user only has one image, learn the look from it and use the neutral motion
defaults; say which parts are guessed.

## 0.5 Whole videos: let the tool cut them up first

When `references/videos/` holds finished videos (longer than a minute, with talking head, b-roll and graphics),
run the whole-video study on each one BEFORE steps 1 and 2:

```
.venv/bin/python tools/study_video.py shots references/videos/<video>.mp4 --out references/study
```

1. It finds every cut (hard cuts and soft joins) and sorts each shot: `aroll` (the recurring camera setup with the
   presenter), `broll` (other footage), `graphics` (motion graphics), `overlay` (A-roll with a graphic on top).
   ~40 s for a 15 min video.
2. **Open `references/study/<video>/shots.png` and check every label** (you judge pictures well; the tool judges
   them from numbers). Typical misses: small captions or a lower third on A-roll (shown as `aroll`, should be
   `overlay`), a graphic that keeps the presenter's grey background, b-roll with big text. Shots marked
   `CHECK: graphic?` need a look.
3. Run the study with your corrections (types: aroll, broll, graphics, overlay, skip):
   ```
   .venv/bin/python tools/study_video.py study references/videos/<video>.mp4 --out references/study --fix 12=graphics,40=overlay
   ```
   (about 10 minutes for a 15-minute video on 18 cores, in parallel: run it in the background). It writes
   `stills/` (settled full-size frames of every graphic, b-roll and overlay shot, plus each A-roll setup: use them as
   the stills for step 1), `motion/` (study_motion results per section, step 2), `rhythm.json` and `SUMMARY.md`
   (shot lengths per type, cuts per minute, A-roll punch-ins, and the medians of every camera move and entrance).
4. Read SUMMARY.md, then open the motion sheets behind any number you will put in the style pack.

Edit rhythm (cuts per minute, how long graphics stay up, punch-ins on A-roll) goes into STYLE.md under "Edit".

## 1. Look (from stills)

1. **Palette**: `python3 tools/extract_palette.py references/<img>...` prints the dominant colours with their share
   of pixels. Assign roles: ground (background), primary (main shapes/characters), accent (highlight), text,
   text-2, strike (negation mark). Check by eye; the extractor can't tell role.
2. **Type**: family, weight, case (Title / ALL CAPS), italic for quotes?, size relative to frame height, tracking,
   line height, text shadow. Measure a cap height in pixels and divide by frame height. If the font is unknown, show
   the user 2-3 close candidates; never ship a fallback silently.
3. **Shapes and depth**: corner radius, stroke vs fill, flat vs gradient, drop-shadow offset/blur/opacity (measure
   the offset in px), texture/grain (usually a timeline layer: ask).
4. **Layout**: margins, where the hero sits (thirds?), how much empty space, how big icons are relative to H,
   alignment habits.
5. **Characters / icons**: silhouettes recoloured with a token (CSS mask), or full-colour art? Same box size for a set.

## 2. Motion (from videos): MEASURE it, never judge it from frames

Do this when there is any reference video; it matters as much as the look. Video AI models (you included) cannot
read speed from frames: studies in 2026 found even the best model answered speed questions right only 14 % of the
time, and more frames do not help. So every timing, ease and camera value comes from the measuring tool:

```
.venv/bin/python tools/study_motion.py references/<clip>.mp4 [--start F --end F] --out references/motion
```

It writes `<clip>.motion.json` and `<clip>.sheet.png` and prints a summary per shot:
- **cuts** (each shot is studied on its own; up to 3600 frames per run, so split long videos into sections);
- **camera moves**: start/end, every speed peak ("fastest f142"), peak/average speed (steepness), 90 %-done frame,
  total zoom (x1.08 = push-in 8 %), pan (fractions of the frame width), rotation, the fitted CSS `cubic-bezier`,
  and the speed ratio of a second layer when the scene has parallax;
- **elements** (camera removed): enters / exits, first and last frame, length, fastest frame, fitted bezier, fade
  vs wipe/scale, slide direction and distance, and stagger groups (words or items N frames apart).

Then:
1. **Open the sheet** (thumbnails + speed graphs) and match each measured move to what is on screen at its fastest
   frame (the word, the element). That pairing is the camera grammar: "push-ins peak on the new element".
2. **Collect several examples** of each kind (entrances, pushes, pans) across clips and take the median of the
   numbers, not one example. Record the range too.
3. **Text**: element bars in the same row starting a steady number of frames apart = word-by-word (stagger N f);
   one bar for the whole line = block. Fade vs wipe comes from the element's `in_place` value.
4. **Joins and exits**: hard cut (`cuts`), blur-behind, slide off (an element that `exits`).
5. Read the confidence: moves marked `confidence: low` (flat frames, few corners) and `minor` drifts (talking-head
   movement, handheld) are not style. Element rows with a `note` are usually parallax layers, not entrances.
6. `tools/track_color.py` is still there for one flat-coloured element when the automatic element pass misses it.

Accuracy (tested on rendered scenes with known curves): camera peaks within 0-1 frame of the truth in the middle of a
clip (up to 2 frames in a clip's first frames), zoom within 0.5 %, eases close to the true bezier. Element lengths are
the VISIBLE change (2-98 %): a strong ease-out's slow tail is shorter on screen than its keyframes; reproduce the
visible length with the fitted curve and it looks the same.

## 3. Write the style pack

```
style/
  STYLE.md       the style sheet in words (copy STYLE.template.md): every measured value + its source reference
  style.css      tokens (:root vars), @font-face, .txt / .quote / .shadow classes
  style.js       eases + defaults + K.CH character geometry
  fonts/ *.ttf   (referenced from style.css as url("fonts/X.ttf"))
  *.png          characters / icons / textures used as masks or images
  checks.json    the style's checkable rules (entrance lengths per role, text modes, max moves, peak tolerance):
                 the checker enforces them from then on. Only what the references or the user clearly show.
  blender.json   the same look for 3D builds: palette, font files per role, depths, camera curves, shadows,
                 entrance (docs/BLENDER_TECHNICAL.md). If the references are 3D/parallax comps, measure camera
                 curves (peak position, peak speed) and depth separation from them.
```

Rules:
- Scenes use **tokens only** (`var(--accent)`, palette names in blender.json), never raw hex. A palette change is
  then one edit.
- Every number in STYLE.md cites where it came from (`ref_03.png`, `intro.mp4 f 112-171`), or says "guess".
- Anything the style does differently from ANIMATION_FUNDAMENTALS goes under "Deviations" in STYLE.md, with the
  user's confirmation.

## 4. Style test, then approval

1. `cd project && ./mk.sh style_test`, then rebuild the starter scene so it looks like one of the references (same
   kind of shot, same text length). Keep the fundamentals.
2. Check, render a draft, pull frames, and put a reference still and your frame side by side (PIL).
3. Show the user the comparison and list the guessed values. Fix until they approve.
4. Only then build production scenes. Record the approval date in STYLE.md.

## 5. Keep learning

Every review note about the look goes into STYLE.md (and style.css/js); every note about motion that applies to all
styles goes into ANIMATION_FUNDAMENTALS.md. A trained style folder (style pack + example scenes + review frames +
notes) is a duplicate of the whole framework folder, renamed after the client.
