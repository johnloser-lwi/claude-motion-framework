# Animation fundamentals (style-independent)

These rules hold for every style. A learned style changes the **look** (colours, fonts, shapes, shadows, the exact
ease curves of its tools, entrance distances). It does not change these rules unless the user says so for that style.
They were distilled from many review rounds with a demanding motion designer; each one exists because breaking it
got a revision note.

## Composition before animation

**Resolve the layout on timed storyboards before keyframing.** Apply this to both 2D and 3D work.
Use the delivery aspect ratio and representative assets, including the longest line of copy.

1. **Show the timing.** Label each panel with its cue and duration. Show the opening, both sides of each
   reveal or exit, the midpoint of a reframe, the fullest layout and the landing. Reuse a panel for a hold.
   Step through the boards at speaking speed. For complex moves, play a rough slideshow against the audio.
2. **Centre what is visible now.** Start a lone subject near the visual centre. Reframe as the other side
   fills, then balance the group as a whole. Rebalance when something leaves. Never leave a lone subject
   off to one side with the opposite side empty for more than two seconds (60 frames at 30 fps).
   This is a ceiling. Avoid the empty hold altogether when possible.
3. **Use the frame.** At thumbnail size, look for an empty middle, large unused bands or isolated elements.
   Bring related pieces closer, enlarge the group and balance its visible weight on both axes. Slight overlap
   is fine when the meaning stays clear. At full size, check faces, gestures, letters and essential values.
4. **Design with distance.** Decide which elements should travel together and which should stay relatively
   steady. Keep an icon and its label, a chart and its scale, or a group of peers on a common plane.
   For parallax, place the more mobile subject nearer and the steadier group farther back. Size both for
   the landing view. In 2D use a shared depth factor within each group. In 3D test a camera translation
   with fixed objects. A focal-length change alone cannot create relative parallax.
5. **Test the path.** Compare the opening, midpoint and landing. If a gap opens or the subject crowds the
   copy, adjust spacing, depth or camera travel before adding individual keyframes. Fix weak panels and
   check them again before animation. A title-safe pass cannot establish visual balance or readability.

Example: a speaker talks alone for four seconds before a chart appears. Start centred on the speaker.
As the chart enters, reveal room beside the speaker and centre the pair. Keep the labels with the chart.
If the chart disappears while the speaker continues, bring the focus back to the speaker.

## 1. Camera

1. **One move, keyed on the first and last frame.** A camera move starts accelerating on frame 0 and settles on the
   last frame. Never "still, then a sudden acceleration" (a move that starts at frame 18, or `sine.in` glued to
   `power2.out`).
2. **Fastest frame = the first frame of a real on-screen event**: an element appearing, a line starting to draw, a row
   highlighting, a stressed word. Never peak on nothing (a midpoint, the middle of a line).
   ```js
   K.span(tl, "#zoom", { scale: 1 }, { scale: 1.17 }, 0, L, 26);   // fastest on frame 26, when the quote starts
   ```
3. **Steep S-curve.** A soft ease (peak speed under ~2.5x the average) reads as linear. `K.peakEase` peaks ~2.5x (with a 3 % speed floor so the first and last frames still move),
   `K.CAM` ~4x.
4. **No camera pulse per element.** One S-curve on the big beat, then a slow steady linear drift (`K.steady`) until
   the next big beat. Several pulses read as "stuttery".
5. **"Zoom" means scale only.** No tilt or pan unless asked.
6. **Two moves in one comp** (tilt, then zoom) = two `K.span`s on nested wrappers, each first to last frame, each with
   its own event peak.
7. **Verify peaks numerically before rendering** (HYPERFRAMES_TECHNICAL.md section 5).

## 2. Fake 3D

- Build the camera as nested wrappers, one per move, each with its own `transform-origin`.
- Each depth layer moves by **the same curve and keys**, distance scaled by a depth factor: background ~0.15,
  mid-ground (icons behind a character) ~0.55, hero/character 1.0. Further back moves less.
- With a tilt-up, far layers start lower and travel less than the hero: that parallax sells the 3D.
- Any drift that belongs to the camera move (a character sliding while the camera zooms) uses **exactly** the
  camera's keys and curve. A drift that finishes before the zoom reads as jerky.

## 3. Framing

- When the user draws a box on a frame ("frame it like this"), map the box to comp pixels, then solve the origin so
  the box centre `c` lands on the frame centre `t` at scale `s`:
  `O = (t - s*c) / (1 - s)` per axis (`K.originFor(c, t, s)`), `s` = frame width / box width or gentler.
- A zoom **out** that should keep the focal point centred: scale down about the frame centre, no y shift. Don't drift
  back to the top.
- Give the eye one focal point. Highlight a result right where the eye already is.
- Overlapping elements: things that sit "behind" a character are behind it in paint order.
- Same-kind assets get the same box size (all icons one size), not normalised by visible content.

## 4. Timing

- Every frame moves. No still frames anywhere in a comp; a steady drift carries quiet stretches.
- Entrances 45-60 f (at 30 fps) with easing; faster reads as rushed.
- Give each item time to read before the next transition (a short label needs ~40 f on screen before it is covered).
- Events come from the voice-over: an element appears a few frames **before** the word that names it.

## 5. Text

- How each kind of text enters (whole block, word by word, character by character) and how many lines it may take
  is **style**: learn it into STYLE.md, then apply it the same way in every scene.
- Text is set in the style's own fonts, loaded from local files. Never rely on system fonts.
- When the user names a weight ("lighter"), step one weight (ExtraBold -> SemiBold), not a different family.

## 6. Joins and layering

- Two touching MGs that should flow: one clip. The outgoing scene blurs and darkens behind while the next builds on
  top. No 1-frame gaps.
- Looks the editor applies on the timeline (texture, grain, glow adjustment clips) are **not** baked into the HTML.
  Ask what the style puts above the MG in the edit.

## 7. Revisions

- Collect each note, restate it in concrete terms (frames, sizes, which element), and apply only on the user's go.
- A request for a small addition is an **addition**. Never redo an approved move to make room for it.
- When a note reveals a pattern, fix every scene built the same way and say so.

## 8. Real 3D (Blender builds, docs/BLENDER_TECHNICAL.md)

- **Elements are fixed in space; the camera moves.** Parallax comes from depth, not from animating positions.
  Elements get their entrance and exit; a style may allow a rare content move (learned, never assumed).
- **Compose first, then the camera.** Place everything at the settled framing, then plan moves between framings.
- **Depth makes the composition**: the focal element nearest, supporting text and icons behind, background far.
- Sections 1, 4 and 5 hold in 3D too: every frame moves, every move peaks on a real on-screen event (verify the
  measured peaks).
- **Title safe on every frame**, including during moves (checked numerically, not on one frame).
- **Only change what a note asks for.** A note that doesn't mention the camera keeps the camera exactly.
- How the camera behaves (opening move, push-ins vs pull-outs, how many moves, sideways travel) is **style**:
  learn it from the references into STYLE.md.
