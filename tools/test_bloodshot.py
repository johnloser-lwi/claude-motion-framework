"""Client-free checks. Run python3 tools/test_bloodshot.py."""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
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
        plan, scene, self.wash = re.findall(r"```json\n(.*?)\n```", guide, re.S)[:3]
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

    def test_filled_path_and_scaled_text(self):
        doc = self.scene.doc
        doc["media"].update(area=dict(type="path",viewbox=[960,540],fill="#ffffff",commands=[["M",200,200],["C",250,200,300,250,300,300],["L",200,300],["Z"]]))
        doc["clips"].append(dict(id="area",src="area",at=0,duration=90,track=9,audio=False,rect=[0,0,960,540],**{"in":0}))
        (self.d/"bloodshot.json").write_text(json.dumps(doc))
        with patch.object(bs,"cli"):
            self.assertEqual(self.scene.measure(.1)[1], [])
        self.assertEqual(scale_document(doc,2)["media"]["area"]["commands"][1], ["C",500,400,600,500,600,600])
        self.assertEqual(scale_document(doc,2)["media"]["area"]["commands"][-1], ["Z"])

    def test_over_aroll(self):
        plan = json.loads((self.d/"plan.json").read_text())
        def result(**change):
            (self.d/"plan.json").write_text(json.dumps(dict(plan, camera=[], **change)))
            still = self.scene.measure(.1)[0] or [5]
            with patch.object(bs.Scene,"measure",return_value=(still,[])), \
                 patch.object(sys,"argv",["check_scene.py",str(self.d)]), contextlib.redirect_stdout(io.StringIO()):
                try:
                    check_scene.main()
                except SystemExit:
                    pass
            return {r["id"]: r["status"] for r in json.loads((self.d/"check.json").read_text())["rules"]}
        spec = json.loads((self.d/"scene.json").read_text())
        (self.d/"scene.json").write_text(json.dumps(dict(spec, moves=[])))
        (self.d/"bloodshot.json").write_text(json.dumps(bs.Scene(self.d).doc))
        self.scene = bs.Scene(self.d)
        with patch.object(bs,"cli"):
            self.assertEqual(result()["PLAN"], "FAIL")
            self.assertEqual(result(over_aroll="yes")["PLAN"], "FAIL")
            self.assertEqual(result(over_aroll=True)["STILL"], "PASS")

    def test_color_matching(self):
        shades = ["#122F45","#102B3F","#0F2739"]
        for color, opacity, over in (("#38DDE2",.14,shades), ("#FFFFFF",.5,"#102B3F"), ("#000000",.3,["#F4F4F4"]),
                                     ("#C0392B",.6,"#FFFFFF"), ("#FFFFFF",.2,"#000000"), ("#F2B705",1,shades)):
            fill, fade = bs.glaze(color, opacity, over)
            self.assertEqual(fade(0), 0)
            steps = [fade(opacity*i/20) for i in range(21)]
            self.assertEqual(steps, sorted(steps))
            for ground in [over] if isinstance(over,str) else over:
                for g, f, c in zip(bs.rgb(ground), bs.rgb(fill), bs.rgb(color)):
                    shown = bs.screen(bs.light(g)*(1-fade(opacity))+bs.light(f)*fade(opacity))
                    self.assertLess(abs(shown-(g*(1-opacity)+c*opacity))*255, 2)
        self.assertEqual(bs.glaze("#F2B705",1,shades)[0], "#F2B705")
        # In a scene: the entrance ends on the matched opacity and other layers keep their values.
        self.scene.layer("wash", dict(type="solid",color="#38DDE2"), over=shades, rect=[0,0,100,100],
                         transform=dict(opacity=.14), entrance=[10,0,"out","fill","block"])
        fill, fade = bs.glaze("#38DDE2", .14, shades)
        self.assertEqual(self.scene.doc["media"]["wash"]["color"], fill)
        self.assertAlmostEqual(self.scene.doc["clips"][-1]["transform"]["opacity"][-1]["value"], fade(.14), 6)
        # The guide's own example
        area = bs.resolve(json.loads(self.wash), dict(accent="#38DDE2",gain=10))
        self.scene.layer(**area)
        self.assertEqual(self.scene.doc["media"]["area"]["fill"], fill)
        with self.assertRaises(ValueError):
            self.scene.layer("photo", dict(type="gradient",**{"from":"#000000","to":"#ffffff"}), over=shades, rect=[0,0,9,9])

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
