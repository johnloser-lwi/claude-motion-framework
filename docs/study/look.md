# Track: look

Question: what does every graphic, text card and B-roll frame look like when it is settled?
Reads: `stills/` of every video (and `references/stills/`, `fonts/`, `assets/`), the shot sheets.

## Steps

1. **Group the stills by kind** first (title card, quote, bullet list, chart, icon grid, character scene, lower
   third, full-screen text, B-roll). The look can differ per kind; note which values are shared.
2. **Palette**: `python3 tools/extract_palette.py <stills>` prints the dominant colours with their share of pixels.
   Assign roles: ground (background), primary (main shapes / characters), accent (highlight), text, text-2, strike
   (negation mark). The extractor cannot tell the role; you can. Check the same colour plays the same role in
   every video.
3. **Type**: family, weight, case (Title / ALL CAPS / sentence), italic for quotes?, size relative to frame height
   (measure a cap height in pixels and divide by the frame height), tracking, line height, shadow / outline. If the
   font is unknown, name 2-3 close candidates for the user; never pick a fallback silently.
4. **Shapes and depth**: corner radius, stroke vs fill, flat vs gradient, drop shadow (offset in px, blur,
   opacity), texture or grain (often a layer on the timeline: ask).
5. **Layout**: margins, where the hero sits (centre, thirds), how much empty space, icon size relative to the frame
   height, alignment, how many items fit on one screen.
6. **Characters / icons**: silhouettes recoloured with a token, or full-colour art? One box size for a set?
   Files the user gave go to `style/` (characters get geometry via `tools/char_geometry.py`).
7. **B-roll look**: stock or own footage, grade (warm, cool, desaturated), aspect, any frame or vignette added.

## Values for the style pack

- STYLE.md Look tables: palette (token, hex, role, source), type per use (label, quote, number, caption), shapes,
  layout, characters.
- `style.css` tokens and @font-face, `blender.json` palette + fonts per role.
