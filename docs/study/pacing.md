# Track: pacing

Question: what is the rhythm of the edit, and how tightly is it locked to the speech?
Reads: `EDIT.md` + `edit.json` of every video (pacing, speech, sync), `rhythm.json`, `TIMELINE.md`, `shots.png`.

## Steps

1. **Rhythm numbers per video, then across videos**: cuts per minute (and per minute along the video: does it
   slow down after the intro?), share of runtime per type, shot length per type, cutaways per minute, how long
   A-roll runs between cutaways (median, middle half, longest), first cutaway time.
2. **Is the A-roll gap a rule?** Look at the longest A-roll runs in TIMELINE.md: what happens there (emotion, direct
   address)? State the max gap the editor allows and the exceptions.
3. **Sync of cuts to speech**: lead of cuts into each type against the nearest word start (negative = picture
   first), the share on sentence starts and in pauses, each AGAINST the chance numbers EDIT.md prints. Only shares
   well above chance are habits. A tight lead middle half around a small negative number = "cut a few frames
   before the word".
4. **Sync of graphic elements to words** (EDIT.md graphic entrances: lead + middle half). A tight spread around 0 =
   elements land on their word.
5. **A-roll treatment**: jump cuts per minute, punch-in amount at jump cuts and inside shots (`rhythm.json`
   aroll), whether punch-ins alternate in / out, whether A-roll ever goes long without one.
6. **Speech rate** and pauses: does the editor tighten pauses (few pauses over 0.3 s = cut tight)?
7. **Intro / outro shape**: shots and cutaways in the first 30 s and last 60 s against the rest.

## Values for the style pack

- STYLE.md Pacing: a numbers table (median + middle half + source) and the sync rules in words.
- edit.json `pacing`: `{"cuts_per_min": [lo, hi], "cutaways_per_min": [..], "max_aroll_run_s": n,
  "aroll_run_s": [p25, p75], "shot_s": {"graphics": [..], "broll": [..]}, "share": {...}, "first_cutaway_s": n,
  "punch_in": {"zoom": x, "frames": n, "bezier": [...]}}` and `sync`: `{"cut_lead_s": x, "element_lead_s": x,
  "cut_on_sentence_start": share}`.
