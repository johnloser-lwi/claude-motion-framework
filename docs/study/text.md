# Track: text

Question: what kinds of on-screen text does the editor use, and how does each look, sit and reveal against speech?
Reads: `strips/` (every shot), `TIMELINE.md` (what is said + which elements enter on which word), `EDIT.md` (staggered reveal speed vs
speech), stills, the motion sheets of text-heavy sections, `words.json`.

## Steps

1. **Make the text inventory**: go through the strips of EVERY shot (A-roll included: captions on the presenter
   are typed `aroll`) and list each text kind you see, e.g.
   caption on A-roll, keyword pop, title, quote, bullet list, number / stat, full-screen statement, lower third,
   chapter card, call to action. Count each kind per video.
2. For each kind:
   - **look**: font role, size (x frame height), case, colour role, highlight treatment (colour, underline, box,
     marker stroke), box or plate behind, shadow;
   - **place**: where on screen, alignment, max lines, max words per line;
   - **words**: verbatim from speech or rewritten / shortened? (compare the text in the still with the words said
     at that moment in TIMELINE.md). Which words get the highlight (the number, the noun, the punch word)?
   - **reveal**: block, line by line, word by word or letter by letter (stagger groups in the motion sheet), the
     stagger in frames, the entrance (fade, rise, wipe, scale, typewriter), the length;
   - **sync**: does each word appear ON its spoken word (stagger follows speech), or at a fixed rate? EDIT.md's
     staggered reveals give items per second against words per second at that moment; spot-check 3 examples in
     TIMELINE.md (entrance word + lead);
   - **exit**: cut, fade, wipe, replaced by the next card; how long it stays after the last word.
3. **Density**: how many words on screen at once, and how often text appears on A-roll vs only on graphics.

## Values for the style pack

- STYLE.md Text: one row per text kind (look, place, words rule, reveal, sync, exit, examples).
- edit.json `text`: `{"kinds": {"<kind>": {"reveal": "word|line|block|char", "stagger_f": n, "entrance": "...",
  "frames": n, "sync": "on_word|fixed_rate", "max_lines": n, "max_words": n, "verbatim": true, "highlight": "..."}}}`
- `checks.json` `text_modes` (which classes enter as block / words).
