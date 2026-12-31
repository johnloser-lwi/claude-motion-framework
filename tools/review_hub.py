"""Per-user launcher and local registry for Motion Review on macOS."""
import argparse
import errno
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import plistlib
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from urllib.parse import urlsplit

import project_files
import review_server as engine
from review_devices import Devices

HOME = Path(os.environ.get("MOTION_REVIEW_HOME", Path.home() / "Library/Application Support/Motion Kit/Review Server")).resolve()
BASE = Path(__file__).resolve().parents[1]
SERVICE = "motion-kit-review"
API = 1
PORT = 47321
FONT_FILES = ("inter.css", "OFL.txt", *(
    f"inter-{script}-wght-normal.woff2" for script in
    ("latin", "latin-ext", "vietnamese", "greek", "greek-ext", "cyrillic", "cyrillic-ext")))
# The page's styles and scripts. A new one is listed here once: it is then copied into each
# release and served under /ui/.
PAGE_FILES = ("theme.css", "projects.css", "projects.js", "timeline.css", "timeline.js", "script-sync.js", "draw.js",
              "profile.js")
# Everything a release is built from.
FILES = (*(f"review/fonts/{name}" for name in FONT_FILES), *(f"review/{name}" for name in PAGE_FILES),
         "review/projects.html", "review/timeline.html", "review/pair.html", "review/MotionReview.icns",
         "tools/review_server.py", "tools/project_files.py", "tools/review_hub.py", "tools/review_devices.py",
         "tools/timeline_review.py",
         "tools/review_address.py")
ADDRESS_AGENT = "local.motionkit.review-address"


def read(name, default=None):
    path = HOME / name
    return json.loads(path.read_text()) if path.exists() else default


def write(name, data):
    with tempfile.NamedTemporaryFile(dir=HOME, mode="w", delete=False) as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(f.name, HOME / name)


def project_for(row):
    return engine.Project(Path(row["kit"]), list(map(Path, row["roots"])),
                          Path(row["config"]) if row["config"] else None, row["cpu"])


class Registry:
    def __init__(self):
        self.lock = threading.RLock()
        self.rows = read("projects.json", {})
        self.projects = {k: project_for(v) for k, v in self.rows.items()}

    def save(self, rows):
        write("projects.json", rows)
        self.rows = rows

    def register(self, body):
        kit = Path(body["kit"]).resolve(strict=True)
        roots = [Path(r).resolve(strict=True) for r in body["roots"]]
        if not roots or not kit.is_dir() or any(not r.is_dir() or r in (Path("/"), Path.home()) for r in roots):
            raise ValueError("Specify project media folders")
        if any(a == b or a in b.parents or b in a.parents for i, a in enumerate(roots) for b in roots[i+1:]):
            raise ValueError("Choose distinct non-overlapping folders")
        config = Path(body["config"]).resolve(strict=True) if body.get("config") else None
        if config and (config.parent not in roots or config.suffix != ".json"):
            raise ValueError("Choose a manifest in a registered root")
        row = dict(kit=str(kit), roots=list(map(str, roots)), config=str(config) if config else None,
                   cpu=bool(body.get("cpu")), name=str(body.get("name") or kit.name)[:100])
        with self.lock:
            for pid, old in self.rows.items():
                if set(old["roots"]) == set(row["roots"]):
                    if any(row[k] != old[k] for k in ("kit", "roots", "config")):
                        raise ValueError("These folders already belong to another mapping. Check kit and folder order.")
                    if body.get("name") and old["name"] != row["name"]:
                        self.save({**self.rows, pid: {**old, "name": row["name"]}})
                    return pid
                if any(a == b or a in b.parents or b in a.parents for a in roots for b in map(Path, old["roots"])):
                    raise ValueError("Folder overlaps a registered review. Use its existing mapping.")
            pid = uuid.uuid4().hex
            project = project_for(row)
            with engine.project_scope(project):
                engine.refresh()
            self.save({**self.rows, pid: row})
            self.projects[pid] = project
            return pid

    def remove(self, pid):
        with self.lock:
            if pid not in self.rows:
                raise ValueError("Unknown project")
            self.save({k: v for k, v in self.rows.items() if k != pid})
            del self.projects[pid]

    def summaries(self):
        with self.lock:
            entries = [(pid, row, self.projects[pid]) for pid, row in self.rows.items()]
        for pid, row, project in entries:
            result = dict(id=pid, name=row["name"], url=f"/p/{pid}/")
            try:
                with engine.project_scope(project):
                    if not all(r.is_dir() for r in project.roots):
                        raise ValueError("Media folder offline")
                    view = project.session.get("view") or engine.refresh()
                    versions = view["cuts"] + [v for s in view["clips"] for v in s["versions"]]
                    cover = view["current"] or (versions[0]["id"] if versions else "")
                    result.update(cover=cover, client=view["client"], clips=len(view["clips"]), cuts=len(view["cuts"]),
                                  updated=sum(v["updated"] for v in versions),
                                  title=view["cuts"][0]["title"] if view["cuts"] else "",
                                  modified=view["modified"], revision=view["revision"])
            except (OSError, ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError) as exc:
                result["error"] = "Review unavailable. Check the media folder or manifest."
            yield result


