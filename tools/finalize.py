#!/usr/bin/env python3
"""Final audio mastering on the runner: voice (+ optional background music with ducking) -> loudness-normalized AAC.
Video stream is copied untouched.
usage: finalize.py raw.mp4 -o final.mp4 [--music music.mp3] [--music-gain 0.28] [--lufs -14]"""
import argparse, json, subprocess, sys


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path], capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def build_cmd(raw, out, music=None, gain=0.28, lufs=-14.0, dur=None):
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", raw]
    norm = f"loudnorm=I={lufs}:TP=-1.5:LRA=11"
    if music:
        cmd += ["-stream_loop", "-1", "-i", music]
        fc = (f"[0:a]asplit=2[vo][sc];[1:a]volume={gain}[mu];"
              f"[mu][sc]sidechaincompress=threshold=0.04:ratio=8:attack=20:release=450[duck];"
              f"[vo][duck]amix=inputs=2:duration=first:dropout_transition=0,{norm}[a]")
        cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-af", norm, "-map", "0:v", "-map", "0:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart"]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    return cmd + [out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw"); ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--music"); ap.add_argument("--music-gain", type=float, default=0.28); ap.add_argument("--lufs", type=float, default=-14.0)
    a = ap.parse_args()
    r = subprocess.run(build_cmd(a.raw, a.out, a.music, a.music_gain, a.lufs, duration(a.raw)), capture_output=True, text=True)
    if r.returncode:
        print(r.stderr, file=sys.stderr); sys.exit(r.returncode)
    print(f"finalize: {a.out} ({'with music' if a.music else 'voice only'})")


if __name__ == "__main__":
    main()
