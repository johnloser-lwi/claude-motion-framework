#!/usr/bin/env python3
"""Stop: don't end a turn with a scene that was edited (last 12 h) but not re-checked since."""
import json, os, sys, time
d = json.load(sys.stdin)
if d.get("stop_hook_active"):
    sys.exit(0)
root = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tools")); import check_scene, project_files
proj = os.path.join(root, "project"); stale = []
for base in (proj, os.path.join(proj, "blender"), *(str(project_files.Video(p).scenes) for p in project_files.known())):
    if not os.path.isdir(base):
        continue
    for n in os.listdir(base):
        sd = os.path.join(base, n)
        if n.startswith(("_", ".")) or n in ("renders", "node_modules", "blender", "previews") or not os.path.isdir(sd):
            continue
        k = check_scene.kind_of(sd)
        if not k:
            continue
        ins = check_scene.inputs_of(sd, k)
        if not ins or time.time() - max(ins.values()) > 12 * 3600:
            continue
        c = check_scene.load(os.path.join(sd, "check.json"))
        if c is None or c.get("inputs") != ins:
            stale.append(sd)
if stale:
    print("Before finishing: these scenes changed since their last check. Run python3 tools/check_scene.py on each "
          "and tell the user the result (which rules fail, if any): " + ", ".join(stale), file=sys.stderr)
    sys.exit(2)
