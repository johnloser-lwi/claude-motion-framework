"""Full timeline review for the local Motion Kit server. No extra dependencies."""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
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


def brand(style, overrides):
    """Use the kit's root tokens and local typefaces without loading its scene CSS."""
    sheet = style / "style.css"
    css = re.sub(r"/\*.*?\*/", "", sheet.read_text() if sheet.exists() else "", flags=re.S)
    root = "\n".join(re.findall(r":root\s*\{([^{}]*)\}", css))
    props = dict(re.findall(r"--([\w-]+)\s*:\s*([^;}]+)", root))
    def color(key):
        val = props.get(key, "").strip()
        for _ in range(8):
            alias = re.fullmatch(r"var\(--([\w-]+)\)", val)
            if not alias:
                break
            val = props.get(alias[1], "").strip()
        return val if re.fullmatch(r"#[0-9a-fA-F]{6}", val) else None
    palette = {}
    for dest, keys in {"paper": ("paper", "ground"), "ink": ("ink", "text"),
                       "accent": ("accent", "primary"), "secondary": ("primary", "accent")}.items():
        val = overrides.get(dest) or next((color(k) for k in keys if color(k)), None)
        if val:
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", val):
                raise ValueError(f"Use a six-digit hex color for {dest}")
            palette[dest] = val
    fonts = {}
    if "fonts" in overrides:
        fonts = overrides["fonts"]
    else:
        family = None
        for face in re.findall(r"@font-face\s*\{([^{}]*)\}", css):
            if re.search(r"font-style:\s*italic", face):
                continue
            src = re.search(r"""url\(\s*['"]?(?:\./)?fonts/([^)'"]+)""", face)
            fam = re.search(r"font-family:\s*([^;]+)", face)
            weight = re.search(r"font-weight:\s*([1-9]00)", face)
            if src and fam and (style / "fonts" / src[1]).is_file():
                family = family or fam[1]
                if fam[1] == family:
                    fonts.setdefault(weight[1] if weight else "400", src[1])
    files = {}
    folder = (style / "fonts").resolve()
    for weight, name in fonts.items():
        p = (folder / name).resolve()
        if (not re.fullmatch(r"[1-9]00", weight) or folder not in p.parents or
                p.suffix.lower() not in (".woff2", ".woff", ".ttf", ".otf") or not p.is_file()):
            raise ValueError(f"Invalid local review font for weight {weight}")
        files[weight] = p
    return palette, files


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
    colors, fonts = brand(style, data.get("brand", {}))
    groups = data.get("groups", {})
    if not isinstance(groups, dict) or not all(isinstance(s, str) for s in groups.values()):
        raise ValueError("groups must map marker colors to display names")
    manifest = dict(id=f"{ri}:{path.relative_to(roots[ri])}", client=str(data.get("client", "")),
                    title=str(data.get("title") or path.stem), fps=str(fps), frames=info["frames"],
                    timebase=base, colors=colors, fonts=list(fonts), groups=groups,
                    markers=normalize(data["markers"], info["frames"]))
    return manifest, fonts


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
    config = {k: old[k] for k in ("brand", "groups") if k in old}
    config.update(video=path.name, title=a.title or path.stem, client=a.client, fps=a.fps,
                  frames=a.frames, startTimecode=a.start_timecode, markers=normalize(rows, a.frames))
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    try:
        load(tmp, [target.parent], review_server.FRAMEWORK / "style", review_server.probe)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"{target} • {len(config['markers'])} markers at {a.fps} fps")


if __name__ == "__main__":
    main()
