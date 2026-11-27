# youtube-doc-engine

Automated documentary pipeline for **Black File Malayalam** (`blackfile`) and **The Midnight World** / @The3AMWorldDocs (`midnight`).

```
script (Gemini) -> media (Pixabay) -> voice (edge-tts) -> render (FFmpeg)
```

## Repo layout

| Path | Purpose |
|---|---|
| `pipeline/config.py` | Channel settings (language, voice, default topic), video size, grade |
| `pipeline/gemini.py` | Gemini streaming call, bounded retries, optional fallback models |
| `pipeline/script.py` | Step 1 -> `output/<channel>/episode.json` |
| `pipeline/media.py` | Step 2 -> `output/<channel>/media/` + `media.json` (one clip/photo per scene) |
| `pipeline/voice.py` | Step 3 -> `output/<channel>/audio/` + `audio.json` |
| `pipeline/render.py` | Step 4 -> `output/<channel>/final.mp4` + `captions.srt` |
| `pipeline/run.py` | CLI entry point |
| `.github/workflows/build-episode.yml` | GitHub Actions workflow |
| `assets/bgm.mp3` | Optional background music (add your own licensed track) |

## Run on GitHub

Actions -> **Build Documentary Episode** -> **Run workflow** -> pick channel, optional topic.
Schedule: `blackfile` Mon & Thu 06:00 UTC, `midnight` Tue & Fri 07:00 UTC.
The finished video, captions and script are attached to the run as an artifact.

## Settings

Repository **secrets** (Settings -> Secrets and variables -> Actions -> Secrets):
- `GEMINI_API_KEY`
- `PIXABAY_API_KEY`

Optional repository **variable** (same page -> Variables):
- `GEMINI_MODELS` - comma-separated models tried in order. Default: `gemini-3.8-flash`.

## Run locally

```bash
pip install -r requirements.txt
export GEMINI_API_KEY=... PIXABAY_API_KEY=...
python -m pipeline.run --channel blackfile --step all
python -m pipeline.run --channel midnight --step script --topic "The Dyatlov Pass incident"
```
