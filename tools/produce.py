#!/usr/bin/env python3
"""End-to-end automatic production for one project:
brief.txt -> [LLM writer] narration -> TTS voice -> ASR word timing -> [LLM designer | rule director] scenes
-> timeline -> composition -> layout check/repair -> render -> audio master -> verify.
Every AI/network stage has a fallback so the run still ends with a finished video. Log: projects/<name>/build_log.json"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
import align, director as D, finalize, llm, llm_director as LD, synth_words as SW, tts
from arabic_norm import tokenize


def ffprobe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(r.stdout.strip())


def scaled_words(narration, duration):
    w = SW.synth_words(narration); end = w[-1]["end"] if w else 1
    f = max(0.5, (duration - 0.5) / end)
    return [{**x, "start": round(x["start"] * f, 3), "end": round(x["end"] * f, 3)} for x in w]


def get_words(project, voice, narration, mode, log):
    if mode == "auto":
        try:
            import faster_whisper  # noqa: F401
            out = project / "words.json"
            r = subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(voice), "-o", str(out), "--prompt-from", str(project / "content.json")], capture_output=True, text=True)
            if r.returncode == 0:
                return json.loads(out.read_text(encoding="utf-8")), "whisper"
            log.append("asr failed: " + r.stderr[-300:])
        except ImportError:
            log.append("asr: faster-whisper not installed")
    return scaled_words(narration, ffprobe_duration(voice)), "estimated"


def layout_issues(html, tl):
    from playwright.sync_api import sync_playwright
    from render_frames import LAYOUT_JS
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"]); pg = b.new_page(viewport={"width": tl["size"][0], "height": tl["size"][1]})
        pg.goto(Path(html).resolve().as_uri()); pg.evaluate("document.fonts.ready")
        for sc in tl["scenes"]:
            times = {round((sc["start"] + sc["end"]) / 2, 2)} | {round(min(e["start"] + e.get("duration", 0.8) + 0.3, sc["end"] - 0.05), 2) for e in sc["elements"]}
            for t in sorted(times):
                pg.evaluate(f"seek({t})")
                out += [{"scene": sc["scene"], "t": t, **x} for x in pg.evaluate(LAYOUT_JS)]
        b.close()
    return out


def shrink(content, scene_names, n):
    for sc in content["scenes"]:
        if sc["scene"] not in scene_names:
            continue
        for e in sc["elements"]:
            if e["type"] == "text": e["text"] = D.short(tokenize(e["text"]), n)
            elif e["type"] == "chat":
                for m in e["messages"]: m["text"] = D.short(tokenize(m["text"]), n + 2)
            elif e["type"] == "compare":
                for side in ("left", "right"): e[side]["text"] = D.short(tokenize(e[side]["text"]), n); e[side]["title"] = D.short(tokenize(e[side]["title"]), 2)
            elif e["type"] == "steps":
                for it in e["items"]: it["text"] = D.short(tokenize(it["text"]), max(2, n - 1))
            elif e["type"] == "stat": e["label"] = D.short(tokenize(e["label"]), n)


def produce(name, seed=None, llm_mode="auto", backend=None, tts_engine="auto", asr_mode="auto", scale=1.0, render=True, projects_dir=None):
    P = (Path(projects_dir) if projects_dir else ROOT / "projects") / name
    log, t0 = [], time.time()
    brief_f = P / "brief.txt"
    brief = brief_f.read_text(encoding="utf-8").strip() if brief_f.exists() else ""
    if not brief and (P / "content.json").exists():
        brief = json.loads((P / "content.json").read_text(encoding="utf-8")).get("narration", "")
    if not brief:
        raise SystemExit(f"produce: no brief.txt for project {name}")
    if seed is None:
        seed = int(hashlib.sha256((brief + os.environ.get("GITHUB_RUN_NUMBER", str(int(time.time())))).encode()).hexdigest()[:8], 16)
    log.append(f"seed {seed}")
    if backend is None and llm_mode != "off":
        mp = os.environ.get("LLM_MODEL") or llm.find_model(os.environ.get("LLM_DIR", str(Path.home() / "models")))
        if mp:
            try:
                backend = llm.LlamaBackend(mp, seed=seed % (2 ** 31))
                log.append(f"llm: {Path(mp).name}")
            except Exception as e:
                log.append(f"llm load failed: {type(e).__name__}: {e}")
        else:
            log.append("llm: no model found, rule-based director only")
    # 1 narration
    title, narration = name, brief
    if len(tokenize(brief)) < 50 and backend:
        w = LD.write_narration(backend, brief, seed, log)
        if w: title, narration = w
        else: log.append("writer failed; using brief as narration")
    else:
        log.append("brief treated as a finished script")
    if len(tokenize(narration)) < 5:
        raise SystemExit("produce: narration too short (write a longer idea)")
    (P / "narration.txt").write_text(narration, encoding="utf-8")
    content = {"title": title, "fps": 30, "size": [1080, 1920], "narration": narration, "scenes": []}
    (P / "content.json").write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    # 2 voice
    voice = tts.synthesize(narration, P / "voice", tts_engine, seed, log)
    # 3 timing
    words, asr_src = get_words(P, voice, narration, asr_mode, log)
    log.append(f"timing: {asr_src}")
    # 4 design
    if backend:
        scenes, plan = LD.design(backend, narration, seed, log)
        if plan: (P / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        scenes = D.direct(narration, seed)
    content["scenes"] = scenes
    # 5 timeline (fall back to estimated timing if ASR words barely match the script)
    try:
        tl = align.build(content, words)
        if len(tl["unmatched"]) / len(tl["words"]) > 0.25 and asr_src == "whisper":
            raise ValueError("ASR/script mismatch")
    except (ValueError, SystemExit) as e:
        log.append(f"alignment fallback to estimated timing ({e})")
        tl = align.build(content, scaled_words(narration, ffprobe_duration(voice)))
    # 6 composition + layout check/repair
    def build_html():
        (P / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
        r = subprocess.run([sys.executable, str(ROOT / "tools/build_composition.py"), str(P / "timeline.json"), "-o", str(P / "index.html")], capture_output=True, text=True)
        if r.returncode: raise RuntimeError(r.stderr)
        for line in r.stderr.splitlines(): log.append(line)
    build_html()
    for level, n in enumerate((5, 3, 2)):
        issues = layout_issues(P / "index.html", tl)
        if not issues: break
        bad = {i["scene"] for i in issues}; log.append(f"layout issues in {sorted(bad)}; shortening texts to {n} words")
        shrink(content, bad, n); tl = align.build(content, words if len(tl["unmatched"]) / len(tl["words"]) <= 0.25 else scaled_words(narration, ffprobe_duration(voice))); build_html()
    else:
        log.append("layout issues remain after repairs")
    (P / "content.json").write_text(json.dumps({**content, "auto": True, "seed": seed}, ensure_ascii=False, indent=2), encoding="utf-8")
    result = {"project": name, "seed": seed, "duration": tl["duration"], "scenes": [s["template"] for s in tl["scenes"]], "timing": asr_src}
    # 7 render + master + verify
    if render:
        raw = P / "final_raw.mp4"
        r = subprocess.run([sys.executable, str(ROOT / "tools/render_frames.py"), str(P / "index.html"), str(P / "timeline.json"), "--audio", str(voice), "--scale", str(scale), "-o", str(raw), "--no-sandbox"], capture_output=True, text=True)
        if r.returncode not in (0, 3): raise RuntimeError("render failed: " + r.stderr[-500:])
        music = next(iter(sorted(P.glob("music.*"))), None)
        fin = P / "final.mp4"
        subprocess.run(finalize.build_cmd(str(raw), str(fin), str(music) if music else None, dur=ffprobe_duration(raw)), check=True, capture_output=True)
        if scale == 1.0:
            v = subprocess.run([sys.executable, str(ROOT / "verify/verify_video.py"), str(fin), "--timeline", str(P / "timeline.json"), "--report", str(P / "report.json")], capture_output=True, text=True)
            result["verify_ok"] = v.returncode == 0
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.0", "-i", str(fin), "-frames:v", "1", str(P / "thumbnail.png")])
    result["log"] = log; result["seconds"] = round(time.time() - t0, 1)
    (P / "build_log.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--project", required=True); ap.add_argument("--seed", type=int)
    ap.add_argument("--llm", default="auto", choices=["auto", "off"]); ap.add_argument("--tts", default="auto"); ap.add_argument("--asr", default="auto", choices=["auto", "estimate"])
    ap.add_argument("--scale", type=float, default=1.0); ap.add_argument("--no-render", action="store_true"); a = ap.parse_args()
    res = produce(a.project, a.seed, a.llm, None, a.tts, a.asr, a.scale, not a.no_render)
    print(json.dumps({k: v for k, v in res.items() if k != "log"}, ensure_ascii=False)); print("\n".join(res["log"]))
