"""Synthetic word timings so scenes can be previewed before a voice exists (evenly paced Arabic reading)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from arabic_norm import normalize, tokenize


def synth_words(narration, start=0.3):
    t, out = start, []
    for i, w in enumerate(tokenize(narration)):
        d = 0.18 + 0.045 * len(normalize(w))
        out.append({"id": f"a{i}", "text": w, "start": round(t, 3), "end": round(t + d, 3)})
        t += d + 0.04
    return out


if __name__ == "__main__":
    import argparse, json
    ap = argparse.ArgumentParser(); ap.add_argument("content"); ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    c = json.loads(Path(a.content).read_text(encoding="utf-8"))
    Path(a.out).write_text(json.dumps(synth_words(c["narration"]), ensure_ascii=False, indent=1), encoding="utf-8")