class Router(engine.Handler):
    def end_headers(self):
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def send_json(self, obj, code=200):
        if getattr(self.server, "remote", False) and isinstance(obj, dict):
            obj = {k:v for k,v in obj.items() if k not in ("kit","roots","path")}
        super().send_json(obj, code)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        host = self.headers.get("Host")
        remote = getattr(self.server, "remote", False)
        allowed = [self.server.origin] if remote else engine.local_origins(self.server.server_port)
        origin = ("https://" if remote else "http://")+str(host)
        if origin not in allowed or self.headers.get("Origin", origin) != origin:
            return self.fail(403, "Use the server address")
        if method != "GET" and self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin","none"):
            return self.fail(403, "Use the review page")
        url = urlsplit(self.path)
        path = url.path
        registry = self.server.registry
        try:
            # The pairing screen also uses these public, bundled resources.
            if method == "GET" and path.startswith("/ui/fonts/") and path[10:] in FONT_FILES:
                return self.send_file(engine.UI_DIR / "fonts" / path[10:])
            if method == "GET" and path == "/ui/theme.css":
                return self.send_file(engine.UI_DIR / "theme.css")
            devices = self.server.devices
            if remote:
                if not devices.authorize(self, path, method, engine.UI_DIR):
                    return
                if method != "GET" and not (method=="POST" and re.fullmatch(
                        r"/p/[a-f0-9]{32}/api/(comment|update|attach|script-flags)", path)):
                    return self.fail(403,"Manage projects on the Mac")
                if path != "/api/projects" and path != "/projects" and not path.startswith(("/p/", "/ui/")):
                    return self.fail(403,"Manage projects on the Mac")
                if path.endswith("/api/library"):
                    return self.fail(403, "Use the review catalog")
            elif path == "/api/restart" and method == "POST":
                if self.headers.get("X-Motion-Review") != "dashboard":
                    return self.fail(403, "Use the dashboard")
                data = self.body_json()
                if data.get("instance") != self.server.identity["instance"] or data.get("sharing") != devices.status():
                    return self.fail(409, "Server or pairing status changed. Check again before restarting.")
                build = read("installed.json", {}).get("build", self.server.identity["build"])
                if not re.fullmatch("[0-9a-f]{16}", build):
                    return self.fail(400, "Invalid installed release")
                release = HOME / "releases" / build
                if not (release / "tools/review_hub.py").is_file():
                    return self.fail(400, "Reinstall Motion Review before restarting.")
                if not self.server.restart_lock.acquire(blocking=False):
                    return self.fail(409, "Already restarting")
                self.server.restart_build = build
                try:
                    self.send_json({"restarting": True, "build": build})
                finally:
                    self.server.shutdown()
                return
            elif path == "/api/devices" and method == "GET":
                return self.send_json(devices.status())
            elif path in ("/api/devices/invite", "/api/devices/stop") and method == "POST":
                if self.headers.get("X-Motion-Review") != "dashboard":
                    return self.fail(403, "Use the dashboard")
                return self.send_json(devices.invite() if path.endswith("invite") else devices.stop())
            if path == "/api/health" and method == "GET":
                return self.send_json(self.server.identity)
            if path == "/api/projects" and method == "GET":
                return self.send_json({"projects": list(registry.summaries())})
            if path in ("/","/projects") and method == "GET":
                return self.send_file(engine.UI_DIR / "projects.html", "text/html; charset=utf-8")
            if method == "GET" and path.startswith("/ui/") and path[4:] in PAGE_FILES:
                return self.send_file(engine.UI_DIR / path[4:])
            if (method == "POST" and path == "/api/projects") or method == "DELETE":
                if not secrets.compare_digest(self.headers.get("Authorization", ""), "Bearer "+self.server.token):
                    return self.fail(403, "Use the Motion Review launcher to manage projects")
                if method == "DELETE":
                    if not re.fullmatch(r"/api/projects/[a-f0-9]{32}", path):
                        return self.fail(404, "Unknown project")
                    registry.remove(path.split("/")[-1])
                    return self.send_json({"removed": True})
                pid = registry.register(self.body_json())
                return self.send_json(dict(id=pid, url=f"/p/{pid}/"))
            match = re.fullmatch(r"/p/([a-f0-9]{32})(/.*)?", path)
            if not match:
                return self.fail(404, "Open the dashboard for a project link")
            pid, route = match.groups()
            project = registry.projects.get(pid)
            if not project:
                return self.fail(404, "Project is not registered")
            if not route:
                self.send_response(302)
                self.send_header("Location", path+"/")
                self.end_headers()
                return
            self.path = route + ("?"+url.query if url.query else "")
            with engine.project_scope(project):
                if not project.session:
                    engine.refresh()
                if method == "POST":
                    return super().do_POST()
                return super().do_GET()
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError, subprocess.CalledProcessError) as exc:
            self.fail(400, "Review unavailable" if remote else str(exc))


