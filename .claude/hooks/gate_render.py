#!/usr/bin/env python3
"""PreToolUse (Bash): deliveries only through the gated scripts. Blocks a direct HyperFrames delivery render
(anything but -q draft) and direct Blender animation renders; ss_render.py / render_parallel.py check the scenes
themselves and refuse when a scene has not passed tools/check_scene.py."""
import json, re, sys
cmd = (json.load(sys.stdin).get("tool_input") or {}).get("command", "")
def block(msg):
    print(msg, file=sys.stderr); sys.exit(2)
if re.search(r"\b(?:bloodshot(?:\s+project)?|project\.sh)\s+render\b|\bproject_render\b", cmd):
    block("Use tools/bloodshot_render.py with a checked scene.")
if re.search(r"hyperframes\s+render", cmd) and "ss_render.py" not in cmd and not re.search(r"-q\s+draft", cmd):
    block("Blocked: deliveries go through project/ss_render.py (it checks the scene first). Use -q draft for a look-only render.")
if re.search(r"Blender(\.app/Contents/MacOS/Blender)?\b.*\s-b\s.*\.blend.*\s(-a|--render-anim)\b", cmd):
    block("Blocked: final 3D renders go through blender/render_parallel.py (GPU only, checked scenes only). "
          "Previews come from the scene's build.py (mg3d finish()).")
