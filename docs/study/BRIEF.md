# Study track brief (shared by every track agent)

You are studying ONE layer of an editor's style from finished videos. Read this, then your track file
(`docs/study/<track>.md`). The lead agent gave you: the framework folder, the study folders
(`references/study/<video>/`), and anything the user said (`references/notes.md`).

## What is in a study folder

| File | What it is |
|---|---|
| `shots.json`, `shots.png` | every shot: start/end frame, type, features; the sheet shows one thumbnail per shot. Types: `aroll` = the presenter's camera; `broll` = other footage; `graphics` = a full-screen motion graphic; `overlay` = A-roll with a graphic on top for the WHOLE shot (a graphic that comes and goes inside an A-roll shot stays `aroll`: find it in the strips); `skip` |
| `stills/` | ONE settled full-size frame of every graphics / B-roll / overlay shot, plus one per A-roll camera setup |
| `strips/<id>_<type>.jpg` | 4-12 frames across EVERY shot, A-roll included, with timecodes. Your main way to see inside a shot: captions, lower thirds, cards on A-roll, how a long graphic builds |
| `motion/<section>.motion.json` + `.sheet.png` | per graphics or B-roll section: camera moves (start, end, fastest frame, zoom, pan, bezier) and element entrances (start, length, fade / wipe / slide side + distance, stagger group, bezier). Frames are relative to the section's `start` |
| `SUMMARY.md`, `rhythm.json` | shot types, A-roll punch-ins, medians of camera moves and entrances |
| `words.json` | every spoken word with start/end seconds |
| `audio.json` | speech level, music bed, sound events, every onset |
| `EDIT.md`, `edit.json` | pacing, speech rate, sync of cuts / entrances to words, reveal speed, sound at cuts, each against chance |
| `TIMELINE.md` | one row per shot: time, type, everything said in it, the cut word and lead, which elements enter on which word, the still |

Python with numpy / opencv / PIL: `<framework>/.venv/bin/python` (the system python3 may have none of them). Label or
combine pictures with PIL, not ffmpeg drawtext (often missing).

Look at pictures with the Read tool (strips first, then stills, `shots.png`, motion sheets). For a moment with no still, grab one:
`ffmpeg -v error -ss <seconds> -i <video> -frames:v 1 -vf scale=960:-2 <your scratch>/x.png` (put -ss before -i).
For a quick filmstrip of a moment: `-vf "fps=10,scale=320:-2,tile=8x2"` over 1.6 s.

## How to work

- **Numbers come from the tool files, never from looking.** You cannot see speed or timing in frames. If you need a
  number the files do not have, say which measurement is missing (the lead can run tools/study_motion.py on a range)
  instead of estimating it.
- **Pictures and meaning are yours**: what a graphic shows, what kind of text it is, which speech pattern it
  illustrates, whether two shots belong to one idea.
- **Count before you generalise.** A rule needs several examples, ideally from more than one video. Report the count.
- **Look for the exceptions too**: where the editor broke the habit, and why (intro, outro, a sponsor read).
- Stay inside your track. If you notice something for another track, add it under "Notes for other tracks".
- Read only. Write only your findings file and scratch files in `references/study/_scratch/<track>/`.

## What to write: `references/study/findings/<track>.md`

```
# <Track> findings
Sources: <videos, sections>   Examples looked at: <n>

## Rules
1. <the rule, in one or two plain sentences, written so a builder can follow it>
   Evidence: <video + time / TIMELINE # / file>, <more examples>.   Certainty: measured | seen Nx | guess
2. ...

## Values for the style pack
<a table or JSON block with exactly the fields your track file asks for>

## Exceptions
## Questions for the user
<each with your best guess>
## Notes for other tracks
```

Keep it short and concrete: a builder who never saw the videos must be able to reproduce the style from your rules.