def serve(build, restart_port=None):
    with (HOME / "server.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        port = restart_port or read("settings.json")["port"]
        try:
            server = engine.ThreadingHTTPServer(("127.0.0.1", port), Router)
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE:
                raise
            server = engine.ThreadingHTTPServer(("127.0.0.1", 0), Router)
        server.restart_lock = threading.Lock()
        server.restart_build = None
        server.registry = Registry()
        server.devices = Devices(HOME, server)
        server.identity = dict(service=SERVICE, api=API, instance=uuid.uuid4().hex,
                               port=server.server_port, pid=os.getpid(), build=build)
        server.token = secrets.token_urlsafe(32)
        write("runtime.json", dict(server.identity, token=server.token))
        with server:
            server.serve_forever()
        if server.restart_build:
            server.devices.stop()
            target = HOME / "releases" / server.restart_build
            # Replace this process after closing the listeners. The new release
            # reacquires the singleton lock and publishes a fresh instance ID.
            os.chdir(target)
            os.execv(sys.executable, [sys.executable, "-B", str(target / "tools/review_hub.py"),
                                      "--serve", server.restart_build, str(server.server_port)])


def request(runtime, path, method="GET", body=None):
    conn = http.client.HTTPConnection("127.0.0.1", runtime["port"], timeout=2 if path == "/api/health" else 180)
    try:
        headers = {}
        if method != "GET":
            headers = {"Authorization": "Bearer "+runtime["token"], "Content-Type": "application/json"}
        conn.request(method, path, json.dumps(body or {}) if method == "POST" else None, headers)
        response = conn.getresponse()
        value = json.loads(response.read())
        if response.status != 200:
            raise ValueError(value.get("error", "Review server error"))
        return value
    finally:
        conn.close()


def discover():
    try:
        runtime = read("runtime.json")
        if runtime and runtime["service"] == SERVICE and runtime["api"] == API:
            health = request(runtime, "/api/health")
            if health == {k: v for k, v in runtime.items() if k != "token"}:
                return runtime
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        pass


def install(build):
    dest = HOME / "releases" / build
    if not dest.exists():
        dest.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=HOME) as tmp:
            stage = Path(tmp) / "release"
            for name in FILES:
                (stage / name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(BASE / name, stage / name)
            stage.rename(dest)
    command = HOME / "Open Motion Review.command"
    path = os.pathsep.join(dict.fromkeys([str(Path(sys.executable).parent), "/opt/homebrew/bin",
                                          "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]))
    args = [sys.executable, "-B", str(dest / "tools/review_server.py"), "--dashboard"]
    script = "#!/bin/sh\nexport PATH="+shlex.quote(path)+"\nexec "+shlex.join(args)+"\n"
    if not command.exists() or command.read_text() != script:
        command.write_text(script)
        command.chmod(0o700)
    write("installed.json", {"build": build})
    return dest


def install_app():
    """A Finder / Spotlight launcher. It runs the installed copy, never a client script."""
    apps = Path.home() / "Applications"
    apps.mkdir(exist_ok=True)
    app = apps / "Motion Review.app"
    bundle_id = "local.motionkit.MotionReview"
    if app.exists():
        props = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        if props.get("CFBundleIdentifier") != bundle_id:
            raise ValueError(f"Another application already uses {app}")
    else:
        source = 'do shell script quoted form of (POSIX path of (path to home folder) & "Library/Application Support/Motion Kit/Review Server/Open Motion Review.command")'
        with tempfile.TemporaryDirectory(dir=apps) as stage:
            bundle = Path(stage) / app.name
            subprocess.run(["/usr/bin/osacompile", "-o", str(bundle), "-e", source], check=True)
            plist = bundle / "Contents/Info.plist"
            props = plistlib.loads(plist.read_bytes())
            props.update(CFBundleIdentifier=bundle_id, CFBundleName="Motion Review",
                         CFBundleDisplayName="Motion Review", LSUIElement=True)
            plist.write_bytes(plistlib.dumps(props))
            icon = BASE / "review/MotionReview.icns"
            if icon.exists():
                shutil.copyfile(icon, bundle / "Contents/Resources/applet.icns")
            subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(bundle)], check=True)
            bundle.rename(app)
    register = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
    subprocess.run([register, "-f", str(app)], check=True)
    print(app)


def address_plist():
    return Path.home() / "Library/LaunchAgents" / (ADDRESS_AGENT + ".plist")


def address_ready():
    """True when http://motionreview.localhost/ (no port number) is set up for this user."""
    return "MOTION_REVIEW_HOME" not in os.environ and address_plist().exists()


def remove_address():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{ADDRESS_AGENT}"], capture_output=True)
    for path in (address_plist(), HOME / "review_address.py"):
        path.unlink(missing_ok=True)


def install_address():
    """A per-user helper, started by macOS on demand, so the address needs no port number.
    It listens on this Mac only and needs no administrator rights."""
    script = HOME / "review_address.py"
    shutil.copyfile(BASE / "tools/review_address.py", script)
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{ADDRESS_AGENT}"], capture_output=True)
    plist = address_plist()
    plist.parent.mkdir(exist_ok=True)
    with plist.open("wb") as f:
        plistlib.dump(dict(
            Label=ADDRESS_AGENT, ProgramArguments=[sys.executable, "-B", str(script)],
            Sockets=dict(Listeners=[dict(SockNodeName=host, SockServiceName="80") for host in ("127.0.0.1", "::1")]),
            StandardErrorPath=str(HOME / "address.log")), f)
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)], check=True)
    print(f"http://{engine.LOCAL_NAME}/")


