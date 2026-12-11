# Style: <name>

Learned from: <list of files in references/>   Approved by the user on: <date or "not yet">

Every value cites its source (`ref_02.png`, `intro.mp4 f 112-171`, `video 2 TIMELINE #24`) and its certainty:
**measured** (tool numbers over many examples), **seen Nx**, or **guess**. Machine-readable edit rules: `edit.json`.

# Part 1: the edit

## Edit patterns (what is said -> what is shown)
Vocabulary: each treatment the editor uses, one line each, share of runtime.
| Treatment | Definition | Share | Source |
|---|---|---|---|

| When the speaker... | The editor shows | How often | Exceptions | Examples |
|---|---|---|---|---|

Stays on A-roll: ...   One graphic covers: ... sentences.   Openings / endings: ...

## Pacing
| Thing | Value (median, middle half) | Source |
|---|---|---|
| Cuts per minute (and along the video) | | |
| Cutaways per minute / first cutaway | | |
| A-roll run between cutaways / longest allowed | | |
| Shot length per type (graphics, B-roll, overlay) | | |
| Share of runtime per type | | |
| A-roll punch-ins (zoom, frames, ease; at jump cuts / inside shots) | | |
| Intro (first 30 s) / outro shape | | |

## Sync
| Thing | Value | Source |
|---|---|---|
| Cut into graphics / B-roll / A-roll: lead to the word (negative = picture first) | | |
| Cuts on sentence starts / in pauses (vs chance) | | |
| Graphic element lands on its word: lead | | |
| Text reveal speed vs speech | | |

## Text (every kind of on-screen text)
| Kind | Look (font role, size x H, case, colour, highlight) | Place | Words (verbatim? max) | Reveal (mode, stagger, entrance, frames) | Sync | Exit | Source |
|---|---|---|---|---|---|---|---|

## Sound
Bed (music / room tone, level under speech, ducking): ...
| Moment | Sound kind | How often (vs chance) | Level | Source |
|---|---|---|---|---|

## Transitions and joins
Between A-roll and cutaways, between two graphics, inside a graphic section: hard cut, blur-behind, slide, ...

# Part 2: the graphics

## Palette (tokens in style.css)
| Token | Hex | Role | Source |
|---|---|---|---|
| --ground | | background | |
| --primary | | main shapes / characters | |
| --accent | | highlight | |
| --text | | text | |
| --text-2 | | secondary text | |
| --strike | | negation mark | |

## Type
| Use | Family / weight | Size (x H) | Case | Tracking | Shadow | Source |
|---|---|---|---|---|---|---|
| Label | | | | | | |
| Quote | | | | | | |
| Number / big | | | | | | |

## Shapes, depth, texture
Corner radius, stroke/fill, shadow offset/blur/opacity, textures (and whether they live on the timeline instead).

## Layout habits
Margins, hero placement, icon size (x H), density, alignment.

## Characters / icons
Silhouette + recolour token, or full colour? Files and K.CH geometry.

## Motion (style.js)
| Thing | Value | Source |
|---|---|---|
| Entrance ease (K.RISE) | | |
| Entrance distance / length | | |
| Text mode (block / word / char), stagger, ease | | |
| Camera: typical scale range, peak behaviour | | |
| Strike / draw ease, length | | |
| Joins / exits | | |

## 3D (Blender) values (style/blender.json)
| Thing | Value | Source |
|---|---|---|
| Depths: hero / text / quote / group back / front / icons / bg | | |
| Opening move (none / pull-out / push-in, amount, length) | | |
| Event move curves (bezier, peak, speed), typical move %, direction habits, moves per scene | | |
| Content moves allowed (e.g. an element sliding aside), when | | |
| Entrance (rise px, frames, ease) | | |
| Text block / word timing (frames, stagger, rise) | | |
| Shadows (image, icon, text blur %) | | |
| Measured layout per scene type (sizes, positions at the settled framing) | | |

## Timeline layers (not baked)
What the editor puts above the MG (texture, grain, glow), and on which track.

## Deviations from ANIMATION_FUNDAMENTALS.md
None, or each one with the user's confirmation.

## Review notes log
Date - note - what changed.
