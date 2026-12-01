#!/usr/bin/env python3
"""Deterministic frame capture: open index.html in headless Chromium, seek(t) per frame, pipe PNGs to FFmpeg.
usage: render_frames.py projects/demo/index.html projects/demo/timeline.json -o out.mp4 [--audio voice.wav] [--scale 0.5]
Also runs a layout check (text must stay inside the stage) and writes <out>.layout.json."""
import argparse, json, math, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

LAYOUT_JS = """() => { const out=[]; document.querySelectorAll('.el-text .fx, .chunk').forEach(n => {
  if (getComputedStyle(n).display==='none') return;
  const r=n.getBoundingClientRect(); const bad = r.left < -1 || r.right > 1081 || r.top < -1 || r.bottom > 1921;
  if (bad) out.push({cls:n.className, rect:[Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom)]}); }); return out; }"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html"); ap.add_argument("timeline"); ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--audio"); ap.add_argument("--scale", type=float, default=1.0, help="device scale (0.5 = fast 540x960 preview)")
    ap.add_argument("--no-sandbox", action="store_true"); ap.add_argument("--still", type=float, help="write PNG at this time and exit")
    a = ap.parse_args()
    tl = json.loads(Path(a.timeline).read_text(encoding="utf-8"))
    W, H = tl["size"]; fps = tl["fps"]; n = math.ceil(tl["duration"] * fps)
    args = ["--no-sandbox"] if a.no_sandbox else []
    layout_issues = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=args)
        pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=a.scale)
        pg.goto(Path(a.html).resolve().as_uri()); pg.evaluate("document.fonts.ready")
        if a.still is not None:
            pg.evaluate(f"seek({a.still})"); pg.screenshot(path=a.out); b.close(); return
        ow, oh = int(W * a.scale) // 2 * 2, int(H * a.scale) // 2 * 2
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-i", "-"]
        cmd += ["-i", a.audio] if a.audio else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        cmd += ["-vf", f"scale={ow}:{oh},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-r", str(fps),
                "-c:a", "aac", "-b:a", "160k", "-t", f"{tl['duration']:.3f}", "-movflags", "+faststart", a.out]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        check_every = max(1, fps // 2)
        for i in range(n):
            pg.evaluate(f"seek({i / fps:.5f})")
            if i % check_every == 0:
                layout_issues += [dict(t=round(i / fps, 2), **x) for x in pg.evaluate(LAYOUT_JS)]
            ff.stdin.write(pg.screenshot(type="png"))
        ff.stdin.close(); ff.wait(); b.close()
    Path(a.out + ".layout.json").write_text(json.dumps(layout_issues, ensure_ascii=False, indent=1))
    print(f"rendered {n} frames -> {a.out}; layout issues: {len(layout_issues)}")
    sys.exit(3 if layout_issues else 0)


if __name__ == "__main__":
    main()
