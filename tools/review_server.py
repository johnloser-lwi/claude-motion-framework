#!/usr/bin/env python3
"""Review page: a local, frame.io-style place to review renders and designs.

    python3 tools/review_server.py [--root DIR ...] [--port 8765]

Then open http://localhost:8765 . Standard library only (plus ffmpeg/ffprobe for
previews). Binds to 127.0.0.1, so only this computer can reach it.

What it serves
- review/            the web page (index.html, app.js, app.css)
- /api/library       every video and picture under the roots, grouped into version
                     stacks (name_r1, name_r2 ... or _v1, _v2 ...), with comment counts and,
                     when the clip's scene is found, its place on the edit timeline ("at" in
                     the scene's plan.json / report.json; the page can sort by it)
- /api/media?id=     one item: probe info + its review (comments, status)
- /media/<id>        the file itself, or a browser-playable preview of it (Range ok)
- /thumb/<id>        a poster picture

Where reviews are kept (agents read these; tools/review_notes.py prints them)
- next to each file:  <name>.review.json      comments, drawings, status
                      <name>.review/<id>.png  the frame + drawing, as seen when commenting
                      <name>.review/files/    files the reviewer attached to a note (a logo, an
                                              icon, a font, a photo, a clip to copy): the assets
                                              they want used, or an example of what they mean
- previews/posters:   <root>/.review_cache/   (safe to delete; rebuilt on demand)

Previews: files Chrome can't play (ProRes, alpha, HEVC) get an H.264 preview made with
the GPU encoder (h264_videotoolbox), alpha flattened on dark grey, max 1920 wide. No CPU
encoder fallback unless --allow-cpu-preview is given.
"""
import argparse
import hashlib
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

if __package__:
    from . import timeline_review
else:
    import timeline_review

FRAMEWORK = Path(__file__).resolve().parent.parent
UI_DIR = FRAMEWORK / "review"
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
SKIP_DIRS = {"node_modules", ".git", ".venv", "__pycache__", ".review_cache", "_ss", ".hyperframes"}
PLAYABLE_CODECS = {"h264", "vp8", "vp9", "av1"}
VERSION_RE = re.compile(r"^(?P<base>.+?)[ _\-\.]?(?P<tag>[rv])(?P<num>\d{1,3})$", re.I)
STATUSES = ("needs_review", "changes", "approved")
FONT_EXT = {".ttf", ".otf", ".woff", ".woff2"}
MAX_ATTACH = 2 * 1024 ** 3          # one attached file, bytes
ATTACH_CSP = "sandbox; default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'"

ROOTS: list[Path] = []
ALLOW_CPU = False
TIMELINE = None
TIMELINE_FONTS = {}
LOCK = threading.Lock()
PROBE_CACHE: dict[str, dict] = {}
JOBS: dict[str, dict] = {}  # preview jobs by cache key


# ---------------------------------------------------------------- ids and paths
def media_id(root_i: int, rel: str) -> str:
    return f"{root_i}:{rel}"


def resolve_id(mid: str) -> tuple[Path, Path, str]:
    """id -> (root, absolute file, rel). Raises ValueError if outside the roots."""
    try:
        ri, rel = mid.split(":", 1)
        root = ROOTS[int(ri)]
    except (ValueError, IndexError):
        raise ValueError("bad id")
    # Keep the path as listed (no symlink resolving): reviews are written next to the
    # file the user sees in this folder, never into a folder a link points to.
    if os.path.isabs(rel) or ".." in Path(rel).parts:
        raise ValueError("outside root")
    p = Path(os.path.normpath(root / rel))
    if root not in p.parents:
        raise ValueError("outside root")
    if not p.is_file():
        raise ValueError("no such file")
    return root, p, rel


def sidecar(p: Path) -> Path:
    return p.with_name(p.stem + ".review.json")


def snap_dir(p: Path) -> Path:
    return p.with_name(p.stem + ".review")


def files_dir(p: Path) -> Path:
    return snap_dir(p) / "files"


def safe_name(name: str) -> str:
    """A plain file name for an attachment: no folders, no odd characters, sane length."""
    name = Path(str(name).replace("\\", "/")).name.strip() or "file"
    name = re.sub(r"[^\w.\- ()+,&@]", "_", name).strip(". ") or "file"
    stem, ext = os.path.splitext(name)
    return stem[:80] + ext[:12].lower()


