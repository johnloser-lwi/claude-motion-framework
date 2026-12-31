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

**One kit serves many videos.** A video's work is saved in that video's own project folder, never in the kit:
`Motion Graphics/Project Files` (keep) and `Motion Graphics/Renders` (disposable, with the review notes). Follow
[where files go](docs/FILES.md) for every scene, render, review and clean-up. In the paths below, a video's scenes are in
`Project Files/Scenes/<scene>` and its deliveries in `Renders`.

**Workflows are skills** in `.claude/skills/`: `make-mg` (plan → build → check → deliver), `revise` (notes, "go
ahead", approval), `learn-style`, `cinema-shot` (lit Blender shots), `clean-up` (free space, keep what matters). Use them. **Hooks** in `.claude/settings.json` put the core rules in front of you on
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

1. **Check the kit before working.** Follow [setup](docs/SETUP.md) on a fresh copy, missing dependencies or a
   requested upgrade. Use the local tools in a working client kit. Keep its tested versions between sessions.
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
4. Know the video's project folder before the first scene (the user names it, or it is where the footage and edit are;
   ask once if unclear) and run `python3 tools/project_files.py new "<video folder>"`.
5. Follow `docs/REVIEW_WORKFLOW.md` for every build and revision (the make-mg and revise skills walk it).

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
  yourself; scene name = X in snake_case, made with
  `tools/project_files.py scene`; make-mg skill: plan.json, build, check_scene.py PASS,
  inspect preview frames and use the checked renderer for that engine.
  Tell them it is ready in the video's folder, in Motion Graphics > Renders, in plain words.
