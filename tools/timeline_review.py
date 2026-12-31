"""Full timeline review for the local Motion Kit server. No extra dependencies."""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import tempfile
from fractions import Fraction
from pathlib import Path

CONFIG = "timeline.json"


def rate_of(info):
    fps = Fraction(info["fps_exact"])
    if fps <= 0 or fps > 240:
        raise ValueError("Invalid video frame rate")
    return fps


def timebase(tc, fps):
    """Return nominal fps, skipped frame numbers per minute and the edit origin."""
    n = round(fps)
    match = re.fullmatch(r"(\d\d):([0-5]\d):([0-5]\d)([:;])(\d{2,3})", tc)
    if not match or int(match[1]) > 23 or int(match[5]) >= n:
        raise ValueError(f"Invalid start timecode {tc!r}")
    h, m, s, f = (int(match[i]) for i in (1, 2, 3, 5))
    drop = 0
    if match[4] == ";":
        if fps not in (Fraction(30000, 1001), Fraction(60000, 1001)):
            raise ValueError("Drop-frame requires 30000/1001 or 60000/1001")
        drop = n // 15
        if m % 10 and s == 0 and f < drop:
            raise ValueError("Timecode names a skipped drop frame")
    minutes = 60*h + m
    return n, drop, (60*minutes+s)*n + f - drop*(minutes-minutes//10)


def timecode(frame, base):
    n, d, origin = base
    v = frame + origin
    if d:
        ten = 600*n - 9*d
        blocks, rest = divmod(v, ten)
        v += d * (9*blocks + max(0, rest-d)//(60*n-d))
    sec, f = divmod(v, n)
    return f"{sec//3600%24:02}:{sec//60%60:02}:{sec%60:02}{';' if d else ':'}{f:02}"


def integer(value):
    if isinstance(value, bool) or not re.fullmatch(r"\d+(?:\.0+)?", str(value)):
        raise ValueError(f"Expected a nonnegative integral frame, got {value!r}")
    return int(str(value).split(".")[0])


def normalize(rows, frame_count):
    """Accept a Resolve GetMarkers dump or an array of relative region markers."""
    if isinstance(rows, dict):
        rows = [dict(marker, frame=k) for k, marker in rows.items()]
    if not isinstance(rows, list):
        raise ValueError("Expected a marker array or a Resolve marker map")
    out = []
    for i, row in enumerate(rows, 1):
        start = integer(row.get("frame", row.get("start")))
        duration = integer(row.get("duration", 1))
        if duration < 1 or start + duration > frame_count:
            raise ValueError(f"Marker {i} falls outside this cut or has zero duration")
        out.append(dict(frame=start, duration=duration, name=str(row.get("name") or f"Marker {i}"),
                        color=str(row.get("color") or "Blue").strip().title() or "Blue",
                        note=str(row.get("note") or "")))
    return sorted(out, key=lambda item: item["frame"])


def video_deleted(config, roots):
    """Old renders may be deleted at any time (docs/FILES.md). Their leftover manifest must not block the project."""
    video = json.loads(config.read_text(encoding="utf-8-sig")).get("video")
    path = (config.parent / str(video)).resolve()
    return bool(video) and not path.exists() and any(root in path.parents for root in roots)


def load(config, roots, style, probe):
    data = json.loads(config.read_text(encoding="utf-8-sig"))
    path = (config.parent / data["video"]).resolve()
    ri = next((i for i, root in enumerate(roots) if root in path.parents), None)
    if ri is None or not path.is_file() or path.suffix.lower() not in {".mp4", ".m4v"}:
        raise ValueError("Review video must be an MP4 inside a served review folder")
    info = probe(path)
    if not info.get("playable") or not info.get("frames") or info.get("codec") != "h264":
        raise ValueError("Use a browser-ready H.264 MP4 with a known frame count. Check ffprobe.")
    fps = rate_of(info)
    if "fps" in data and abs(float(Fraction(str(data["fps"])) - fps)) > .001:
        raise ValueError("Marker frame rate differs from the review video")
    if "frames" in data and integer(data["frames"]) != info["frames"]:
        raise ValueError("Cut length differs from the marker export")
    base = timebase(data.get("startTimecode", "00:00:00:00"), fps)
    groups = data.get("groups", {})
    if not isinstance(groups, dict) or not all(isinstance(s, str) for s in groups.values()):
        raise ValueError("groups must map marker colors to display names")
    manifest = dict(id=f"{ri}:{path.relative_to(roots[ri])}", client=str(data.get("client", "")),
                    title=str(data.get("title") or path.stem), fps=str(fps), frames=info["frames"],
                    timebase=base, groups=groups,
                    markers=normalize(data["markers"], info["frames"]))
    return manifest, {}


def script_for(movie, info):
    """Use only word timings for this exact published version. All ends are exclusive."""
    paths = [movie.with_suffix(".words.json"), movie.with_suffix("") / "words.json"]
    path = next((p for p in paths if p.is_file()), None)
    if not path:
        return {"words": []}
    if path.resolve() != path:
        raise ValueError("Use a local transcript beside the render")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    fps = float(rate_of(info))
    frames = info["frames"]
    if data.get("video") and Path(data["video"]).name != movie.name:
        raise ValueError("Transcript belongs to another render")
    if "duration" in data and abs(float(data["duration"])-frames/fps) > max(.15,2/fps):
        raise ValueError("Transcript length differs from this version")
    words = []
    for i, row in enumerate(data["words"], 1):
        text = row.get("w", row.get("word", ""))
        start, end = float(row["start"]), float(row["end"])
        if (not isinstance(text, str) or not text.strip() or not 0 <= start <= end <= frames/fps+.15
                or start >= frames/fps or (words and start < words[-1]["start"])):
            raise ValueError(f"Check word {i} and its time range")
        words.append(dict(w=text.strip(), start=start, end=min(end, frames/fps),
                          paragraph=bool(row.get("paragraph"))))
    return dict(words=words)


def context(manifest, frame):
    if type(frame) is not int or not 0 <= frame < manifest["frames"]:
        raise ValueError("Invalid timeline frame")
    cue = next((x for x in reversed(manifest["markers"])
                if x["frame"] <= frame < x["frame"] + x["duration"]), None)
    return {"tc": timecode(frame, manifest["timebase"]), "cue": cue["name"] if cue else "",
            "cueFrame": frame - cue["frame"] if cue else None}


def main():
    import review_server
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video", type=Path)
    ap.add_argument("markers", type=Path, help="Resolve JSON, marker list JSON, or frame CSV")
    ap.add_argument("--title")
    ap.add_argument("--client", default="")
    ap.add_argument("--start-timecode", required=True)
    ap.add_argument("--fps", required=True)
    ap.add_argument("--frames", type=int, required=True)
    a = ap.parse_args()
    with a.markers.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f)) if a.markers.suffix.lower() == ".csv" else json.load(f)
    path = a.video.resolve()
    target = path.parent / CONFIG
    old = json.loads(target.read_text()) if target.exists() else {}
    config = {k: old[k] for k in ("groups",) if k in old}
    config.update(video=path.name, title=a.title or path.stem, client=a.client, fps=a.fps,
                  frames=a.frames, startTimecode=a.start_timecode, markers=normalize(rows, a.frames))
    # Freeze each cut beside its media, including pre-upgrade timeline.json.
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", mode="w",
                                     encoding="utf-8", delete=False) as out:
        tmp = Path(out.name)
        json.dump(config, out, ensure_ascii=False, indent=2)
        out.write("\n")
    try:
        load(tmp, [target.parent], review_server.FRAMEWORK / "style", review_server.probe)
        for item in (old, config):
            if not item:
                continue
            movie = Path(item["video"])
            if movie.name != str(movie):
                raise ValueError("Keep the cut and timeline.json together before publishing")
            archive = target.parent / (movie.stem + ".timeline.json")
            if archive.exists():
                if json.loads(archive.read_text()) != item:
                    raise ValueError(f"Preserve {archive.name}. Use a new round name.")
            else:
                with archive.open("x", encoding="utf-8") as f:
                    json.dump(item, f, ensure_ascii=False, indent=2)
                    f.write("\n")
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"{target} • {len(config['markers'])} markers at {a.fps} fps")


if __name__ == "__main__":
    main()
