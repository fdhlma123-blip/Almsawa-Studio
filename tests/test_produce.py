import json, re, shutil, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import llm, llm_director as LD, produce, svg_safe, director as D

GOOD_SVG = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><path d="M8 12h8M12 8v8"/></svg>'
BAD_SVG = '<svg viewBox="0 0 24 24"><script>alert(1)</script></svg>'

def designer(bad_first=False, svg=GOOD_SVG):
    state = {"n": 0}
    def reply(system, user, schema):
        state["n"] += 1
        sents = [(int(a), int(b), int(c)) for a, b, c in re.findall(r"S(\d+) \[words (\d+)-(\d+)\]", user)]
        tpls = ["icon-statement", "statistics", "comparison", "steps", "chat-ui", "phone-ui", "big-statement"]
        scenes = []
        for i, (sid, w1, w2) in enumerate(sents):
            sc = dict(first_sentence=sid, last_sentence=sid, template=tpls[i % len(tpls)], headline="عنوان المشهد رقم %d" % (i + 1),
                      icon="custom" if i == 0 else "rocket", custom_svg=svg if i == 0 else "", anchor_word=w1 + 1,
                      stat_value=90, stat_suffix="%", stat_label="توفير الوقت",
                      compare_left_title="القديم", compare_left_text="بطيء ومكلف", compare_right_title="الجديد", compare_right_text="سريع ومجاني",
                      chat_me="كيف أبدأ؟", chat_them="ابدأ الآن بخطوة واحدة", steps=[{"text": "فكرة", "icon": "bulb", "anchor_word": w1}, {"text": "تنفيذ", "icon": "code", "anchor_word": w1 + 1}],
                      transition="wipe_custom", transition_color="#ff00aa", transition_direction="up", camera="push_in",
                      shapes=[{"kind": "ring", "x": 20, "y": 30, "size": 400, "speed": 0.5}])
            scenes.append(sc)
        if bad_first and state["n"] == 1:
            scenes[0]["first_sentence"] = 2          # violates contiguity -> must trigger a repair round
        return {"title": "t", "palette": "ocean", "scenes": scenes}
    return reply

NARR = "هل تريد بناء متجر إلكتروني؟ نوفر لك الأمان والسرعة والدعم. تسعون بالمئة من عملائنا راضون. القديم بطيء بينما الجديد سريع جدا. ابدأ اليوم وأطلق متجرك."

class LLMDirector(unittest.TestCase):
    def test_repair_loop_and_custom_svg(self):
        log = []; be = llm.MockBackend([designer(bad_first=True)])
        scenes, plan = LD.design(be, NARR, 1, log)
        self.assertIsNotNone(plan); self.assertEqual(len(be.calls), 2)                       # 1 rejected + 1 accepted
        self.assertTrue(any("rejected" in l for l in log))
        self.assertIn("svg", scenes[0]["elements"][0])                                        # model-drawn icon accepted
        self.assertEqual(scenes[0]["transition_out"]["color"], "#ff00aa")                     # model-parametrised transition
        self.assertEqual({s["template"] for s in scenes} <= set(D.TEMPLATES), True)

    def test_unsafe_svg_is_dropped(self):
        log = []; scenes, _ = LD.design(llm.MockBackend([designer(svg=BAD_SVG)]), NARR, 1, log)
        self.assertTrue(any("svg rejected" in l for l in log))
        self.assertNotIn("svg", scenes[0]["elements"][0]); self.assertIn("asset", scenes[0]["elements"][0])

    def test_total_failure_falls_back_to_rules(self):
        log = []; scenes, plan = LD.design(llm.MockBackend([RuntimeError("model crashed")]), NARR, 1, log)
        self.assertIsNone(plan); self.assertGreaterEqual(len(scenes), 3); self.assertTrue(any("falling back" in l for l in log))

    def test_writer(self):
        ok = {"title": "x", "narration": "جملة " * 40}
        self.assertEqual(LD.write_narration(llm.MockBackend([ok]), "فكرة", 1, [])[0], "x")
        self.assertIsNone(LD.write_narration(llm.MockBackend([{"title": "x", "narration": "قصير"}]), "فكرة", 1, []))

class Variation(unittest.TestCase):
    def test_different_seeds_give_different_videos(self):
        a, b = D.direct(NARR, seed=1), D.direct(NARR, seed=2)
        self.assertNotEqual(json.dumps(a), json.dumps(b))

class EndToEnd(unittest.TestCase):
    def test_full_pipeline_with_mocks(self):
        try:
            import playwright  # noqa
        except ImportError:
            self.skipTest("playwright missing")
        d = Path(tempfile.mkdtemp())
        try:
            (d / "demo").mkdir(); (d / "demo/brief.txt").write_text("فكرة: فيديو عن بناء متجر إلكتروني", encoding="utf-8")
            be = llm.MockBackend([{"title": "متجرك", "narration": NARR}, designer()])
            def two(system, user, schema):                      # writer reply first, designer afterwards
                return {"title": "متجرك", "narration": NARR} if "title" in schema["properties"] and "narration" in schema["properties"] else designer()(system, user, schema)
            res = produce.produce("demo", seed=5, backend=llm.MockBackend([two]), tts_engine="mock", asr_mode="estimate", scale=0.3, projects_dir=d)
            self.assertTrue((d / "demo/final.mp4").exists()); self.assertTrue((d / "demo/build_log.json").exists())
            self.assertGreaterEqual(len(res["scenes"]), 4); self.assertIn("steps", res["scenes"])
        finally:
            shutil.rmtree(d, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
