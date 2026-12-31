---
name: clean-up
description: Clean up a video's motion graphics files and free disk space without losing anything needed to make the graphics again. Use whenever the user says "clean up", "tidy", "free some space", "this video/project is finished", asks what can be deleted, or asks to bring deleted renders back.
---

# Clean up

Read [docs/FILES.md](../../../docs/FILES.md) and follow "Clean up a video". For work without a `Motion Graphics/Project
Files` folder follow "Clean up older work without this layout" in the same file.

1. **List**: `python3 tools/project_files.py status "<video folder>"`, then `python3 tools/project_files.py tidy "<video folder>"`.
   This changes nothing. Project Files and the newest version of each render stay. Notes are disposable.
2. **Tell** the editor in plain words what stays, what goes and how much space it frees. Say if notes are still open or
   if the edit still uses an older version. Wait for a clear yes.
3. **Do it**: the same command with `--apply`. Files go to the Trash. Never use `rm`, never empty the Trash.
4. Only if the editor also wants the newest renders gone: `--all`, listed first, then `--all --apply` after their yes.

Bring renders back: `python3 tools/project_files.py render "<video folder>" --missing`.
