"""AI director: (1) writer: idea -> Arabic narration; (2) designer: narration -> scene plan (templates, icons incl. custom SVG,
shapes, transitions) which is validated and converted to content.json. Any failure falls back to the rule-based director."""
import json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import director as D
from svg_safe import sanitize
from arabic_norm import tokenize

ICONS = sorted(p.stem for p in D.ICON_DIR.glob("*.svg"))
TRANS = ["flash_white", "fade_black", "dip_color", "wipe_accent", "wipe_dark", "wipe_custom"]
STYLES = ["bold and energetic, fast cuts, high contrast", "calm and clean, generous space, soft transitions",
          "playful, lots of shapes and colourful accents", "serious and technical, minimal shapes, steady camera",
          "cinematic, dramatic camera moves, dark mood"]


def writer_schema():
    return {"type": "object", "properties": {"title": {"type": "string"}, "narration": {"type": "string"}}, "required": ["title", "narration"]}


def plan_schema():
    s = {"type": "string"}; i = {"type": "integer"}
    steps = {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {"text": s, "icon": {"enum": ICONS}, "anchor_word": i}, "required": ["text", "icon", "anchor_word"]}}
    shapes = {"type": "array", "maxItems": 5, "items": {"type": "object", "properties": {"kind": {"enum": ["circle", "ring", "bar", "dots"]}, "x": i, "y": i, "size": i, "speed": {"type": "number"}}, "required": ["kind", "x", "y", "size", "speed"]}}
    props = {"first_sentence": i, "last_sentence": i, "template": {"enum": D.TEMPLATES}, "headline": s, "icon": {"enum": ICONS + ["custom"]},
             "custom_svg": s, "anchor_word": i, "stat_value": i, "stat_suffix": s, "stat_label": s,
             "compare_left_title": s, "compare_left_text": s, "compare_right_title": s, "compare_right_text": s,
             "chat_me": s, "chat_them": s, "steps": steps, "transition": {"enum": TRANS}, "transition_color": s,
             "transition_direction": {"enum": ["left", "right", "up", "down"]}, "camera": {"enum": D.CAMERAS}, "shapes": shapes}
    return {"type": "object", "properties": {"title": s, "palette": {"enum": sorted(D.PALETTES)},
            "scenes": {"type": "array", "minItems": 2, "maxItems": 8, "items": {"type": "object", "properties": props, "required": list(props)}}},
            "required": ["title", "palette", "scenes"]}


WRITER_SYS = ("You write voice-over scripts in Modern Standard Arabic for short vertical explainer videos (TikTok/Reels/Shorts). "
              "Rules: strong hook in the first sentence; short sentences (max 14 words); 55-95 words in total; concrete facts or numbers when natural; "
              "end with a clear call to action; plain text only (no markdown, no emojis); write numbers as digits. Reply with JSON only.")


def write_narration(backend, brief, seed, log):
    user = f"Idea / draft from the user (Arabic):\n{brief}\n\nWrite the script. Variation seed: {seed}."
    for attempt in range(2):
        try:
            r = backend.complete_json(WRITER_SYS, user, writer_schema(), temperature=0.8 + 0.1 * attempt, max_tokens=700)
            n = len(tokenize(r["narration"]))
            if 25 <= n <= 160:
                return r["title"].strip(), r["narration"].strip()
            user += f"\nPrevious attempt had {n} words; target 55-95."
        except Exception as e:
            log.append(f"writer attempt {attempt+1}: {type(e).__name__}: {e}")
    return None


