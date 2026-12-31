#!/usr/bin/env python3
"""Where every file of a video goes, and how a finished video is cleaned up. The rules: docs/FILES.md.

    <video folder>/Motion Graphics/
        Project Files/                    KEEP: everything needed to make the graphics again (small)
            project.json                  marks the folder and names the video
            README.md                     log: what was built, what the notes changed
            timeline_audio.json, Audio/   the edit's sound that goes under the renders
            Style/                        the look this video uses, copied from the kit
            Scenes/<scene>/               plan, settings, code, .blend, pictures and fonts of one graphic
        Renders/                          DISPOSABLE: <scene>_r1.mov, _r2 ... and the review notes beside them
            Previews/                     quick previews and stills
            _work/                        temporary render files

    python3 tools/project_files.py new "<video folder>" [--title "..."]
    python3 tools/project_files.py scene "<video folder>" <scene_name> [--engine bloodshot|html|blender]
    python3 tools/project_files.py style "<video folder>"         copy the kit's current style into this video
    python3 tools/project_files.py status "<video folder>"        sizes, newest renders, anything that blocks a clean-up
    python3 tools/project_files.py render "<video folder>" [scene ...] [--missing]
                                                                  a new round with the saved settings; --missing makes
                                                                  deleted renders again under their old names
    python3 tools/project_files.py tidy "<video folder>" [--all] [--apply]
                                                                  keep Project Files + the newest version of each render
                                                                  (--all: remove those too). Lists only; --apply moves
                                                                  the listed files to the Trash

Every render script asks this file where to save, so nobody picks a folder or a file name by hand. A scene that is
not inside a video folder (the kit's own project/ folder) keeps the older behaviour.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
MOTION, FILES, RENDERS = "Motion Graphics", "Project Files", "Renders"
SCENES, STYLE, PREVIEWS, WORK = "Scenes", "Style", "Previews", "_work"
MARKER, RECIPE = "project.json", "render.json"
KNOWN = KIT / "project" / "videos.json"          # the videos this kit works on (local, not in git)
VIDEO = {".mov", ".mp4", ".m4v", ".webm", ".mkv"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
ASSET = VIDEO | IMAGE | {".svg", ".tif", ".tiff", ".exr", ".hdr", ".wav", ".mp3", ".m4a", ".aif", ".aiff", ".ttf", ".otf",
                         ".woff", ".woff2", ".blend", ".glb", ".gltf", ".fbx", ".obj", ".usdz", ".abc"}
ROUND = re.compile(r"^(?P<base>.+?)[ _\-.][rv](?P<num>\d{1,3})$", re.I)
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
# Review leftovers and helper files that live beside renders. All of them are disposable.
REVIEW = re.compile(r"(\.review\.json|\.script-sync\.json|\.timeline\.json|\.words\.json|\.tmp|\.part)$|"
                    r"^(timeline|words|markers|clip-categories|render_log)\.json$|^\.DS_Store$")
JUNK_DIRS = {".bloodshot", ".hyperframes", "__pycache__", "node_modules"}


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def save(p, data):
    p = Path(p)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, p)


# ---------------------------------------------------------------- the layout
class Video:
    """One video's Motion Graphics folder."""

    def __init__(self, motion):
        self.motion = Path(motion)
        self.folder = self.motion.parent
        self.files, self.renders = self.motion / FILES, self.motion / RENDERS
        self.scenes, self.style = self.files / SCENES, self.files / STYLE
        self.previews, self.work = self.renders / PREVIEWS, self.renders / WORK

    @property
    def title(self):
        return (load(self.files / MARKER) or {}).get("title") or self.folder.name

    def scene_dirs(self):
        if not self.scenes.is_dir():
            return []
        return sorted(d for d in self.scenes.iterdir() if d.is_dir() and not d.is_symlink() and not d.name.startswith((".", "_")))


def video_of(path):
    """The Video a path belongs to (the video folder itself, or anything in its Motion Graphics folder), or None."""
    p = Path(path).expanduser().resolve()
    if (p / MOTION / FILES / MARKER).is_file():
        return Video(p / MOTION)
    for d in (p, *p.parents):
        if (d / FILES / MARKER).is_file():
            return Video(d)
    return None


def scene_video(scene):
    """The Video whose Scenes folder holds this scene folder, or None for a scene kept anywhere else."""
    d = Path(scene).expanduser().resolve()
    v = video_of(d)
    return v if v and d.parent == v.scenes else None


