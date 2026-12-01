#!/usr/bin/env python3
"""Quality gate for the final MP4. Exit code 1 if any check fails.
usage: verify_video.py final.mp4 [--timeline timeline.json] [--report report.json]
Targets (edit in CONFIG): 1080x1920, 30fps, h264 + aac, loudness window, no black/freeze/silence."""
import argparse, json, re, subprocess, sys
from pathlib import Path

CONFIG = dict(width=1080, height=1920, fps=30, vcodec="h264", acodec="aac",
              lufs_min=-18.0, lufs_max=-12.0, duration_tol=0.15, sync_tol=0.10,
              black_max_total=0.5, freeze_max_total=1.0, silence_max_total=1.5)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path):
    r = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    return json.loads(r.stdout) if r.returncode == 0 else None


def total(pattern, text):
    return round(sum(float(x) for x in re.findall(pattern, text)), 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--timeline"); ap.add_argument("--report", default="report.json")
    ap.add_argument("--allow-no-voice", action="store_true", help="skip loudness/silence checks (preview renders without voice.wav)")
    a = ap.parse_args()
    C, checks = CONFIG, []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    p = Path(a.video)
    add("file_exists", p.exists() and p.stat().st_size > 0, str(p))
    info = probe(a.video) if p.exists() else None
    add("ffprobe_readable", info is not None)
    if info:
        v = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
        au = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
        num, den = (v.get("avg_frame_rate", "0/1").split("/") + ["1"])[:2]
        fps = float(num) / float(den or 1) if float(den or 1) else 0
        dur = float(info["format"].get("duration", 0))
        add("resolution", (v.get("width"), v.get("height")) == (C["width"], C["height"]), f"{v.get('width')}x{v.get('height')}")
        add("fps", abs(fps - C["fps"]) < 0.01, f"{fps:.3f}")
        add("video_codec", v.get("codec_name") == C["vcodec"], v.get("codec_name", "none"))
        add("pixel_format", v.get("pix_fmt") == "yuv420p", v.get("pix_fmt", "none"))
        add("audio_codec", au.get("codec_name") == C["acodec"], au.get("codec_name", "none"))
        if a.timeline:
            tl = json.loads(Path(a.timeline).read_text(encoding="utf-8"))
            add("duration_vs_timeline", abs(dur - tl["duration"]) <= C["duration_tol"], f"video {dur:.2f}s vs timeline {tl['duration']}s")
            warn = [e["id"] for s in tl["scenes"] for e in s["elements"] if e.get("warning")]
            add("anchors_in_scene_range", not warn, ",".join(warn))
        if au and not a.allow_no_voice:
            ad = float(au.get("duration", dur))
            add("av_duration_sync", abs(ad - float(v.get("duration", dur))) <= C["sync_tol"], f"a={ad:.2f}s v={v.get('duration')}s")
            r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", a.video, "-af", "loudnorm=print_format=json", "-vn", "-f", "null", "-"])
            m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', r.stderr)
            lufs = float(m.group(1)) if m else None
            add("loudness_lufs", lufs is not None and C["lufs_min"] <= lufs <= C["lufs_max"], f"{lufs}")
            r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", a.video, "-af", "silencedetect=n=-45dB:d=0.7", "-vn", "-f", "null", "-"])
            sil = total(r"silence_duration: ([\d.]+)", r.stderr)
            add("silence_total", sil <= C["silence_max_total"], f"{sil}s")
        r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", a.video, "-vf", "blackdetect=d=0.2:pix_th=0.10,freezedetect=n=-60dB:d=1.0", "-an", "-f", "null", "-"])
        black = total(r"black_duration:([\d.]+)", r.stderr)
        freeze = total(r"freeze_duration: ([\d.]+)", r.stderr)
        add("black_frames", black <= C["black_max_total"], f"{black}s")
        add("frozen_video", freeze <= C["freeze_max_total"], f"{freeze}s")
        r = run(["ffmpeg", "-v", "error", "-i", a.video, "-f", "null", "-"])
        add("decode_clean", r.returncode == 0 and not r.stderr.strip(), r.stderr.strip()[:200])

    Path(a.report).write_text(json.dumps({"video": a.video, "ok": all(c["ok"] for c in checks), "checks": checks}, ensure_ascii=False, indent=2), encoding="utf-8")
    for c in checks:
        print(("PASS " if c["ok"] else "FAIL ") + c["check"] + (f"  [{c['detail']}]" if c["detail"] else ""))
    sys.exit(0 if all(c["ok"] for c in checks) else 1)


if __name__ == "__main__":
    main()
