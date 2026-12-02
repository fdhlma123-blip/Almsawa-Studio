#!/usr/bin/env python3
"""Almsawa Studio: local control panel (stdlib only, runs on Termux, binds to 127.0.0.1).
Termux = write script, preview in the phone browser, push, trigger + collect. GitHub Actions = voice ASR, render, FFmpeg, music, export.
run:  python3 studio/server.py   ->  http://127.0.0.1:8787"""
import json, mimetypes, os, re, shutil, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import align, synth_words as sw, director as dr          # noqa: E402

PROJECTS, OUTPUTS, STUDIO = ROOT / "projects", ROOT / "outputs", ROOT / "studio"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".aac", ".opus", ".flac"}
MAX_UPLOAD = 90 * 1024 * 1024            # GitHub rejects files >100MB
STARTER = {"title": "فيديو جديد", "fps": 30, "size": [1080, 1920],
           "narration": "اكتب النص هنا. هذه جملة تجريبية للمعاينة.", "scenes": []}
lock = threading.Lock()


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg); self.code = code


def pdir(name):
    if not NAME_RE.match(name or ""):
        raise ApiError("اسم المشروع: أحرف إنجليزية صغيرة وأرقام و - _ فقط")
    return PROJECTS / name


def media(name, kind):
    d = pdir(name)
    return next((p for p in sorted(d.glob(f"{kind}.*")) if p.suffix.lower() in AUDIO_EXT), None)


def run(cmd, timeout=180):
    if not shutil.which(cmd[0]):
        raise ApiError(f"الأداة غير مثبتة: {cmd[0]}  (في Termux: pkg install {'gh' if cmd[0]=='gh' else cmd[0]})")
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def project_state(name):
    d = pdir(name)
    if not d.exists():
        raise ApiError("المشروع غير موجود", 404)
    v, m = media(name, "voice"), media(name, "music")
    bf = d / "brief.txt"
    return {"name": name, "content": json.loads((d / "content.json").read_text(encoding="utf-8")), "brief": bf.read_text(encoding="utf-8") if bf.exists() else "",
            "voice": v.name if v else None, "music": m.name if m else None,
            "has_real_words": (d / "words.json").exists()}


