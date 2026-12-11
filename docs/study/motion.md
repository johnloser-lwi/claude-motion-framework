# Track: motion

Question: how do graphics and the camera move?
Reads: `motion/*.motion.json` + `.sheet.png`, `SUMMARY.md`, `rhythm.json`, the stills for context.

## What the tool measured (tools/study_motion.py)

- **camera moves**: start / end, every speed peak ("fastest f142"), peak over average speed (steepness), 90 %-done
  frame, total zoom (x1.08 = push-in 8 %), pan (fraction of the frame width), rotation, the fitted CSS
  `cubic-bezier`, and the speed ratio of a second layer when there is parallax;
- **elements** (camera removed): enters / exits, first and last frame, length, fastest frame, fitted bezier, fade vs
  wipe / scale (`in_place`), slide direction and distance, stagger groups (words or items N frames apart).

Accuracy (rendered tests with known curves): camera peaks within 0-1 frame (up to 2 in a clip's first frames), zoom
within 0.5 %, eases close to the true bezier. Element lengths are the VISIBLE change (2-98 %): a strong ease-out's
slow tail looks shorter than its keyframes; reproduce the visible length with the fitted curve and it looks the same.

## Steps

1. Read SUMMARY.md, then **open the sheets** and pair each measured move with what is on screen at its fastest
   frame (a new element, a word). That pairing is the camera grammar ("push-ins peak on the new element").
2. **Collect several examples of each kind** (entrances per role, pushes, pulls, pans) across videos. Report the
   median and the middle half, never one example.
3. **Opening move** of a graphic (pull-out, push-in, none), moves per graphic, how long the camera rests.
4. **Joins inside a graphic section**: hard cut, blur-behind, slide off (`exits`), match on a shape.
5. **A-roll punch-ins** (`rhythm.json` aroll): zoom amount at jump cuts and inside shots, and the ease.
6. Ignore `confidence: low` moves, `minor` drifts (handheld, talking head) and element rows with a `note`
   (usually parallax layers).
7. Missing a number (one clip not measured, a range cut wrong)? Ask the lead to run
   `tools/study_motion.py <video> --start F --end F [--crop x0,y0,x1,y1]`. `tools/track_color.py` follows one
   flat-coloured element when the element pass misses it.

## Values for the style pack

- STYLE.md Motion table, `style.js` eases (K.RISE etc.) and entrance defaults, `blender.json` camera curves.
- `checks.json`: `entrance_frames` per role, `max_event_moves`, `peak_tolerance`, only what is clearly shown.