def attach_kind(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in IMAGE_EXT | {".svg", ".avif", ".bmp", ".tif", ".tiff", ".heic"}:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in FONT_EXT:
        return "font"
    if ext in {".wav", ".mp3", ".m4a", ".aif", ".aiff", ".flac"}:
        return "audio"
    return "file"


def cache_dir(root: Path) -> Path:
    d = root / ".review_cache"
    d.mkdir(exist_ok=True)
    return d


def cache_key(p: Path) -> str:
    st = p.stat()
    return hashlib.sha1(f"{p}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]


# ---------------------------------------------------------------- probing
def probe(p: Path) -> dict:
    key = cache_key(p)
    if key in PROBE_CACHE:
        return PROBE_CACHE[key]
    info = {"kind": "image" if p.suffix.lower() in IMAGE_EXT else "video"}
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)],
            capture_output=True, text=True, timeout=30).stdout
        j = json.loads(out or "{}")
    except Exception:
        j = {}
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    if v:
        info["width"], info["height"] = int(v.get("width", 0)), int(v.get("height", 0))
        info["codec"] = v.get("codec_name", "")
        info["pix_fmt"] = v.get("pix_fmt", "")
        fr = v.get("r_frame_rate") or v.get("avg_frame_rate") or "0/1"
        n, d = (fr.split("/") + ["1"])[:2]
        info["fps"] = round(float(n) / float(d), 3) if float(d) else 0
        info["fps_exact"] = fr
        dur = float(v.get("duration") or j.get("format", {}).get("duration") or 0)
        info["duration"] = round(dur, 3)
        if info["kind"] == "video":
            nb = v.get("nb_frames")
            info["frames"] = int(nb) if nb and nb.isdigit() else int(round(dur * info["fps"]))
        info["alpha"] = any(k in info["pix_fmt"] for k in ("yuva", "rgba", "argb", "bgra", "gbrap", "ya"))
    info["audio"] = bool(a)
    if info["kind"] == "video":
        info["playable"] = (p.suffix.lower() in {".mp4", ".m4v", ".webm", ".mov"}
                            and info.get("codec") in PLAYABLE_CODECS
                            and info.get("pix_fmt", "").startswith("yuv420p"))
    PROBE_CACHE[key] = info
    return info


# ---------------------------------------------------------------- previews and posters
def preview_path(root: Path, p: Path) -> Path:
    return cache_dir(root) / f"{cache_key(p)}.mp4"


def start_preview(root: Path, p: Path) -> dict:
    out = preview_path(root, p)
    key = out.name
    if out.exists():
        return {"state": "ready"}
    with LOCK:
        job = JOBS.get(key)
        if job:
            return job
        job = JOBS[key] = {"state": "working", "progress": 0.0}
    threading.Thread(target=_make_preview, args=(p, out, job), daemon=True).start()
    return job


def _make_preview(p: Path, out: Path, job: dict):
    info = probe(p)
    w, h, fps = info.get("width", 1920), info.get("height", 1080), info.get("fps_exact", "30/1")
    sw = min(1920, w)
    sh = int(round(h * sw / w / 2)) * 2
    tmp = out.with_suffix(".part.mp4")
    if info.get("alpha"):
        vf = (f"color=c=0x1e1e1e:s={sw}x{sh}:r={fps}[bg];[0:v]scale={sw}:{sh}[fg];"
              f"[bg][fg]overlay=shortest=1:format=auto,format=yuv420p[v]")
    else:
        vf = f"[0:v]scale={sw}:{sh},format=yuv420p[v]"
    gop = max(1, int(round(info.get("fps", 30) / 2)))
    encoders = [["-c:v", "h264_videotoolbox", "-b:v", "14M", "-maxrate", "20M", "-bufsize", "28M"]]
    if ALLOW_CPU:
        encoders.append(["-c:v", "libx264", "-preset", "fast", "-crf", "18"])
    total = max(info.get("duration", 0), 0.01)
    err = ""
    for enc in encoders:
        cmd = (["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats",
                "-hwaccel", "videotoolbox", "-i", str(p), "-filter_complex", vf, "-map", "[v]"]
               + (["-map", "0:a:0", "-c:a", "aac", "-b:a", "192k"] if info.get("audio") else [])
               + enc + ["-g", str(gop), "-bf", "0", "-tag:v", "avc1", "-movflags", "+faststart", str(tmp)])
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for line in proc.stdout:
            if line.startswith("out_time_us=") and line.strip().split("=")[1].isdigit():
                job["progress"] = min(0.99, int(line.split("=")[1]) / 1e6 / total)
        proc.wait()
        if proc.returncode == 0 and tmp.exists():
            tmp.rename(out)
            job["state"] = "ready"
            job["progress"] = 1.0
            return
        err = (proc.stderr.read() or "")[-400:]
    job["state"] = "failed"
    job["error"] = ("The GPU encoder could not make a preview. " + err.strip()) if not ALLOW_CPU else err.strip()
    try:
        tmp.unlink()
    except OSError:
        pass


