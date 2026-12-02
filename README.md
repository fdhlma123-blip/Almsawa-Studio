# Motion-engine-FM
Arabic motion-graphics video engine: `content.json` + `voice.wav` -> `words.json` -> `timeline.json` -> HTML composition -> MP4.

## Status (Phases 1-2 + first templates)
Working and tested: Arabic-aware alignment (`tools/align.py`), word-anchored scene timing, MP4 quality gate (`verify/verify_video.py`), asset/font validators, GitHub Actions skeleton with the Ubuntu 24.04 Chrome sandbox fix.
Also working: deterministic motion presets (`engine/presets.js`), seekable runtime (`engine/runtime.js`), templates `big-statement`, `phone-ui`, `chat-ui`, `statistics` (animated counter), `comparison`, word-by-word RTL captions, `flash_white` transition, `push_in` camera, composition builder and frame renderer (Playwright + FFmpeg) that produced a verified 1080x1920 H.264 demo.
NOT built yet: templates (Browser UI, Timeline, Data Chart, Process, Before/After, Flow, Map, Code, AI interface, Hook, Outro), charts/diagrams, shader transitions, GSAP SplitText (the pure-JS presets cover word-level motion), HyperFrames/givemotion bake-off, real Tabler/Lucide icon import, Arabic fonts (demo used DejaVu Sans).

## Automatic production (push a text -> get a video)
Write `projects/<name>/brief.txt` (an idea or a full script) and push (or use Studio -> "ارفع وابدأ الإنتاج"). The `produce` workflow then:
1. runs a local LLM (Qwen2.5 GGUF via llama.cpp, CPU, on the runner) that writes the Arabic script (if the brief is only an idea),
2. generates the voice (edge-tts, fallback espeak-ng), times the words (faster-whisper),
3. has the LLM design the scenes as a constrained JSON plan: templates, icons (it can draw its own SVG), shapes, camera, parametric transitions,
4. validates/repairs the plan (falls back to the rule-based `tools/director.py` if anything fails), renders, masters audio, verifies, uploads `final.mp4`.
Each run uses a different seed, so the same idea gives a different video. `build_log.json` records every fallback that was used.

## Studio (browser control panel)
`python3 studio/server.py` then open http://127.0.0.1:8787 (see studio/README.md). Preview runs in the browser; voice ASR, rendering, music mixing and verification run on GitHub Actions.

## Try it
```
python3 -m unittest discover -s tests -v
python3 tools/align.py projects/demo/content.json projects/demo/words.sample.json -o projects/demo/timeline.json
python3 tools/build_composition.py projects/demo/timeline.json -o projects/demo/index.html
pip install playwright && playwright install chromium
python3 tools/render_frames.py projects/demo/index.html projects/demo/timeline.json -o demo.mp4
python3 verify/verify_video.py demo.mp4 --timeline projects/demo/timeline.json --allow-no-voice
```
Real ASR: `npx hyperframes transcribe voice.wav --model small --language ar` (never use an `.en` model for Arabic).

## Rules
- All Arabic text is rendered by Chromium via HTML. No arabic-reshaper / python-bidi in this path.
- Split Arabic by words, never `letter-spacing`; use GSAP `splitArabicText` for letter-level effects.
- Display text always comes from the script; ASR only provides time.
