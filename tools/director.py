#!/usr/bin/env python3
"""Rule-based Arabic "auto director": narration -> content.json (scenes, icons, shapes, transitions).
Needs no model and no network. Also the safety net behind the LLM director (llm_director.py).
usage: director.py content.json [--seed N] [--if-empty]   (fills content["scenes"] in place)"""
import argparse, json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from arabic_norm import normalize, tokenize

ICON_DIR = Path(__file__).resolve().parent.parent / "assets/icons/local"
PALETTES = {"gold": ["#ffb400", "#36d1dc", "#ff5470", "#7cf29c"], "ocean": ["#36d1dc", "#5b86e5", "#7cf29c", "#ffb400"],
            "sunset": ["#ff7a59", "#ffb400", "#ff5470", "#c77dff"], "mint": ["#7cf29c", "#36d1dc", "#ffd166", "#ff5470"]}
TEMPLATES = ["big-statement", "icon-statement", "phone-ui", "chat-ui", "statistics", "comparison", "steps"]
TRANSITIONS = ["flash_white", "wipe_accent", "dip_color", "wipe_dark", "fade_black"]
CAMERAS = ["push_in", "pull_out", "none"]
GENERIC = ["bulb", "star", "bolt", "target", "globe", "check"]

# keyword stem (normalized) -> icon. Matching: word (minus common prefixes) starts with the stem.
KEYWORDS = {
 "هاتف": "phone", "جوال": "phone", "موبايل": "phone", "تطبيق": "phone", "بحث": "search", "ابحث": "search", "اكتشف": "search",
 "وقت": "clock", "ساعه": "clock", "ساعات": "clock", "دقيقه": "clock", "يوم": "calendar", "تاريخ": "calendar", "موعد": "calendar",
 "سريع": "bolt", "سرعه": "bolt", "فورا": "bolt", "طاقه": "bolt", "امان": "shield", "حمايه": "shield", "آمن": "shield", "خصوصيه": "shield",
 "قفل": "lock", "سري": "lock", "كلمه": "lock", "كود": "code", "برمج": "code", "مبرمج": "code", "سحابه": "cloud", "خادم": "cloud", "رفع": "cloud",
 "مال": "coin", "ربح": "coin", "دخل": "coin", "سعر": "coin", "تكلف": "coin", "مجان": "coin", "دولار": "coin", "اسعار": "coin",
 "نمو": "chart", "ارتفع": "chart", "زياده": "chart", "احصاء": "chart", "مبيعات": "chart", "ارباح": "chart", "تقرير": "chart",
 "مستخدم": "user", "عميل": "user", "عملاء": "user", "شخص": "user", "فريق": "user", "ناس": "user", "موظف": "user",
 "فكره": "bulb", "ابتكار": "bulb", "ابداع": "bulb", "ذكاء": "bulb", "حل": "bulb", "صاروخ": "rocket", "اطلق": "rocket", "انطلاق": "rocket", "ابدا": "rocket",
 "رساله": "message", "دردشه": "message", "سوال": "message", "اسال": "message", "مساعد": "message", "نجم": "star", "افضل": "star", "جوده": "star", "تقييم": "star",
 "احذف": "trash", "حذف": "trash", "امسح": "trash", "صوره": "camera", "صور": "camera", "كاميرا": "camera", "فيديو": "play", "شاهد": "play",
 "ملف": "folder", "مجلد": "folder", "مستند": "folder", "تحميل": "download", "نزل": "download", "حمل": "download",
 "انترنت": "globe", "موقع": "globe", "عالم": "globe", "عالمي": "globe", "اعدادات": "sliders", "ضبط": "sliders", "اداه": "sliders", "ادوات": "sliders",
 "قلب": "heart", "حب": "heart", "اعجاب": "heart", "نجاح": "check", "ناجح": "check", "تم": "check", "خطر": "warning", "تحذير": "warning", "خطا": "warning", "مشكل": "warning",
 "حاسوب": "laptop", "كمبيوتر": "laptop", "لابتوب": "laptop", "هدف": "target", "استهدف": "target",
}
PHONE_STEMS = ("هاتف", "جوال", "موبايل", "تطبيق")
PAIRS = [("قديم", "جديد"), ("قبل", "بعد"), ("بطيء", "سريع"), ("بطيئه", "سريعه"), ("صعب", "سهل"), ("مكلف", "مجان"), ("تقليدي", "حديث"), ("تقليديه", "حديثه")]
CTA = ("ابدا", "اشترك", "تابع", "جرب", "حمل", "انضم", "اطلب", "سجل", "زر", "اضغط", "لا تنس", "شارك", "اطلق")
QUESTION = ("هل", "كيف", "لماذا", "ماذا", "ما", "متى", "اين", "من", "كم")
PERCENT = tuple(normalize(x) for x in ("بالمئة", "بالمائة", "في المئة", "نسبة", "بالمية"))
_N = lambda d: {normalize(k): v for k, v in d.items()}
UNITS = _N({"واحد": 1, "اثنان": 2, "اثنين": 2, "ثلاثة": 3, "ثلاث": 3, "أربعة": 4, "أربع": 4, "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6,
            "سبعة": 7, "سبع": 7, "ثمانية": 8, "ثماني": 8, "تسعة": 9, "تسع": 9, "عشرة": 10, "عشر": 10})
