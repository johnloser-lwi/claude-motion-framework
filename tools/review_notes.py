#!/usr/bin/env python3
"""Read and answer the notes left on the review page (tools/review_server.py).

    python3 tools/review_notes.py [--project "<video folder>" | --root DIR ...] [--all] [--json]
        Every file with notes: its status, then each open note (frame or range, timecode,
        who, what) and the snapshot PNG of the frame with the reviewer's drawing on it.
        LOOK at each snapshot: the drawing is often the note. Files the reviewer attached to a
        note (a logo, icons, a character, a font, a photo, a clip) are listed with their full
        paths: open each one; they are the assets the reviewer wants used, or an example of
        what they mean (the note text says which).
    python3 tools/review_notes.py reply <file> <note-id> "text" [--done]
        Answer a note (e.g. "Fixed in r3: card lands on f 129") and, with --done, close it.
    python3 tools/review_notes.py done <file> <note-id>

Reviews live next to each file as <name>.review.json (+ <name>.review/<id>.png snapshots and
<name>.review/files/ attachments).
--project reads the Renders folder of a video (docs/FILES.md). Without it: the kit's project/renders and
project/blender/previews. Notes are disposable: write what they changed into the video's Project Files/README.md.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import project_files

FRAMEWORK = Path(__file__).resolve().parent.parent
MEDIA = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
SKIP = {"node_modules", ".git", ".venv", "__pycache__", ".review_cache", "_ss", ".hyperframes", project_files.WORK}


def find_reviews(roots):
    for root in roots:
        for dp, dns, fns in os.walk(root, followlinks=True):
            dns[:] = [d for d in dns if d not in SKIP and not d.startswith(".") and not d.endswith(".review")]
            for fn in sorted(fns):
                if fn.endswith(".review.json"):
                    yield Path(dp) / fn


def media_for(sc: Path) -> Path | None:
    stem = sc.name[: -len(".review.json")]
    for p in sc.parent.iterdir():
        if p.stem == stem and p.suffix.lower() in MEDIA:
            return p
    return None


def fps_of(p: Path) -> float:
    try:
        import subprocess
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=r_frame_rate", "-of", "csv=p=0", str(p)], capture_output=True, text=True,
                           timeout=20).stdout.strip()
        n, d = (r.split("/") + ["1"])[:2]
        return float(n) / float(d)
    except Exception:
        return 0.0


def tc(frame, fps):
    if not fps or frame is None:
        return ""
    s = int(frame // fps)
    return f"{s // 60:02d}:{s % 60:02d}:{int(round(frame - s * fps)) % max(1, round(fps)):02d}"


def where(c):
    if c.get("frame") is None:
        return "whole picture"
    if c.get("frame_end") not in (None, c["frame"]):
        return f"f {c['frame']}-{c['frame_end']}"
    return f"f {c['frame']}"


def size(n) -> str:
    n = n or 0
    return f"{n / 1e9:.1f} GB" if n > 1e9 else f"{n / 1e6:.1f} MB" if n > 1e6 else f"{max(1, round(n / 1e3))} KB"


def load(sc: Path) -> dict:
    return json.loads(sc.read_text())


def save(sc: Path, rev: dict):
    rev["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    tmp = sc.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rev, indent=2, ensure_ascii=False))
    os.replace(tmp, sc)


def sidecar_for(arg: str) -> Path:
    p = Path(arg).expanduser()
    if p.name.endswith(".review.json"):
        return p
    sc = p.with_name(p.stem + ".review.json")
    if not sc.exists():
        sys.exit(f"no review for {p}")
    return sc


def cmd_list(a):
    if a.project:
        a.root = [project_files.get(a.project).renders]
    roots = [Path(r).expanduser() for r in (a.root or [FRAMEWORK / "project" / "renders",
                                                       FRAMEWORK / "project" / "blender" / "previews"])]
    out, n_open = [], 0
    for sc in find_reviews([r for r in roots if r.exists()]):
        rev = load(sc)
        m = media_for(sc)
        cs = rev.get("comments", [])
        show = cs if a.all else [c for c in cs if not c.get("resolved")]
        if not show and rev.get("status") != "approved":
            continue
        fps = fps_of(m) if m and m.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"} else 0
        n_open += sum(1 for c in cs if not c.get("resolved"))
        out.append({"file": str(m or sc), "status": rev.get("status"), "fps": round(fps, 3), "notes": [
            {**{k: c.get(k) for k in ("id", "author", "created", "text", "frame", "frame_end", "resolved")},
             "where": where(c), "timecode": tc(c.get("frame"), fps), "timeline": c.get("timeline"),
             "snapshot": str(sc.parent / c["snapshot"]) if c.get("snapshot") else None,
             "drawing": [d.get("tool") for d in c.get("drawing", [])],
             "attachments": [{"path": str(sc.parent / x["file"]), "name": x.get("name"), "kind": x.get("kind"),
                              "size": x.get("size")} for x in c.get("attachments", []) if x.get("file")],
             "replies": c.get("replies", [])} for c in sorted(show, key=lambda c: (c.get("frame") or -1))]})
    if a.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return
    if not out:
        print("No open review notes.")
        return
    print(f"{n_open} open note(s) in {len(out)} file(s)\n")
    for f in out:
        print(f"## {f['file']}  [{f['status']}]")
        for c in f["notes"]:
            mark = "done" if c["resolved"] else "open"
            t = f" ({c['timecode']})" if c["timecode"] else ""
            if c.get("timeline"):
                item = c["timeline"]
                t = f" (edit {item['tc']}" + (f", {item['cue']} +{item['cueFrame']}f" if item['cue'] else "") + ")"
            draw = f"  drawing: {', '.join(c['drawing'])}" if c["drawing"] else ""
            empty = "(drawing only)" if c["drawing"] else "(attachments only)"
            print(f"- [{mark}] {c['id']}  {c['where']}{t}  {c['author']}: {c['text'] or empty}{draw}")
            if c["snapshot"]:
                print(f"    snapshot: {c['snapshot']}")
            for x in c["attachments"]:
                missing = "" if os.path.exists(x["path"]) else "  (MISSING)"
                print(f"    attached {x['kind']}: {x['path']}  ({size(x['size'])}){missing}")
            for r in c["replies"]:
                print(f"    > {r['author']}: {r['text']}")
        print()


def cmd_reply(a, done_only=False):
    sc = sidecar_for(a.file)
    rev = load(sc)
    c = next((c for c in rev.get("comments", []) if c["id"] == a.id), None)
    if not c:
        sys.exit(f"no note {a.id} in {sc}")
    if not done_only:
        c.setdefault("replies", []).append({"author": a.author, "text": a.text, "created": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if done_only or a.done:
        c["resolved"] = True
    save(sc, rev)
    print(f"{'closed' if c.get('resolved') else 'answered'} {a.id} ({where(c)})")


def main():
    ap = argparse.ArgumentParser(description="Review page notes")
    sub = ap.add_subparsers(dest="cmd")
    ap.add_argument("--root", action="append")
    ap.add_argument("--project", help="the video's own project folder")
    ap.add_argument("--all", action="store_true", help="include closed notes")
    ap.add_argument("--json", action="store_true")
    r = sub.add_parser("reply")
    r.add_argument("file"); r.add_argument("id"); r.add_argument("text")
    r.add_argument("--done", action="store_true")
    r.add_argument("--author", default="Claude")
    d = sub.add_parser("done")
    d.add_argument("file"); d.add_argument("id")
    a = ap.parse_args()
    if a.cmd == "reply":
        cmd_reply(a)
    elif a.cmd == "done":
        cmd_reply(a, done_only=True)
    else:
        cmd_list(a)


if __name__ == "__main__":
    main()