def poster(root: Path, p: Path) -> Path | None:
    out = cache_dir(root) / f"{cache_key(p)}.jpg"
    if out.exists():
        return out
    info = probe(p)
    t = 0.0
    if info["kind"] == "video":
        t = min(max(info.get("duration", 0) * 0.5, 0), max(info.get("duration", 0) - 0.05, 0))
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if info["kind"] == "video":
        cmd += ["-ss", f"{t:.3f}"]
    cmd += ["-i", str(p), "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(out)]
    try:
        subprocess.run(cmd, timeout=60, capture_output=True)
    except Exception:
        return None
    return out if out.exists() else None


# ---------------------------------------------------------------- reviews
def load_review(p: Path) -> dict:
    sc = sidecar(p)
    if sc.exists():
        try:
            return json.loads(sc.read_text())
        except Exception:
            pass
    return {"file": p.name, "status": "needs_review", "comments": []}


def save_review(p: Path, rev: dict):
    rev["file"] = p.name
    rev["updated"] = now()
    sc = sidecar(p)
    tmp = sc.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rev, indent=2, ensure_ascii=False))
    os.replace(tmp, sc)


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def counts(rev: dict) -> dict:
    cs = rev.get("comments", [])
    return {"open": sum(1 for c in cs if not c.get("resolved")), "resolved": sum(1 for c in cs if c.get("resolved"))}


# ---------------------------------------------------------------- library
_norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def scene_index(root: Path) -> list[tuple[str, float]]:
    """Scene folders that sit near a review root, as (normalised name, timeline frame), longest name first.
    A scene says where it sits on the edit timeline with "at" in plan.json (2D) or report.json (3D)."""
    dirs = {FRAMEWORK / "project", FRAMEWORK / "project" / "blender", root.parent, root.parent / "blender"}
    found: dict[str, float] = {}
    for d in dirs:
        try:
            subs = [x for x in d.iterdir() if x.is_dir() and not x.name.startswith((".", "_"))]
        except OSError:
            continue
        for sd in subs:
            for fn in ("plan.json", "report.json"):
                f = sd / fn
                if not f.is_file():
                    continue
                try:
                    at = json.loads(f.read_text()).get("at")
                except Exception:
                    at = None
                if isinstance(at, (int, float)) and not isinstance(at, bool):
                    found.setdefault(_norm(sd.name), float(at))
                    break
    return sorted(((k, v) for k, v in found.items() if k), key=lambda kv: -len(kv[0]))


def timeline_frame(stem: str, scenes: list[tuple[str, float]]):
    """The timeline frame of the scene a render came from, matched by name: the render's name is the scene's
    folder name (MyScene.mov <- my_scene/) or starts with it (intro_v2_720p.mp4 <- intro/). None if unknown."""
    toks = [t for t in re.split(r"[ _\-.]+", stem) if t]
    heads = {_norm("".join(toks[:i])) for i in range(1, len(toks) + 1)}     # whole words only: intro/ != introduction
    for k, at in scenes:
        if k in heads:
            return at
    return None


def timeline_fps():
    try:
        return float(json.loads((FRAMEWORK / "project" / "timeline_audio.json").read_text()).get("fps") or 0) or None
    except Exception:
        return None


