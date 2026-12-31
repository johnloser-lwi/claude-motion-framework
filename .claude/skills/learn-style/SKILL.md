---
name: learn-style
description: Learn an editor's whole style from the files in references/ (finished videos, stills, fonts, assets, project files): look, motion, text animation, edit patterns (what is said -> what is shown), pacing and sync, and sound, with the study tracks run in parallel, into the style pack (STYLE.md, edit.json, style files, checks), then test it and get approval. Use when the user says "learn the style in references", adds reference files, asks to study an editor's style or editing patterns, or tells you a rule about the style ("quotes always rise word by word", "never more than 15 seconds of talking head").
---

# Learn an edit style

`docs/STYLE_LEARNING.md` is the process; follow its stages in order. This skill adds how to run them.

1. **Intake** (Stage 0). Sort `references/`, write `references/notes.md` from what the user said, ask ONE batch of
   questions for what is missing (font files, frame size + rate, who added music / SFX). Tell the user in plain
   words what you will study and that it runs in the background.

2. **Measure** (Stage 1), per finished video, all videos side by side, long steps in the background:
   - `tools/study_video.py shots`, then look at `shots.png` and correct the types;
   - `tools/transcribe.py` and `tools/study_audio.py` while you check the labels;
   - `tools/study_video.py study ... --fix ...` (the long one), then `tools/study_video.py strips`;
   - `tools/study_edit.py` once both are done.
   No speech engine: ask the user before installing `tools/requirements-speech.txt` (one plain sentence).
   Tell the user what was found: minutes studied, shots per type, cuts per minute, what you corrected.

3. **Study tracks in parallel** (Stage 2). In ONE message start one agent per track that has its inputs
   (look, motion, text, patterns, pacing, sound; 3D only for depth references). Each agent's prompt:
   ```
   Read <framework>/docs/study/BRIEF.md and <framework>/docs/study/<track>.md, then study these folders:
   <references/study/<video 1>>, <...>. User notes: <references/notes.md>. Write
   references/study/findings/<track>.md as the brief says. Read only; do not touch style/.
   ```
   For small jobs or when parallel helpers are unavailable or disallowed, do the tracks in order using the same files.
   While they run, do not repeat their work; wait for them.

4. **Merge** (Stage 3). Read every findings file. Check each rule's evidence where tracks overlap (a text reveal the
   motion track measured differently, a pattern the pacing numbers contradict). Fill:
   - `style/STYLE.md` from STYLE.template.md, every section, values with sources and certainty;
   - `style/edit.json` from edit.template.json (pacing, sync, patterns, text, transitions, sound);
   - `style/bloodshot.json` for new 2D work including layered parallax, following [Bloodshot](../../../docs/BLOODSHOT.md). Store measured font paths, colors, easing and timings in the client kit.
   - For HTML and Blender workflows, `style/style.css`, `style/style.js`, `style/blender.json`;
   - `style/checks.json`: only what the references or the user clearly show.
   Then ask the user all open questions in ONE message, grouped, each with your best guess.

5. **Test** (Stage 4): the style test scene with the make-mg skill (side by side with its reference) AND the
   held-out edit test (a fresh agent plans 2-3 minutes from the words alone with edit.json + STYLE.md;
   `tools/compare_plan.py` scores it). Show both. Sharpen vague rules and test again.

6. **Rules the user states in chat** go to `references/notes.md`, then to STYLE.md and edit.json, and to
   checks.json if checkable. Say which file you changed.

7. On "the style is approved", write the date into STYLE.md.

Never write a duration, ease, stagger, camera value, sync lead or level from looking at frames: you cannot see time.
Every number comes from a tool file and cites it.
