#!/usr/bin/env python3
"""PostToolUse (Edit/Write): when a scene file changes, remind the agent that the scene must be re-checked."""
import json, os, re, sys
d = json.load(sys.stdin)
p = (d.get("tool_input") or {}).get("file_path", "")
m = re.search(r"(.*/project/(?:blender/)?[^/]+)/(index\.html|build\.py|plan\.json|scene\.json|bloodshot\.json)$", p)
if m and "/_" not in m.group(1).split("/project/")[1]:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext":
        f"Scene {os.path.basename(m.group(1))} changed. Rebuild if needed, then run: python3 tools/check_scene.py "
        f"\"{m.group(1)}\" before showing, placing or rendering it."}}))
