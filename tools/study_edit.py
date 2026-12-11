"""study_edit: join everything measured about one finished video into ONE timeline (shots + words + graphic entrances
+ sounds) and measure the EDITING: pacing, how cuts and graphics sync to the words, how fast text reveals compared
with speech, where sounds go. Writes the readable timeline the pattern / text / sound study tracks work from.

    python3 tools/study_edit.py <video> [--out DIR]

Needs, in DIR/<name>/ (DIR defaults to references/study):
  shots.json   tools/study_video.py shots (+ study for motion/ and stills/)      required
  words.json   tools/transcribe.py                                                 strongly recommended
  audio.json   tools/study_audio.py                                                optional
Writes DIR/<name>/edit.json (all numbers), EDIT.md (the numbers in words) and TIMELINE.md (one row per shot: time,
type, what is said, which graphic elements enter on which word, the sound at the cut, the still).
Times are seconds of the video. lead = visual time - word start (negative = the picture comes BEFORE the word).
"""
import sys, os, json, glob, bisect, random
import numpy as np

NEAR = 0.6          # a cut / entrance belongs to a word whose start is this close


def stats(x, r=3):
    x = [v for v in x if v is not None]
    if not x: return None
    q = np.percentile(x, [25, 50, 75])
    return {"n": len(x), "median": round(float(q[1]), r), "p25": round(float(q[0]), r), "p75": round(float(q[2]), r),
            "min": round(float(min(x)), r), "max": round(float(max(x)), r)}


def fmt(s, u=""):
    return "n/a" if not s else f"{s['median']}{u} (middle half {s['p25']}-{s['p75']}{u}, n={s['n']})"


class Words:
    def __init__(self, words):
        self.w = words; self.starts = [x["start"] for x in words]

    def nearest(self, t, within=NEAR):
        if not self.w: return None
        i = bisect.bisect_left(self.starts, t)
        best = min([j for j in (i - 1, i, i + 1) if 0 <= j < len(self.w)], key=lambda j: abs(self.starts[j] - t))
        return best if abs(self.starts[best] - t) <= within else None

    def between(self, a, b):
        return [x for x in self.w if a <= x["start"] < b]

    def in_pause(self, t, gap=0.15):
        """True when t falls in a silence of at least `gap` s between two words (or before the first / after the last)."""
        i = bisect.bisect_right(self.starts, t)
        prev_end = self.w[i - 1]["end"] if i > 0 else -1e9
        nxt = self.starts[i] if i < len(self.w) else 1e9
        return prev_end <= t <= nxt and nxt - prev_end >= gap


def sentence_starts(words):
    out = []
    for i, x in enumerate(words):
        if i == 0 or words[i - 1]["w"].rstrip().endswith((".", "?", "!")) or x["start"] - words[i - 1]["end"] > 0.6:
            out.append(x["start"])
    return out