TENS = _N({"عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "أربعون": 40, "أربعين": 40, "خمسون": 50, "خمسين": 50,
           "ستون": 60, "ستين": 60, "سبعون": 70, "سبعين": 70, "ثمانون": 80, "ثمانين": 80, "تسعون": 90, "تسعين": 90})
HUND = _N({"مئة": 100, "مائة": 100, "ميه": 100})
MULT = _N({"ألف": 1000, "الاف": 1000, "آلاف": 1000, "مليون": 1000000, "ملايين": 1000000})


def strip_punct(t):
    return re.sub(r"^[\W_]+|[\W_]+$", "", t)


def variants(word):
    w = normalize(word); out = {w}
    for _ in range(2):
        for v in list(out):
            for pre in ("و", "ف", "ب", "ل", "ك", "وال", "بال", "لل", "فال", "كال", "ال"):
                if v.startswith(pre) and len(v) - len(pre) >= 3:
                    out.add(v[len(pre):])
    return out


def find_icon(words, used=()):
    for w in words:
        vs = variants(w)
        for stem, icon in KEYWORDS.items():
            if icon in used:
                continue
            if any(v.startswith(stem) for v in vs):
                return icon
    return None


def split_sentences(narration):
    parts = [p.strip() for p in re.split(r"(?<=[.!?؟!\n؛])\s+|\n+", narration) if p.strip()]
    return parts or [narration.strip()]


def sentence_table(narration):
    """[{id, text, tokens, first, last}] with 1-based global word ids consistent with tokenize()."""
    out, n = [], 0
    for i, s in enumerate(split_sentences(narration)):
        toks = tokenize(s)
        if not toks:
            continue
        out.append({"id": i + 1, "text": s, "tokens": toks, "first": n + 1, "last": n + len(toks)})
        n += len(toks)
    return out


def parse_number(tokens):
    """-> (value, start_idx, end_idx_exclusive, percent) for the first number in tokens, else None."""
    norm = [normalize(strip_punct(t)) for t in tokens]
    for i, w in enumerate(norm):
        if re.fullmatch(r"\d+", w):
            j = i + 1
            return int(w), i, j, any(x.startswith(PERCENT) for x in norm[j:j + 2]) or "%" in tokens[i] or any("%" in t for t in tokens[j:j + 1])
    def val(w):
        w = w[1:] if w.startswith("و") and w[1:] in {**UNITS, **TENS, **HUND, **MULT} else w
        return UNITS.get(w) or TENS.get(w) or HUND.get(w) or MULT.get(w) and ("m", MULT[w]) or None
    for i, w in enumerate(norm):
        if val(w) is None:
            continue
        total = cur = 0; j = i
        while j < len(norm) and val(norm[j]) is not None:
            v = val(norm[j])
            if isinstance(v, tuple):
                total += (cur or 1) * v[1]; cur = 0
            elif v == 100:
                cur = (cur or 1) * 100
            else:
                cur += v
            j += 1
        total += cur
        pct = any(norm[k].startswith(PERCENT) for k in range(j, min(j + 2, len(norm))))
        return total, i, j, pct
    return None


