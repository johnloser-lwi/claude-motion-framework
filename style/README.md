# style/ : the learned style pack

Holds the placeholder neutral style until a style is learned from `references/` (docs/STYLE_LEARNING.md).

- `style.css`  tokens (:root vars), @font-face (fonts in `fonts/`), .txt / .quote / .shadow classes
- `style.js`   eases, defaults, character geometry (K.CH)
- `STYLE.md`   the style sheet in words with sources (start from STYLE.template.md)
- `blender.json` the 3D values for Blender builds (palette, fonts, depths, camera curves); see docs/BLENDER_TECHNICAL.md
- `fonts/`, `*.png` the style's own files

`project/sync.sh` copies this folder into every scene's `assets/style/` (markdown excluded).
To keep a trained style, copy the whole framework folder and name it after the client/style.
