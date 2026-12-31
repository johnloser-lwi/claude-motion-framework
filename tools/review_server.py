#!/usr/bin/env python3
"""Register or publish this kit on the per-user Motion Kit review server.

Run python3 tools/review_server.py --open to open this project.
Run python3 tools/review_server.py --publish after finishing a batch.
Run python3 tools/review_server.py --dashboard to browse all projects.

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
from contextvars import ContextVar, copy_context
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
import mimetypes
import os
import re
import subprocess
import threading
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

if __package__:
    from . import project_files, timeline_review
else:
    import project_files
    import timeline_review

FRAMEWORK = Path(__file__).resolve().parent.parent
UI_DIR = FRAMEWORK / "review"
# Names this Mac answers to in the browser. Names ending in .localhost always point back at
# this computer, so the friendly one needs no setup and cannot be redirected elsewhere.
LOCAL_NAME = "motionreview.localhost"
LOCAL_HOSTS = ("127.0.0.1", "localhost", LOCAL_NAME)


def local_origins(port):
    """Addresses a browser on this Mac may use. The last one has no port number: it arrives
    through the address helper (review_address.py), which listens on this Mac only."""
    return [*(f"http://{host}:{port}" for host in LOCAL_HOSTS), f"http://{LOCAL_NAME}"]
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
SKIP_DIRS = {"node_modules", ".git", ".venv", "__pycache__", ".review_cache", "_ss", project_files.WORK, ".hyperframes"}
PLAYABLE_CODECS = {"h264", "vp8", "vp9", "av1"}
VERSION_RE = re.compile(r"^(?P<base>.+?)[ _\-\.]?(?P<tag>[rv])(?P<num>\d{1,3})$", re.I)
STATUSES = ("needs_review", "changes", "approved")
FONT_EXT = {".ttf", ".otf", ".woff", ".woff2"}
MAX_ATTACH = 2 * 1024 ** 3          # one attached file, bytes
ATTACH_CSP = "sandbox; default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'"

@dataclass
class Project:
    kit: Path
    roots: list[Path]
    config: Path | None = None
    allow_cpu: bool = False
    session: dict = field(default_factory=dict)
    refresh_lock: threading.RLock = field(default_factory=threading.RLock)


_current = ContextVar("review_project")


@contextmanager
def project_scope(project):
    token = _current.set(project)
    try:
        yield project
    finally:
        _current.reset(token)


LOCK = threading.Lock()
PROBE_CACHE: dict[str, dict] = {}
JOBS: dict[str, dict] = {}  # preview jobs by cache key


# ---------------------------------------------------------------- ids and paths
def media_id(root_i: int, rel: str) -> str:
    return f"{root_i}:{rel}"


def resolve_id(mid: str, published=False) -> tuple[Path, Path, str]:
    """id -> (root, absolute file, rel). Raises ValueError if outside the roots."""
    if published and mid not in _current.get().session["media"]:
        raise ValueError("Media has not been published")
    try:
        ri, rel = mid.split(":", 1)
        if not ri.isdecimal() or str(int(ri)) != ri:
            raise ValueError("bad root")
        root = _current.get().roots[int(ri)]
    except (ValueError, IndexError):
        raise ValueError("bad id")
    # Keep the path as listed (no symlink resolving): reviews are written next to the
    # file the user sees in this folder, never into a folder a link points to.
    if os.path.isabs(rel) or ".." in Path(rel).parts or Path(rel).suffix.lower() not in VIDEO_EXT | IMAGE_EXT:
        raise ValueError("outside root")
    p = Path(os.path.normpath(root / rel))
    if root not in p.parents or root not in p.resolve().parents:
        raise ValueError("outside root")
    if not p.is_file():
        raise ValueError("no such file")
    if p.resolve() != p or any(f.is_symlink() for f in (sidecar(p), snap_dir(p), files_dir(p))):
        raise ValueError("Review files must be local to the registered folder")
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
    threading.Thread(target=copy_context().run, args=(_make_preview, p, out, job), daemon=True).start()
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
    if _current.get().allow_cpu:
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
    job["error"] = ("The GPU encoder could not make a preview. " + err.strip()) if not _current.get().allow_cpu else err.strip()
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
    dirs = {_current.get().kit / "project", _current.get().kit / "project" / "blender", root.parent, root.parent / "blender",
            root.parent / project_files.FILES / project_files.SCENES}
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
        return float(json.loads((_current.get().kit / "project" / "timeline_audio.json").read_text()).get("fps") or 0) or None
    except Exception:
        return None


def scan() -> list[dict]:
    items = []
    for ri, root in enumerate(_current.get().roots):
        if not root.exists():
            continue
        scenes = scene_index(root)
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")
                           and not d.endswith(".review")]
            for fn in filenames:
                ext = Path(fn).suffix.lower()
                if fn.startswith(".") or fn.endswith(".part.mp4") or ext not in VIDEO_EXT | IMAGE_EXT:
                    continue
                p = Path(dirpath) / fn
                if p.is_symlink():
                    continue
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


def classify_clips(clips, cut):
    """Explicit per-root assignments win. Only infer unambiguous marker matches."""
    markers = {}
    for marker in cut.get("markers", []):
        key = "".join(c for c in marker["name"].casefold() if c.isalnum())
        if key:
            markers.setdefault(key, set()).add(marker["color"])
    assignments = {}
    for i, root in enumerate(_current.get().roots):
        path = root / "clip-categories.json"
        if path.is_file():
            values = json.loads(path.read_text())
            if not isinstance(values, dict) or not all(isinstance(v, str) and v.strip() for v in values.values()):
                raise ValueError(f"Map each clip base name to a marker color in {path}")
            assignments[i] = values
    for stack in clips:
        ri = int(stack["versions"][0]["id"].split(":", 1)[0])
        base = str(Path(stack["folder"]) / stack["name"])
        color = assignments.get(ri, {}).get(base)
        choices = markers.get("".join(c for c in stack["name"].casefold() if c.isalnum()), set())
        stack["color"] = color.strip().title() if color else (
            next(iter(choices)) if len(choices) == 1 else "Uncategorized")


def mark_updates(view):
    """Keep the last media delta across page loads, no-op refreshes and restarts."""
    key = hashlib.sha256(json.dumps(view["roots"]).encode()).hexdigest()[:16]
    path = cache_dir(_current.get().roots[0]) / f"rounds-{key}.json"
    versions = view["cuts"] + [v for stack in view["clips"] for v in stack["versions"]]
    files = {v["id"]: cache_key(resolve_id(v["id"])[1]) for v in versions}
    prior = json.loads(path.read_text()) if path.exists() else None
    if prior is None or prior["files"] != files:
        changed = [mid for mid, stamp in files.items() if prior and prior["files"].get(mid) != stamp]
        tmp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        tmp.write_text(json.dumps(dict(files=files, changed=changed)))
        os.replace(tmp, path)
    else:
        changed = prior["changed"]
    updated = set(changed)
    for v in versions:
        v["updated"] = v["id"] in updated
    for stack in view["clips"]:
        stack["updated"] = any(v["updated"] for v in stack["versions"])


def still_there(mid):
    try:
        return resolve_id(mid)[1].is_file()
    except ValueError:
        return False


def refresh():
    """Build a replacement off to the side. A failed refresh keeps the live session."""
    project = _current.get()
    with project.refresh_lock:
        if not all(root.is_dir() for root in project.roots):
            raise ValueError("Review folder unavailable. Reconnect its volume and retry.")
        cfg = project.config or next((r / timeline_review.CONFIG for r in project.roots
                                   if (r / timeline_review.CONFIG).is_file()), None)
        archives = [p for root in project.roots for p in sorted(root.glob("*.timeline.json"))
                    if not p.name.startswith(".")]
        paths = ([cfg] if cfg else []) + archives
        cuts = {}
        for path in paths:
            if timeline_review.video_deleted(path, project.roots):
                continue
            cut, _ = timeline_review.load(path, project.roots, project.kit / "style", probe)
            mid = cut["id"]
            previous = project.session.get("cuts", {}).get(mid)
            if previous and any(previous[k] != cut[k] for k in ("frames", "fps", "timebase", "markers")):
                raise ValueError(f"Timing changed for {mid}. Publish a new round.")
            if mid in cuts and cuts[mid] != cut:
                raise ValueError(f"Conflicting manifests for {mid}. Use a new round.")
            cuts[mid] = cut
        missing = [mid for mid in project.session.get("cuts", {}).keys() - cuts.keys() if still_there(mid)]
        if missing:
            raise ValueError("Preserve previous cut manifests before refreshing: " + ", ".join(sorted(missing)))
        active = next(iter(cuts), None)
        clips, seen = [], {}
        for stack in scan():
            versions = []
            for item in reversed(stack["versions"]):
                mid = item["id"]
                key = os.path.splitext(mid)[0]
                if key in seen:
                    raise ValueError(f"Shared notes filename for {mid} and {seen[key]}. Use unique stems.")
                seen[key] = mid
                if mid not in cuts:
                    versions.append(dict(id=mid, name=item["name"]))
            if versions:
                clips.append(dict(name=stack["base"], folder=stack["folder"], versions=versions))

        def number(mid):
            m = VERSION_RE.match(Path(mid).stem)
            return int(m["num"]) if m else 0

        ordered = sorted(cuts, key=lambda mid: (mid == active, number(mid), mid), reverse=True)
        view = dict(roots=list(map(str, project.roots)), kit=str(project.kit), revision=uuid.uuid4().hex,
                    current=active, cuts=[dict(id=k, name=Path(k).name, title=cuts[k]["title"],
                                               client=cuts[k]["client"]) for k in ordered], clips=clips,
                    client=cuts[active]["client"] if active else "")
        cut = cuts.get(active, {})
        view["groups"] = cut.get("groups", {})
        classify_clips(clips, cut)
        view["modified"] = max((resolve_id(mid)[1].stat().st_mtime for mid in seen.values()), default=0)
        mark_updates(view)
        project.session = dict(view=view, cuts=cuts, media=frozenset(seen.values()))
        return view


def flag_path(movie):
    return movie.with_name(movie.name + ".script-sync.json")


def script_flags(movie):
    path = flag_path(movie)
    if path.exists():
        state = json.loads(path.read_text())
        if (state.get("file") != movie.name or type(state.get("revision")) is not int
                or not isinstance(state.get("flags"), list)):
            raise ValueError("Invalid Script Sync file")
        return state
    # Seed only explicitly tagged legacy selections. Never rewrite a feedback thread.
    flags = []
    prefix = "Remove suggestion: "
    for c in load_review(movie).get("comments", []):
        if (c.get("script_range") and not c.get("resolved") and c.get("frame_end") is not None
                and c.get("text", "").startswith(prefix)):
            flag = {k: c.get(k) for k in ("id", "frame", "frame_end", "script_range", "author", "created")}
            flags.append(dict(flag, text=c["text"][len(prefix):]))
    return dict(file=movie.name, revision=int(bool(flags)), flags=flags)


def edit_flags(movie, state, data):
    flags = state["flags"]
    if data.get("action") == "add":
        selection = data.get("script_range")
        start, end, text = data.get("frame"), data.get("frame_end"), data.get("text")
        if (not isinstance(selection, list) or len(selection) != 2
                or not all(type(i) is int for i in selection) or not 0 <= selection[0] <= selection[1]
                or type(start) is not int or type(end) is not int
                or not 0 <= start <= end < probe(movie).get("frames", 0)
                or not isinstance(text, str) or not text.strip()):
            raise ValueError("Invalid Script Sync range")
        flags.append(dict(id=uuid.uuid4().hex, text=text, frame=start, frame_end=end,
                          script_range=selection, created=now(), author=str(data.get("author") or "Reviewer")[:60]))
    elif data.get("action") == "remove":
        ids = data.get("ids")
        if (not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids)
                or not set(ids) <= {f["id"] for f in flags}):
            raise ValueError("Unknown Script Sync flag")
        remove = set(ids)
        state["flags"] = [f for f in flags if f["id"] not in remove]
    else:
        raise ValueError("Unknown Script Sync action")
    state["revision"] += 1
    state["updated"] = now()
    path = flag_path(movie)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    os.replace(tmp, path)
    return state


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "ReviewPage/1"

    @staticmethod
    def published(mid):
        return resolve_id(mid, published=True)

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
        if n < 0 or n > 40 * 1024 * 1024:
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
            session = _current.get().session
            view = session["view"]
            if path == "/api/review":
                return self.send_json(view if q.get("revision") != view["revision"] else
                                      {"revision": view["revision"]})
            if path == "/api/timeline":
                return self.send_json(session["cuts"].get(q.get("id", view["current"]), {}))
            if path in ("/", "/timeline", "/library", "/index.html", "/ui/index.html"):
                return self.send_file(UI_DIR / "timeline.html", "text/html; charset=utf-8")
            if path in ("/ui/draw.js", "/ui/profile.js", "/ui/timeline.js", "/ui/timeline.css", "/ui/theme.css"):
                f = (UI_DIR / path[4:]).resolve()
                if UI_DIR.resolve() not in f.parents or not f.is_file():
                    return self.fail(404, "not found")
                return self.send_file(f)
            if path == "/api/script-flags":
                _, movie, _ = self.published(q.get("id", ""))
                try:
                    state = script_flags(movie)
                except (OSError, ValueError, AttributeError):
                    return self.fail(400, "Check this version’s Script Sync file.")
                if q.get("revision") == str(state["revision"]):
                    return self.send_json({"revision": state["revision"]})
                return self.send_json(state)
            if path == "/api/script":
                _, movie, _ = self.published(q.get("id", ""))
                try:
                    return self.send_json(timeline_review.script_for(movie, probe(movie)))
                except (ValueError, TypeError, KeyError, AttributeError, OSError, ZeroDivisionError) as exc:
                    return self.fail(400, f"Check this version’s timed transcript. {exc}")
            if path == "/api/media":
                root, p, rel = self.published(q.get("id", ""))
                info = probe(p)
                rev = load_review(p)
                prev = None
                if info["kind"] == "video" and not info.get("playable"):
                    prev = start_preview(root, p)
                return self.send_json({"id": q["id"], "name": p.name, "rel": rel, "path": str(p),
                                       "info": info, "review": rev, "preview": prev})
            if path == "/api/preview":
                root, p, _ = self.published(q.get("id", ""))
                return self.send_json(start_preview(root, p))
            if path.startswith("/media/"):
                root, p, _ = self.published(path[7:])
                info = probe(p)
                if info["kind"] == "video" and not info.get("playable"):
                    pv = preview_path(root, p)
                    if not pv.exists():
                        return self.fail(409, "preview not ready")
                    return self.send_file(pv, "video/mp4")
                return self.send_file(p)
            if path.startswith("/thumb/"):
                root, p, _ = self.published(path[7:])
                t = poster(root, p)
                return self.send_file(t, "image/jpeg", cache=True) if t else self.fail(404, "no poster")
            if path.startswith("/snap/"):
                root, p, _ = self.published(q.get("id", ""))
                f = (snap_dir(p) / Path(path[6:]).name)
                return self.send_file(f, "image/png") if f.is_file() and not f.is_symlink() else self.fail(404, "no snapshot")
            if path.startswith("/att/"):
                # an attached file; sandboxed so a page or SVG someone attached can't run here
                root, p, _ = self.published(q.get("id", ""))
                f = files_dir(p) / Path(path[5:]).name
                if not f.is_file() or f.is_symlink():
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
        if path == "/api/refresh":
            if self.headers.get("Origin") and self.headers["Origin"] not in local_origins(self.server.server_port):
                return self.fail(403, "Local review only")
            try:
                return self.send_json(refresh())
            except (OSError, ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError) as exc:
                return self.fail(400, str(exc))
        if path == "/api/attach":
            return self.attach({k: v[0] for k, v in parse_qs(u.query).items()})
        try:
            data = self.body_json()
            if path == "/api/status" and isinstance(data.get("ids"), list):
                return self.batch_status(data)
            root, p, _ = self.published(data.get("id", ""))
        except (ValueError, json.JSONDecodeError) as e:
            return self.fail(400, str(e))
        with LOCK:
            if path == "/api/script-flags":
                try:
                    state = script_flags(p)
                    if data.get("revision") != state["revision"]:
                        return self.fail(409, "Script Sync changed. Check the latest flags and try again.")
                    return self.send_json(edit_flags(p, state, data))
                except (OSError, ValueError, AttributeError) as exc:
                    return self.fail(400, str(exc))
            rev = load_review(p)
            cs = rev.setdefault("comments", [])
            if path == "/api/comment":
                c = data.get("comment") or {}
                if "script_range" in c:
                    return self.fail(409, "Reload the page to use separate Script Sync flags.")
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
                cut = _current.get().session["cuts"].get(data["id"])
                if cut:
                    try:
                        c["timeline"] = timeline_review.context(cut, c["frame"])
                    except ValueError as err:
                        return self.fail(400, str(err))
                if c["frame_end"] is not None:
                    if (type(c["frame"]) is not int or type(c["frame_end"]) is not int or
                            not 0 <= c["frame"] <= c["frame_end"] < probe(p).get("frames", 0)):
                        return self.fail(400, "Invalid note range")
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
                if data.get("expected") != c:
                    return self.fail(409, "This thread changed. Refresh your notes before deleting.")
                if "replyIndex" in data:
                    index = data["replyIndex"]
                    if type(index) is not int or not 0 <= index < len(c.get("replies", [])):
                        return self.fail(400, "Invalid reply")
                    c["replies"].pop(index)
                else:
                    cs.remove(c)
                    def assets(note):
                        links = {a["file"] for a in note.get("attachments", []) if a.get("file")}
                        if note.get("snapshot"):
                            links.add(note["snapshot"])
                        return links
                    removed = assets(c)
                    for remaining in cs:
                        removed.difference_update(assets(remaining))
                    save_review(p, rev)
                    for rel in removed:
                        f = p.parent / rel
                        if f.parent in (snap_dir(p), files_dir(p)) and f.resolve() == f:
                            try:
                                f.unlink(missing_ok=True)
                            except OSError:
                                pass
                    return self.send_json({"ok": True, "review": rev})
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
            root, p, _ = self.published(q.get("id", ""))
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
        files = [self.published(i)[1] for i in data["ids"][:2000]]   # all ids valid, or nothing is written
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


if __name__ == "__main__":
    from review_hub import launch
    launch()
