"""Run with python3 tools/test_timeline_review.py. No network or client files."""
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from timeline_review import brand, context, load, normalize, timebase, timecode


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

    def test_local_tokens(self):
        (self.style / "style.css").write_text(
            ':root{--ink:#112233;--ground:#fffafa;--text:var(--ink);--accent:#123456}'
            '@font-face{font-family:Example;src:url("fonts/Body.ttf");font-weight:400}')
        (self.style / "fonts/Body.ttf").touch()
        values, fonts = brand(self.style, {"accent":"#321321"})
        self.assertEqual(values["ink"], "#112233")
        self.assertEqual(values["accent"], "#321321")
        self.assertEqual(fonts["400"].name, "Body.ttf")
        with self.assertRaises(ValueError):
            brand(self.style, {"fonts":{"400":"../style.css"}})


if __name__ == "__main__":
    unittest.main()