def find_pair(tokens):
    norm = [list(variants(t)) for t in tokens]
    for a, b in PAIRS:
        ia = next((i for i, vs in enumerate(norm) if any(v.startswith(normalize(a)) for v in vs)), None)
        ib = next((i for i, vs in enumerate(norm) if i != ia and ia is not None and i > ia and any(v.startswith(normalize(b)) for v in vs)), None)
        if ia is not None and ib is not None:
            return ia, ib
    return None


def short(tokens, n):
    toks = [strip_punct(t) for t in tokens[:n]]
    toks = [t for t in toks if t]
    return " ".join(toks)


def make_shapes(rng, accent_count=4):
    kinds = ["circle", "ring", "bar", "dots"]; out = []
    for _ in range(rng.randint(3, 5)):
        out.append({"kind": rng.choice(kinds), "x": rng.randint(5, 95), "y": rng.randint(5, 95),
                    "size": rng.choice([240, 320, 420, 560]), "speed": round(rng.uniform(0.3, 1.1), 2), "phase": round(rng.uniform(0, 6), 2)})
    return out


def direct(narration, seed=0, palette=None):
    rng = random.Random(seed)
    pal = PALETTES[palette] if palette in PALETTES else PALETTES[rng.choice(sorted(PALETTES))]
    sents = sentence_table(narration)
    # merge very short sentences (<3 words) into the next one
    merged, i = [], 0
    while i < len(sents):
        s = dict(sents[i])
        while len(s["tokens"]) < 3 and i + 1 < len(sents):
            i += 1; n = sents[i]
            s = {"id": s["id"], "text": s["text"] + " " + n["text"], "tokens": s["tokens"] + n["tokens"], "first": s["first"], "last": n["last"]}
        merged.append(s); i += 1
    scenes, used_icons, prev_tpl, ci = [], [], None, 0
    for k, s in enumerate(merged):
        if s.get("_skip"):
            continue
        toks, text, w0 = s["tokens"], s["text"], s["first"]
        wid = lambda idx: f"w{w0 + idx}"
        scene = {"scene": f"s{k+1}", "voice": {"from_word": f"w{s['first']}", "to_word": f"w{s['last']}"}, "accent": pal[k % len(pal)],
                 "shapes": make_shapes(rng), "camera": {"preset": CAMERAS[k % len(CAMERAS)], "amount": 0.05}}
        norm0 = normalize(strip_punct(toks[0]))
        is_q = text.rstrip().endswith(("؟", "?")) or norm0 in QUESTION
        is_last = k == len(merged) - 1
        num = parse_number(toks); pair = find_pair(toks) if len(toks) >= 6 else None
        clauses = [c for c in re.split(r"[،,]", text) if tokenize(c)]
        icon = find_icon(toks, used_icons[-2:]) or GENERIC[(k + ci) % len(GENERIC)]
        phone = any(any(v.startswith(st) for v in variants(t) for st in map(normalize, PHONE_STEMS)) for t in toks)
        cta = is_last and k > 0 and (norm0 in map(normalize, CTA) or any(normalize(strip_punct(t)) in map(normalize, CTA) for t in toks[:2]))
        if num and num[0] and k > 0 and prev_tpl != "statistics" and (num[3] or num[0] >= 10):
            v, a, b, pct = num; label = short([t for i2, t in enumerate(toks) if i2 < a or i2 >= b + (1 if pct else 0)][:6], 5)
            scene.update(template="statistics", elements=[{"id": "s1", "type": "stat", "preset": "none", "value": v, "suffix": "%" if pct else "",
                         "label": label, "duration": 1.6, "at": {"word_id": wid(a)}}])
        elif pair:
            a, b = pair; split = next((j for j in range(b, a, -1) if toks[j - 1].endswith(("،", ",")) or normalize(toks[j]).startswith("و")), None)
            split = split if split else (a + b + 1) // 2 + 0
            L, R = toks[:split], toks[split:]
            tl = lambda side: (short(side[:2], 2).lstrip("و") or "قبل", short(side[2:], 6) or short(side, 6))
            (lt, lx), (rt, rx) = tl(L), tl([t[1:] if t.startswith("و") and i2 == 0 else t for i2, t in enumerate(R)])
            scene.update(template="comparison", elements=[{"id": "cmp", "type": "compare", "preset": "none", "at": {"word_id": wid(0)},
                         "left": {"title": lt, "text": lx}, "right": {"title": rt, "text": rx}}])
        elif len(clauses) >= 3 and len(toks) <= 20:
            items, pos = [], 0
            for c in clauses[:4]:
                ct = tokenize(c); ic = find_icon(ct) or GENERIC[(k + pos) % len(GENERIC)]
                items.append({"text": short(ct, 4), "asset": f"local:{ic}", "at": {"word_id": wid(pos)}}); pos += len(ct)
            scene.update(template="steps", elements=[{"id": "st", "type": "steps", "preset": "none", "items": items, "at": {"word_id": wid(0)}}])
        elif is_q and k > 0 and k + 1 < len(merged) and not is_last and len(toks) <= 9:
            nxt = merged[k + 1]
            scene.update(template="chat-ui", elements=[{"id": "c1", "type": "chat", "preset": "none", "step": 0.9, "at": {"word_id": wid(0)},
                         "messages": [{"side": "me", "text": short(toks, 8)}, {"side": "them", "text": short(nxt["tokens"], 9)}]}])
            scene["voice"]["to_word"] = f"w{nxt['last']}"; merged[k + 1]["_skip"] = True
        elif cta or (is_last and k > 0):
            scene.update(template="icon-statement", elements=[{"id": "ic", "type": "icon", "asset": "local:rocket" if cta else f"local:{icon}", "preset": "draw_stroke", "at": {"word_id": wid(0)}},
                         {"id": "t1", "type": "text", "text": short(toks, 6), "split": "words", "preset": "kinetic_rise", "at": {"word_id": wid(0), "offset": 0.15}}])
        elif phone:
            scene.update(template="phone-ui", elements=[{"id": "t1", "type": "text", "text": short(toks, 6), "split": "words", "preset": "kinetic_rise", "at": {"word_id": wid(0)}},
                         {"id": "ph", "type": "mockup", "preset": "scale_in", "at": {"word_id": wid(min(2, len(toks) - 1))}}])
        else:
            tpl = "icon-statement" if (prev_tpl != "icon-statement" or k == 0) else "big-statement"
            els = [{"id": "t1", "type": "text", "text": short(toks, 8), "split": "words", "preset": "kinetic_rise", "at": {"word_id": wid(0), "offset": 0.15 if tpl == "icon-statement" else 0}}]
            if tpl == "icon-statement":
                els.insert(0, {"id": "ic", "type": "icon", "asset": f"local:{icon}", "preset": "draw_stroke", "at": {"word_id": wid(0)}})
            scene.update(template=tpl, elements=els)
        used_icons.append(icon); prev_tpl = scene["template"]
        scenes.append(scene)
    for k, sc in enumerate(scenes[:-1]):
        sc["transition_out"] = {"preset": TRANSITIONS[(k + seed) % len(TRANSITIONS)], "duration": 0.5}
    return scenes


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("content"); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--if-empty", action="store_true"); a = ap.parse_args()
    p = Path(a.content); c = json.loads(p.read_text(encoding="utf-8"))
    if a.if_empty and c.get("scenes"):
        print("director: scenes already present, skipping"); return
    c["scenes"] = direct(c["narration"], a.seed)
    p.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"director: {len(c['scenes'])} scenes -> {p}")


if __name__ == "__main__":
    main()
