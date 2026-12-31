#!/usr/bin/env python3
"""Set up a fresh motion kit. Run from any directory. See docs/SETUP.md."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "project"
VENV = ROOT / ".venv"
PYTHON = VENV / "bin" / "python"
REQUIREMENTS = ROOT / "tools" / "requirements.txt"
LOCK = ROOT / "tools" / "requirements.lock.txt"


def run(*args, cwd=ROOT, capture=False):
    result = subprocess.run(args, cwd=cwd, check=True, text=True,
                            stdout=subprocess.PIPE if capture else None)
    return (result.stdout or "").strip()


def verify_render(stage):
    """Exercise the real checker and ProRes delivery with no footage or client style."""
    p = stage / "project"
    tools = stage / "tools"
    tools.mkdir()
    for name in ("check_scene.py", "project_files.py", "measure_hf.cjs", "timeline_audio.py"):
        shutil.copy2(ROOT / "tools" / name, tools)
    for name in ("ss_render.py", "mk.sh", "sync.sh"):
        shutil.copy2(PROJECT / name, p)
    shutil.copytree(PROJECT / "_template", p / "_template")
    shutil.copytree(ROOT / "tools" / "setup_sample", p / "_starter")
    (stage / "style").mkdir()
    (stage / "engine").mkdir()
    shutil.copy2(ROOT / "engine" / "core.js", stage / "engine")
    run("./mk.sh", "probe", cwd=p)
    run(sys.executable, tools / "check_scene.py", p / "probe", cwd=stage)
    run(sys.executable, p / "ss_render.py", "probe", "probe", "--fps", "24", "--no-audio", cwd=p)
    video = p / "renders" / "probe.mov"
    info = json.loads(run("ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                          "-show_entries", "stream=profile,width,height,r_frame_rate,nb_read_frames,pix_fmt",
                          "-of", "json", video, capture=True))["streams"][0]
    if (info["width"], info["height"], info["profile"], info["r_frame_rate"], info["nb_read_frames"]) != (
            320, 180, "4444", "24/1", "48") or not info["pix_fmt"].startswith("yuva"):
        raise SystemExit(f"Unexpected test movie {info}")
    frames = run("ffmpeg", "-v", "error", "-i", video, "-f", "framemd5", "-", capture=True)
    hashes = {row.split(",")[-1] for row in frames.splitlines() if not row.startswith("#")}
    if len(hashes) != 48:
        raise SystemExit("The rendered test has missing or repeated frames.")
    print("Verified 48 unique frames of ProRes 4444 with an alpha channel at 24 fps.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--restore", action="store_true", help="Use the kit's existing locks on a new machine")
    mode.add_argument("--verify", action="store_true", help="Test the installed kit without installing packages")
    mode.add_argument("--bloodshot", action="store_true", help="Verify only the Bloodshot renderer and alpha conversion")
    args = parser.parse_args()
    import bloodshot_render
    try:
        bloodshot_render.smoke()
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        message = f"Bloodshot unavailable ({exc}). See docs/BLOODSHOT.md."
        if args.bloodshot:
            parser.error(message)
        print(message, file=sys.stderr)
    if args.bloodshot:
        return
    for cmd in ("node", "npm", "ffmpeg", "ffprobe", "bash", "rsync"):
        if not shutil.which(cmd):
            parser.error(f"Missing {cmd}. See docs/SETUP.md.")
    print("Node", run("node", "--version", capture=True), "npm", run("npm", "--version", capture=True),
          "Python", sys.version.split()[0], flush=True)
    for cmd in ("ffmpeg", "ffprobe"):
        print(run(cmd, "-version", capture=True).splitlines()[0], flush=True)
    modules = PROJECT / "node_modules"
    if args.verify:
        if not modules.is_dir() or not PYTHON.exists():
            parser.error("Missing environment. See docs/SETUP.md.")
        args.restore = True
    if not args.restore and (modules.exists() or VENV.exists() or LOCK.exists()
                             or (ROOT / "style" / "STYLE.md").exists()
                             or any(not f.parent.name.startswith("_") for f in PROJECT.glob("*/index.html"))):
        parser.error("Existing kit. Keep its versions with --restore or test updates in a fresh copy per docs/SETUP.md.")
    # Stage dependencies next to the target so the tested modules can move without reinstalling.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".setup-") as temp:
        stage = Path(temp)
        p = stage / "project"
        p.mkdir()
        manifests = ("package.json", "package-lock.json")
        for name in manifests:
            shutil.copy2(PROJECT / name, p)
        flags = ("--engine-strict", "--no-fund", "--no-audit")
        if args.restore:
            if modules.exists():
                (p / "node_modules").symlink_to(modules, target_is_directory=True)
            else:
                run("npm", "ci", *flags, cwd=p)
        else:
            deps = json.loads((p / "package.json").read_text())["dependencies"]
            packages = []
            for name in deps:
                version = json.loads(run("npm", "view", name + "@latest", "version", "--json",
                                         "--prefer-online", "--fetch-retries=1", cwd=p, capture=True))
                if not all(part.isdecimal() for part in version.split(".")):
                    raise SystemExit(f"Unexpected stable release for {name} {version}")
                packages.append(name + "@" + version)
            print("Testing", *packages, flush=True)
            run("npm", "install", "--save-exact", "--prefer-online", *flags, *packages, cwd=p)
        cli = p / "node_modules" / ".bin" / "hyperframes"
        if not args.verify:
            run(cli, "browser", "ensure", cwd=p)
        verify_render(stage)
        fresh_env = not PYTHON.exists()
        if fresh_env:
            run(sys.executable, "-m", "venv", VENV)
        pip = (PYTHON, "-m", "pip")
        if fresh_env:
            run(*pip, "install", "--upgrade", "pip")
        if args.restore and LOCK.exists() and not args.verify:
            run(*pip, "install", "--only-binary=:all:", "-r", LOCK)
        elif not args.restore or fresh_env:
            run(*pip, "install", "--upgrade", "--only-binary=:all:", "-r", REQUIREMENTS)
        run(*pip, "check")
        if args.restore and LOCK.exists():
            installed = set(run(*pip, "freeze", capture=True).lower().splitlines())
            missing = set(LOCK.read_text().lower().splitlines()) - installed
            if missing:
                raise SystemExit(f"Python lock differs from this environment. Check {sorted(missing)}")
        run(PYTHON, "-c", "import cv2, PIL, numpy; print('OpenCV', cv2.__version__, 'Pillow', PIL.__version__, 'NumPy', numpy.__version__)")
        if not args.restore or (fresh_env and not LOCK.exists()):
            (stage / "requirements.lock.txt").write_text(run(*pip, "freeze", capture=True) + "\n")
            (stage / "requirements.lock.txt").replace(LOCK)
        if not modules.exists():
            (p / "node_modules").rename(modules)
        if not args.restore:
            for name in manifests:
                (p / name).replace(PROJECT / name)
    print("Local setup passed.", json.loads((PROJECT / "package.json").read_text())["dependencies"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Setup stopped. {error}. See docs/SETUP.md.") from error
