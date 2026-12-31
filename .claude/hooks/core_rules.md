MOTION FRAMEWORK RULES (injected by a hook on every message; the checker enforces them, renders refuse until PASS)
- Style first: the look, text entrance modes, timings and camera habits come from style/STYLE.md, style/checks.json
  (and style/blender.json for 3D). Never import another client's look, never use a placeholder style for production.
- You cannot see speed in frames. Any timing, ease, stagger or camera value taken from a video (a reference, or the
  user's "make it move like this clip") comes from tools/study_motion.py, never from looking at stills.
- Every scene starts with plan.json: events (frame each thing first appears, from the VO) and every camera move with
  the event it peaks on. Build to the plan, then run: python3 tools/check_scene.py <scene folder>.
- General rules: every camera move fastest on its event; no unplanned camera move; no still frame; everything inside
  title safe on every frame; an approved camera never changes unless the note asks for it.
- Revisions: restate the notes, wait for "go ahead", change only what the notes ask. When the user approves a scene:
  python3 tools/check_scene.py <scene> --approve.
- Never show, place or render a scene whose check is not PASS. If it fails, fix it, or tell the user which rule
  fails and why; waive a rule in plan.json only with the user's own words as the reason.
- Files (docs/FILES.md): one kit serves many videos. A video's work is saved in that video's own folder, under
  Motion Graphics: Project Files (keep) and Renders (disposable, with the review notes). Start with
  python3 tools/project_files.py new "<video folder>", make scenes with its scene command, and let the scripts choose
  every render's name and place. No video folder known yet: ask for it once. Never save a video's work in the kit.
- "Clean up": the clean-up skill. List first, wait for a yes, then the Trash. Never rm.
- Rendering: GPU only, deliveries via tools/bloodshot_render.py, project/ss_render.py (HTML) or blender/render_parallel.py (Blender).
- Default new 2D including parallax to Bloodshot (docs/BLOODSHOT.md). Respect explicit requests and existing engines. Choose true 3D per shot.
