---
name: revise
description: Handle the user's review notes on MG scenes in this framework (from the review page or chat): collect and restate each note, apply them only on "go ahead", change nothing that wasn't asked, re-check and re-deliver; and lock a scene in when the user approves it. Use whenever the user gives feedback on a rendered animation ("too slow here", a marked-up screenshot), says "go ahead", or says a scene is approved / looks good.
---

# Revise

Preserve the reviewed engine. For [Bloodshot](../../../docs/BLOODSHOT.md), edit the scene source and plan,
rebuild, recheck against the existing camera lock and render a fresh version. Never replace a reviewed file.

## Collect
- Check `GET api/script-flags?id=<encoded media id>` from the project URL on every revision and before editing. Use the reviewed version’s latest flags separately from comments. An empty list withdraws earlier flags. Wait for editing approval.
- Follow [the single review workflow](../../../docs/TIMELINE_REVIEW.md) for clips and cuts.
  Clip frames are local to the render. For timeline feedback, use the original round’s marker map.
  Match each note to its exact cut, edit timecode and cue offset. Verify the current scene start
  before converting a note to a scene frame. Check the film directly for notes in gaps or imported
  text notes without snapshots. Use the same review roots as the server.
- Notes from the review page: `python3 tools/review_notes.py --project "<video folder>"` lists every open note (file, frame or range, who,
  text) with a snapshot PNG of that frame plus the reviewer's drawing. Read each snapshot: an arrow or circle is
  often the whole note. Only explicit editor approval counts. Updated identifies changed media.
- **Attached files** (listed under a note as `attached <kind>: <path>`): open every one (pictures with Read, a
  font by setting a sample in it, a clip with `tools/study_motion.py` or a contact sheet). Each is either an
  **asset to use** ("use this logo") or an **example** ("make it look like this"); the note says which, else ask.
  Never import another client's look from an example: take only what the note asks for.
- For each note, restate it concretely: which scene, which element, which frames, which way, how much. Don't change
  anything yet. Ask only if a note can be read two ways.
- If a note reveals a pattern ("bullets always too long"), say you'll fix every scene built that way, and that you'll
  write the rule down (look: STYLE.md; motion: ANIMATION_FUNDAMENTALS.md or STYLE.md; checkable values:
  style/checks.json).

For list notes, [review the full passage](../../../docs/LISTS.md) before proposing shorter wording. Identify any missing idea and verify the last row has time to read.

## Apply (only after "go ahead")
- Change only what the notes ask. "Add X" is an addition: never redo an approved move to make room for it.
- An attached asset is **copied** into the scene before use, never linked from the review folder (it sits next to
  a render and is deleted with it): `<scene folder>/assets/media/` (not `assets/engine` or `assets/style`,
  which sync.sh replaces). Convert it if needed (an SVG or a big photo to a PNG at the
  size used, a clip to the scene's frame rate). Keep the reviewer's file untouched.
- An asset that belongs to the whole style (the logo, the character set, an icon set, the font): ask whether to add
  it to `references/assets/` (fonts: `references/fonts/` + `style/fonts/`) so every later animation uses it, and
  update STYLE.md if it changes the look.
- If a note asks for a camera change, set `"allow_camera_change": true` in that scene's plan.json (with the note in
  a "why" field); otherwise the checker holds the approved camera exactly.
- Update plan.json if events moved. Re-run `python3 tools/check_scene.py <scene>` until PASS, look at the frames the
  note was about, render again: the script picks the next round (`<scene>_r2`, `_r3` ...), so the editor doesn't play a cached
  file. Run `python3 tools/review_server.py --project "<video folder>" --publish`. Check the new ID and that Version still opens the
  reviewed round. A changed clip requires a new cut export before it appears in Full timeline.
- Answer each review-page note: `python3 tools/review_notes.py reply <file> <id> "Fixed in r3: card lands on f 129"
  --done` (file = the version the note was left on).
- Notes are disposable. Write one line per scene in the video's `Project Files/README.md`: what changed and why.
- Report per scene: what changed, check result.

## Approve
When the user approves a scene ("this one's good", "approved"): `python3 tools/check_scene.py <scene> --approve`.
From then on its camera can't change unless a note asks. Remove `allow_camera_change` after the round.
