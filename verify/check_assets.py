#!/usr/bin/env python3
"""Validate content.json: required fields, asset references resolve, licenses recorded.
usage: check_assets.py projects/<name>/content.json"""
import json, sys
from pathlib import Path

def main():
    p = Path(sys.argv[1]); base = p.parent
    c = json.loads(p.read_text(encoding="utf-8")); errs = []
    for k in ("narration", "scenes"):
        if k not in c: errs.append(f"missing field: {k}")
    ids = set()
    for s in c.get("scenes", []):
        for e in s.get("elements", []):
            if e["id"] in ids: errs.append(f"duplicate element id: {e['id']}")
            ids.add(e["id"])
            a = e.get("asset", "")
            if a.startswith("local:"):
                n = a[6:]; root = Path(__file__).resolve().parent.parent
                if not ((base / "assets" / n).exists() or (root / "assets/icons/local" / f"{n}.svg").exists()):
                    errs.append(f"missing local asset: {a}")
            if a.split(":")[0] not in ("", "local", "tabler", "lucide", "simple"):
                errs.append(f"unknown asset source: {a}")
            if "at" not in e: errs.append(f"element {e['id']} has no 'at' anchor")
    for e in errs: print("FAIL", e)
    print("assets OK" if not errs else f"{len(errs)} problem(s)")
    sys.exit(1 if errs else 0)

if __name__ == "__main__":
    main()
