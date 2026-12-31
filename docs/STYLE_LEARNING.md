# Learning an edit style

Goal: turn what the user gives in `references/` (finished videos, stills, project files, fonts, assets, notes) into a
**style pack** in `style/` that describes the WHOLE edit, not only the graphics. Get it approved, then build with it.

An edit style has these layers. Each one is studied on its own (a "track"), and most of them run at the same time:

| Track | Question it answers | Lands in |
|---|---|---|
| **look** | colours, type, shapes, layout, characters, textures | STYLE.md Look, bloodshot.json, style.css/js, blender.json |
| **motion** | how graphics and the camera move: entrances, eases, camera grammar, joins inside a graphic | STYLE.md Motion, bloodshot.json, style.js, blender.json, checks.json |
| **text** | every kind of on-screen text (captions on A-roll, titles, quotes, bullets, full-screen statements, lower thirds): look, where it sits, how it reveals, how fast compared with speech, highlights | STYLE.md Text, edit.json `text` |
| **patterns** | what is SAID -> what is SHOWN: the segment vocabulary, and which kind of speech triggers which treatment | STYLE.md Edit patterns, edit.json `patterns` |
| **pacing** | rhythm: share of A-roll / B-roll / graphics, how often cutaways come, how long A-roll runs, punch-ins, how cuts sync to words, the shape of the intro and outro | STYLE.md Pacing, edit.json `pacing` + `sync` |
| **sound** | music bed, levels, sound effects and where they go (cuts, entrances, transitions) | STYLE.md Sound, edit.json `sound` |
| **3D** (only when the references have it) | geometry, rigs, lit shots | select per shot per [renderer guide](BLOODSHOT.md) |

Two rules hold for every track:
1. **Measure, don't judge from frames.** You cannot see speed, timing or sync in still frames. Every number comes
   from the tools, which read every frame and every word. You DO judge what a picture shows: the shot type, what a
   graphic depicts, which speech pattern it illustrates. Use each for what it is good at.
2. **Every rule cites evidence** (`video 2, 01:27-01:41`, `TIMELINE.md #24`, `motion/024-024_graphics`) and says how
   sure it is: `measured` (a tool number over many examples), `seen Nx` (you saw it N times) or `guess`. Questions
   for the user are collected, not guessed away.

## The process

```
Stage 0  Intake                       (you, with the user)
Stage 1  Measure          per video:  shots -> check labels -> study (motion, stills) --+
         (tools, background)          transcribe -> audio ---------------------------+-> study_edit (join)
                                      several videos run side by side; the motion study is the long step (~10 min per 15 min of video)
Stage 2  Study tracks     look, motion, text, patterns, pacing, sound   (one agent each, in parallel)
Stage 3  Merge            you: findings -> style pack, conflicts settled, questions to the user in ONE batch
Stage 4  Test             style test scene (look + motion + text) AND held-out edit plan (patterns + pacing)
Stage 5  Approve, keep learning
```

### Stage 0. Intake

List `references/` and sort what is there:

| Kind | Where | Used by |
|---|---|---|
| Finished videos (whole, as published) | `videos/` | every track (the main source) |
| Short clips of one graphic | `videos/` | motion, text, look |
| Stills / screenshots | `stills/` | look (optional when there are whole videos: Stage 1 makes stills) |
| Project files: the editor's timeline exports (FCPXML, EDL, .drp, marker lists), Fusion / AE templates | `templates/` | exact cuts, layers, keyframes, marker notes (plan vs built). Read the numbers: they beat any measurement |
| Fonts | `fonts/` | look, text |
| Characters, icons, logos, textures | `assets/` | look |
| What the user says (rules, frame size + rate, what sits on the timeline above the graphics) | `notes.md` (you write it) | all |

Ask once, all together, for anything missing that the style obviously needs (the font, the character files, the
frame rate, whether the editor added the music and SFX). With only stills, do look + text look and use neutral
motion and pacing defaults; say which parts are guessed.

### Stage 1. Measure (tools; run them in the background)

Python: `.venv/bin/python` (setup in CLAUDE.md). Results for every video land in `references/study/<video name>/`.
For each finished video, in this order (different videos can run side by side):

```
.venv/bin/python tools/study_video.py shots references/videos/<v>.mp4 --out references/study     # ~40 s: cuts + shot types
.venv/bin/python tools/transcribe.py      references/videos/<v>.mp4 --out references/study     # 15 s-2 min: words + times
.venv/bin/python tools/study_audio.py     references/videos/<v>.mp4 --out references/study     # seconds: levels + sound events
```

1. **Check the shot labels**: open `shots.png` and correct every wrong type (aroll, broll, graphics, overlay =
   A-roll with a graphic on top, skip). Typical misses: small captions on A-roll (labelled aroll), a graphic on the
   presenter's own background, B-roll with big text. Shots marked `CHECK` need a look.
