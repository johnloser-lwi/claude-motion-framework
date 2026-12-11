# Track: sound

Question: how is the sound designed: music, levels, effects, and where the effects go?
Reads: `audio.json` (levels, bed, sound events, onsets), the Sound section of `EDIT.md`, `TIMELINE.md`, `words.json`.
You cannot hear. Times and levels are measured; what a sound IS is a guess from its shape (whoosh / riser = builds
up, hit = sudden and rings, pop / click = very short and bright). Say so in your findings.

## Steps

1. **Bed**: music or room tone under the speech? Its level below speech (dB), whether it is steady, whether it
   changes between A-roll and graphics (`bed_db_between_words_by_type`), ducks, stops or changes along the video
   (`bed_db_per_10s`).
   Effects under speech cannot be told apart from the voice in the event list (cuts land on words, so most effects
   do): the onset numbers below catch them as a habit, not one by one.
2. **Where effects go**: EDIT.md gives the share of cuts into each type and of graphic entrances that have a sound
   within 0.1 s, next to the chance at a random word start. Only shares well above chance are habits. Then look at
   the clear sound events (between words) in audio.json against TIMELINE.md: what happens on screen at each one?
3. **Kinds per moment**: which kind of sound sits on which visual event (whoosh on a graphic cut, pop on an icon,
   hit on a number, riser into a chapter card). Several examples each.
4. **Levels**: speech level, peak, effects relative to speech.
5. If the user gave the editor's sound library or SFX rules (`references/notes.md`, `templates/`), map the measured
   moments to those files.

## Values for the style pack

- STYLE.md Sound: the bed, the effect rules (moment -> kind of sound, share, level), what has no sound.
- edit.json `sound`: `{"bed": {"music": true, "below_speech_db": n, "ducks_on": "..."}, "sfx": [{"on":
  "cut_into_graphics", "kind": "whoosh", "share": x}], "speech_db": n}`
