# Motion-engine-FM
Arabic motion-graphics video engine: `content.json` + `voice.wav` -> `words.json` -> `timeline.json` -> HTML composition -> MP4.

## Status (Phase 1 scaffold)
Working and tested: Arabic-aware alignment (`tools/align.py`), word-anchored scene timing, MP4 quality gate (`verify/verify_video.py`), asset/font validators, GitHub Actions skeleton with the Ubuntu 24.04 Chrome sandbox fix.
NOT built yet: motion presets, templates, composition generator (Phases 2-9). The Render step is skipped until `projects/<name>/index.html` exists.

## Try it
```
python3 -m unittest discover -s tests -v
python3 tools/align.py projects/demo/content.json projects/demo/words.sample.json -o projects/demo/timeline.json
python3 verify/verify_video.py some.mp4 --timeline projects/demo/timeline.json
```
Real ASR: `npx hyperframes transcribe voice.wav --model small --language ar` (never use an `.en` model for Arabic).

## Rules
- All Arabic text is rendered by Chromium via HTML. No arabic-reshaper / python-bidi in this path.
- Split Arabic by words, never `letter-spacing`; use GSAP `splitArabicText` for letter-level effects.
- Display text always comes from the script; ASR only provides time.