def style_dir(scene):
    """The style a scene is built with: its video's own copy, else the kit's."""
    v = scene_video(scene)
    return v.style if v and v.style.is_dir() else KIT / "style"


def work_dir(scene, fallback):
    """A fresh temporary folder for one render, on the same disk as the result."""
    v = scene_video(scene)
    base = v.work if v else Path(fallback)
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=Path(scene).resolve().name + "_", dir=base))


def rounds(folder, base):
    """{number: file} of every round of `base` in a folder."""
    out = {}
    if Path(folder).is_dir():
        for p in Path(folder).iterdir():
            m = ROUND.match(p.stem)
            if m and m["base"].lower() == base.lower() and p.suffix.lower() in VIDEO | IMAGE:
                out[int(m["num"])] = p
    return out


def output(scene, wanted=None, suffix=".mov", preview=False):
    """The file a render of this scene goes to: <scene>_r<next>.<suffix> in Renders (or Renders/Previews).
    Round numbers are never used twice, also after older renders were deleted. `wanted` is only for making a deleted
    round again: it must be <scene>_r<number> and must not exist. None when the scene is not in a video folder."""
    v = scene_video(scene)
    if not v:
        return None
    name = Path(scene).resolve().name
    folder = v.previews if preview else v.renders
    if wanted:
        w = Path(wanted).name
        w = w[:-len(suffix)] if w.lower().endswith(suffix) else w
        if not re.fullmatch(re.escape(name) + r"_r\d{1,3}", w) or (folder / (w + suffix)).exists():
            raise ValueError(f"In a video folder the name is chosen for you ({name}_r1, _r2 ...). Leave it out.")
        num = w
    else:
        used = rounds(folder, name)
        last = 0 if preview else ((load(Path(scene) / RECIPE) or {}).get("round") or 0)
        num = f"{name}_r{max([last, *used]) + 1}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / (num + suffix)


