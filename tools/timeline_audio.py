#!/usr/bin/env python3
"""timeline_audio: put the edit's own sound (voice-over + music) under a render, so timing can be judged by ear.

    python3 tools/timeline_audio.py <video> [--scene DIR | --at FRAME] [--strip]

The render scripts call this after every render (ss_render.py, blender/render_parallel.py, mg3d previews). It is ON by
default once the project has timeline audio; pass --no-audio to a render to leave it silent, or set "default": false.

Setup (once per project):
  1. Export the timeline's full mix as one WAV from the timeline's first frame (Resolve: Deliver > Audio Only,
     whole timeline) into the video's Project Files/Audio/ (docs/FILES.md), e.g. Audio/timeline.wav. Re-export after
     the edit changes.
  2. Write Project Files/timeline_audio.json (project/timeline_audio.json for a test inside the kit):
       {"file": "Audio/timeline.wav",   path relative to this json (or absolute)
        "fps": 29.97,                   timeline frame rate (the "at" frames below count in it)
        "file_starts_at": 0,            timeline frame where the WAV begins (0 = exported from the first frame)
        "default": true}                renders get the sound unless told --no-audio
  3. Each scene says where it sits on the timeline: "at": <frame> in its plan.json (frames from the timeline start,
     the same numbers as the marker it was built for). Blender scenes: Scene(..., at=<frame>) writes it to report.json.

The audio is cut to the scene's exact length (silence-padded if the WAV ends early) and muxed in without re-encoding
the picture: PCM in .mov, AAC in .mp4. Placing such a clip in the NLE: put the PICTURE only on the timeline (the
edit already has this sound), see docs/HYPERFRAMES_TECHNICAL.md section 7.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
CONFIG = "timeline_audio.json"


def settings(start):
    """Nearest timeline_audio.json at or above `start` (a scene folder or a file), or None."""
    d = os.path.abspath(start if os.path.isdir(start) else os.path.dirname(start))
    while True:
        for c in (os.path.join(d, CONFIG), os.path.join(d, "project", CONFIG)):
            if os.path.isfile(c):
                cfg = json.load(open(c))
                f = cfg.get("file", "")
                cfg["path"] = f if os.path.isabs(f) else os.path.join(os.path.dirname(c), f)
                cfg["config"] = c
                return cfg
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def scene_at(scene_dir):
    """The scene's first frame on the timeline ("at" in plan.json, else report.json), or None."""
    for n in ("plan.json", "report.json"):
        p = os.path.join(scene_dir, n)
        if os.path.isfile(p):
            try:
                v = json.load(open(p)).get("at")
            except Exception:
                v = None
            if v is not None:
                return float(v)
    return None


def _probe(video):
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                          "-of", "json", video], capture_output=True, text=True).stdout
    j = json.loads(out or "{}")
    return float(j.get("format", {}).get("duration") or 0), any(s.get("codec_type") == "audio" for s in j.get("streams", []))


def _aac():
    enc = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return "aac_at" if " aac_at " in enc else "aac"


def mux(video, wav, start_sec):
    """Replace the video's sound with wav[start_sec : start_sec + video length]. Picture is copied untouched."""
    dur, _ = _probe(video)
    if dur <= 0:
        raise RuntimeError(f"cannot read the length of {video}")
    pre, delay = (start_sec, 0.0) if start_sec >= 0 else (0.0, -start_sec)
    af = (f"adelay={int(delay * 1000)}:all=1," if delay else "") + "apad"
    mp4 = os.path.splitext(video)[1].lower() in (".mp4", ".m4v")
    ca = ["-c:a", _aac(), "-b:a", "256k"] if mp4 else ["-c:a", "pcm_s24le"]
    tmp = video + ".audio_tmp" + os.path.splitext(video)[1]
    cmd = [FFMPEG, "-v", "error", "-y", "-i", video, "-ss", f"{pre:.9f}", "-i", wav,
           "-map", "0:v", "-map", "1:a:0", "-c:v", "copy", "-af", af, "-ar", "48000", *ca,
           "-t", f"{dur:.9f}", "-map_metadata", "0"]
    if mp4:
        cmd += ["-movflags", "+faststart"]
    r = subprocess.run(cmd + [tmp], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(tmp):
        if os.path.exists(tmp):
            os.remove(tmp)
        raise RuntimeError("ffmpeg could not add the audio: " + r.stderr[-400:])
    os.replace(tmp, video)


def strip(video):
    tmp = video + ".audio_tmp" + os.path.splitext(video)[1]
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", video, "-map", "0:v", "-c", "copy", "-an", tmp], check=True)
    os.replace(tmp, video)


def apply(video, scene_dir, want=None, at=None, log=print):
    """Called by the render scripts. want: True / False / None (= the project default). Never fails a render:
    when the sound can't be added it says why and leaves the render silent. Returns a one-line status."""
    cfg = settings(scene_dir) or settings(video)
    if want is None:
        want = bool(cfg.get("default", True)) if cfg else False
    if not want:
        return "audio: off"
    if not cfg:
        msg = f"audio: none (no {CONFIG} in the project; see tools/timeline_audio.py)"
    elif not os.path.isfile(cfg["path"]):
        msg = f"audio: none (timeline audio file missing: {cfg['path']})"
    else:
        at = at if at is not None else scene_at(scene_dir)
        if at is None:
            msg = f"audio: none (no \"at\" timeline frame in {os.path.basename(scene_dir)}/plan.json)"
        else:
            fps = float(cfg.get("fps") or 30)
            start = (at - float(cfg.get("file_starts_at", 0))) / fps
            try:
                mux(video, cfg["path"], start)
                msg = f"audio: timeline from frame {int(at)} ({start:.2f} s into {os.path.basename(cfg['path'])})"
            except RuntimeError as e:
                msg = f"audio: none ({e})"
    log(msg)
    return msg


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video")
    ap.add_argument("--scene", help="scene folder (reads its \"at\"); default: the video's folder")
    ap.add_argument("--at", type=float, help="timeline frame of the video's first frame")
    ap.add_argument("--strip", action="store_true", help="remove the sound instead")
    a = ap.parse_args()
    if a.strip:
        strip(a.video); print("audio removed:", a.video); return
    msg = apply(a.video, a.scene or os.path.dirname(os.path.abspath(a.video)), want=True, at=a.at)
    sys.exit(0 if msg.startswith("audio: timeline") else 1)


if __name__ == "__main__":
    main()