def designer_prompt(table, style):
    cat = ("TEMPLATES: big-statement (one big sentence, no icon) | icon-statement (icon + headline) | phone-ui (headline + phone mockup; for apps/mobile) | "
           "chat-ui (a question and its answer as chat bubbles; needs chat_me and chat_them) | statistics (animated counter; needs stat_value>0) | "
           "comparison (two cards; needs all compare_* fields) | steps (2-4 short items each with icon and anchor_word).\n"
           f"ICONS: {', '.join(ICONS)}, or 'custom' with custom_svg: an inline <svg viewBox=\"0 0 24 24\"> you draw yourself using only path/circle/rect/line/polyline/polygon/ellipse, "
           "stroke-only (no fill, no text, no scripts, <= 1200 chars).\n"
           "TRANSITIONS: flash_white, fade_black, dip_color, wipe_accent, wipe_dark, wipe_custom (uses transition_color '#rrggbb' and transition_direction).\n"
           "SHAPES: background decoration, kind circle|ring|bar|dots, x,y in 0-100 (percent), size 200-600, speed 0.3-1.2.\n")
    rules = ("RULES: scenes must cover ALL sentences in order without gaps or overlap (first_sentence/last_sentence, 1-based). One scene per 1-2 sentences. "
             "Use at least 4 different templates when there are 5+ scenes. headline: at most 7 Arabic words, taken from or summarising the scene. "
             "anchor_word: the 1-based global word index (from the ranges below) where the main visual should appear, inside the scene's range. "
             "Unused fields must be empty string / 0 / empty array. The last scene is the call to action (icon rocket or similar). "
             "Pick icons that MEAN something in the scene.\n")
    lines = "\n".join(f"S{s['id']} [words {s['first']}-{s['last']}]: {s['text']}" for s in table)
    return f"{cat}{rules}Visual style for this video: {style}.\nSENTENCES:\n{lines}"


DESIGNER_SYS = "You are a motion-graphics art director. You plan short vertical videos as JSON using a fixed catalogue. Reply with JSON only."


def _scene_range(table, a, b):
    ids = {s["id"]: s for s in table}
    return ids[a]["first"], ids[b]["last"]


def validate_plan(plan, table):
    errs = []
    ids = [s["id"] for s in table]; expect = ids[0]
    for i, sc in enumerate(plan.get("scenes", [])):
        a, b = sc.get("first_sentence"), sc.get("last_sentence")
        if a != expect:
            errs.append(f"scene {i+1}: first_sentence must be {expect} (scenes must be contiguous), got {a}")
            break
        if b is None or b < a or b not in ids:
            errs.append(f"scene {i+1}: invalid last_sentence {b}"); break
        expect = b + 1
    else:
        if expect != ids[-1] + 1:
            errs.append(f"scenes must end at sentence {ids[-1]}")
    return errs


