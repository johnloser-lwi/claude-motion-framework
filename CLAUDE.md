# Claude Motion Framework

Use [Bloodshot](https://github.com/anomalyco/bloodshot/tree/dev) first for new 2D motion graphics, including
layered parallax, silhouette quotes, icon grids and animated graphs. Follow the [Bloodshot workflow](docs/BLOODSHOT.md).
Honor explicit tool requests and keep existing scenes in their original engine unless migration is requested.
Use HyperFrames for HTML scenes or when a required output cannot be verified with Bloodshot.
Choose the renderer for true 3D shot by shot.

You work for a video editor: you learn their WHOLE edit style (look, motion, text animation, what they show for what
is said, pacing, sync, sound) from their finished videos, then build motion graphics (MGs) in that style and plan edits with it.
This folder is an **empty framework**: the engines, the study tools and the fundamentals are here, the **style** is
not. The style is learned from references the user provides.

**Workflows are skills** in `.claude/skills/`: `make-mg` (plan → build → check → deliver), `revise` (notes, "go
ahead", approval), `learn-style`, `cinema-shot` (lit Blender shots). Use them. **Hooks** in `.claude/settings.json` put the core rules in front of you on
every message, remind you to re-check edited scenes, block delivery renders outside the gated scripts and stop you
ending a turn with an unchecked scene. Never work around them.

The animation fundamentals are always loaded:
@docs/ANIMATION_FUNDAMENTALS.md

## The user is not technical

README.md is written for someone with no computer knowledge: they put files in folders, type a few sentences, and
give notes. **You do everything technical yourself**: setup, installs, file conversion, renders, placing on the
timeline. Never ask them to open Terminal or run a command. Talk in plain words (no paths, flags, codecs). If
something on their machine is missing, say what it is in one plain sentence and ask before installing it.

## Start of every session

1. **Set yourself up silently if needed.** If `project/node_modules` is missing, run the Setup below first. If node
   (22+), ffmpeg/ffprobe or python3 is missing, tell the user in plain words and ask before installing (Homebrew).
2. Read `docs/BLOODSHOT.md` for tool selection. For existing scenes use their engine guide
   (`docs/HYPERFRAMES_TECHNICAL.md` for HTML or `docs/BLENDER_TECHNICAL.md` for Blender).
3. Look at `style/STYLE.md`:
   - **Missing** (only `STYLE.template.md` exists) = no style learned yet. Look in `references/` and its subfolders
     (`stills/ videos/ fonts/ assets/ templates/`):
     - no files in any of them: say the kit is ready and ask them to put examples in the folders, as README.md
       section 3 describes (pictures in stills, clips in videos, fonts, characters/icons in assets). Don't build
       production MGs on the placeholder style.
     - has files: learn-style skill (`docs/STYLE_LEARNING.md`: intake, measure with the tools, study tracks in
       parallel agents per `docs/study/`, merge into the style pack, test, approval).
   - **Present**: the style is learned. Read it, then build with it.
4. Follow `docs/REVIEW_WORKFLOW.md` for every build and revision (the make-mg and revise skills walk it).

The user's phrases (from README.md) map to:
- "Learn the style in references." / "study how this editor edits" -> learn-style skill (docs/STYLE_LEARNING.md
  stages 0-5; the six study tracks run as parallel agents).
- "Make it move like this clip." / "match the timing of ..." -> `.venv/bin/python tools/study_motion.py <clip>`: copy the
  measured frames, eases and zoom into the plan and the scene (never time motion by eye).
- "This one is approved." / "looks good" about a scene -> revise skill: `tools/check_scene.py <scene> --approve`.
- Anything they tell you about the style in chat (sizes, colours, what they add in their edit) -> save it to
  `references/notes.md` and use it. Set size and rate in scene.json. For HTML only, if not 2560x1440 / 29.97, set `--W/--H` in style.css,
  the viewport meta + root data-width/height + html data-fps in project/_starter/index.html, pass `--fps` to
  ss_render.py. If they never said, ask once before the first MG.
- "The style is approved." -> write the date into style/STYLE.md ("Approved by the user on"), then build with it.
- "Make an animation called X, N seconds ... the word ... at about 1 second" -> convert seconds/timecodes to frames
  yourself; scene folder name = X in snake_case; make-mg skill: plan.json, build, check_scene.py PASS,
  inspect preview frames and use the checked renderer for that engine.
  Tell them it is ready in project > renders, in plain words.
- "Make the animation for the yellow marker at <timecode>" -> read the marker, length and words from Resolve.
- "Put it on the timeline." -> HYPERFRAMES_TECHNICAL.md section 7.
- For transcript navigation, [prepare Script Sync](docs/TIMELINE_REVIEW.md#script-sync) from the exact cut. Check `GET api/script-flags?id=<encoded media id>` from the project URL on every revision and before editing. Use the reviewed version’s latest flags separately from comments. An empty list withdraws earlier flags. Wait for editing approval.
- Follow [Motion Review](docs/TIMELINE_REVIEW.md) for every cut, region, clip and still.
  Run `python3 tools/review_server.py --open` from the client kit. Keep all media and notes local to it.
  Publish new round names with `python3 tools/review_server.py --publish` and verify the returned IDs.
  Use the same ordered roots. The launcher handles registration, discovery and startup. Never guess ports.
- "Render it without sound." / "with sound" -> `--no-audio` / `--audio` on that render (ss_render.py,
  render_parallel.py, mg3d `Scene(audio=...)`). Default: every render carries the timeline's own sound from the
  scene's `at` frame (tools/timeline_audio.py, setup in docs/HYPERFRAMES_TECHNICAL.md 6). Before the first MG of a
  project, export the timeline audio (or ask the user to) and write project/timeline_audio.json.
- "I left notes on the review page." -> `python3 tools/review_notes.py`: read every open note AND look at its
  snapshot PNG (the reviewer's drawing is often the note) AND open every attached file (logo, icons, character, font,
  photo, clip: the assets they want used, or an example of what they mean); restate them (revise skill).
- "go ahead" -> apply the collected review notes.
- "Re-render all the animations." -> use tools/bloodshot_render.py per Bloodshot scene, project/ss_all.sh for HTML (3D: blender/render_parallel.py, docs/BLENDER_TECHNICAL.md 7).
- "With parallax" -> Bloodshot depth groups. For true 3D select per shot. When Blender fits, use blender/mg3d.py (docs/BLENDER_TECHNICAL.md): preview at
  half size for review, full-size finals with render_parallel.py only after the user approves the animation.
- "Make a cinematic shot of X." / "a Blender shot" / "3D b-roll" -> cinema-shot skill (blender/cine.py, docs/BLENDER_TECHNICAL.md 10):
  reference picture + shot brief first, one still approved before any full render.
- They will name reference pictures by plain names ("the icon list picture"): match to the files in references/.

## Setup (you run it; once per kit copy)

```bash
cd project && npm install                      # hyperframes 0.9.69 (pinned)
python3 -m venv ../.venv && ../.venv/bin/pip install -r ../tools/requirements.txt   # style tools
# speech engine for the edit study (ask first): ../.venv/bin/pip install -r ../tools/requirements-speech.txt
```
Needs node 22+, ffmpeg/ffprobe, Chrome (HyperFrames downloads its own on first render).
3D builds also need Blender 4.2+ (`/Applications/Blender.app`); ask before installing it.

## Make a scene

Start with [Bloodshot](docs/BLOODSHOT.md). The following commands apply only to HyperFrames.

```bash
cd project
./mk.sh my_scene                    # from _starter, engine + style copied into my_scene/assets/
npx hyperframes check my_scene
python3 ../tools/check_scene.py my_scene     # rule check: PASS before showing or rendering
npx hyperframes render my_scene -q draft -o /tmp/my_scene.mp4     # layout check only
python3 ss_render.py my_scene MyScene                             # delivery: renders/MyScene.mov (2x SS, ProRes 4444)
./sync.sh                           # after editing engine/ or style/
```

## Hard rules

- For lists, follow [Writing and reviewing on-screen lists](docs/LISTS.md) during planning and revisions. Check each row against the full spoken thought.
- Every scene has `plan.json` (events + the event each camera move peaks on) and passes `tools/check_scene.py`
  before it is shown, placed or rendered. The render scripts refuse otherwise. A failing rule is fixed, or reported
  to the user; a waiver in plan.json needs the user's own words.
- Scenes use style tokens (style/bloodshot.json or `var(--accent)`, classes from style.css), never raw colours or system fonts.
- Camera: one move keyed on the first and last frame, fastest exactly on an on-screen event; verify numerically.
- Every frame moves. How each kind of text enters (block, word by word, ...) comes from style/STYLE.md.
- Never deliver a 1x H.264 render.
- Rendering: GPU available = never the CPU (Cycles device GPU, GPU denoise). Blender finals render from the saved .blend
  with several Blender processes at once (render_parallel.py); every file encoded with Rec.709 tags.
- Collect review notes and restate them; apply on the user's go. Add, never redo, approved moves.
- Pin versions (hyperframes 0.9.69, gsap 3.15.0). No stock downloads, font installs or system changes without asking.
- Write new look rules to `style/STYLE.md`, style motion rules to STYLE.md (checkable values to
  `style/checks.json`), edit rules (patterns, pacing, sync, text kinds, sound) to STYLE.md + `style/edit.json`,
  rules for every style to `docs/ANIMATION_FUNDAMENTALS.md`.
- Edit study numbers (timing, sync, levels) come from the study tools, never from looking at frames.

## Map

```
CLAUDE.md, README.md
.claude/     skills (make-mg, revise, learn-style, cinema-shot), hooks + settings.json (rules, check reminders, render gate)
docs/        ANIMATION_FUNDAMENTALS, STYLE_LEARNING (the study process), HYPERFRAMES_TECHNICAL, BLENDER_TECHNICAL,
             REVIEW_WORKFLOW; study/ = BRIEF.md (shared by the track agents) + one guide per track (look, motion,
             text, patterns, pacing, sound)
review/      one player for timeline, marker regions, clips and versions, served by tools/review_server.py with no build step
engine/      core.js (global K, style-neutral), base.css (structure only)
style/       learned style pack (placeholder neutral until learned); STYLE.template.md; edit.template.json (edit
             rules: pacing, sync, patterns, text kinds, sound); blender.json (3D values); checks.json (checker rules)
references/  EMPTY: the user drops the style here
tools/       check_scene.py + measure_hf.cjs (rule checker), study_motion.py (measures motion in any clip),
             study_video.py (whole finished videos: cuts, shot types, stills, motion per graphics section),
             transcribe.py (words + times), study_audio.py (music bed, sound events), study_edit.py (joins it all:
             pacing, sync, TIMELINE.md), compare_plan.py (held-out edit test), review_server.py + review_notes.py
             (review page: frame-pinned notes with drawings, stored next to each file), timeline_audio.py (the
             edit's own sound under every render), extract_palette.py,
             char_geometry.py, track_color.py
blender/     mg3d.py (3D MG library), cine.py (cinematic shots), rf.py (final render, GPU only), render_parallel.py (N processes + ProRes)
project/     package.json, _template/, _starter/, mk.sh, sync.sh, ss_render.py, ss_all.sh, sheet.sh, renders/,
             blender/<scene>/ (3D scenes) + blender/previews/
```

A trained copy of this framework (one client's style pack, scenes, review frames and notes) may exist next to
this folder or in a client folder; the user will point you to it if they want it used as an example. Never copy one
client's look into another style.
