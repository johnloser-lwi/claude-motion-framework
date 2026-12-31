#!/bin/bash
# mk.sh NAME : new scene folder; copies engine/ and the learned style/ into NAME/assets/
# NAME may be a full path: tools/project_files.py makes scenes in a video's own folder this way (docs/FILES.md).
# Re-run ./sync.sh after editing engine/ or style/ so every scene gets the update.
set -e; cd "$(dirname "$0")"; N=$1; [ -n "$N" ] || { echo "usage: ./mk.sh NAME"; exit 1; }
[ -e "$N" ] && { echo "$N exists"; exit 1; }
[ -f node_modules/gsap/dist/gsap.min.js ] || { echo "Install the locked packages in project/ with npm ci first." >&2; exit 1; }
mkdir -p "$N"; B=$(basename "$N"); cp _starter/index.html _starter/plan.json "$N/"; cp _template/hyperframes.json "$N/"
printf '{\n  "name": "%s",\n  "private": true,\n  "type": "module"\n}\n' "$B" > "$N/package.json"
printf '{\n  "id": "%s",\n  "name": "%s",\n  "createdAt": "%s"\n}\n' "$B" "$B" "$(date -u +%Y-%m-%dT%H:%M:%S.000Z)" > "$N/meta.json"
./sync.sh "$N"
echo "made $N/ from _starter (edit $N/index.html)"