def record(scene, out, tool, options):
    """Keep how a delivery was rendered next to the scene's settings, so it can be made again."""
    if not scene_video(scene):
        return
    git = subprocess.run(["git", "-C", str(KIT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    save(Path(scene) / RECIPE, dict(file=Path(out).name, round=int(ROUND.match(Path(out).stem)["num"]), tool=tool,
                                    options=[str(o) for o in options], rendered=time.strftime("%Y-%m-%d %H:%M"),
                                    kit=KIT.name, kit_version=git.stdout.strip() or None))


# ---------------------------------------------------------------- what a scene needs
def strings(f):
    """Every quoted text in a scene file: JSON is read properly, other code by its quotes and url()."""
    if f.suffix.lower() == ".json":
        todo = [load(f)]
        while todo:
            x = todo.pop()
            if isinstance(x, str):
                yield x
            elif isinstance(x, (dict, list)):
                todo.extend(x.values() if isinstance(x, dict) else x)
        return
    for m in re.finditer(r"""(?=("[^"\n]{3,1000}"|'[^'\n]{3,1000}'|\([^()\n]{3,1000}\)))""", f.read_text(errors="ignore")):
        yield m[1][1:-1]


def used_files(scene):
    """Every picture, clip, font, sound or model a scene's own files point to, as (where it is named, path, exists)."""
    d = Path(scene).resolve()
    out = {}
    for base, dirs, names in os.walk(d):
        dirs[:] = [x for x in dirs if not x.startswith(".") and x not in JUNK_DIRS and Path(base, x) != d / "assets" / "engine"]
        for n in names:
            f = Path(base) / n
            if f.suffix.lower() not in {".json", ".html", ".css", ".js", ".py", ".svg"} or f.stat().st_size > 5e6 \
                    or n in (RECIPE, "check.json", "report.json", "approved_camera.json"):
                continue
            for s in strings(f):
                s = s.strip() if len(s) < 1000 else ""
                if Path(s).suffix.lower() not in ASSET or re.match(r"[a-z][a-z0-9+.-]+:", s, re.I) or any(c in s for c in "{}%*<>"):
                    continue
                if os.path.isabs(s) or s.startswith("~"):
                    p = Path(s).expanduser()
                    out[str(p)] = (n, p.resolve(), p.is_file())
                else:                                     # a bare name may be looked up by the engine: only report real files
                    p = next((q for q in (f.parent / s, d / s) if q.is_file()), None)
                    if p:
                        out[str(p)] = (n, p.resolve(), True)
    return list(out.values())


def outside_files(scene):
    """Reasons why this scene could not be made again from the video folder alone. Empty = self-contained."""
    v = scene_video(scene)
    if not v:
        return []
    bad = []
    home, renders = v.folder.resolve(), v.renders.resolve()
    import timeline_audio
    sound = timeline_audio.settings(str(scene))
    sound = [("the sound setup", Path(sound["path"]).resolve(), True)] if sound and os.path.isfile(sound["path"]) else []
    for named_in, p, exists in used_files(scene) + sound:
        if not exists:
            bad.append(f"{named_in} uses {p.name}, which is missing")
        elif renders in p.parents:
            bad.append(f"{named_in} uses {p.name} from {RENDERS}, which gets deleted")
        elif home not in p.parents:
            bad.append(f"{named_in} uses {p.name} from outside the video folder")
    return bad


def keep_asset(scene, path):
    """A picture found in the kit is copied into the scene, so the scene never depends on the kit's references."""
    v, p = scene_video(scene), Path(path).resolve()
    if not v or v.folder.resolve() in p.parents:
        return str(path)
    dest = Path(scene).resolve() / "assets" / p.name
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)
    elif dest.read_bytes() != p.read_bytes():
        print(f"{dest.name}: using the copy in the scene, which differs from the one in the kit", file=sys.stderr)
    return str(dest)


# ---------------------------------------------------------------- commands
def known():
    return [Path(p) for p in load(KNOWN, []) if (Path(p) / FILES / MARKER).is_file()]


def remember(v):
    rows = [str(p) for p in known()]
    if str(v.motion) not in rows:
        save(KNOWN, rows + [str(v.motion)])


def copy_style(v):
    if v.style.is_symlink():
        raise ValueError("The Style folder is a link. Replace it with a normal folder first.")
    shutil.copytree(KIT / "style", v.style, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".DS_Store", "*.template.*", "README.md"))


def new(folder, title=None):
    folder = Path(folder).expanduser().resolve()
    if folder.name == MOTION:
        folder = folder.parent
    if not folder.is_dir():
        raise ValueError(f"This folder does not exist: {folder}")
    if folder in (Path("/"), Path.home()) or folder == KIT or KIT in folder.parents:
        raise ValueError("Choose the video's own project folder, not the motion kit.")
    v = Video(folder / MOTION)
    if any(p.is_symlink() for p in (v.motion, v.files, v.renders)):
        raise ValueError("One of the Motion Graphics folders is a link. Use normal folders.")
    made = not (v.files / MARKER).is_file()
    for d in (v.scenes, v.files / "Audio", v.previews):
        d.mkdir(parents=True, exist_ok=True)
    if made:
        save(v.files / MARKER, dict(motion_project=1, title=title or folder.name, created=time.strftime("%Y-%m-%d"),
                                    kit=KIT.name))
        if not (v.files / "README.md").exists():
            (v.files / "README.md").write_text(
                f"# {title or folder.name}: motion graphics\n\n"
                f"- **{FILES}** (this folder): keep it. It holds everything needed to make the graphics again.\n"
                f"- **{RENDERS}**: the finished videos and the review notes. Safe to delete once the video is done.\n\n"
                "Rules for both: `docs/FILES.md` in the motion kit.\n\n## Log\n\n"
                "One line per round and scene: what changed and why, so nothing useful is lost with the notes.\n")
    if not v.style.exists():
        copy_style(v)
    remember(v)
    return v, made


def get(folder):
    v = video_of(folder)
    if not v:
        raise ValueError(f'No motion project here yet. Make one with: project_files.py new "{folder}"')
    return v


def new_scene(v, name, engine="bloodshot"):
    if not NAME.fullmatch(name) or ROUND.match(name):
        raise ValueError("Name a scene in small letters, numbers and _ , for example coaching_quote. No version number.")
    d = v.scenes / name
    if d.exists():
        raise ValueError(f"{name} already exists. A change is a new round of the same scene, not a new folder.")
    remember(v)
    if engine == "html":
        subprocess.run([str(KIT / "project" / "mk.sh"), str(d)], check=True)
        return d
    d.mkdir(parents=True)
    plan = dict(length=0, at=None, events={}, camera=[])
    save(d / "plan.json", dict(engine="bloodshot", **plan) if engine == "bloodshot" else plan)
    return d


def size(p):
    p = Path(p)
    if p.is_symlink():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(size(c) for c in p.iterdir()) if p.is_dir() else 0


def human(n):
    for unit, step in (("GB", 1e9), ("MB", 1e6)):
        if n >= step:
            return f"{n / step:.1f} {unit}"
    return f"{n / 1e3:.0f} KB"


def problems(scene):
    """What stands between this scene's settings and making its render again."""
    import check_scene
    out = outside_files(scene)
    if not (Path(scene) / RECIPE).is_file():
        out.append("never rendered as a delivery")
    elif changed_since_render(scene):
        out.append("changed after its last render")
    if (load(Path(scene) / "check.json") or {}).get("result") != "PASS":
        out.append("has not passed its check")
    elif not check_scene.gate(str(scene))[0]:
        out.append("needs a fresh check")
    return out


def changed_since_render(scene):
    made = (Path(scene) / RECIPE).stat().st_mtime
    for base, dirs, names in os.walk(scene):
        dirs[:] = [x for x in dirs if x not in JUNK_DIRS]
        for n in names:
            if n not in (RECIPE, "check.json", "approved_camera.json", ".measure.json", ".DS_Store") \
                    and (Path(base) / n).stat().st_mtime > made:
                return True
    return False


def status(v):
    print(f"{v.title}\n  {FILES}: {human(size(v.files))} (keep)\n  {RENDERS}: {human(size(v.renders))} (disposable)")
    for d in v.scene_dirs():
        r = load(d / RECIPE) or {}
        have = bool(r) and (v.renders / r["file"]).is_file()
        p = problems(d)
        print(f"  {d.name}: {r.get('file', 'no render yet')}{'' if have or not r else ' (deleted, can be made again)'}"
              + (f"  ! {'; '.join(p)}" if p else ""))


def open_notes(v):
    """Review notes nobody closed yet, on any version."""
    return sum(1 for f in v.renders.rglob("*.review.json") for c in (load(f) or {}).get("comments", [])
               if not c.get("resolved"))


def sort_renders(v, everything=False):
    """(keep, remove, unknown) in Renders, plus temporary files left in the scene folders."""
    keep, remove, unknown, media = [], [], [], {}
    for base, dirs, names in os.walk(v.renders):
        here = Path(base)
        for x in list(dirs):
            p = here / x
            if p.is_symlink():
                unknown.append(p); dirs.remove(x)
            elif x in (WORK, ".review_cache") or x.endswith((".review", "_frames")) or p == v.previews:
                remove.append(p); dirs.remove(x)
        for n in names:
            p = here / n
            if p.is_symlink():
                unknown.append(p)
            elif REVIEW.search(n):
                remove.append(p)
            elif p.suffix.lower() in VIDEO | IMAGE:
                m = ROUND.match(p.stem)
                key = (here, (m["base"] if m else p.stem).lower(), p.suffix.lower())
                media.setdefault(key, []).append((int(m["num"]) if m else 0, p))
            else:
                unknown.append(p)
    scenes = {d.name.lower(): d for d in v.scene_dirs()}
    for (_, name, _), found in media.items():
        found.sort()
        remove += [p for _, p in found[:-1]]
        newest = found[-1][1]
        if not everything:
            keep.append((newest, "newest version"))
        elif name not in scenes:
            keep.append((newest, "no scene to make it again from"))
        elif (load(scenes[name] / RECIPE) or {}).get("file") != newest.name:
            keep.append((newest, "the scene holds the settings of another version"))
        elif problems(scenes[name]):
            keep.append((newest, "; ".join(problems(scenes[name]))))
        else:
            remove.append(newest)
    # The markers of a cut that stays are part of that cut, not notes.
    stay = {p for p, _ in keep}
    for p in [p for p in remove if p.name.endswith("timeline.json")]:
        if p.parent / str((load(p) or {}).get("video")) in stay:
            remove.remove(p)
            keep.append((p, "markers of the cut"))
    for d in v.scene_dirs():
        for base, dirs, names in os.walk(d):
            for x in list(dirs):
                if x in JUNK_DIRS and not Path(base, x).is_symlink():
                    remove.append(Path(base) / x); dirs.remove(x)
            remove += [Path(base) / n for n in names if re.search(r"\.blend\d+$", n)]
    return keep, sorted(remove), unknown


def busy(v):
    """A render is writing right now (a file in _work changed in the last 2 minutes)."""
    if not v.work.is_dir():
        return False
    return any(time.time() - (Path(b) / n).stat().st_mtime < 120 for b, _, ns in os.walk(v.work) for n in ns)


def tidy(v, everything=False, apply=False):
    if v.renders.is_symlink():
        raise ValueError("The Renders folder is a link. Nothing was changed.")
    # A scene that uses something out of Renders would break: that is always solved first.
    stuck = [f"{d.name}: {b}" for d in v.scene_dirs() for b in outside_files(d) if RENDERS in b]
    if stuck:
        raise ValueError("Copy these into their scene folders first:\n  " + "\n  ".join(stuck))
    keep, remove, unknown = sort_renders(v, everything)
    rel = lambda p: str(p.relative_to(v.motion))
    print(f"{v.title}\nKEEP  {FILES} ({human(size(v.files))})")
    for p, why in sorted(keep):
        print(f"KEEP  {rel(p)} ({human(size(p))}, {why})")
    for p in unknown:
        print(f"KEEP  {rel(p)} (not recognised, decide by hand)")
    for p in remove:
        print(f"{'TRASH' if apply else 'WOULD TRASH'}  {rel(p)} ({human(size(p))})")
    total = human(sum(size(p) for p in remove))
    if not remove:
        print("Already clean.")
        return
    if open_notes(v):
        print(f"\nATTENTION  {open_notes(v)} review note(s) are still open. Ask the editor if they can go.")
    if not apply:
        print(f"\nNothing was changed. {total} can go. Show this list to the editor, and after their yes run it with --apply.")
        return
    if busy(v):
        raise ValueError("A render ran in the last 2 minutes and may still be going. Nothing was changed. Try again in a moment.")
    trash = shutil.which("trash") or "/usr/bin/trash"
    if not os.access(trash, os.X_OK):
        raise ValueError("This Mac has no trash command. Nothing was changed.")
    for i in range(0, len(remove), 100):
        subprocess.run([trash, *map(str, remove[i:i + 100])], check=True)
    v.previews.mkdir(parents=True, exist_ok=True)
    print(f"\n{total} moved to the Trash. The space is free after the editor empties it.")


def render(v, names, missing=False):
    """Render scenes again with their saved settings. Each is checked first."""
    import check_scene
    scenes = [v.scenes / n for n in names] if names else [d for d in v.scene_dirs() if (d / RECIPE).is_file()]
    failed = []
    for d in scenes:
        r = load(d / RECIPE)
        if not r:
            failed.append(f"{d.name}: no saved render settings. Render it once with its own script.")
            continue
        if missing and (v.renders / r["file"]).exists():
            continue
        if not check_scene.gate(str(d))[0] and subprocess.run(
                [sys.executable, str(KIT / "tools" / "check_scene.py"), str(d)]).returncode:
            failed.append(f"{d.name}: the check fails now, so it was not rendered")
            continue
        name = Path(r["file"]).stem if missing else None
        script = str(KIT / r["tool"])
        blend = r["tool"].startswith("blender/")
        cmd = [sys.executable, script, str(d / f"{d.name}.blend") if blend else str(d)]
        cmd += ([] if not name else ["--name", name] if blend else [name]) + r["options"]
        if subprocess.run(cmd).returncode:
            failed.append(f"{d.name}: the render failed")
    if failed:
        raise ValueError("\n  ".join(["Not rendered:", *failed]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    def cmd(name, **kw):
        s = sub.add_parser(name, **kw)
        s.add_argument("video")
        return s
    cmd("new").add_argument("--title")
    s = cmd("scene")
    s.add_argument("name")
    s.add_argument("--engine", choices=("bloodshot", "html", "blender"), default="bloodshot")
    cmd("style")
    cmd("status")
    s = cmd("render")
    s.add_argument("scenes", nargs="*")
    s.add_argument("--missing", action="store_true")
    s = cmd("tidy")
    s.add_argument("--all", action="store_true", help="also remove the newest renders that can be made again")
    s.add_argument("--apply", action="store_true", help="move the listed files to the Trash")
    a = ap.parse_args()
    try:
        if a.cmd == "new":
            v, made = new(a.video, a.title)
            print(("Made " if made else "Already there: ") + str(v.motion))
            return
        v = get(a.video)
        remember(v)
        if a.cmd == "scene":
            print(new_scene(v, a.name, a.engine))
        elif a.cmd == "style":
            copy_style(v)
            html = [str(d) for d in v.scene_dirs() if (d / "index.html").is_file()]
            if html:
                subprocess.run([str(KIT / "project" / "sync.sh"), *html], check=True)
            print("Style updated. Check every scene again before its next render.")
        elif a.cmd == "status":
            status(v)
        elif a.cmd == "render":
            render(v, a.scenes, a.missing)
        else:
            tidy(v, a.all, a.apply)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
