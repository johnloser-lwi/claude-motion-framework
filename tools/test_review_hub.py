"""Run with python3 tools/test_review_hub.py. Uses isolated loopback ports and temporary media."""
import concurrent.futures
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError

SCRIPT = Path(__file__).with_name("review_server.py").resolve()


class HubTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base / "hub"
        self.env = dict(os.environ, MOTION_REVIEW_HOME=str(self.home))
        self.addCleanup(self.stop)

    def run_cli(self, *args):
        return subprocess.check_output([sys.executable, "-B", str(SCRIPT), *args],
                                       text=True, env=self.env, timeout=30).strip()

    def runtime(self):
        return json.loads((self.home / "runtime.json").read_text())

    def stop(self):
        if not (self.home / "runtime.json").exists():
            return
        runtime = self.runtime()
        try:
            who = self.get("http://127.0.0.1:%s/api/health" % runtime["port"])
        except OSError:
            return
        if who["instance"] == runtime["instance"]:
            os.kill(runtime["pid"], signal.SIGTERM)
            time.sleep(.25)

    def get(self, url, body=None):
        with urlopen(Request(url, None if body is None else json.dumps(body).encode(),
                             {"Content-Type":"application/json"}), timeout=10) as r:
            return json.load(r)

    def test_comment_and_reply_deletion(self):
        root = self.base / "comments"
        root.mkdir()
        (root / "image.png").touch()
        url = self.run_cli("--root", str(root), "--port", "0")
        def post(action, **payload):
            return self.get(url + "api/" + action, dict(id="0:image.png", **payload))["review"]["comments"]
        original = post("comment", comment=dict(text="first", frame=0))[0]
        cid = original["id"]
        post("comment", comment=dict(text="keep", frame=0))
        with_reply = post("update", cid=cid, reply="response")[0]
        with self.assertRaises(HTTPError) as exc:
            post("delete", cid=cid, expected=original)
        self.assertEqual(exc.exception.code, 409)
        exc.exception.close()
        notes = post("delete", cid=cid, expected=with_reply, replyIndex=0)
        self.assertEqual(notes[0]["replies"], [])
        self.assertEqual(len(notes), 2)
        left = post("delete", cid=cid, expected=notes[0])
        self.assertEqual([n["text"] for n in left], ["keep"])
        self.assertTrue((root / "image.png").exists())

    def test_script_flags_are_independent(self):
        root = self.base / "scripts"
        root.mkdir()
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=s=64x64:r=24",
                        "-t", "1", str(root / "cut.mp4")], check=True)
        url = self.run_cli("--root", str(root), "--port", "0")
        mid = "0:cut.mp4"
        endpoint = url + "api/script-flags"
        query = endpoint + "?id=" + mid
        self.get(url + "api/comment", dict(id=mid, comment=dict(text="keep", frame=0)))
        notes = root / "cut.review.json"
        before = notes.read_bytes()
        self.assertEqual(self.get(query)["flags"], [])
        payload = dict(id=mid, action="add", revision=0, frame=2, frame_end=8, text="word", script_range=[1,1])
        saved = self.get(endpoint, payload)
        self.assertEqual(self.get(query + "&revision=1"), {"revision": 1})
        with self.assertRaises(HTTPError) as exc:
            self.get(endpoint, payload)
        self.assertEqual(exc.exception.code, 409)
        exc.exception.close()
        self.assertEqual(self.get(query), saved)
        self.get(endpoint, dict(id=mid, action="remove", revision=1, ids=[saved["flags"][0]["id"]]))
        cleared = self.get(query + "&revision=1")
        self.assertEqual(cleared["revision"], 2)
        self.assertEqual(cleared["flags"], [])
        self.assertEqual(notes.read_bytes(), before)
        self.assertEqual(json.loads((root / "cut.mp4.script-sync.json").read_text()), cleared)

    def test_dashboard_restart(self):
        root = self.base / "restart"
        root.mkdir()
        (root / "image.png").touch()
        url = self.run_cli("--root", str(root), "--port", "0")
        base = url.split("/p/")[0]
        old = self.runtime()
        body = dict(instance=old["instance"], sharing=self.get(base+"/api/devices"))
        endpoint = base+"/api/restart"
        with self.assertRaises(HTTPError) as exc:
            self.get(endpoint, body)
        self.assertEqual(exc.exception.code, 403)
        exc.exception.close()
        def restart(payload):
            with urlopen(Request(endpoint, json.dumps(payload).encode(),
                                 {"Content-Type":"application/json","X-Motion-Review":"dashboard"}),timeout=5) as r:
                return json.load(r)
        with self.assertRaises(HTTPError) as exc:
            restart(dict(body, instance="stale"))
        self.assertEqual(exc.exception.code, 409)
        exc.exception.close()
        self.assertTrue(restart(body)["restarting"])
        for _ in range(100):
            if self.runtime()["instance"] != old["instance"]:
                break
            time.sleep(.1)
        self.assertNotEqual(self.get(base+"/api/health")["instance"],old["instance"])
        self.assertEqual(self.get(base+"/api/projects")["projects"][0]["url"],url[len(base):])

    def test_shared_service(self):
        a,b = [self.base / name for name in ("alpha", "beta")]
        for d in (a,b):
            d.mkdir()
            (d / "same.png").touch()
        with socket.socket() as occupied, concurrent.futures.ThreadPoolExecutor(4) as pool:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            port = occupied.getsockname()[1]
            def register(folder):
                return self.run_cli("--root", str(folder), "--port", str(port), "--name", folder.name)
            x,y,z = pool.map(register, (a,b,a))
            self.assertEqual(x,z)
            self.assertNotEqual(x,y)
            runtime = self.runtime()
            self.assertNotEqual(runtime["port"], port)
            address = f"http://127.0.0.1:{runtime['port']}"
            self.assertTrue(all(url.startswith(address+"/p/") for url in (x,y)))
            self.assertEqual(len(self.get(address+"/api/projects")["projects"]),2)
            with self.assertRaises(HTTPError) as exc:
                self.get(address+"/api/projects", {})
            self.assertEqual(exc.exception.code,403)
            exc.exception.close()
            def leave(url):
                self.get(url+"api/comment", {"id":"0:same.png","comment":{"frame":0,"text":url}})
            list(pool.map(leave,(x,y)))
            for url, folder in [(x,a),(y,b)]:
                entry = json.loads((folder / "same.review.json").read_text())
                self.assertEqual([c["text"] for c in entry["comments"]],[url])
            beta = self.get(y+"api/review")
            (a/"second.png").touch()
            self.assertEqual(len(self.get(x+"api/refresh",{})["clips"]),2)
            self.assertEqual(self.get(y+"api/review"),beta)
            self.stop()
            self.assertEqual(register(a).split("/p/")[1],x.split("/p/")[1])
            self.assertNotEqual(self.runtime()["instance"],runtime["instance"])
            self.assertEqual(len(json.loads(self.run_cli("--list"))["projects"]),2)
            self.run_cli("--unregister", y.rstrip("/").split("/")[-1])
            self.assertTrue((b/"same.review.json").exists())
            self.assertEqual(len(json.loads(self.run_cli("--list"))["projects"]),1)

    def test_local_names(self):
        root = self.base / "names"
        root.mkdir()
        (root / "image.png").touch()
        self.run_cli("--root", str(root), "--port", "0")
        port = self.runtime()["port"]
        def status(host):
            try:
                with urlopen(Request("http://127.0.0.1:%s/api/health" % port, headers={"Host": host}), timeout=10) as r:
                    return r.status
            except HTTPError as exc:
                exc.close()
                return exc.code
        for host in ("127.0.0.1:%s" % port, "motionreview.localhost:%s" % port, "motionreview.localhost"):
            self.assertEqual(status(host), 200, host)
        for host in ("example.com", "example.com:%s" % port, "motionreview.localhost.example.com"):
            self.assertEqual(status(host), 403, host)