def plan_to_content(plan, table, narration, seed, log):
    rng = random.Random(seed); pal = D.PALETTES.get(plan.get("palette"), D.PALETTES["gold"])
    scenes = []
    for k, p in enumerate(plan["scenes"]):
        w_from, w_to = _scene_range(table, p["first_sentence"], p["last_sentence"])
        anchor = p.get("anchor_word") or w_from
        anchor = min(max(anchor, w_from), w_to); wid = f"w{anchor}"; first = f"w{w_from}"
        head = D.short(tokenize(p.get("headline", "")), 8)
        if not head:
            head = D.short(tokenize(next(s["text"] for s in table if s["id"] == p["first_sentence"])), 7)
        tpl = p["template"]; icon = p.get("icon") or "bulb"
        icon_spec = {}
        if icon == "custom":
            try:
                icon_spec = {"svg": sanitize(p.get("custom_svg", ""))}
            except ValueError as e:
                log.append(f"scene {k+1}: custom svg rejected ({e}); using keyword icon")
                icon_spec = {"asset": "local:" + (D.find_icon(tokenize(head)) or D.GENERIC[k % len(D.GENERIC)])}
        else:
            icon_spec = {"asset": f"local:{icon if icon in ICONS else 'bulb'}"}
        sc = {"scene": f"s{k+1}", "template": tpl, "voice": {"from_word": first, "to_word": f"w{w_to}"}, "accent": pal[k % len(pal)],
              "camera": {"preset": p.get("camera") or "none", "amount": 0.05}}
        shapes = [{"kind": s["kind"], "x": min(max(s["x"], 0), 100), "y": min(max(s["y"], 0), 100), "size": min(max(s["size"], 150), 700),
                   "speed": min(max(float(s["speed"]), 0.2), 1.4), "phase": round(rng.uniform(0, 6), 2)} for s in p.get("shapes", [])]
        sc["shapes"] = shapes or D.make_shapes(rng)
        text_el = {"id": "t1", "type": "text", "text": head, "split": "words", "preset": "kinetic_rise", "at": {"word_id": wid}}
        icon_el = {"id": "ic", "type": "icon", "preset": "draw_stroke", "at": {"word_id": wid}, **icon_spec}
        if tpl == "statistics" and p.get("stat_value", 0) > 0:
            sc["elements"] = [{"id": "s1", "type": "stat", "preset": "none", "value": int(p["stat_value"]), "suffix": p.get("stat_suffix", "")[:3],
                               "label": D.short(tokenize(p.get("stat_label") or head), 5), "duration": 1.6, "at": {"word_id": wid}}]
        elif tpl == "comparison" and all(p.get(f) for f in ("compare_left_title", "compare_left_text", "compare_right_title", "compare_right_text")):
            sc["elements"] = [{"id": "cmp", "type": "compare", "preset": "none", "at": {"word_id": first},
                               "left": {"title": D.short(tokenize(p["compare_left_title"]), 3), "text": D.short(tokenize(p["compare_left_text"]), 7)},
                               "right": {"title": D.short(tokenize(p["compare_right_title"]), 3), "text": D.short(tokenize(p["compare_right_text"]), 7)}}]
        elif tpl == "chat-ui" and p.get("chat_me") and p.get("chat_them"):
            sc["elements"] = [{"id": "c1", "type": "chat", "preset": "none", "step": 0.9, "at": {"word_id": first},
                               "messages": [{"side": "me", "text": D.short(tokenize(p["chat_me"]), 9)}, {"side": "them", "text": D.short(tokenize(p["chat_them"]), 10)}]}]
        elif tpl == "steps" and len(p.get("steps", [])) >= 2:
            items = [{"text": D.short(tokenize(s["text"]), 4), "asset": f"local:{s['icon'] if s['icon'] in ICONS else 'check'}",
                      "at": {"word_id": f"w{min(max(s['anchor_word'], w_from), w_to)}"}} for s in p["steps"][:4]]
            sc["elements"] = [{"id": "st", "type": "steps", "preset": "none", "items": items, "at": {"word_id": first}}]
        elif tpl == "phone-ui":
            sc["elements"] = [text_el, {"id": "ph", "type": "mockup", "preset": "scale_in", "at": {"word_id": wid}}]
        elif tpl == "big-statement":
            sc["elements"] = [text_el]
        else:                                               # icon-statement, or a template whose required fields were empty
            sc["template"] = "icon-statement"; text_el["at"] = {"word_id": wid, "offset": 0.15}
            sc["elements"] = [icon_el, text_el]
        if k < len(plan["scenes"]) - 1:
            tr = {"preset": p.get("transition") or "flash_white", "duration": 0.5}
            if tr["preset"] == "wipe_custom":
                col = p.get("transition_color", "")
                tr.update(color=col if re.fullmatch(r"#[0-9a-fA-F]{6}", col or "") else pal[k % len(pal)], direction=p.get("transition_direction") or "left")
            sc["transition_out"] = tr
        scenes.append(sc)
    return scenes


def design(backend, narration, seed, log, max_repairs=2):
    table = D.sentence_table(narration); style = random.Random(seed).choice(STYLES)
    prompt = designer_prompt(table, style); feedback = ""
    for attempt in range(max_repairs + 1):
        try:
            plan = backend.complete_json(DESIGNER_SYS, prompt + feedback, plan_schema(), temperature=0.6 + 0.15 * attempt, max_tokens=3200)
        except Exception as e:
            log.append(f"designer attempt {attempt+1}: {type(e).__name__}: {e}"); continue
        errs = validate_plan(plan, table)
        if not errs:
            log.append(f"designer: accepted plan on attempt {attempt+1} (style: {style})")
            return plan_to_content(plan, table, narration, seed, log), plan
        log.append(f"designer attempt {attempt+1} rejected: {'; '.join(errs)}")
        feedback = "\nYOUR PREVIOUS ANSWER HAD THESE PROBLEMS, FIX THEM:\n- " + "\n- ".join(errs)
    log.append("designer: falling back to rule-based director")
    return D.direct(narration, seed), None