def build_preview(name):
    d = pdir(name)
    content = json.loads((d / "content.json").read_text(encoding="utf-8"))
    if not content.get("scenes"):                       # nothing designed yet: let the rule-based director decide
        content["scenes"] = dr.direct(content.get("narration", ""), seed=0)
    words_path = d / "words.json"
    if words_path.exists():
        asr, source = json.loads(words_path.read_text(encoding="utf-8")), "words.json (تفريغ حقيقي)"
    else:
        asr, source = sw.synth_words(content.get("narration", "")), "توقيت تقديري (قبل الصوت)"
    try:
        tl = align.build(content, asr)
    except (KeyError, ValueError, SystemExit) as e:
        raise ApiError(f"خطأ في المحتوى: {e}")
    (d / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
    rc, out = run([sys.executable, str(ROOT / "tools/build_composition.py"), str(d / "timeline.json"), "-o", str(d / "index.html")])
    if rc:
        raise ApiError(out)
    return {"duration": tl["duration"], "source": source, "unmatched": tl["unmatched"],
            "words": [{"id": w["id"], "text": w["text"], "start": w["start"]} for w in tl["words"]],
            "warnings": [e["id"] for s in tl["scenes"] for e in s["elements"] if e.get("warning")],
            "build_log": out}


def publish(name):
    d = pdir(name)
    for p in d.iterdir():
        if p.is_file() and p.stat().st_size > MAX_UPLOAD:
            raise ApiError(f"{p.name} أكبر من 90MB")
    rc, out = run(["git", "add", f"projects/{name}"])
    if rc: raise ApiError(out)
    rc, out = run(["git", "commit", "-m", f"studio: update project {name}"])
    msg = "لا تغييرات جديدة" if "nothing to commit" in out else out
    rc, out2 = run(["git", "push"], timeout=300)
    if rc: raise ApiError("فشل git push:\n" + out2)
    return {"log": msg + "\n" + out2}


def trigger(name):
    pdir(name)
    rc, out = run(["gh", "workflow", "run", "render.yml", "-f", f"project={name}", "-f", "engine=own"])
    if rc: raise ApiError("فشل تشغيل الـ workflow:\n" + out)
    return {"log": out or "تم الإرسال"}


def list_runs():
    rc, out = run(["gh", "run", "list", "--workflow", "render.yml", "--limit", "10", "--json", "databaseId,status,conclusion,createdAt,url"])
    if rc: raise ApiError(out)
    return json.loads(out)


def download(run_id):
    if not re.fullmatch(r"\d+", run_id):
        raise ApiError("معرّف تشغيل غير صالح")
    dest = OUTPUTS / f"run-{run_id}"
    rc, out = run(["gh", "run", "download", run_id, "-D", str(dest)], timeout=600)
    if rc: raise ApiError("فشل التنزيل:\n" + out)
    return {"files": sorted(str(p.relative_to(OUTPUTS)) for p in dest.rglob("*") if p.is_file())}


class H(BaseHTTPRequestHandler):
    server_version = "AlmsawaStudio/1"

    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def serve_file(self, path, base):
        try:
            p = path.resolve()
            if base.resolve() not in p.parents or not p.is_file(): raise FileNotFoundError
        except (FileNotFoundError, OSError):
            return self.send(404, {"error": "غير موجود"})
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        size = p.stat().st_size; start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng and (m := re.match(r"bytes=(\d*)-(\d*)", rng)):          # video seeking on mobile browsers needs Range
            if m.group(1): start = int(m.group(1))
            if m.group(2): end = min(int(m.group(2)), size - 1)
            code = 206
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if code == 206: self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(start); left = end - start + 1
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk: break
                self.wfile.write(chunk); left -= len(chunk)

    def route(self, method):
        u = urlparse(self.path); parts = [unquote(x) for x in u.path.strip("/").split("/") if x]
        q = parse_qs(u.query)
        if method == "GET" and not parts:
            return self.send(200, (STUDIO / "index.html").read_bytes(), "text/html; charset=utf-8")
        if parts[:1] == ["preview"] and len(parts) == 3:
            return self.serve_file(pdir(parts[1]) / parts[2], PROJECTS)
        if parts[:1] == ["outputs"]:
            return self.serve_file(OUTPUTS.joinpath(*parts[1:]), OUTPUTS)
        if parts[:1] == ["media"] and len(parts) == 3:       # voice/music for in-browser preview
            p = media(parts[1], parts[2]); return self.serve_file(p, PROJECTS) if p else self.send(404, {"error": "لا يوجد"})
        if parts[:1] != ["api"]:
            return self.send(404, {"error": "غير موجود"})
        a = parts[1:]
        if method == "GET" and a == ["projects"]:
            return self.send(200, sorted(p.name for p in PROJECTS.iterdir() if (p / "content.json").exists()))
        if method == "GET" and a == ["runs"]:
            return self.send(200, list_runs())
        if method == "POST" and a == ["projects"]:
            name = json.loads(self.body() or b"{}").get("name", "")
            d = pdir(name)
            if d.exists(): raise ApiError("المشروع موجود مسبقًا")
            d.mkdir(parents=True); (d / "content.json").write_text(json.dumps(STARTER, ensure_ascii=False, indent=2), encoding="utf-8")
            return self.send(200, project_state(name))
        if a[:1] == ["project"] and len(a) >= 3:
            name, action = a[1], a[2]
            if method == "GET" and action == "state": return self.send(200, project_state(name))
            if method == "PUT" and action == "content":
                c = json.loads(self.body())
                if not isinstance(c.get("narration"), str) or not isinstance(c.get("scenes"), list):
                    raise ApiError("المحتوى يحتاج narration (نص) وscenes (قائمة)")
                (pdir(name) / "content.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
                return self.send(200, {"ok": True})
            if method == "PUT" and action == "brief":
                b = json.loads(self.body()).get("brief", "")
                if not isinstance(b, str) or len(b) > 20000: raise ApiError("نص غير صالح")
                (pdir(name) / "brief.txt").write_text(b.strip() + "\n", encoding="utf-8")
                return self.send(200, {"ok": True})
            if method == "POST" and action == "direct":
                c = json.loads((pdir(name) / "content.json").read_text(encoding="utf-8"))
                seed = int((q.get("seed") or ["0"])[0])
                return self.send(200, {"scenes": dr.direct(c.get("narration", ""), seed)})
            if method == "POST" and action == "upload":
                kind = (q.get("kind") or [""])[0]; ext = Path((q.get("filename") or [""])[0]).suffix.lower()
                if kind not in ("voice", "music") or ext not in AUDIO_EXT: raise ApiError("نوع الملف غير مدعوم")
                data = self.body(MAX_UPLOAD); d = pdir(name)
                for old in d.glob(f"{kind}.*"): old.unlink()
                (d / f"{kind}{ext}").write_bytes(data)
                if kind == "voice" and (d / "words.json").exists(): (d / "words.json").unlink()   # stale timing
                return self.send(200, project_state(name))
            if method == "POST" and action == "delete-media":
                p = media(name, (q.get("kind") or [""])[0] or "x")
                if p: p.unlink()
                return self.send(200, project_state(name))
            if method == "POST" and action == "preview":
                with lock: return self.send(200, build_preview(name))
            if method == "POST" and action == "publish":
                with lock: return self.send(200, publish(name))
            if method == "POST" and action == "render":
                with lock: p = publish(name); t = trigger(name)
                return self.send(200, {"log": p["log"] + "\n" + t["log"]})
        if method == "POST" and a[:1] == ["runs"] and len(a) == 3 and a[2] == "download":
            return self.send(200, download(a[1]))
        return self.send(404, {"error": "مسار غير معروف"})

    def body(self, limit=5 * 1024 * 1024):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit: raise ApiError("الملف كبير جدًا", 413)
        return self.rfile.read(n)

    def handle_any(self, method):
        try:
            self.route(method)
        except ApiError as e:
            self.send(e.code, {"error": str(e)})
        except (json.JSONDecodeError, subprocess.TimeoutExpired) as e:
            self.send(400, {"error": f"{type(e).__name__}: {e}"})
        except BrokenPipeError:
            pass

    do_GET = lambda s: s.handle_any("GET")
    do_POST = lambda s: s.handle_any("POST")
    do_PUT = lambda s: s.handle_any("PUT")


def make_server(port=8787):
    PROJECTS.mkdir(exist_ok=True); OUTPUTS.mkdir(exist_ok=True)
    return ThreadingHTTPServer(("127.0.0.1", port), H)     # localhost only: the panel can push to your GitHub


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8787))
    print(f"Almsawa Studio -> http://127.0.0.1:{port}   (Ctrl+C للإيقاف)")
    make_server(port).serve_forever()
