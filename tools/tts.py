#!/usr/bin/env python3
"""Arabic voice-over generation with fallbacks: edge-tts (free neural voices, needs internet) -> espeak-ng (local, robotic).
usage: tts.py narration.txt -o projects/x/voice [--engine auto|edge|espeak|mock] [--seed N]   (writes voice.mp3 or voice.wav)"""
import argparse, asyncio, shutil, subprocess, sys
from pathlib import Path

EDGE_VOICES = ["ar-SA-HamedNeural", "ar-EG-ShakirNeural", "ar-AE-HamdanNeural", "ar-SA-ZariyahNeural", "ar-EG-SalmaNeural"]


def _edge(text, out, voice, rate):
    import edge_tts
    asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(str(out)))
    if not out.exists() or out.stat().st_size < 2000:
        raise RuntimeError("edge-tts produced no audio")


def _espeak(text, out):
    if not shutil.which("espeak-ng"):
        raise RuntimeError("espeak-ng not installed")
    subprocess.run(["espeak-ng", "-v", "ar", "-s", "140", "-w", str(out), text], check=True, capture_output=True)


def _mock(text, out):
    n = max(1, len(text.split())); d = 0.38 * n
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=180:d={d:.2f}", "-ar", "24000", str(out)], check=True)


def synthesize(text, base, engine="auto", seed=0, log=None):
    log = log if log is not None else []
    base = Path(base); base.parent.mkdir(parents=True, exist_ok=True)
    for old in base.parent.glob(base.name + ".*"):
        old.unlink()
    order = {"auto": ["edge", "espeak"], "edge": ["edge", "espeak"], "espeak": ["espeak"], "mock": ["mock"]}[engine]
    for eng in order:
        try:
            if eng == "edge":
                out = base.with_suffix(".mp3"); voices = EDGE_VOICES[seed % len(EDGE_VOICES):] + EDGE_VOICES[:seed % len(EDGE_VOICES)]
                last = None
                for v in voices[:2]:                       # chosen voice first, then the next one if it fails
                    try:
                        _edge(text, out, v, "+0%"); log.append(f"tts: edge {v}"); return out
                    except Exception as e:
                        last = e
                raise last
            out = base.with_suffix(".wav")
            (_espeak if eng == "espeak" else _mock)(text, out)
            log.append(f"tts: {eng}"); return out
        except Exception as e:
            log.append(f"tts {eng} failed: {type(e).__name__}: {e}")
    raise RuntimeError("all TTS engines failed: " + "; ".join(log))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("text_file"); ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--engine", default="auto"); ap.add_argument("--seed", type=int, default=0); a = ap.parse_args()
    lg = []
    try:
        print(synthesize(Path(a.text_file).read_text(encoding="utf-8"), a.out, a.engine, a.seed, lg))
    finally:
        print("\n".join(lg), file=sys.stderr)
