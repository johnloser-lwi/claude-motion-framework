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

## 2. Motion (from videos)

Do this when there is any reference video; it matters as much as the look.

1. Pull frames: `ffmpeg -i ref.mp4 -vf "fps=30,scale=640:-2" frames/%04d.png`, make a contact sheet, and find each
   event (an element entering, a camera move).
2. **Entrance**: track one element's position per frame with `tools/track_color.py` (follows a flat colour) and read:
   distance (px, as a fraction of H), length (frames), and the ease. `track_color.py --fit` fits a cubic-bezier to the
   normalised curve; put it in `style/style.js` (`K.RISE = K.bez(...)`).
3. **Text**: block fade, per word, per character? Stagger in frames, distance, length.
4. **Camera**: scale/position of the whole frame per frame (track two far-apart features). Where is the fastest
   frame, and what happens on screen then? Is there a steady drift between beats? Usually it already obeys
   ANIMATION_FUNDAMENTALS section 1; note anything that differs.
5. **Joins and exits**: hard cut, blur-behind, slide off?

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
