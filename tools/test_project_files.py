"""Client-free checks of the file layout and the clean-up. Run python3 tools/test_project_files.py."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import check_scene
import project_files as pf


class ProjectFilesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.trash = self.base / "trash"
        known = patch.object(pf, "KNOWN", self.base / "videos.json")
        known.start()
        self.addCleanup(known.stop)
        self.folder = self.base / "001 It's a (test) video"
        self.folder.mkdir()
        self.v, made = pf.new(self.folder)
        self.assertTrue(made)

    def scene(self, name="coach_quote"):
        """A scene with three delivered rounds, notes on each, the last note still open."""
        d = pf.new_scene(self.v, name)
        (d / "scene.json").write_text("{}")
        for i in (1, 2, 3):
            out = pf.output(d)
            self.assertEqual(out.name, f"{name}_r{i}.mov")
            out.write_bytes(b"x" * 1000)
            out.with_name(out.stem + ".review.json").write_text(json.dumps(dict(comments=[dict(resolved=i < 3)])))
            pf.record(d, out, "tools/bloodshot_render.py", ["--scale", 2])
        (d / "check.json").write_text(json.dumps(dict(result="PASS", inputs=check_scene.inputs_of(str(d), "bloodshot"))))
        return d

    def tidy(self, **kw):
        """Run the clean-up with a stand-in Trash inside the temporary folder."""
        def fake(cmd, **_):
            self.trash.mkdir(exist_ok=True)
            for p in map(Path, cmd[1:]):
                p.rename(self.trash / f"{len(list(self.trash.iterdir()))}-{p.name}")
        text = io.StringIO()
        with patch.object(pf.subprocess, "run", side_effect=fake), contextlib.redirect_stdout(text):
            pf.tidy(self.v, **kw)
        return text.getvalue()

    def left(self):
        return sorted(str(p.relative_to(self.v.renders)) for p in self.v.renders.rglob("*") if p.is_file())

    def test_layout(self):
        self.assertFalse(pf.new(self.folder / pf.MOTION)[1])
        self.assertEqual(pf.known(), [self.v.motion])
        d = pf.new_scene(self.v, "coach_quote")
        for p in (self.folder, self.v.renders, d, d / "plan.json"):
            self.assertEqual(pf.video_of(p).motion, self.v.motion)
        self.assertIsNone(pf.scene_video(self.v.scenes))
        self.assertIsNone(pf.scene_video(pf.KIT / "project" / "x"))
        self.assertEqual(pf.style_dir(d), self.v.style)
        self.assertEqual(pf.style_dir(pf.KIT / "project" / "x"), pf.KIT / "style")
        for bad in ("Coach Quote", "coach_r2", "../x", "coach_quote"):
            with self.assertRaises(ValueError):
                pf.new_scene(self.v, bad)
        pf.new_scene(self.v, "year3")
        for bad in (pf.KIT / "project", pf.KIT, Path.home(), self.base / "missing"):
            with self.assertRaises(ValueError):
                pf.new(bad)

    def test_names(self):
        d = self.scene()
        for p in self.v.renders.glob("*.mov"):
            p.unlink()
        self.assertEqual(pf.output(d).name, "coach_quote_r4.mov")          # a number is never used twice
        self.assertEqual(pf.output(d, "coach_quote_r3"), self.v.renders / "coach_quote_r3.mov")
        self.assertEqual(pf.output(d, suffix=".mp4", preview=True), self.v.previews / "coach_quote_r1.mp4")
        for bad in ("Coach_final", "other_r1.mov", "coach_quote"):
            with self.assertRaises(ValueError):
                pf.output(d, bad)

    def test_self_contained(self):
        d = self.scene()
        inside = self.folder / "Footages" / "Sam's (new) clip.mov"
        outside, render = self.base / "logo.png", self.v.renders / "still.png"
        for p in (inside, outside, render):
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(b"x")
        use = lambda p: (d / "scene.json").write_text(json.dumps(dict(media=dict(a=str(p)))))
        use(inside)
        self.assertEqual(len(pf.used_files(d)), 1)
        self.assertEqual(pf.outside_files(d), [])
        for p, word in ((outside, "outside"), (self.base / "gone.png", "missing"), (render, "deleted")):
            use(p)
            self.assertIn(word, pf.outside_files(d)[0])
        with self.assertRaises(ValueError):
            self.tidy(apply=True)
        (d / "scene.json").write_text("{}")
        (d / "build.py").write_text(f'a = "{outside}"\n')
        self.assertEqual(len(pf.outside_files(d)), 1)
        self.assertEqual(Path(pf.keep_asset(d, outside)), d / "assets" / "logo.png")

    def test_tidy(self):
        d = self.scene()
        r = self.v.renders
        for p in (r / "Episode_r1.mp4", r / "Episode_r2.mp4", r / "timeline.json", self.v.previews / "a.png",
                  r / "from client.pdf", d / "coach_quote.blend1"):
            p.write_bytes(b"x")
        (r / "coach_quote_r3.review" / "files").mkdir(parents=True)
        for i in (1, 2):
            (r / f"Episode_r{i}.timeline.json").write_text(json.dumps(dict(video=f"Episode_r{i}.mp4")))
        before = self.left()
        text = self.tidy()
        self.assertEqual(self.left(), before)
        self.assertIn("1 review note(s) are still open", text)
        self.assertIn("Nothing was changed", text)
        self.tidy(apply=True)
        self.assertEqual(self.left(), ["Episode_r2.mp4", "Episode_r2.timeline.json", "coach_quote_r3.mov",
                                       "from client.pdf"])
        self.assertFalse((d / "coach_quote.blend1").exists())
        self.assertTrue((d / "scene.json").exists() and (d / "render.json").exists())

    def test_tidy_all(self):
        d, second = self.scene(), self.scene("intro")
        (self.v.renders / "Episode_r1.mp4").write_bytes(b"x")
        later = time.time() + 5
        os.utime(second / "scene.json", (later, later))                     # edited after its render
        text = self.tidy(everything=True, apply=True)
        self.assertEqual(self.left(), ["Episode_r1.mp4", "intro_r3.mov"])
        self.assertIn("changed after its last render", text)
        self.assertEqual(pf.output(d).name, "coach_quote_r4.mov")

    def test_running_render(self):
        d = self.scene()
        job = pf.work_dir(d, "unused")
        self.assertEqual(job.parent, self.v.work)
        (job / "raw.mov").write_bytes(b"x")
        with self.assertRaises(ValueError):
            self.tidy(apply=True)
        self.assertTrue((self.v.renders / "coach_quote_r1.mov").exists())

    def test_links_are_never_followed(self):
        self.scene()
        away = self.base / "elsewhere"
        away.mkdir()
        for n in ("x_r1.mov", "x_r2.mov"):
            (away / n).write_bytes(b"x")
        (self.v.renders / "linked").symlink_to(away)
        self.tidy(apply=True)
        self.assertEqual(len(list(away.iterdir())), 2)
        self.assertTrue((self.v.renders / "linked").is_symlink())

    def test_missing_renders_come_back_under_their_name(self):
        d = self.scene()
        (self.v.renders / "coach_quote_r3.mov").unlink()
        calls = []
        done = lambda c, **_: calls.append(c) or subprocess.CompletedProcess(c, 0)
        with patch.object(pf.subprocess, "run", side_effect=done):
            pf.render(self.v, [], missing=True)
        self.assertEqual(calls, [[sys.executable, str(pf.KIT / "tools/bloodshot_render.py"), str(d),
                                  "coach_quote_r3", "--scale", "2"]])


if __name__ == "__main__":
    unittest.main()