def study(path, out):
    name = os.path.splitext(os.path.basename(path))[0]; od = os.path.join(out, name)
    sj = os.path.join(od, "shots.json")
    if not os.path.exists(sj): raise SystemExit(f"missing {sj}: run tools/study_video.py shots first")
    rec = json.load(open(sj)); fps = rec["fps"]; shots = rec["shots"]; dur = rec["frames"] / fps
    wj, aj = os.path.join(od, "words.json"), os.path.join(od, "audio.json")
    W = Words(json.load(open(wj))["words"] if os.path.exists(wj) else [])
    A = json.load(open(aj)) if os.path.exists(aj) else None
    ss = sentence_starts(W.w)
    notes = []
    if not W.w: notes.append("no words.json: sync, speech and pattern numbers are missing (run tools/transcribe.py)")
    if not A: notes.append("no audio.json: sound numbers are missing (run tools/study_audio.py)")

    # graphic element entrances from the motion study, in video seconds
    ents = []
    for mf in sorted(glob.glob(os.path.join(od, "motion", "*.motion.json"))):
        if "_aroll_zoom" in mf: continue
        m = json.load(open(mf)); base = m["start"]
        for sh in m["shots"]:
            for e in sh["elements"]:
                if e["kind"] != "enters" or "note" in e or e["frames"] < 3: continue
                ents.append({"t": round((base + e["start"]) / fps, 3), "frames": e["frames"], "box": e.get("box"),
                             "how": ("slide from " + e["slide_from"]["side"]) if "slide_from" in e else e.get("in_place", "?"),
                             "stagger_f": e.get("stagger_frames"), "group": (os.path.basename(mf), e.get("stagger_group")) if e.get("stagger_group") is not None else None,
                             "src": os.path.basename(mf)})
    ents.sort(key=lambda e: e["t"])

    # per shot: spoken text, cut-in word + lead, pause or mid-sentence
    rows = []
    for s in shots:
        t0, t1 = s["start"] / fps, (s["end"] + 1) / fps
        r = {"id": s["id"], "type": s["type"], "start": round(t0, 3), "end": round(t1, 3), "seconds": round(t1 - t0, 2),
             "still": s.get("still"), "check": s.get("check")}
        if W.w:
            sp = W.between(t0, t1); r["said"] = " ".join(x["w"] for x in sp)
            j = W.nearest(t0)
            if j is not None and s["start"] > 0:
                r["cut_in_word"] = W.w[j]["w"]; r["cut_in_lead"] = round(t0 - W.w[j]["start"], 3)
            r["cut_in_pause"] = W.in_pause(t0) if s["start"] > 0 else None
            r["cut_on_sentence"] = bool(ss and min(abs(t0 - x) for x in ss) <= 0.35) if s["start"] > 0 else None
        r["entrances"] = []
        for e in ents:
            if t0 <= e["t"] < t1:
                x = dict(e); j = W.nearest(e["t"]) if W.w else None
                if j is not None: x["word"] = W.w[j]["w"]; x["lead"] = round(e["t"] - W.w[j]["start"], 3)
                r["entrances"].append(x)
        rows.append(r)

    # ---------------------------------------------------------------- pacing
    types = sorted({r["type"] for r in rows})
    vis = [r for r in rows if r["type"] not in ("aroll", "skip")]
    # A-roll runs = time between cutaways (consecutive A-roll shots, jump cuts included, count as one run)
    runs, cur = [], None
    for r in rows:
        if r["type"] == "aroll": cur = (cur or 0) + r["seconds"]
        else:
            if cur: runs.append(cur)
            cur = None
    if cur: runs.append(cur)
    vis_starts = [r["start"] for k, r in enumerate(rows) if r["type"] not in ("aroll", "skip") and (k == 0 or rows[k - 1]["type"] in ("aroll", "skip"))]
    per_min = [0] * (int(dur // 60) + 1)
    for r in rows[1:]: per_min[int(r["start"] // 60)] += 1
    pacing = {
        "duration_s": round(dur, 2), "shots": len(rows), "cuts_per_minute": round((len(rows) - 1) / (dur / 60), 2),
        "cuts_per_minute_by_minute": per_min,
        "share_of_runtime": {t: round(sum(r["seconds"] for r in rows if r["type"] == t) / dur, 3) for t in types},
        "shot_seconds_by_type": {t: stats([r["seconds"] for r in rows if r["type"] == t], 2) for t in types},
        "cutaways_per_minute": round(len(vis_starts) / (dur / 60), 2),
        "aroll_run_seconds": stats(runs, 2),
        "longest_aroll_run_s": round(max(runs), 2) if runs else None,
        "first_cutaway_s": round(vis_starts[0], 2) if vis_starts else None,
        "intro_first_30s": {"shots": sum(1 for r in rows if r["start"] < 30), "cutaways": sum(1 for x in vis_starts if x < 30)},
        "outro_last_60s": {"shots": sum(1 for r in rows if r["start"] >= dur - 60), "cutaways": sum(1 for x in vis_starts if x >= dur - 60)},
    }

    # ---------------------------------------------------------------- speech + sync
    sync, speech = {}, {}
    if W.w:
        talk = sum(x["end"] - x["start"] for x in W.w)
        gaps = [W.w[i + 1]["start"] - W.w[i]["end"] for i in range(len(W.w) - 1)]
        speech = {"words": len(W.w), "words_per_second_spoken": round(len(W.w) / max(talk, 1e-9), 2),
                  "words_per_minute_of_video": round(len(W.w) / (dur / 60), 1),
                  "pauses_over_0.3s": sum(1 for g in gaps if g > 0.3), "pauses_over_0.7s": sum(1 for g in gaps if g > 0.7),
                  "pause_seconds": stats([g for g in gaps if g > 0.3], 2)}
        # chance: the same measures at random moments while he talks (words are dense: at 3-4 words per second almost
        # any moment is near SOME word start, so only a share well above chance is a habit)
        rnd = random.Random(7); t_lo, t_hi = W.w[0]["start"], W.w[-1]["end"]
        R = [rnd.uniform(t_lo, t_hi) for _ in range(3000)]
        def near_w(t, win):
            j = W.nearest(t, win); return j is not None
        chance = {"within_0.1s_of_a_word_start": round(sum(near_w(t, 0.1) for t in R) / len(R), 2),
                  "in_a_pause": round(sum(W.in_pause(t) for t in R) / len(R), 2),
                  "on_a_sentence_start": round(sum(1 for t in R if min(abs(t - x) for x in ss) <= 0.35) / len(R), 2) if ss else None}
        sync["chance_at_a_random_moment"] = chance
        def cutstats(sel):
            c = [r for r in sel if r.get("cut_in_lead") is not None]
            if not c: return None
            L = [r["cut_in_lead"] for r in c]
            return {"lead_s": stats(L), "within_0.1s_of_a_word_start": round(sum(1 for r in sel if near_w(r["start"], 0.1)) / len(sel), 2),
                    "in_a_pause": round(sum(1 for r in sel if r.get("cut_in_pause")) / len(sel), 2),
                    "on_a_sentence_start": round(sum(1 for r in sel if r.get("cut_on_sentence")) / len(sel), 2)}
        for t in types:
            sel = [r for k, r in enumerate(rows) if k > 0 and r["type"] == t]
            if sel: sync[f"cut_into_{t}"] = cutstats(sel)
        jump = [r for k, r in enumerate(rows) if k > 0 and r["type"] == "aroll" and rows[k - 1]["type"] == "aroll"]
        if jump: sync["aroll_jump_cuts"] = cutstats(jump)
        E = [e for r in rows for e in r["entrances"] if "lead" in e]
        if E:
            L = [e["lead"] for e in E]
            sync["graphic_entrances_vs_word"] = {"lead_s": stats(L), "within_0.1s_of_a_word_start": round(sum(1 for e in E if near_w(e["t"], 0.1)) / len(E), 2),
                                                 "entrances_with_a_word_near": f"{len(E)} of {sum(len(r['entrances']) for r in rows)}"}
        # text reveal speed vs speech: staggered groups (words / items appearing N frames apart)
        rates = []
        for r in rows:
            for g in {e["group"] for e in r["entrances"] if e["group"]}:
                es = [e for e in r["entrances"] if e["group"] == g]
                if len(es) < 3 or not es[0]["stagger_f"]: continue
                reveal = fps / es[0]["stagger_f"]
                said = W.between(es[0]["t"] - 1, es[-1]["t"] + 1)
                talk_rate = len(said) / max(said[-1]["end"] - said[0]["start"], 0.5) if said else None
                rates.append({"t": es[0]["t"], "items": len(es), "items_per_s": round(reveal, 2),
                              "speech_words_per_s": round(talk_rate, 2) if talk_rate else None})
        if rates:
            sync["staggered_reveals"] = {"items_per_s": stats([x["items_per_s"] for x in rates], 2),
                                         "speech_words_per_s_then": stats([x["speech_words_per_s"] for x in rates], 2),
                                         "examples": rates[:12]}

    # ---------------------------------------------------------------- sound
    sound = {}
    if A:
        on = np.array([o[0] for o in A.get("onsets", [])]); st = np.array([o[1] for o in A.get("onsets", [])])
        def hit(times, win=0.1, strength=2.0):
            if len(on) == 0 or not len(times): return None
            k = 0
            for t in times:
                m = np.abs(on - t) <= win
                k += bool(m.any() and st[m].max() >= strength)
            return round(k / len(times), 2)
        rnd = random.Random(1); base = hit([rnd.uniform(0, dur) for _ in range(2000)])
        wbase = hit(rnd.sample([x["start"] for x in W.w], min(2000, len(W.w)))) if W.w else None
        sound = {"speech_db": A.get("speech_db"), "bed": A.get("bed"), "chance_of_a_sound_at_a_random_moment": base,
                 "chance_of_a_sound_at_a_random_word_start": wbase, "sound_at": {}}
        for t in types:
            ts = [r["start"] for k, r in enumerate(rows) if k > 0 and r["type"] == t]
            if ts: sound["sound_at"][f"cut_into_{t}"] = hit(ts)
        if ents: sound["sound_at"]["graphic_entrance"] = hit([e["t"] for e in ents])
        sound["read_it"] = ("cuts and entrances sit on word starts, and a word start is itself a sound: compare with the "
                            "random WORD START chance. Well above it = the editor adds a sound there; close to it = no habit")
        lv = A.get("level_10hz")
        if lv and W.w:
            lv = np.array(lv, float); speak = np.zeros(len(lv), bool)
            for x in W.w: speak[int(x["start"] * 10):int(x["end"] * 10) + 1] = True
            bed = {}
            for t in types:
                m = np.zeros(len(lv), bool)
                for r in rows:
                    if r["type"] == t: m[int(r["start"] * 10):int(r["end"] * 10)] = True
                g = m & ~speak
                if g.sum() > 20: bed[t] = round(float(np.median(lv[g])), 1)
            sound["bed_db_between_words_by_type"] = bed
        loud = [e for e in A.get("events", []) if not e["in_speech"] or e["strength"] > 8]
        sound["clear_sound_events"] = len(loud)

    res = {"video": rec["video"], "name": name, "fps": fps, "notes": notes, "pacing": pacing, "speech": speech,
           "sync": sync, "sound": sound, "shots": rows}
    json.dump(res, open(os.path.join(od, "edit.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    write_md(res, od)
    print(open(os.path.join(od, "EDIT.md")).read().split("\n## Timeline")[0][:4000])
    print("EDIT_JSON", os.path.join(od, "edit.json")); print("TIMELINE", os.path.join(od, "TIMELINE.md"))


def write_md(r, od):
    p, s, sy, so = r["pacing"], r["speech"], r["sync"], r["sound"]
    L = [f"# Edit study: {r['name']}", ""] + [f"> {n}" for n in r["notes"]] + [
        "## Pacing", "",
        f"- {round(p['duration_s'] / 60, 1)} min, {p['shots']} shots, {p['cuts_per_minute']} cuts per minute "
        f"(per minute: {p['cuts_per_minute_by_minute']}).",
        f"- Cutaways (anything that is not A-roll) start {p['cutaways_per_minute']} times per minute; the first at {p['first_cutaway_s']} s.",
        f"- A-roll stays on screen {fmt(p['aroll_run_seconds'], ' s')} between cutaways; longest {p['longest_aroll_run_s']} s.",
        f"- Intro (first 30 s): {p['intro_first_30s']['shots']} shots, {p['intro_first_30s']['cutaways']} cutaways. "
        f"Outro (last 60 s): {p['outro_last_60s']['shots']} shots, {p['outro_last_60s']['cutaways']} cutaways.", "",
        "| type | share of runtime | shot length |", "|---|---|---|"]
    for t, v in p["share_of_runtime"].items():
        L.append(f"| {t} | {round(100 * v)} % | {fmt(p['shot_seconds_by_type'][t], ' s')} |")
    if s:
        L += ["", "## Speech", "", f"- {s['words_per_second_spoken']} words per second while talking, {s['words_per_minute_of_video']} per minute "
              f"of video; {s['pauses_over_0.3s']} pauses over 0.3 s, {s['pauses_over_0.7s']} over 0.7 s ({fmt(s['pause_seconds'], ' s')})."]
    if sy:
        ch = sy.get("chance_at_a_random_moment", {})
        L += ["", "## Sync (lead = picture time minus word start; negative = picture first)", "",
              f"Chance at a random moment while talking: "
              f"{round(100 * ch.get('in_a_pause', 0))} % in a pause, {round(100 * (ch.get('on_a_sentence_start') or 0))} % on a sentence start. "
              "Only shares well above these are habits. Words are dense (3-4 per second), so "
              "'near a word' means little: read the LEAD (its median and how tight the middle half is) and the sentence-start share.", ""]
        for k, v in sy.items():
            if k.startswith("cut_into") or k == "aroll_jump_cuts":
                if v: L.append(f"- {k.replace('_', ' ')}: lead {fmt(v['lead_s'], ' s')}; "
                               f"{round(100 * v['in_a_pause'])} % in a pause; {round(100 * v['on_a_sentence_start'])} % on a sentence start.")
        if "graphic_entrances_vs_word" in sy:
            v = sy["graphic_entrances_vs_word"]
            L.append(f"- Graphic elements enter: lead {fmt(v['lead_s'], ' s')} to the nearest word start "
                     f"({v['entrances_with_a_word_near']} entrances had a word within {NEAR} s). A tight middle half around 0 = elements land on words.")
        if "staggered_reveals" in sy:
            v = sy["staggered_reveals"]
            L.append(f"- Staggered reveals (word by word / item by item): {fmt(v['items_per_s'], ' per s')} while the speaker says "
                     f"{fmt(v['speech_words_per_s_then'], ' words per s')}.")
    if so:
        L += ["", "## Sound", "", f"- Speech {so['speech_db']} dBFS; bed between words {so['bed']['median_db']} dBFS, "
              f"{so['bed']['below_speech_db']} dB under speech, {'music likely' if so['bed']['music_likely'] else 'room tone or quiet'}.",
              f"- A sound starts within 0.1 s of: " + ", ".join(f"{k.replace('_', ' ')} {round(100 * v)} %" for k, v in so["sound_at"].items() if v is not None)
              + f" (chance: random moment {round(100 * so['chance_of_a_sound_at_a_random_moment'])} %, random word start "
              f"{round(100 * (so['chance_of_a_sound_at_a_random_word_start'] or 0))} %; only shares well above the word-start chance are a sound habit).",
              f"- Bed level between words by shot type: {so.get('bed_db_between_words_by_type')}.",
              f"- {so['clear_sound_events']} clear sound events (between words, or far stronger than the speech): see audio.json."]
    L += ["", "## Timeline", "", "One row per shot. Entrances: +seconds into the shot, how, (word it lands on, lead).", "",
          "| # | time | s | type | said | cut-in (lead) | entrances | still |", "|---|---|---|---|---|---|---|---|"]
    for x in r["shots"]:
        said = (x.get("said") or "")
        cin = f"{x['cut_in_word']} ({x['cut_in_lead']:+.2f})" if x.get("cut_in_word") else ""
        en = "; ".join(f"+{e['t'] - x['start']:.1f} {e['how']}" + (f" ({e['word']} {e['lead']:+.2f})" if "word" in e else "") for e in x["entrances"][:6])
        if len(x["entrances"]) > 6: en += f"; +{len(x['entrances']) - 6} more"
        m, sec = divmod(x["start"], 60)
        L.append(f"| {x['id']} | {int(m):02d}:{sec:05.2f} | {x['seconds']} | {x['type']}{' CHECK' if x.get('check') else ''} | {said.replace('|', '/')} | {cin} | {en} | {x.get('still') or ''} |")
    md = "\n".join(L) + "\n"
    open(os.path.join(od, "EDIT.md"), "w").write(md)
    open(os.path.join(od, "TIMELINE.md"), "w").write("# Timeline: " + r["name"] + "\n\n" + md.split("## Timeline\n\n", 1)[1])


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    out = None; vids = []; i = 0
    while i < len(a):
        if a[i] == "--out": out = a[i + 1]; i += 2
        else: vids.append(a[i]); i += 1
    for v in vids:
        study(v, out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(v))), "study"))


if __name__ == "__main__":
    main()
