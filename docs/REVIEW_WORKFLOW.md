# Review workflow

1. **Plan** from the marker / script beat, written to `<scene>/plan.json` before building: which events happen on which
   frame (from the VO), every camera move and the event it peaks on, and `at` (the scene's first frame on the edit
   timeline). The checker holds the scene to it. With `at` set, every render carries the timeline's own sound
   under the scene (tools/timeline_audio.py), so timing is reviewed by ear on the review page.
2. **Build** the scene from `_starter`, tokens only, fundamentals applied.
3. **Self-check** before showing anything: `python3 tools/check_scene.py <scene>` PASS (plan, lint, camera peaks on
   their events, no unplanned move, no still frame, title safe, approved camera unchanged, the style's checkable
   rules), then frames looked at and measured (first frame of each reveal, last frame, any text near an edge).
4. **Deliver** with `ss_render.py` (never 1x H.264) and place it where the user reviews.
5. **Feedback**: the user leaves notes on the **review page** (`tools/review_server.py`, http://localhost:8765):
   each note is pinned to a frame or a frame range, may carry a drawing, and has a snapshot PNG of the frame as they
   saw it. `python3 tools/review_notes.py` lists the open ones; look at every snapshot. Notes can also arrive in chat,
   often as marked-up screenshots.
   - Restate each note concretely (frame numbers, sizes, which element, which way). Don't apply yet.
   - Apply all collected notes when the user says go. Re-deliver as `<Name>_r2`, `_r3` ... so the review page stacks
     the versions, then answer each page note with what changed and its new frame
     (`review_notes.py reply <file> <id> "..." --done`).
   - The page's **Approved** status is the user saying "approved": run the approve step (6) for that scene.
   - An "add X" note is an addition: never redo an approved move to make room for it.
   - A note that reveals a pattern: fix it in every scene built the same way, say so, and write the rule down
     (STYLE.md for look, ANIMATION_FUNDAMENTALS.md for motion).
6. **Approve**: when the user approves a scene, `check_scene.py <scene> --approve` locks its camera (a later change
   needs `allow_camera_change` in plan.json, from a note that asks for it).
7. **Log** each round in `project/README.md`: what changed per scene and which frame each camera peak sits on.