class AddressHelperTests(unittest.TestCase):
    """The helper behind http://motionreview.localhost/, on ordinary sockets instead of launchd's."""

    def fetch(self, port):
        try:
            with urlopen("http://127.0.0.1:%s/hello" % port, timeout=10) as r:
                return r.status, r.read()
        except HTTPError as exc:
            with exc:
                return exc.code, exc.read()

    def test_forwards_to_the_running_server(self):
        import asyncio
        import http.server
        import threading
        sys.path.insert(0, str(SCRIPT.parent))
        import review_address as helper

        class Hello(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = ("served " + self.path).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *args):
                pass

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        helper.HOME = Path(tmp.name)
        upstream = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hello)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        loop = asyncio.new_event_loop()
        front = loop.run_until_complete(asyncio.start_server(helper.forward, "127.0.0.1", 0))
        threading.Thread(target=loop.run_forever, daemon=True).start()
        self.addCleanup(loop.call_soon_threadsafe, loop.stop)
        port = front.sockets[0].getsockname()[1]

        (helper.HOME / "runtime.json").write_text(json.dumps({"port": upstream.server_port}))
        self.assertEqual(self.fetch(port), (200, b"served /hello"))
        upstream.shutdown()
        upstream.server_close()
        status, page = self.fetch(port)
        self.assertEqual(status, 503)
        self.assertIn(b"Motion Review is not running", page)
        (helper.HOME / "runtime.json").unlink()
        self.assertEqual(self.fetch(port)[0], 503)


if __name__ == "__main__":
    unittest.main()
