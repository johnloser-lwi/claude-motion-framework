#!/usr/bin/env python3
"""UserPromptSubmit: put the core rules and the learned style checks in front of the agent on every message."""
import json, os
root = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
print(open(os.path.join(root, ".claude", "hooks", "core_rules.md")).read().strip())
try:
    c = json.load(open(os.path.join(root, "style", "checks.json")))
    learned = {k: v for k, v in c.items() if not k.startswith("_") and k in ("entrance_frames", "text_modes", "max_event_moves") and v}
    print("Learned style checks: " + (json.dumps(learned) if learned else "none yet (style not learned: placeholder look)"))
except Exception:
    pass
