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


if __name__ == "__main__":
    unittest.main()
