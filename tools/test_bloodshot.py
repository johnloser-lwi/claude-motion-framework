"""Client-free checks. Run python3 tools/test_bloodshot.py."""
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import bloodshot_scene as bs
import check_scene
from bloodshot_render import scale_document


class BloodshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        guide = (bs.ROOT/"docs/BLOODSHOT.md").read_text()
        plan, scene, _ = re.findall(r"```json\n(.*?)\n```", guide, re.S)
        (self.d/"plan.json").write_text(plan)
        (self.d/"scene.json").write_text(scene)
        self.scene = bs.Scene(self.d)
        (self.d/"bloodshot.json").write_text(json.dumps(self.scene.doc))

    def test_gate(self):
        (self.d/"build.py").touch()
        self.assertEqual(check_scene.kind_of(self.d), "bloodshot")
        stamp = bs.inputs(self.d)
        (self.d/"check.json").write_text(json.dumps(dict(inputs=stamp,result="PASS")))
        self.assertTrue(check_scene.gate(self.d)[0])
        (self.d/"bloodshot.json").write_text("{}")
        self.assertFalse(check_scene.gate(self.d)[0])
        with self.assertRaises(ValueError):
            self.scene.measure(.1)

    def test_projection(self):
        with patch.object(bs,"cli"):
            self.assertEqual(self.scene.measure(.1), ([],[]))
            self.assertTrue(self.scene.measure(.4)[1])
        self.assertEqual(self.scene.peaks, {"pull":0})
        doc = scale_document(self.scene.doc,2)
        self.assertEqual(doc["size"], [1920,1080])
        self.assertEqual(doc["media"]["trace"]["commands"][-1], ["L",1480,320])
        self.assertEqual(doc["clips"][-1]["transform"]["tx"][-1]["value"],520)

    def test_wrap(self):
        with patch.object(bs,"advance",side_effect=lambda font,size,text: len(text)*10):
            self.scene.quote("q","plot","ab cd ef gh","test.ttf",16,[400,200],52,24,
                             "#ffffff",0,3,[12,0,"out","quote","words"])
        words = self.scene.doc["clips"][-4:]
        self.assertEqual([w["at"] for w in words],[0,3,6,9])
        self.assertEqual([w["transform"]["tx"] for w in words],[-95,-65,-95,-65])
        self.assertEqual([w["transform"]["ty"][0]["value"] for w in words],[-82,-82,-58,-58])


if __name__ == "__main__":
    unittest.main()
