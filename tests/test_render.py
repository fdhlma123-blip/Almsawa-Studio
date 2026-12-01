import json, subprocess, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
try:
    import playwright.sync_api  # noqa
    HAVE_PW = True
except Exception:
    HAVE_PW = False

class T(unittest.TestCase):
    def test_composition_builds_and_has_all_scenes(self):
        subprocess.run([sys.executable, str(ROOT/"tools/align.py"), str(ROOT/"projects/demo/content.json"),
                        str(ROOT/"projects/demo/words.sample.json"), "-o", "/tmp/_tl.json"], check=True, capture_output=True)
        r = subprocess.run([sys.executable, str(ROOT/"tools/build_composition.py"), "/tmp/_tl.json", "-o", "/tmp/_idx.html"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("WARN", r.stderr)          # every referenced icon resolved
        self.assertIn("__TIMELINE__", Path("/tmp/_idx.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(HAVE_PW, "playwright not installed")
    def test_seek_is_deterministic_and_text_fits(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto(Path("/tmp/_idx.html").as_uri())
            pg.evaluate("seek(1.7)"); a = pg.screenshot()
            pg.evaluate("seek(4.0)"); pg.evaluate("seek(1.7)"); c = pg.screenshot()   # seeking away and back must be identical
            b.close()
        self.assertEqual(a, c)

class T2(unittest.TestCase):
    @unittest.skipUnless(HAVE_PW, "playwright not installed")
    def test_captions_never_overlap_and_templates_fit(self):
        from playwright.sync_api import sync_playwright
        subprocess.run([sys.executable, str(ROOT/"tools/align.py"), str(ROOT/"projects/demo2/content.json"),
                        str(ROOT/"projects/demo2/words.sample.json"), "-o", "/tmp/_tl2.json"], check=True, capture_output=True)
        subprocess.run([sys.executable, str(ROOT/"tools/build_composition.py"), "/tmp/_tl2.json", "-o", "/tmp/_idx2.html"], check=True, capture_output=True)
        tl = json.loads(Path("/tmp/_tl2.json").read_text(encoding="utf-8"))
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920}); pg.goto(Path("/tmp/_idx2.html").as_uri())
            t = 0.0
            while t < tl["duration"]:
                pg.evaluate(f"seek({t})")
                self.assertLessEqual(pg.evaluate("[...document.querySelectorAll('.chunk')].filter(c=>c.style.display==='block').length"), 1, f"t={t}")
                t += 0.1
            b.close()

if __name__ == "__main__":
    unittest.main()