- "Make the animation for the yellow marker at <timecode>" -> read the marker, length and words from Resolve.
- "Put it on the timeline." -> HYPERFRAMES_TECHNICAL.md section 7.
- For transcript navigation, [prepare Script Sync](docs/TIMELINE_REVIEW.md#script-sync) from the exact cut. Check `GET api/script-flags?id=<encoded media id>` from the project URL on every revision and before editing. Use the reviewed version’s latest flags separately from comments. An empty list withdraws earlier flags. Wait for editing approval.
- Follow [Motion Review](docs/TIMELINE_REVIEW.md) for every cut, region, clip and still.
  Run `python3 tools/review_server.py --project "<video folder>" --open` from the client kit. Keep all media and notes local to it.
  Publish new round names with the same command and `--publish` instead of `--open`, and verify the returned IDs.
  Use the same ordered roots. The launcher handles registration, discovery and startup. Never guess ports.
- "Render it without sound." / "with sound" -> `--no-audio` / `--audio` on that render (ss_render.py,
  render_parallel.py, mg3d `Scene(audio=...)`). Default: every render carries the timeline's own sound from the
  scene's `at` frame (tools/timeline_audio.py, setup in docs/HYPERFRAMES_TECHNICAL.md 6). Before the first MG of a
  video, export the timeline audio (or ask the user to) into Project Files/Audio and write Project Files/timeline_audio.json.
- "I left notes on the review page." -> `python3 tools/review_notes.py --project "<video folder>"`: read every open note AND look at its
  snapshot PNG (the reviewer's drawing is often the note) AND open every attached file (logo, icons, character, font,
  photo, clip: the assets they want used, or an example of what they mean); restate them (revise skill).
- "go ahead" -> apply the collected review notes.
- "Re-render all the animations." -> `python3 tools/project_files.py render "<video folder>"` (every engine, saved settings).
- "Clean up." / "This video is finished." / "Free some space." -> clean-up skill (docs/FILES.md): list, wait for a yes, Trash.
- "Bring the renders back." -> `python3 tools/project_files.py render "<video folder>" --missing`.
- "With parallax" -> Bloodshot depth groups. For true 3D select per shot. When Blender fits, use blender/mg3d.py (docs/BLENDER_TECHNICAL.md): preview at
  half size for review, full-size finals with render_parallel.py only after the user approves the animation.
- "Make a cinematic shot of X." / "a Blender shot" / "3D b-roll" -> cinema-shot skill (blender/cine.py, docs/BLENDER_TECHNICAL.md 10):
  reference picture + shot brief first, one still approved before any full render.
- They will name reference pictures by plain names ("the icon list picture"): match to the files in references/.

## Setup

Follow [the common setup instructions](docs/SETUP.md). From the root of a **new kit** run
`python3 tools/setup.py` to resolve the latest stable tools, test the local renderer and lock the working versions.
For a **handoff** run `python3 tools/setup.py --restore`. To retest installed tools use `python3 tools/setup.py --verify`.
For agents without Claude hooks, [AGENTS.md](AGENTS.md) lists the equivalent steps.

## Make a scene

Start with [Bloodshot](docs/BLOODSHOT.md). For a video, make and render every scene with the
[commands in the file guide](docs/FILES.md#working-in-a-video-folder). The following apply only to HyperFrames tests inside the kit.

```bash
cd project
./mk.sh my_scene                    # from _starter, engine + style copied into my_scene/assets/
python3 ../tools/check_scene.py my_scene     # includes local HyperFrames checks at transitions
./node_modules/.bin/hyperframes render my_scene -q draft -f 30000/1001 -o /tmp/my_scene.mp4
python3 ss_render.py my_scene MyScene                             # delivery: renders/MyScene.mov (2x SS, ProRes 4444)
./sync.sh                           # after editing engine/ or style/
```

## Hard rules

- Files: follow [where files go](docs/FILES.md). The scripts choose the name and place of every render. Never save a
  video's work in the kit, never mix renders into Project Files, never delete without a yes, never use `rm` on client files.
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
- Resolve latest stable versions at setup and preserve the tested locks for delivery. Ask before stock downloads,
  font installs or system changes.
- Write new look rules to `style/STYLE.md`, style motion rules to STYLE.md (checkable values to
  `style/checks.json`), edit rules (patterns, pacing, sync, text kinds, sound) to STYLE.md + `style/edit.json`,
  rules for every style to `docs/ANIMATION_FUNDAMENTALS.md`.
- Edit study numbers (timing, sync, levels) come from the study tools, never from looking at frames.

## Map

```
CLAUDE.md, README.md
.claude/     skills (make-mg, revise, learn-style, cinema-shot, clean-up), hooks + settings.json (rules, check reminders, render gate)
docs/        FILES (where files go, clean-up), ANIMATION_FUNDAMENTALS, STYLE_LEARNING (the study process), HYPERFRAMES_TECHNICAL, BLENDER_TECHNICAL,
             REVIEW_WORKFLOW; study/ = BRIEF.md (shared by the track agents) + one guide per track (look, motion,
             text, patterns, pacing, sound)
review/      one player for timeline, marker regions, clips and versions, served by tools/review_server.py with no build step
engine/      core.js (global K, style-neutral), base.css (structure only)
style/       learned style pack (placeholder neutral until learned); STYLE.template.md; edit.template.json (edit
             rules: pacing, sync, patterns, text kinds, sound); blender.json (3D values); checks.json (checker rules)
references/  EMPTY: the user drops the style here
tools/       project_files.py (a video's folders, names, re-render, clean-up), check_scene.py + measure_hf.cjs (rule checker), study_motion.py (measures motion in any clip),
             study_video.py (whole finished videos: cuts, shot types, stills, motion per graphics section),
             transcribe.py (words + times), study_audio.py (music bed, sound events), study_edit.py (joins it all:
             pacing, sync, TIMELINE.md), compare_plan.py (held-out edit test), review_server.py + review_notes.py
             (review page: frame-pinned notes with drawings, stored next to each file), timeline_audio.py (the
             edit's own sound under every render), extract_palette.py,
             char_geometry.py, track_color.py
blender/     mg3d.py (3D MG library), cine.py (cinematic shots), rf.py (final render, GPU only), render_parallel.py (N processes + ProRes)
project/     the kit's own test area, not for client videos: package.json, _template/, _starter/, mk.sh, sync.sh, ss_render.py, ss_all.sh, sheet.sh, renders/,
             blender/<scene>/ (3D scenes) + blender/previews/
```

A trained copy of this framework (one client's style pack, scenes, review frames and notes) may exist next to
this folder or in a client folder; the user will point you to it if they want it used as an example. Never copy one
client's look into another style.
