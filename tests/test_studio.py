import json, shutil, sys, threading, unittest, urllib.request, urllib.error
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "studio")); sys.path.insert(0, str(ROOT / "tools"))
import server, transcribe, finalize, synth_words

NAME = "zz-test-proj"

def call(base, method, path, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()

class StudioAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.make_server(0); cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        shutil.rmtree(ROOT / "projects" / NAME, ignore_errors=True)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); shutil.rmtree(ROOT / "projects" / NAME, ignore_errors=True)

    def test_flow(self):
        self.assertEqual(call(self.base, "POST", "/api/projects", {"name": "Bad Name!"})[0], 400)
        c, b = call(self.base, "POST", "/api/projects", {"name": NAME}); self.assertEqual(c, 200)
        self.assertEqual(call(self.base, "POST", "/api/projects", {"name": NAME})[0], 400)        # duplicate
        c, b = call(self.base, "POST", f"/api/project/{NAME}/preview"); self.assertEqual(c, 200, b)
        r = json.loads(b); self.assertGreater(r["duration"], 1); self.assertTrue(r["words"])
        c, html = call(self.base, "GET", f"/preview/{NAME}/index.html"); self.assertEqual(c, 200); self.assertIn(b"__TIMELINE__", html)
        self.assertEqual(call(self.base, "PUT", f"/api/project/{NAME}/content", {"narration": 5, "scenes": []})[0], 400)
        c, b = call(self.base, "POST", f"/api/project/{NAME}/upload?kind=voice&filename=a.mp3", raw=b"ID3fake"); self.assertEqual(c, 200)
        self.assertEqual(json.loads(b)["voice"], "voice.mp3")
        self.assertEqual(call(self.base, "POST", f"/api/project/{NAME}/upload?kind=voice&filename=evil.exe", raw=b"x")[0], 400)
        c, b = call(self.base, "POST", f"/api/project/{NAME}/delete-media?kind=voice"); self.assertIsNone(json.loads(b)["voice"])
        self.assertEqual(call(self.base, "PUT", f"/api/project/{NAME}/brief", {"brief": "فكرة عن الأمان الرقمي"})[0], 200)
        self.assertEqual(json.loads(call(self.base, "GET", f"/api/project/{NAME}/state")[1])["brief"].strip(), "فكرة عن الأمان الرقمي")
        c, b = call(self.base, "POST", f"/api/project/{NAME}/direct?seed=3"); self.assertEqual(c, 200); self.assertTrue(json.loads(b)["scenes"])
        self.assertEqual(call(self.base, "PUT", f"/api/project/{NAME}/brief", {"brief": 5})[0], 400)

    def test_path_traversal_blocked(self):
        for p in ("/preview/demo/..%2F..%2Fstudio%2Fserver.py", "/outputs/..%2Fstudio%2Fserver.py", "/preview/..%2F/x", "/media/demo/..%2Fcontent"):
            self.assertIn(call(self.base, "GET", p)[0], (400, 404), p)

class Units(unittest.TestCase):
    def test_segments_to_words(self):
        seg = SimpleNamespace(words=[SimpleNamespace(word=" تحذف", start=0.5, end=0.9), SimpleNamespace(word=" ", start=1, end=1.1)])
        self.assertEqual(transcribe.segments_to_words([seg]), [{"id": "a0", "text": "تحذف", "start": 0.5, "end": 0.9}])

    def test_finalize_cmd_music_vs_plain(self):
        self.assertIn("sidechaincompress", " ".join(finalize.build_cmd("a.mp4", "b.mp4", music="m.mp3")))
        self.assertNotIn("sidechaincompress", " ".join(finalize.build_cmd("a.mp4", "b.mp4")))

    def test_synth_monotonic(self):
        w = synth_words.synth_words("اكتب النص هنا الآن")
        self.assertEqual(len(w), 4); self.assertTrue(all(a["end"] <= b["start"] for a, b in zip(w, w[1:])))

if __name__ == "__main__":
    unittest.main()
