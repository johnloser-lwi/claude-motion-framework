"""transcribe: word-level transcript of a finished video (what is SAID, and exactly when), for the edit study.

    python3 tools/transcribe.py <video> [--out DIR] [--model NAME]

Writes DIR/<video name>/words.json: {"duration", "language", "words": [{"w", "start", "end"}], "segments": [...]}
(times in seconds of the video itself; DIR defaults to references/study next to the video's folder).

Engine, first one found: mlx_whisper (Apple Silicon, fast), faster_whisper, openai whisper. If none is installed in
this Python, set WHISPER_PYTHON to a Python that has one (the tool re-runs itself with it), or ask the user before
installing:  .venv/bin/pip install -r tools/requirements-speech.txt
Spelling of names can be off; the TIMING is what the study needs.
"""
import sys, os, json, subprocess, tempfile, importlib.util

MODELS = {"mlx_whisper": "mlx-community/whisper-large-v3-turbo", "faster_whisper": "large-v3", "whisper": "turbo"}


def engine():
    for m in ("mlx_whisper", "faster_whisper", "whisper"):
        if importlib.util.find_spec(m): return m
    return None


def run(src, out, model=None):
    eng = engine()
    if eng is None:
        alt = os.environ.get("WHISPER_PYTHON")
        if alt and os.path.realpath(alt) != os.path.realpath(sys.executable):
            os.execv(alt, [alt, os.path.abspath(__file__)] + sys.argv[1:])
        raise SystemExit("no speech engine: install mlx-whisper (ask the user first: tools/requirements-speech.txt) "
                         "or set WHISPER_PYTHON to a Python that has mlx_whisper / faster_whisper / whisper")
    model = model or MODELS[eng]
    name = os.path.splitext(os.path.basename(src))[0]
    od = os.path.join(out, name); os.makedirs(od, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
        print(f"transcribing {name} with {eng} ({model}) ...", flush=True)
        if eng == "mlx_whisper":
            import mlx_whisper
            r = mlx_whisper.transcribe(wav, path_or_hf_repo=model, word_timestamps=True, condition_on_previous_text=False)
            segs, lang = r["segments"], r.get("language")
        elif eng == "faster_whisper":
            from faster_whisper import WhisperModel
            it, info = WhisperModel(model).transcribe(wav, word_timestamps=True, condition_on_previous_text=False)
            segs = [{"start": s.start, "end": s.end, "text": s.text, "words": [{"word": w.word, "start": w.start, "end": w.end} for w in s.words]} for s in it]
            lang = info.language
        else:
            import whisper
            r = whisper.load_model(model).transcribe(wav, word_timestamps=True, condition_on_previous_text=False)
            segs, lang = r["segments"], r.get("language")
    words, S = [], []
    for s in segs:
        ws = [{"w": w["word"].strip(), "start": round(float(w["start"]), 3), "end": round(float(w["end"]), 3)} for w in s.get("words", []) if w["word"].strip()]
        words += ws
        S.append({"start": round(float(s["start"]), 3), "end": round(float(s["end"]), 3), "text": s["text"].strip()})
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                               capture_output=True, text=True).stdout.strip() or 0)
    rec = {"video": os.path.abspath(src), "duration": round(dur, 3), "language": lang, "engine": f"{eng} {model}",
           "words": words, "segments": S}
    p = os.path.join(od, "words.json"); json.dump(rec, open(p, "w"), indent=1)
    talk = sum(w["end"] - w["start"] for w in words)
    print(f"{len(words)} words, {len(S)} sentences-ish, {len(words) / max(talk, 1e-9):.2f} words per second of speech")
    print("WORDS_JSON", p)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    o = {"out": None, "model": None}; vids = []; i = 0
    while i < len(a):
        if a[i] in ("--out", "--model"): o[a[i][2:]] = a[i + 1]; i += 2
        else: vids.append(a[i]); i += 1
    for v in vids:
        run(v, o["out"] or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(v))), "study"), o["model"])


if __name__ == "__main__":
    main()
