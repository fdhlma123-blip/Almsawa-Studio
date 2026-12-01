#!/usr/bin/env python3
"""Word-level Arabic ASR with faster-whisper (runs on the GitHub runner, not on the phone).
usage: transcribe.py voice.mp3 -o words.json [--model small] [--language ar] [--prompt-from content.json]
Output: [{"id","text","start","end"}]  (same shape tools/align.py expects)"""
import argparse, json
from pathlib import Path


def segments_to_words(segments):
    out = []
    for seg in segments:
        for w in (getattr(seg, "words", None) or []):
            text = w.word.strip()
            if text:
                out.append({"id": f"a{len(out)}", "text": text, "start": round(float(w.start), 3), "end": round(float(w.end), 3)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio"); ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--model", default="small"); ap.add_argument("--language", default="ar")
    ap.add_argument("--prompt-from", help="content.json: its narration biases Whisper toward the intended spelling")
    a = ap.parse_args()
    prompt = None
    if a.prompt_from:
        prompt = json.loads(Path(a.prompt_from).read_text(encoding="utf-8")).get("narration")
    from faster_whisper import WhisperModel          # imported late: heavy, only needed on the runner
    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(a.audio, language=a.language, word_timestamps=True, vad_filter=True, initial_prompt=prompt)
    words = segments_to_words(segments)
    if not words:
        raise SystemExit("transcribe: no words recognised")
    Path(a.out).write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"transcribe: {len(words)} words -> {a.out}")


if __name__ == "__main__":
    main()
