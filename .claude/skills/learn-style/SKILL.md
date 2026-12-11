---
name: learn-style
description: Learn a new MG style from the files in references/ (stills, videos, fonts, assets, templates) into the style pack, including the 3D values and the checkable style rules, then make a style test for approval. Use when the user says "learn the style in references", adds reference files, or tells you a rule about the style ("quotes always rise word by word", "entrances are about 2 seconds").
---

# Learn a style

Follow `docs/STYLE_LEARNING.md` steps 0-4 (with 0.5 when the user gave whole videos). On top of it:

0. **Whole videos first.** For every finished video in `references/videos/`: `tools/study_video.py shots`, look at
   `shots.png` and correct the shot types, then `tools/study_video.py study ... --fix ...` (background). Its stills
   are your stills, its SUMMARY.md and motion sheets are your motion source. Tell the user how many shots of each
   kind you found and what you corrected.

1. **Measure, don't guess.** Sizes, positions, colours (tools/extract_palette.py), character geometry
   (tools/char_geometry.py). **Motion only from `tools/study_motion.py`** (STYLE_LEARNING.md section 2): run it on
   every reference clip with animation, open each `.sheet.png`, pair every measured move with what is on screen at
   its fastest frame, and take medians over several examples. Never write a duration, ease, stagger or camera value
   from looking at frames: you cannot see speed. Every value in STYLE.md cites its source (clip + frames, or "guess").
2. **Fill all three style files:**
   - `style/style.css` + `style/style.js` (2D look and eases), `style/STYLE.md` (in words, with sources);
   - `style/blender.json` (3D: palette, fonts per role, depths, camera curves, entrance, shadows);
   - `style/checks.json`, the rules the checker will enforce from now on: `entrance_frames` per role,
     `text_modes` (which text enters as a block / word by word), `max_event_moves`, `peak_tolerance`. Only what the
     references or the user clearly show; leave the rest empty.
3. **Camera habits are style**: opening move or not, push-ins or pull-outs, how many moves, sideways travel. Write
   them in STYLE.md under Motion.
4. **Rules the user states in chat** go to `references/notes.md`, then into STYLE.md and, if checkable, checks.json.
   Say which file you changed.
5. **Style test**: build one scene with the make-mg skill (plan, build, check PASS), show it next to the reference it
   should match, collect notes with the revise skill. On "the style is approved", write the date into STYLE.md.
