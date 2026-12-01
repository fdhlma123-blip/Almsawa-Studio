import json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from arabic_norm import normalize
import align

class T(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("تَخَيَّل"), normalize("تخيل"))
        self.assertEqual(normalize("أنك"), normalize("انك"))
        self.assertEqual(normalize("إلى،"), "الي")
        self.assertEqual(normalize("١٢"), "12")

    def _tl(self, asr=None):
        c = json.loads((ROOT / "projects/demo/content.json").read_text(encoding="utf-8"))
        a = asr or json.loads((ROOT / "projects/demo/words.sample.json").read_text(encoding="utf-8"))
        return align.build(c, a)

    def test_anchors_follow_voice(self):
        tl = self._tl(); el = {e["id"]: e for s in tl["scenes"] for e in s["elements"]}
        self.assertAlmostEqual(el["phone"]["start"], 1.95)   # هاتفك
        self.assertAlmostEqual(el["t1"]["start"], 0.90)      # تحذف
        self.assertAlmostEqual(el["ic"]["start"], 1.00)      # تحذف + 0.1

    def test_changing_voice_moves_animation(self):
        a = json.loads((ROOT / "projects/demo/words.sample.json").read_text(encoding="utf-8"))
        for w in a: w["start"] += 1; w["end"] += 1
        el = {e["id"]: e for s in self._tl(a)["scenes"] for e in s["elements"]}
        self.assertAlmostEqual(el["t1"]["start"], 1.90)

    def test_missing_asr_word_is_interpolated(self):
        a = [w for w in json.loads((ROOT / "projects/demo/words.sample.json").read_text(encoding="utf-8")) if w["text"] != "تكتشف"]
        tl = self._tl(a); self.assertEqual(len(tl["unmatched"]), 1)
        w = tl["words"][8 - 1]
        self.assertTrue(3.30 <= w["start"] < w["end"] <= 3.86)

if __name__ == "__main__":
    unittest.main()
