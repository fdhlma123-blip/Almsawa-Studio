# Almsawa Studio (control panel)
Termux = control only (edit script, live preview in the phone browser, push, trigger, download).
GitHub Actions = everything heavy (Whisper ASR, frame rendering, FFmpeg, music ducking, loudness, verification).

## Run on Termux
```
pkg install -y python git gh        # once; `gh auth status` must be logged in
cd ~/Almsawa-Studio-UPLOAD/Motion-engine-FM
python3 studio/server.py            # then open http://127.0.0.1:8787 in the phone browser
```
Server binds to 127.0.0.1 only (it can push to your GitHub). No pip packages needed.

## Flow
1. **المحتوى**: write narration, add scenes from templates (anchors use `word_id` like `w3`, or `word` text).
2. **المعاينة**: instant preview in the browser with *estimated* timing; tap a word chip to jump to it.
3. **الصوت**: upload voice (and optional music). Real word timing is computed on the runner.
4. **التصيير**: push + run workflow, then download the finished MP4 + quality report.
