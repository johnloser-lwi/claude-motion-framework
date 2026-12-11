"""study_audio: MEASURE the sound of a finished video: speech level, the bed under it (music / room tone), and every
sound event that is not speech (whooshes, hits, pops, risers): the raw material for the sound-design study.

    python3 tools/study_audio.py <video> [--out DIR]

Uses DIR/<name>/words.json (tools/transcribe.py) when it exists, to tell speech from sound effects; run transcribe
first. Writes DIR/<name>/audio.json and prints a summary. Needs numpy only.

What it reports
- speech level (median dBFS while words are spoken), bed level in the gaps between words (music or room tone), how
  steady and how tonal the bed is (music_likely), and the bed per 10 s (does the music duck, stop, change?).
- events: sharp rises of sound energy (spectral flux onsets). Each: time, strength, length, brightness (centroid),
  rise time, whether it falls inside a word, and a GUESS of its kind from its shape:
    whoosh/riser  energy builds for > 120 ms before the peak, broadband
    hit/impact    sudden, low/mid centre, rings > 150 ms
    pop/click/ui  very short (< 90 ms), bright
  You cannot hear: treat kinds as guesses, the times are measured. A sound inside speech is only reported when it is
  far brighter or stronger than the speech around it.
study_edit.py then lines these events up with cuts and graphic entrances (which sounds go with which visual event).
"""
import sys, os, json, subprocess
import numpy as np