def scan() -> list[dict]:
    items = []
    for ri, root in enumerate(ROOTS):
        if not root.exists():
            continue
        scenes = scene_index(root)
        for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")
                           and not d.endswith(".review")]
            for fn in filenames:
                ext = Path(fn).suffix.lower()
                if fn.startswith(".") or fn.endswith(".part.mp4") or ext not in VIDEO_EXT | IMAGE_EXT:
                    continue
                p = Path(dirpath) / fn
                rel = str(p.relative_to(root))
                st = p.stat()
                rev = load_review(p) if sidecar(p).exists() else {"status": "needs_review", "comments": []}
                stem = p.stem
                m = VERSION_RE.match(stem)
                base, ver = (m.group("base"), int(m.group("num"))) if m else (stem, 0)
                items.append({
                    "id": media_id(ri, rel), "name": fn, "rel": rel, "root": str(root),
                    "folder": str(Path(rel).parent) if str(Path(rel).parent) != "." else "",
                    "kind": "image" if ext in IMAGE_EXT else "video",
                    "size": st.st_size, "modified": st.st_mtime,
                    "status": rev.get("status", "needs_review"), "counts": counts(rev),
                    "stack": f"{ri}:{Path(rel).parent}/{base.lower()}", "base": base, "version": ver,
                    "timeline": timeline_frame(stem, scenes),
                })
    stacks: dict[str, list] = {}
    for it in items:
        stacks.setdefault(it["stack"], []).append(it)
    out = []
    for key, vs in stacks.items():
        vs.sort(key=lambda x: (x["version"], x["modified"]))
        latest = vs[-1]
        out.append({**latest, "versions": [{"id": v["id"], "name": v["name"], "version": v["version"],
                                            "status": v["status"], "counts": v["counts"]} for v in vs]})
    out.sort(key=lambda x: -x["modified"])
    return out


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "ReviewPage/1"

    def log_message(self, fmt, *args):
        if os.environ.get("REVIEW_LOG"):
            super().log_message(fmt, *args)

    # helpers
    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, code, msg):
        self.send_json({"error": msg}, code)

    def body_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 40 * 1024 * 1024:
            raise ValueError("too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def send_file(self, path: Path, ctype: str | None = None, cache=False, headers: dict | None = None):
        size = path.stat().st_size
        ctype = ctype or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2)))
                end = min(end, size - 1)
            if start > end or start >= size:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-cache")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    # routes
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        path = unquote(u.path)
        try:
            if path == "/api/timeline":
                return self.send_json(TIMELINE or {})
            if path.startswith("/timeline-font/"):
                font = TIMELINE_FONTS.get(path.split("/")[-1])
                return self.send_file(font) if font else self.fail(404, "Unknown weight")
            if path == "/timeline" or (path == "/" and TIMELINE):
                if not TIMELINE:
                    return self.fail(404, "No full cut configured")
                return self.send_file(UI_DIR / "timeline.html", "text/html; charset=utf-8")
            if path in ("/", "/library", "/index.html"):
                return self.send_file(UI_DIR / "index.html", "text/html; charset=utf-8")
            if path.startswith("/ui/"):
                f = (UI_DIR / path[4:]).resolve()
                if UI_DIR.resolve() not in f.parents or not f.is_file():
                    return self.fail(404, "not found")
                return self.send_file(f)
            if path == "/api/library":
                return self.send_json({"roots": [str(r) for r in ROOTS], "items": scan(), "fps": timeline_fps()})
            if path == "/api/media":
                root, p, rel = resolve_id(q.get("id", ""))
                info = probe(p)
                rev = load_review(p)
                prev = None
                if info["kind"] == "video" and not info.get("playable"):
                    prev = start_preview(root, p)
                return self.send_json({"id": q["id"], "name": p.name, "rel": rel, "path": str(p),
                                       "info": info, "review": rev, "preview": prev})
            if path == "/api/preview":
                root, p, _ = resolve_id(q.get("id", ""))
                return self.send_json(start_preview(root, p))
            if path.startswith("/media/"):
                root, p, _ = resolve_id(path[7:])
                info = probe(p)
                if info["kind"] == "video" and not info.get("playable"):
                    pv = preview_path(root, p)
                    if not pv.exists():
                        return self.fail(409, "preview not ready")
                    return self.send_file(pv, "video/mp4")
                return self.send_file(p)
            if path.startswith("/thumb/"):
                root, p, _ = resolve_id(path[7:])
                t = poster(root, p)
                return self.send_file(t, "image/jpeg", cache=True) if t else self.fail(404, "no poster")
            if path.startswith("/snap/"):
                root, p, _ = resolve_id(q.get("id", ""))
                f = (snap_dir(p) / Path(path[6:]).name)
                return self.send_file(f, "image/png") if f.is_file() else self.fail(404, "no snapshot")
            if path.startswith("/att/"):
                # an attached file; sandboxed so a page or SVG someone attached can't run here
                root, p, _ = resolve_id(q.get("id", ""))
                f = files_dir(p) / Path(path[5:]).name
                if not f.is_file():
                    return self.fail(404, "no such attachment")
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                if f.suffix.lower() in FONT_EXT:
                    ctype = {".ttf": "font/ttf", ".otf": "font/otf", ".woff": "font/woff", ".woff2": "font/woff2"}[f.suffix.lower()]
                hdr = {"Content-Security-Policy": ATTACH_CSP, "X-Content-Type-Options": "nosniff"}
                if q.get("dl") or attach_kind(f.name) in ("file",):
                    hdr["Content-Disposition"] = f'attachment; filename="{f.name.split("-", 1)[-1]}"'
                return self.send_file(f, ctype, cache=True, headers=hdr)
            return self.fail(404, "not found")
        except ValueError as e:
            return self.fail(404, str(e))

    def do_POST(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        if path == "/api/attach":
            return self.attach({k: v[0] for k, v in parse_qs(u.query).items()})
        try:
            data = self.body_json()
            if path == "/api/status" and isinstance(data.get("ids"), list):
                return self.batch_status(data)
            root, p, _ = resolve_id(data.get("id", ""))
        except (ValueError, json.JSONDecodeError) as e:
            return self.fail(400, str(e))
        with LOCK:
            rev = load_review(p)
            cs = rev.setdefault("comments", [])
            if path == "/api/comment":
                c = data.get("comment") or {}
                cid = uuid.uuid4().hex[:8]
                c = {
                    "id": cid,
                    "author": str(c.get("author") or "Reviewer")[:60],
                    "created": now(),
                    "text": str(c.get("text") or "").strip(),
                    "frame": c.get("frame"), "frame_end": c.get("frame_end"),
                    "time": c.get("time"),
                    "drawing": c.get("drawing") or [],
                    "attachments": self.check_attachments(p, c.get("attachments")),
                    "resolved": False, "replies": [],
                }
                if TIMELINE and data["id"] == TIMELINE["id"]:
                    try:
                        c["timeline"] = timeline_review.context(TIMELINE, c["frame"])
                    except ValueError as err:
                        return self.fail(400, str(err))
                snap = data.get("snapshot")
                if snap and snap.startswith("data:image/png;base64,"):
                    import base64
                    d = snap_dir(p)
                    d.mkdir(exist_ok=True)
                    (d / f"{cid}.png").write_bytes(base64.b64decode(snap.split(",", 1)[1]))
                    c["snapshot"] = f"{d.name}/{cid}.png"
                if not c["text"] and not c["drawing"] and not c["attachments"]:
                    return self.fail(400, "empty comment")
                cs.append(c)
                if rev.get("status") == "approved":
                    rev["status"] = "changes"
            elif path == "/api/update":
                c = next((c for c in cs if c["id"] == data.get("cid")), None)
                if not c:
                    return self.fail(404, "no such comment")
                if "resolved" in data:
                    c["resolved"] = bool(data["resolved"])
                if "text" in data:
                    c["text"] = str(data["text"]).strip()
                    c["edited"] = now()
                if data.get("reply"):
                    c.setdefault("replies", []).append({"author": str(data.get("author") or "Reviewer")[:60],
                                                        "text": str(data["reply"]).strip(), "created": now()})
            elif path == "/api/delete":
                c = next((c for c in cs if c["id"] == data.get("cid")), None)
                if not c:
                    return self.fail(404, "no such comment")
                cs.remove(c)
                gone = [c["snapshot"]] if c.get("snapshot") else []
                gone += [a["file"] for a in c.get("attachments", []) if a.get("file")]
                for rel in gone:
                    f = Path(os.path.normpath(p.parent / rel))
                    if snap_dir(p) in f.parents:
                        try:
                            f.unlink()
                        except OSError:
                            pass
            elif path == "/api/status":
                st = data.get("status")
                if st not in STATUSES:
                    return self.fail(400, "bad status")
                rev["status"] = st
                rev.setdefault("history", []).append({"status": st, "by": str(data.get("author") or "")[:60],
                                                      "at": now()})
            else:
                return self.fail(404, "not found")
            save_review(p, rev)
        return self.send_json({"ok": True, "review": rev})

    def attach(self, q):
        """POST /api/attach?id=<media>&name=<file name>, body = the file's bytes. Saves it in
        <name>.review/files/ next to the reviewed file and returns what the note should carry.
        The page uploads attachments when the note is sent, then posts the note with them."""
        try:
            root, p, _ = resolve_id(q.get("id", ""))
            n = int(self.headers.get("Content-Length") or -1)
        except ValueError as e:
            return self.fail(400, str(e))
        if n < 0:
            return self.fail(411, "length required")
        if n > MAX_ATTACH:
            return self.fail(413, "file too large (2 GB max)")
        name = safe_name(q.get("name") or "file")
        d = files_dir(p)
        d.mkdir(parents=True, exist_ok=True)
        out = d / f"{uuid.uuid4().hex[:8]}-{name}"
        tmp = out.with_name(out.name + ".part")
        left = n
        try:
            with open(tmp, "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        raise ConnectionError("upload cut short")
                    f.write(chunk)
                    left -= len(chunk)
            os.replace(tmp, out)
        except (OSError, ConnectionError) as e:
            try:
                tmp.unlink()
            except OSError:
                pass
            return self.fail(400, f"could not save the file: {e}")
        return self.send_json({"file": f"{snap_dir(p).name}/files/{out.name}", "name": name,
                               "size": n, "kind": attach_kind(name)})

    @staticmethod
    def check_attachments(p: Path, atts) -> list:
        """Keep only attachments that were uploaded for this file (inside its .review/files/)."""
        out = []
        for a in (atts or [])[:50]:
            if not isinstance(a, dict):
                continue
            f = Path(os.path.normpath(p.parent / str(a.get("file", ""))))
            if files_dir(p) not in f.parents or not f.is_file():
                continue
            out.append({"file": f"{snap_dir(p).name}/files/{f.name}", "name": safe_name(a.get("name") or f.name),
                        "size": f.stat().st_size, "kind": attach_kind(f.name)})
        return out

    def batch_status(self, data):
        """{ids: [...], status, author}: set the same status on many files (library multi-select)."""
        st = data.get("status")
        if st not in STATUSES:
            return self.fail(400, "bad status")
        files = [resolve_id(i)[1] for i in data["ids"][:2000]]   # all ids valid, or nothing is written
        by = str(data.get("author") or "")[:60]
        with LOCK:
            for p in files:
                rev = load_review(p)
                rev.setdefault("comments", [])
                if rev.get("status") == st:
                    continue
                rev["status"] = st
                rev.setdefault("history", []).append({"status": st, "by": by, "at": now()})
                save_review(p, rev)
        return self.send_json({"ok": True, "changed": len(files)})


def main():
    global ALLOW_CPU, TIMELINE, TIMELINE_FONTS
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", action="append", help="folder to review (repeatable); default project/renders "
                                                     "and project/blender/previews")
    ap.add_argument("--timeline", type=Path, help="Full-cut manifest (default timeline.json in a served root)")
    ap.add_argument("--library-only", action="store_true", help="Start with just the clip library")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--allow-cpu-preview", action="store_true",
                    help="allow a CPU encoder for previews if the GPU encoder fails")
    a = ap.parse_args()
    ALLOW_CPU = a.allow_cpu_preview
    roots = a.root or [str(FRAMEWORK / "project" / "renders"), str(FRAMEWORK / "project" / "blender" / "previews")]
    for r in roots:
        rp = Path(r).expanduser().resolve()
        if rp.exists():
            ROOTS.append(rp)
        else:
            print(f"skipping missing folder: {rp}", file=sys.stderr)
    if not ROOTS:
        sys.exit("no folders to review")
    if not a.library_only:
        cfg = a.timeline or next((r / timeline_review.CONFIG for r in ROOTS
                                  if (r / timeline_review.CONFIG).is_file()), None)
        if cfg:
            try:
                TIMELINE, TIMELINE_FONTS = timeline_review.load(
                    cfg.resolve(), ROOTS, FRAMEWORK / "style", probe)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError) as exc:
                ap.error(f"Check {cfg} ({exc}). Use --library-only to review clips separately.")
            print(f"Timeline review: {TIMELINE['title']} ({len(TIMELINE['markers'])} markers)")
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Review page: http://127.0.0.1:{srv.server_port}  ({len(ROOTS)} folder(s))", flush=True)
    for r in ROOTS:
        print(f"  {r}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
