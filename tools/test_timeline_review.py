"""Run with python3 tools/test_timeline_review.py. No network or client files."""
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from timeline_review import context, load, normalize, timebase, timecode


class TimelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.style = self.root / "style"
        (self.style / "fonts").mkdir(parents=True)
        self.file = self.root / "timeline.json"
        self.data = json.loads((Path(__file__).resolve().parents[1] / "review/timeline.example.json").read_text())
        (self.root / self.data["video"]).touch()

    def read(self):
        self.file.write_text(json.dumps(self.data))
        return load(self.file, [self.root], self.style, lambda _: {
            "fps_exact": "24000/1001", "frames": 1439, "codec": "h264", "playable": True})[0]

    def test_sample_and_start(self):
        cut = self.read()
        self.assertEqual(cut["id"], "0:episode_r1.mp4")
        self.assertEqual(context(cut, 240), {"tc":"01:00:10:00","cue":"Comparison","cueFrame":0})
        self.assertEqual(context(cut, 120)["cue"], "")
        with self.assertRaises(ValueError):
            context(cut, 1439)

    def test_resolve_order_and_bounds(self):
        rows = normalize({"28.0":{"color":"Pink","name":"B","duration":2.0},
                          "2":{"color":"Green","name":"A","duration":3}}, 30)
        self.assertEqual([m["name"] for m in rows], ["A", "B"])
        self.assertEqual(normalize([], 30), [])
        for pos, length in [(-1, 5), (2, 0), (1.5, 1), (28, 3)]:
            with self.assertRaises(ValueError):
                normalize([dict(frame=pos, duration=length)], 30)

    def test_drop_frame(self):
        for nominal in (30, 60):
            fps = Fraction(nominal*1000, 1001)
            base = timebase("01:00:00;00", fps)
            self.assertEqual(timecode(60*nominal, base), f"01:01:00;{nominal//15:02}")
            self.assertEqual(timecode(600*nominal-9*nominal//15, base), "01:10:00;00")
            with self.assertRaises(ValueError):
                timebase("00:01:00;00", fps)
        self.assertEqual(timecode(24, timebase("23:59:59:00", 24)), "00:00:00:00")
        with self.assertRaises(ValueError):
            timebase("01:00:00;00", 24)

    def test_media_mismatch(self):
        for k,v in [("frames",1500), ("fps","30"), ("video","../outside.mp4")]:
            with self.subTest(k=k):
                orig = self.data[k]
                self.data[k] = v
                with self.assertRaises(ValueError):
                    self.read()
                self.data[k] = orig

    def test_word_sidecar(self):
        from timeline_review import script_for
        movie = self.root / self.data["video"]
        info = dict(fps_exact="24", frames=48)
        self.assertEqual(script_for(movie, info)["words"], [])
        sidecar = movie.with_suffix(".words.json")
        source = dict(video=movie.name, duration=2, words=[
            dict(w="We,",start=0,end=.2),dict(w="we",start=.4,end=.6)])
        sidecar.write_text(json.dumps(source))
        self.assertEqual(len(script_for(movie, info)["words"]), 2)
        for invalid in ({"duration":10}, {"video":"other.mp4"},
                        {"words":[dict(w="bad",start=1.2,end=.8)]},
                        {"words":[dict(w="bad",start=2,end=2.5)]}):
            sidecar.write_text(json.dumps({**source, **invalid}))
            with self.assertRaises(ValueError):
                script_for(movie, info)

    def test_standard_theme(self):
        self.data["brand"] = {"accent": "#000000", "fonts": {"400": "missing.ttf"}}
        cut = self.read()
        self.assertNotIn("colors", cut)
        self.assertNotIn("fonts", cut)

    def test_session_refresh_and_history(self):
        from unittest.mock import patch
        import review_server as server
        info = dict(fps_exact="24000/1001", frames=1439, codec="h264", playable=True)
        with server.project_scope(server.Project(self.root, [self.root])) as project, \
                patch.object(server, "probe", return_value=info):
            (self.root / "Intro_r2.mov").touch()
            (self.root / "Intro_r10.mov").touch()
            first = server.refresh()
            self.assertIsNone(first["current"])
            intro = next(x for x in first["clips"] if x["name"] == "Intro")
            self.assertEqual([v["name"] for v in intro["versions"]], ["Intro_r10.mov", "Intro_r2.mov"])
            (self.root / "episode_r1.timeline.json").write_text(json.dumps(self.data))
            self.data["video"] = "episode_r2.mp4"
            self.data["markers"][0]["name"] = "New opening"
            (self.root / self.data["video"]).touch()
            self.file.write_text(json.dumps(self.data))
            second = server.refresh()
            self.assertNotEqual(first["revision"], second["revision"])
            self.assertEqual(second["current"], "0:episode_r2.mp4")
            self.assertEqual(len(second["cuts"]), 2)
            self.assertEqual(len(second["clips"]), 1)
            cuts = project.session["cuts"]
            self.assertEqual(context(cuts["0:episode_r1.mp4"], 0)["cue"], "Opening")
            self.assertEqual(context(cuts["0:episode_r2.mp4"], 0)["cue"], "New opening")
            self.file.write_text("{")
            with self.assertRaises(ValueError):
                server.refresh()
            self.assertIs(project.session["view"], second)

    def test_deleted_renders_do_not_block_the_project(self):
        from unittest.mock import patch
        import review_server as server
        info = dict(fps_exact="24000/1001", frames=1439, codec="h264", playable=True)
        old, new = self.root / "episode_r1.timeline.json", self.root / "episode_r2.timeline.json"
        old.write_text(json.dumps(self.data))
        for f in (new, self.file):
            f.write_text(json.dumps(dict(self.data, video="episode_r2.mp4")))
        (self.root / "episode_r2.mp4").touch()
        with server.project_scope(server.Project(self.root, [self.root])), patch.object(server, "probe", return_value=info):
            self.assertEqual(len(server.refresh()["cuts"]), 2)
            (self.root / "episode_r1.mp4").unlink()                     # only the video, its manifest stays
            view = server.refresh()
            self.assertEqual([c["id"] for c in view["cuts"]], ["0:episode_r2.mp4"])
            self.assertEqual(view["current"], "0:episode_r2.mp4")
            new.unlink()
            self.file.unlink()                                          # a lost manifest of a video that is still there
            with self.assertRaises(ValueError):
                server.refresh()
            (self.root / "episode_r2.mp4").unlink()
            self.assertEqual(server.refresh()["cuts"], [])

    def test_categories_and_last_batch(self):
        from unittest.mock import patch
        import review_server as server
        info = dict(fps_exact="24000/1001", frames=1439, codec="h264", playable=True)
        self.file.write_text(json.dumps(self.data))
        (self.root / "Opening_r1.mov").touch()
        (self.root / "Other_r1.mov").touch()
        (self.root / "clip-categories.json").write_text('{"Other":"Purple"}')
        with server.project_scope(server.Project(self.root, [self.root])) as project, \
                patch.object(server, "probe", return_value=info):
            first = server.refresh()
            self.assertFalse(any(c["updated"] for c in first["clips"]))
            self.assertEqual({c["name"]: c["color"] for c in first["clips"]},
                             {"Opening": "Green", "Other": "Purple"})
            (self.root / "Opening_r2.mov").touch()
            for _ in range(2):
                clips = {c["name"]: c for c in server.refresh()["clips"]}
                self.assertTrue(clips["Opening"]["updated"])
                self.assertFalse(clips["Other"]["updated"])
                self.assertEqual([v["updated"] for v in clips["Opening"]["versions"]], [True, False])
            (self.root / "Other_r2.mov").touch()
            clips = {c["name"]: c for c in server.refresh()["clips"]}
            self.assertFalse(clips["Opening"]["updated"])
            self.assertTrue(clips["Other"]["updated"])

    def test_publish_preserves_previous_round(self):
        from unittest.mock import patch
        import timeline_review
        import review_server
        self.file.write_text(json.dumps(self.data))
        video = self.root / "episode_r2.mp4"
        video.touch()
        markers = self.root / "markers.json"
        markers.write_text("[]")
        args = ["timeline_review.py", str(video), str(markers), "--fps", "24000/1001",
                "--frames", "1439", "--start-timecode", "01:00:00:00"]
        info = dict(fps_exact="24000/1001", frames=1439, codec="h264", playable=True)
        with patch("sys.argv", args), patch.object(review_server, "FRAMEWORK", self.root), \
                patch.object(review_server, "probe", return_value=info), patch("builtins.print"):
            timeline_review.main()
            archive = self.root / "episode_r1.timeline.json"
            self.assertEqual(json.loads(archive.read_text()), self.data)
            published = self.file.read_bytes()
            self.assertEqual((self.root / "episode_r2.timeline.json").read_bytes(), published)
            markers.write_text(json.dumps(self.data["markers"]))
            with self.assertRaises(ValueError):
                timeline_review.main()
            self.assertEqual(self.file.read_bytes(), published)


if __name__ == "__main__":
    unittest.main()
