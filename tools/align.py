#!/usr/bin/env python3
"""Build timeline.json from content.json + ASR words.json.

Script text is the source of truth for display; ASR (Whisper) only supplies time.
Anchors: "at": {"word": "تحذف", "nth": 1, "offset": -0.1} | {"word_id": "w14"} | {"time": 3.2}

usage: align.py content.json words.json -o timeline.json
words.json: [{"id","text","start","end"}, ...]  (HyperFrames transcribe shape)
"""
import argparse, copy, difflib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from arabic_norm import normalize, tokenize


def align_words(script_tokens, asr):
    s_norm = [normalize(t) for t in script_tokens]
    a_norm = [normalize(w["text"]) for w in asr]
    sm = difflib.SequenceMatcher(a=s_norm, b=a_norm, autojunk=False)
    out = [None] * len(script_tokens)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and (i2 - i1) == (j2 - j1)):
            for k in range(i2 - i1):
                a = asr[j1 + k]
                out[i1 + k] = (a["start"], a["end"], tag == "equal")
    known = [i for i, v in enumerate(out) if v]
    if not known:
        raise SystemExit("align: no script word could be matched to ASR output")
    t_end = out[known[-1]][1]
    n = len(out)
    i = 0
    while i < n:                       # fill each run of unmatched words by even split
        if out[i]:
            i += 1; continue
        j = i
        while j < n and not out[j]:
            j += 1
        a = out[i - 1][1] if i > 0 else 0.0
        b = out[j][0] if j < n else t_end
        step = (b - a) / (j - i)
        for k in range(i, j):
            out[k] = (a + step * (k - i), a + step * (k - i + 1), False)
        i = j
    return [{"id": f"w{i+1}", "text": tok, "start": round(out[i][0], 3),
             "end": round(out[i][1], 3), "matched": out[i][2]} for i, tok in enumerate(script_tokens)]


def resolve(at, words, rng):
    off = float(at.get("offset", 0.0))
    if "time" in at:
        return round(float(at["time"]) + off, 3)
    if "word_id" in at:
        w = next((w for w in words if w["id"] == at["word_id"]), None)
        if not w:
            raise ValueError(f"unknown word_id {at['word_id']}")
        return round(w["start"] + off, 3)
    if "word" in at:
        target = normalize(at["word"])
        cands = [w for w in words if normalize(w["text"]) == target]
        inside = [w for w in cands if rng[0] <= w["start"] <= rng[1]] or cands
        if not inside:
            raise ValueError(f"word not found in narration: {at['word']}")
        nth = int(at.get("nth", 1)) - 1
        return round(inside[min(nth, len(inside) - 1)]["start"] + off, 3)
    raise ValueError(f"bad anchor: {at}")


def build(content, asr):
    words = align_words(tokenize(content["narration"]), asr)
    ids = {w["id"]: w for w in words}
    total = max(w["end"] for w in words)
    scenes = []
    for sc in content["scenes"]:
        v = sc.get("voice", {})
        s0 = ids[v["from_word"]]["start"] if "from_word" in v else 0.0
        s1 = ids[v["to_word"]]["end"] if "to_word" in v else total
        pad = float(sc.get("tail", 0.3))
        sc2 = copy.deepcopy(sc)
        sc2["start"], sc2["end"] = round(s0, 3), round(s1 + pad, 3)
        for el in sc2.get("elements", []):
            el["start"] = resolve(el.get("at", {"time": s0}), words, (s0, s1))
            el.setdefault("duration", 0.8)
            for it in el.get("items", []):
                it["start"] = resolve(it.get("at", {"time": el["start"]}), words, (s0, s1))
            if el["start"] < s0 - 0.5 or el["start"] > s1 + pad:
                el["warning"] = "anchor outside scene range"
        scenes.append(sc2)
    for cur, nxt in zip(scenes, scenes[1:]):      # scenes must never overlap on screen
        if cur["end"] > nxt["start"]:
            cur["end"] = nxt["start"]
    return {"fps": content.get("fps", 30), "size": content.get("size", [1080, 1920]),
            "duration": round(max(s["end"] for s in scenes), 3), "words": words, "scenes": scenes,
            "unmatched": [w["id"] for w in words if not w["matched"]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("content"); ap.add_argument("words"); ap.add_argument("-o", "--out", default="timeline.json")
    a = ap.parse_args()
    content = json.loads(Path(a.content).read_text(encoding="utf-8"))
    asr = json.loads(Path(a.words).read_text(encoding="utf-8"))
    if isinstance(asr, dict):
        asr = asr.get("words", asr)
    tl = build(content, asr)
    Path(a.out).write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
    um, tot = len(tl["unmatched"]), len(tl["words"])
    print(f"timeline: {tot} words, {um} interpolated, duration {tl['duration']}s")
    if um / tot > 0.25:
        print("WARNING: >25% of words unmatched; check ASR model/language", file=sys.stderr); sys.exit(2)


if __name__ == "__main__":
    main()