SR, HOP, NFFT = 16000, 160, 1024           # 10 ms hops


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def stft_mag(x):
    n = 1 + (len(x) - NFFT) // HOP
    if n < 1: return np.zeros((0, NFFT // 2 + 1), np.float32)
    win = np.hanning(NFFT).astype(np.float32); out = np.empty((n, NFFT // 2 + 1), np.float32)
    for k in range(0, n, 4096):                          # chunked so a 20-minute video stays small in memory
        idx = np.arange(k, min(n, k + 4096))[:, None] * HOP + np.arange(NFFT)[None, :]
        out[k:k + len(idx)] = np.abs(np.fft.rfft(x[idx] * win, axis=1))
    return out


def db(v): return 20 * np.log10(np.maximum(v, 1e-6))


def study(path, out):
    name = os.path.splitext(os.path.basename(path))[0]; od = os.path.join(out, name); os.makedirs(od, exist_ok=True)
    x = load(path); dur = len(x) / SR
    M = stft_mag(x); n = len(M); t = (np.arange(n) * HOP + NFFT / 2) / SR
    freqs = np.fft.rfftfreq(NFFT, 1 / SR)
    xs = np.pad(x, (NFFT // 2 - HOP // 2, HOP))[:n * HOP]           # 10 ms blocks centred like the STFT frames
    rms = np.sqrt(np.mean(xs.reshape(n, HOP) ** 2, axis=1)) if n else np.zeros(0)
    level = db(rms)
    pw = M ** 2 + 1e-12
    cent = (pw * freqs).sum(1) / pw.sum(1)
    flat = np.exp(np.mean(np.log(pw[:, 2:]), 1)) / np.mean(pw[:, 2:], 1)     # spectral flatness: 1 noise, ~0 tones
    L = np.log1p(M * 50)
    flux = np.concatenate([[0], np.maximum(L[1:] - L[:-1], 0).sum(1)])

    wj = os.path.join(od, "words.json")
    words = json.load(open(wj))["words"] if os.path.exists(wj) else []
    speech = np.zeros(n, bool)
    for w in words:
        speech[max(0, int((w["start"] - 0.05) * 100)):min(n, int((w["end"] + 0.05) * 100))] = True
    gap = ~speech
    if words:                                              # gaps = at least 250 ms without words
        g = np.zeros(n, bool); prev = 0.0
        for w in words + [{"start": dur, "end": dur}]:
            if w["start"] - prev > 0.25: g[int((prev + 0.08) * 100):int((w["start"] - 0.08) * 100)] = True
            prev = max(prev, w["end"])
        gap = g[:n]
    sp_db = float(np.median(level[speech])) if speech.any() else None
    gap_db = float(np.median(level[gap])) if gap.any() else None
    # bed character in the gaps: steady energy + tonal (low flatness) = music; noisy and low = room tone
    bed = {"median_db": round(gap_db, 1) if gap_db is not None else None,
           "below_speech_db": round(sp_db - gap_db, 1) if (sp_db is not None and gap_db is not None) else None,
           "flatness": round(float(np.median(flat[gap])), 3) if gap.any() else None,
           "steady_db_spread": round(float(np.percentile(level[gap], 75) - np.percentile(level[gap], 25)), 1) if gap.any() else None}
    bed["music_likely"] = bool(bed["median_db"] is not None and bed["median_db"] > -50 and bed["flatness"] < 0.15)
    per10 = []
    for s0 in np.arange(0, dur, 10.0):
        m = gap & (t >= s0) & (t < s0 + 10)
        per10.append(round(float(np.median(level[m])), 1) if m.sum() > 20 else None)

    # onsets: flux peaks over a running median, at least 80 ms apart
    k = 25
    pad = np.pad(flux, k, mode="edge")
    base = np.array([np.median(pad[i:i + 2 * k + 1]) for i in range(0, n)]) if n < 400000 else np.full(n, np.median(flux))
    mad = np.median(np.abs(flux - np.median(flux))) + 1e-6
    thr = base + 6 * mad
    pk = [i for i in range(1, n - 1) if flux[i] > thr[i] and flux[i] >= flux[i - 1] and flux[i] > flux[i + 1]]
    ev, onsets, last = [], [], -100
    sp_flux = np.median(flux[speech]) if speech.any() else np.median(flux)
    sp_cent = np.median(cent[speech]) if speech.any() else np.median(cent)
    for i in pk:
        if i - last < 8: continue
        last = i
        onsets.append([round(float(t[i]), 3), round(float(flux[i] / (np.median(flux[speech]) if speech.any() else np.median(flux) + 1e-6)), 2)])
        e0 = level[i]
        j = i
        while j < n - 1 and level[j] > e0 - 12 and j - i < 300: j += 1       # length: until 12 dB down
        sm = np.convolve(level[max(0, i - 160):i + 40], np.ones(5) / 5, mode="same")   # smoothed, 1.6 s back
        pk_ = int(np.argmax(sm[-40:])) + len(sm) - 40                                  # loudest point just after the onset
        below = np.where(sm[:pk_] < sm[pk_] - 10)[0]                                   # rise: from 10 dB under that peak
        rise = (pk_ - below[-1]) * 0.01 if len(below) else 1.6
        r = max(0, i - 160) + (below[-1] if len(below) else 0)
        length = (j - i) * 0.01
        c = float(np.median(cent[i:max(j, i + 1)]))
        in_sp = bool(speech[i])
        strong = flux[i] > 8 * sp_flux                    # bright consonants (s, t) make weaker peaks inside speech
        if in_sp and not strong: continue
        kind = ("whoosh/riser" if rise > 0.12 and np.median(flat[min(r, i):i + 1]) > 0.08 else
                "pop/click/ui" if length < 0.09 and c > 2000 else
                "hit/impact" if length > 0.15 and c < 2500 else "other")
        ev.append({"t": round(float(t[i]), 3), "strength": round(float(flux[i] / (sp_flux + 1e-6)), 2), "length_s": round(length, 2),
                   "rise_s": round(rise, 2), "centroid_hz": int(c), "level_db": round(float(e0), 1), "in_speech": in_sp, "kind_guess": kind})

    rec = {"video": os.path.abspath(path), "duration": round(dur, 3), "speech_db": round(sp_db, 1) if sp_db is not None else None,
           "peak_db": round(float(level.max()), 1) if n else None, "bed": bed, "bed_db_per_10s": per10,
           "words_used": bool(words), "events": ev,
           "onsets": onsets,
           "level_10hz": [round(float(v), 1) for v in level[::10]]}       # dBFS every 0.1 s                                    # every energy rise [t, strength x speech]: for study_edit
    p = os.path.join(od, "audio.json"); json.dump(rec, open(p, "w"), indent=1)
    out_ = [e for e in ev if not e["in_speech"]]
    kinds = {}
    for e in ev: kinds[e["kind_guess"]] = kinds.get(e["kind_guess"], 0) + 1
    print(f"{name}: speech {rec['speech_db']} dBFS, bed {bed['median_db']} dBFS ({bed['below_speech_db']} dB under speech, "
          f"{'music likely' if bed['music_likely'] else 'room tone / quiet'}), {len(ev)} sound events "
          f"({len(out_)} between words): " + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())))
    if not words: print("  (no words.json: run tools/transcribe.py first, or speech counts as sound events)")
    print("AUDIO_JSON", p)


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
