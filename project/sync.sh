#!/bin/bash
# sync.sh [SCENE...] : copy ../engine and ../style into each scene's assets/ (all kit scenes if none given)
# A scene in a video's own folder is given by its full path and gets that video's Style folder (docs/FILES.md).
set -e
cd "$(dirname "$0")"
GSAP=node_modules/gsap/dist/gsap.min.js
[ -f "$GSAP" ] || { echo "Install the locked packages in project/ with npm ci first." >&2; exit 1; }
S=("$@"); [ ${#S[@]} -eq 0 ] && for d in */; do d=${d%/}; [ -f "$d/index.html" ] && S+=("$d"); done
for d in "${S[@]}"; do
  mkdir -p "$d/assets"; STYLE=../style; F="$d/../.."
  [ -f "$F/project.json" ] && [ -d "$F/Style" ] && STYLE="$F/Style"
  rsync -a --delete --exclude 'gsap.min.js' ../engine/ "$d/assets/engine/"
  cp -p "$GSAP" "$d/assets/engine/gsap.min.js"
  rsync -a --delete --exclude '*.md' "$STYLE/" "$d/assets/style/"
  echo "synced $d"
done
