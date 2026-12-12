---
name: revise
description: Handle the user's review notes on MG scenes in this framework (from the review page or chat): collect and restate each note, apply them only on "go ahead", change nothing that wasn't asked, re-check and re-deliver; and lock a scene in when the user approves it. Use whenever the user gives feedback on a rendered animation ("too slow here", a marked-up screenshot), says "go ahead", or says a scene is approved / looks good.
---

# Revise

## Collect
- Notes from the review page: `python3 tools/review_notes.py` lists every open note (file, frame or range, who,
  text) with a snapshot PNG of that frame plus the reviewer's drawing. Read each snapshot: an arrow or circle is
  often the whole note. Files marked Approved there count as approved (see Approve).
- For each note, restate it concretely: which scene, which element, which frames, which way, how much. Don't change
  anything yet. Ask only if a note can be read two ways.
- If a note reveals a pattern ("bullets always too long"), say you'll fix every scene built that way, and that you'll
  write the rule down (look: STYLE.md; motion: ANIMATION_FUNDAMENTALS.md or STYLE.md; checkable values:
  style/checks.json).

## Apply (only after "go ahead")
- Change only what the notes ask. "Add X" is an addition: never redo an approved move to make room for it.
- If a note asks for a camera change, set `"allow_camera_change": true` in that scene's plan.json (with the note in
  a "why" field); otherwise the checker holds the approved camera exactly.
- Update plan.json if events moved. Re-run `python3 tools/check_scene.py <scene>` until PASS, look at the frames the
  note was about, re-deliver under a new round name (`<Name>_r2`, `_r3` ...) so the editor doesn't play a cached
  file and the review page stacks it on the old version.
- Answer each review-page note: `python3 tools/review_notes.py reply <file> <id> "Fixed in r3: card lands on f 129"
  --done` (file = the version the note was left on).
- Report per scene: what changed, check result.

## Approve
When the user approves a scene ("this one's good", "approved"): `python3 tools/check_scene.py <scene> --approve`.
From then on its camera can't change unless a note asks. Remove `allow_camera_change` after the round.
