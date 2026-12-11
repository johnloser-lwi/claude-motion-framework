# Track: patterns

Question: when the speaker says X, what does the editor show? This is the editor's judgement, the core of the style.
Reads: `TIMELINE.md` of every video (the main source), `words.json`, stills, `shots.png`.

## Steps

0. Look through the strips of EVERY shot, A-roll too: editors often put captions, cards and badges on A-roll, and
   the shot types do not show them.
1. **Segment vocabulary**: name every treatment the editor uses, in the editor's terms if `notes.md` has them,
   else plain names: A-roll, A-roll + caption, motion graphic (by kind: icons, chart, character scene, quote card,
   bullet list, process / steps, comparison, number), B-roll (stock, screen recording, own footage), full-screen
   text, picture-in-picture, chapter card, call to action, meme / reaction. Give each a one-line definition and its
   share of runtime (from EDIT.md shares, split further by your labels).
2. **Label every non-A-roll shot** with its treatment and the speech pattern it sits on. Speech patterns to look
   for (add your own): a number or statistic; a list or "three things"; steps / a process; a comparison or
   "instead of"; a quote or what someone says ("they'll say..."); a story or scenario ("imagine..."); a named
   concept / term; a claim of authority ("I've closed..."); a question to the viewer; an emotional beat or a joke;
   a call to action; a section change ("first...", "now..."); a concrete object or place.
3. **Tag the transcript, then count**: go through `words.json` sentence by sentence and write
   `_scratch/patterns/tagged.tsv` (start, end, sentence, speech pattern or `-`, treatment on screen then). The
   strips show what is on screen, including captions on A-roll. `m` = every time the pattern is SAID, `n` = the times
   it got the treatment. A count without the times it stayed on A-roll overstates the rule.
4. **Write the mapping**: for each speech pattern, which treatment the editor picks, how often (n of m), and the
   exceptions. Also the reverse: what stays on A-roll even though it could be illustrated (and why: emotion, direct
   address, eye contact moments).
5. **Units and continuity**: how many sentences one graphic covers, whether one idea continues across a cut (same
   graphic returns after A-roll), whether a graphic builds across several beats.
6. **Openings and endings**: what the first 30 s and the last minute do (hook card, logo, subscribe ask, outro
   card).
7. **What triggers the cut** in words: a graphic starts on the first word of the idea it shows (check the cut word
   in TIMELINE.md), and ends when the speaker moves on.

## Values for the style pack

- STYLE.md "Edit patterns": the vocabulary table + the speech-pattern -> treatment table with counts and examples.
- edit.json `patterns`: `{"vocabulary": {"<treatment>": "definition"}, "rules": [{"when": "speech pattern",
  "show": "treatment", "share": "n/m", "notes": "..."}], "stay_on_aroll": ["..."]}`
