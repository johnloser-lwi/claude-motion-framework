---
name: make-mg
description: Build one motion graphic (MG) scene in this framework, Bloodshot first for 2D, select per shot for 3D, from a marker, a script beat or the user's description, through plan, build, rule check and delivery render. Use whenever the user asks for a new animation, "make the animation for the marker at ...", "make it in 3D", or to rebuild a scene from scratch.
---

# Make an MG

Work through these steps in order. Don't skip the plan or the check: renders refuse to run without a passing check.

## 0. The video's folder
Everything for this video is saved in the video's own project folder, never in the kit ([where files go](../../../docs/FILES.md)).
Know that folder (ask once if unclear), then `python3 tools/project_files.py new "<video folder>"` and
`python3 tools/project_files.py scene "<video folder>" <scene> --engine bloodshot|html|blender`. It prints the scene folder
used below as `<scene folder>`.

## 1. Read before building
- `style/STYLE.md` (the look and the style's motion habits), `style/checks.json` (the style rules the checker
  enforces), `docs/ANIMATION_FUNDAMENTALS.md`. Read `docs/BLOODSHOT.md` first. Blender uses `style/blender.json` + `docs/BLENDER_TECHNICAL.md`. HTML uses
  `docs/HYPERFRAMES_TECHNICAL.md`.
- No STYLE.md yet = the style isn't learned: say so and offer the learn-style skill. Never build production MGs on the
  placeholder look.
- If the user named an earlier approved scene as the model, open it and copy its structure.
- For 2D work use the local tools in [the setup guide](../../../docs/SETUP.md). Match the spoken cue to a
  measured example from this client's references. Record its clip, frame, visible copy and entrance alongside
  the storyboard. When no match exists, label the proposed design as new.

## 2. Plan (plan.json in the scene folder, before any build code)
- Get the words and their frames (marker + transcript, or the user's timings; convert seconds to frames).
- For lists, [map each main idea to its spoken cue](../../../docs/LISTS.md) before writing the board. Keep examples with their parent idea.
- Write `plan.json`:
  ```json
  {"engine":"bloodshot", "length": 150, "at": 3612,
   "events": {"start": 0, "hero": 6, "quote": 40, "last_line": 96},
   "camera": [{"name": "push", "peak_on": "quote"}]}
  ```
  - at = the scene's first frame on the edit timeline (the marker frame, counted from the timeline start). The
    renders put the timeline's own sound under the scene from there (tools/timeline_audio.py), so the user hears the
    VO against the motion. Leave it null if the scene has no place on a timeline.
  - events = the frame each thing first appears on screen (a few frames before the word that names it).
  - camera = every camera move, the event it peaks on, and (HTML only) the depth-layer elements it animates. 3D: the
    move names you pass to `s.move()` / `s.land()` ("land").
  - Camera habits (how many moves, which direction, an opening move or not) come from STYLE.md.
- Show the user the plan in a few plain lines (what appears when, what the camera does) when the brief left room for
  interpretation; otherwise go on.

## 3. Build
- Bloodshot (default including parallax) uses `scene.json`. Run `python3 tools/bloodshot_scene.py "<scene folder>"`.
  See-through or fading color on a card needs `over`, and graphics over the speaker's footage use `"over_aroll": true`
  ([color and transparency](../../../docs/BLOODSHOT.md#color-and-transparency)).
- HyperFrames: the scene command copied the starter page and plan. Edit `index.html` with style tokens only.
- Blender: write `build.py` in the scene folder with `blender/mg3d.py`, run `Blender -b --python build.py`.
- Copy every picture, logo and font the scene uses into the scene folder. The FILES check fails anything outside.
- Put each event at its plan frame and each move's peak on its event (`K.span(..., peakF)`, `s.move(name, peak, ...)`).

## 4. Check (until PASS)
`python3 tools/check_scene.py <scene folder>`. For each FAIL, fix the scene (or the plan, if the plan was wrong),
then re-run. Then look at frames anyway: first frame of each reveal, the last frame, anything near an edge, and
measure composition against STYLE.md (sizes, positions, gaps). The checker can't judge taste; you still must.
A rule may be waived in plan.json only with the user's own words as the reason.

## 5. Deliver
The scripts pick the name (`<scene>_r1.mov`, `_r2` ...) and put it in the video's `Renders` folder. Give no output name.
- Bloodshot: `python3 tools/bloodshot_render.py "<scene folder>"` at delivery size. `--preview` makes a quick MP4.
- HyperFrames: `python3 project/ss_render.py "<scene folder>" --fps <edit-rate>`.
- Blender: preview from `finish()` for review; finals with `python3 blender/render_parallel.py "<scene folder>/<scene>.blend"
  --procs 6 --fps <edit-rate>` only after the user approves the animation.
- [Publish the version](../../../docs/TIMELINE_REVIEW.md) to the verified review server. Check the exact
  render in Clips or the updated cut in Full timeline before sharing the link. Place it on the timeline
  only if asked (HYPERFRAMES_TECHNICAL.md 7).
- Log the scene in the video's `Project Files/README.md`: events, camera peaks, check result.
