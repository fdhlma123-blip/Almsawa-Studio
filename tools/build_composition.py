#!/usr/bin/env python3
"""timeline.json -> self-contained index.html (engine css/js + timeline + icons inlined).
usage: build_composition.py projects/demo/timeline.json -o projects/demo/index.html"""
import argparse, json, re, sys
from svg_safe import sanitize
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
SHAPE_RE = re.compile(r"<(path|circle|rect|line|polyline|polygon|ellipse)(?![^>]*pathLength)")


def with_pathlength(svg):
    return SHAPE_RE.sub(r'<\1 pathLength="1"', svg)


def load_icon(asset, warn):
    src, _, name = asset.partition(":")
    p = ROOT / "assets" / "icons" / src / f"{name}.svg"
    if p.exists():
        return with_pathlength(p.read_text(encoding="utf-8"))
    warn.append(f"icon not found: {asset} (looked in {p.relative_to(ROOT)})")
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("timeline"); ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    tl = json.loads(Path(a.timeline).read_text(encoding="utf-8"))
    icons, warn = {}, []
    def resolve_icon(spec, key):
        if spec.get("svg"):
            try:
                icons[key] = with_pathlength(sanitize(spec["svg"]))
                return
            except ValueError as ex:
                warn.append(f"custom svg rejected for {key}: {ex}")
        svg = load_icon(spec.get("asset", ""), warn) if spec.get("asset") else None
        if svg:
            icons[key] = svg

    for s in tl["scenes"]:
        for e in s["elements"]:
            if e["type"] == "icon":
                resolve_icon(e, e["id"])
            elif e["type"] == "steps":
                for i, it in enumerate(e["items"]):
                    resolve_icon(it, f"{e['id']}.{i}")
    css = (ROOT / "engine/style.css").read_text(encoding="utf-8")
    js = "".join((ROOT / f"engine/{n}").read_text(encoding="utf-8") + "\n" for n in ("presets.js", "runtime.js"))
    # presets must load before runtime but DOM must exist: scripts at end of body
    presets, runtime = js.split("(function () {\n  const { presets", 1)
    runtime = "(function () {\n  const { presets" + runtime
    data = json.dumps(tl, ensure_ascii=False).replace("</", "<\\/")
    ic = json.dumps(icons, ensure_ascii=False).replace("</", "<\\/")
    html = f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width={tl['size'][0]}">
<title>Motion-engine-FM</title>
<style>{css}</style></head>
<body><div id="stage"></div>
<script>window.__TIMELINE__={data};window.__ICONS__={ic};</script>
<script>{presets}</script>
<script>{runtime}</script>
</body></html>"""
    Path(a.out).write_text(html, encoding="utf-8")
    for w in warn:
        print("WARN", w, file=sys.stderr)
    print(f"composition: {a.out} ({len(html)//1024} KB), {len(tl['scenes'])} scenes")


if __name__ == "__main__":
    main()