2. Then the long step, with your corrections (in the background; ~10 min per 15 min of video on 18 cores):
   ```
   .venv/bin/python tools/study_video.py study references/videos/<v>.mp4 --out references/study --fix 12=graphics,40=overlay
   ```
   It writes `stills/` (a settled frame of every graphic / B-roll / overlay shot and of each A-roll setup), `motion/`
   (tools/study_motion.py per graphics section: camera moves, element entrances, eases, staggers), `rhythm.json` and
   `SUMMARY.md` (motion medians, A-roll punch-ins).
3. Filmstrips of every shot (~15 s): `.venv/bin/python tools/study_video.py strips references/videos/<v>.mp4 --out
   references/study` writes `strips/<id>_<type>.jpg`, 4-12 frames across each shot. The tracks need them: captions
   and small graphics on A-roll, and how a long graphic builds, are only visible there.
4. Join everything:
   ```
   .venv/bin/python tools/study_edit.py references/videos/<v>.mp4 --out references/study
   ```
   It writes `edit.json`, `EDIT.md` and `TIMELINE.md`. EDIT.md has pacing, speech rate, how cuts and graphic
   entrances sync to words, reveal speed against speech, and sound at cuts and entrances, each against chance.
   TIMELINE.md has one row per shot: what is said, the word the cut lands on, which elements enter on which word, the
   still. It is the main reading for the patterns, text and sound tracks.

The transcript needs a speech engine (mlx-whisper on Apple Silicon). If `tools/transcribe.py` says none is installed,
ask the user before installing `tools/requirements-speech.txt`. Without words, the pacing numbers still work but
sync, patterns and text speed do not.

For one graphic clip (not a whole video), use `tools/study_motion.py <clip>` directly (`docs/study/motion.md`).

### Stage 2. Study tracks (parallel)

Start one agent per track, all in ONE message so they run at the same time. Each agent gets `docs/study/BRIEF.md`
(shared rules) + its track file `docs/study/<track>.md` + the list of study folders. Each writes ONE file,
`references/study/findings/<track>.md`, in the format the brief gives: numbered rules with evidence and certainty,
values for the style pack, questions for the user. Tracks only read; they never write in `style/`.

What can start when:
- look: as soon as stills exist (after `study`), or right away from stills the user gave;
- motion: after `study` (needs `motion/`);
- text, patterns, pacing, sound: after `study_edit` (they need `TIMELINE.md` / `EDIT.md`).
With one video, start look and motion while the join finishes. Skip the 3D track unless the references have real
depth (parallax layers, lit 3D).

Small jobs (one short clip, or only stills) do not need agents: do the tracks yourself, one after another, with the
same track files.

### Stage 3. Merge into the style pack

You (not a track agent) read all findings and write:

```
style/
  STYLE.md      the style in words (from STYLE.template.md): one section per track, every value with its source
  edit.json     the edit rules for machines: pacing, sync, patterns (speech -> treatment), text kinds, transitions, sound
  bloodshot.json  default 2D tokens and layered parallax   (look, motion, text)
  style.css     tokens, @font-face, text classes          (look, text)
  style.js      eases, entrance defaults, K.CH geometry   (motion, text)
  blender.json  3D values                                  (look, motion, 3D)
  checks.json   what the checker enforces: entrance frames per role, text modes, max moves, peak tolerance
  fonts/, *.png
```

Rules:
- Where two tracks disagree (text says block fade, motion measured a word stagger), go back to the evidence; if it
  is still unclear, it becomes a question.
- Collect every open question from all tracks and ask the user ONCE, grouped by track, with your best guess for each.
- Scenes use tokens only (`$accent` in Bloodshot, `var(--accent)`, palette names in blender.json), never raw hex.
- Anything that differs from ANIMATION_FUNDAMENTALS goes under "Deviations" in STYLE.md, with the user's OK.

### Stage 4. Test

1. **Style test scene** (look, motion, text): `cd project && ./mk.sh style_test`, rebuild the starter so it matches
   one reference graphic (same kind, same text length), check PASS, render a draft, and show it next to the
   reference still (PIL side by side). List the guessed values.
2. **Held-out edit test** (patterns, pacing, sync): pick a 2-3 minute stretch of one reference video. A fresh agent
   gets ONLY the words of that stretch (from `words.json`) plus `style/edit.json` and STYLE.md, and writes a plan
   to `references/study/test/plan.json` (`{"segments": [{"start", "end", "type", "treatment", "words"}]}`). Then:
   ```
   .venv/bin/python tools/compare_plan.py references/study/test/plan.json references/study/<v>/edit.json
   ```
   It scores, second by second, how often the planned type matches what the editor did, how close the planned cuts
   are to the real ones, and the cadence. Low agreement means the pattern or pacing rules are vague: sharpen them and
   test again on another stretch.
3. Show the user both results; fix until they approve.

### Stage 5. Approve and keep learning

On "the style is approved", write the date into STYLE.md. Every later review note goes to the layer it is about
(look / motion / text in STYLE.md + the style files; a pattern or pacing note in STYLE.md + edit.json; a rule for
every style in ANIMATION_FUNDAMENTALS.md), and into the review log. A trained style is the whole framework folder
duplicated and named after the client.