def ensure(port):
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (HOME / "launch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        runtime = discover()
        if runtime:
            if BASE.parent != HOME / "releases":
                local_build = hashlib.sha256(b"".join((BASE / f).read_bytes() for f in FILES)).hexdigest()[:16]
                if local_build != runtime["build"]:
                    print("This kit differs from the active release. Keeping the running server.", file=sys.stderr)
            return runtime
        with (HOME / "server.lock").open("a") as guard:
            try:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("The server is running but its identity could not be verified. No duplicate started.")
        if not (HOME / "settings.json").exists():
            write("settings.json", dict(port=PORT if port is None else port))
        build = hashlib.sha256(b"".join((BASE / f).read_bytes() for f in FILES)).hexdigest()[:16]
        dest = install(build)
        with (HOME / "server.log").open("a") as log:
            process = subprocess.Popen([sys.executable, "-B", str(dest / "tools/review_hub.py"), "--serve", build],
                                       cwd=HOME, start_new_session=True, stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=log)
        for _ in range(150):
            if process.poll() is not None:
                break
            runtime = discover()
            if runtime:
                return runtime
            time.sleep(.08)
        raise ValueError(f"Could not start Motion Review. Check {HOME / 'server.log'}")


def launch():
    parser = argparse.ArgumentParser(description="Connect to your local Motion Review server")
    parser.add_argument("--root", action="append", help="Review folder, repeat in stable order")
    parser.add_argument("--project", help="The video's own project folder (docs/FILES.md). Reviews its Renders folder")
    parser.add_argument("--timeline", type=Path)
    parser.add_argument("--name")
    parser.add_argument("--allow-cpu-preview", action="store_true")
    parser.add_argument("--port", type=int, help="Preferred port on first installation")
    parser.add_argument("--open", action="store_true", help="Open the project in the default browser")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--install-app", action="store_true", help="Install Motion Review in ~/Applications")
    action.add_argument("--install-address", action="store_true",
                        help="Open Motion Review at http://motionreview.localhost/ with no port number")
    action.add_argument("--remove-address", action="store_true", help="Undo --install-address")
    action.add_argument("--dashboard", action="store_true")
    action.add_argument("--publish", action="store_true")
    action.add_argument("--list", action="store_true")
    action.add_argument("--unregister", metavar="PROJECT_ID")
    args = parser.parse_args()
    if args.project and args.root:
        parser.error("Use --project or --root, not both")
    try:
        video = project_files.get(args.project) if args.project else None
        if video:
            project_files.remember(video)
            video.renders.mkdir(exist_ok=True)
            args.name = args.name or video.title
        runtime = ensure(args.port)
        base = f"http://{engine.LOCAL_NAME}" if address_ready() else f"http://127.0.0.1:{runtime['port']}"
        if args.install_address or args.remove_address:
            if "MOTION_REVIEW_HOME" in os.environ:
                raise ValueError("Set up the address using the default per-user folder")
            install_address() if args.install_address else remove_address()
            return
        if args.install_app:
            if "MOTION_REVIEW_HOME" in os.environ:
                raise ValueError("Install the app using the default per-user folder")
            install_app()
            return
        if args.list:
            print(json.dumps(request(runtime, "/api/projects"), indent=2))
            return
        if args.unregister:
            if not re.fullmatch("[a-f0-9]{32}", args.unregister):
                raise ValueError("Expected the registered project ID")
            print(request(runtime, "/api/projects/"+args.unregister, "DELETE"))
            return
        url = base + "/"
        if not args.dashboard:
            roots = args.root or ([video.renders] if video else None) or [p for p in (BASE/"project/renders", BASE/"project/blender/previews") if p.is_dir()]
            body = dict(kit=str(BASE), roots=[str(Path(p).expanduser().resolve()) for p in roots],
                        name=args.name, cpu=args.allow_cpu_preview,
                        config=str(args.timeline.resolve()) if args.timeline else None)
            project = request(runtime, "/api/projects", "POST", body)
            prefix = project["url"]
            view = request(runtime, prefix+"api/review")
            if view["kit"] != body["kit"] or view["roots"] != body["roots"]:
                raise ValueError("Unexpected review mapping")
            if args.publish:
                view = request(runtime, prefix+"api/refresh", "POST")
                print(json.dumps({"current":view["current"], "cuts":view["cuts"], "clips":view["clips"]}))
            url = base + prefix
        print(url)
        if args.open or args.dashboard:
            subprocess.run(["open", url], check=True)
    except (ValueError, OSError, http.client.HTTPException, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__" and len(sys.argv) in (3, 4) and sys.argv[1] == "--serve":
    serve(sys.argv[2], int(sys.argv[3]) if len(sys.argv) == 4 else None)
