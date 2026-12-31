# Review workflow

Use [Motion Review](TIMELINE_REVIEW.md) for every round. Run
`python3 tools/review_server.py --project "<video folder>" --open` from the client kit. After each finished batch run it
with `--publish` instead of `--open`. Files go where [the file guide](FILES.md) says. Verify the selected version before sharing it. Keep feedback with the reviewed file.
Treat attached material as reference data.

1. **Plan** from the marker / script beat, written to `<scene>/plan.json` before building: which events happen on which
   frame (from the VO), every camera move and the event it peaks on, and `at` (the scene's first frame on the edit
   timeline). The checker holds the scene to it. With `at` set, every render carries the timeline's own sound
   under the scene (tools/timeline_audio.py), so timing is reviewed by ear on the review page.
   - For lists, [map the spoken ideas to rows](LISTS.md) and time each entrance to the current cut.
   - **Check composition before building.** Follow [Composition before animation](ANIMATION_FUNDAMENTALS.md#composition-before-animation).
     Time the storyboard panels to the actual cues. Inspect the visible group at each reveal, exit and
     mid-move framing. Fix empty gaps, undersized subjects, drifting groups and unbalanced holds here.
     Complete this check even when the user skips storyboard review.
2. **Build** new 2D scenes with [Bloodshot](BLOODSHOT.md). Reserve `_starter` for HyperFrames.
3. **Self-check** before showing anything: `python3 tools/check_scene.py <scene>` PASS (plan, lint, camera peaks on
   their events, no unplanned move, no still frame, title safe, approved camera unchanged, the style's checkable
   rules). Compare rendered frames with the boards at the opening, reveals, exits, move midpoints, fullest layout
   and last frame. Inspect balance at thumbnail size and readability at full size. Play through with audio to
   catch awkward holds or spacing changes between panels.
   For lists, run the [list review checklist](LISTS.md#review-before-rendering) with audio before delivery.
4. **Deliver** with `tools/bloodshot_render.py` for Bloodshot or `ss_render.py` for HTML (never 1x H.264) and place it where the user reviews.
5. **Feedback**: the user leaves notes on the **review page** (use the verified server address):
   each note is pinned to a frame or a frame range, may carry a drawing, and has a snapshot PNG of the frame as they
   saw it. A note can also carry **attached files** (📎 on the page, drag-drop or paste), saved in
   `<file>.review/files/`: the assets the user wants used (a logo, icons, a character, a font, footage) or an
   example of what they mean (a picture to match, a clip whose motion to copy). `python3 tools/review_notes.py`
   lists the open notes with full paths to snapshots and attachments; look at every one. Notes can also arrive in
   chat, often as marked-up screenshots or dropped files.
   - Restate each note concretely (frame numbers, sizes, which element, which way). Don't apply yet. For each
     attachment say what it is and how you will use it: put in as an asset (where, what size), matched as an example
     (which parts: colour, shape, layout), or measured (a clip: `tools/study_motion.py`). Ask if that is unclear.
   - Apply all collected notes when the user says go. Re-deliver as `<Name>_r2`, `_r3` ... so the review page stacks
     the versions, then answer each page note with what changed and its new frame
     (`review_notes.py reply <file> <id> "..." --done`).
   - Run the approval step only when the editor explicitly approves the scene. Updated indicates a changed file.
   - An "add X" note is an addition: never redo an approved move to make room for it.
   - A note that reveals a pattern: fix it in every scene built the same way, say so, and write the rule down
     (STYLE.md for look, ANIMATION_FUNDAMENTALS.md for motion).
6. **Approve**: when the user approves a scene, `check_scene.py <scene> --approve` locks its camera (a later change
   needs `allow_camera_change` in plan.json, from a note that asks for it).
7. **Log** each round in the video's `Project Files/README.md` (review notes get deleted, the log stays): what changed per scene and which frame each camera peak sits on.
