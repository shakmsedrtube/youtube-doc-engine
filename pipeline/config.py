"""Per-channel settings. Add a new channel by adding one entry to CHANNELS."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_ROOT = ROOT / "output"
ASSETS_DIR = ROOT / "assets"

CHANNELS = {
    "blackfile": {
        "name": "Black File Malayalam",
        "language": "Malayalam",
        "script_rule": "Write all narration and on-screen text in Malayalam script only (no Manglish).",
        "voice": "ml-IN-SobhanaNeural",
        "default_topic": "An unsolved mystery from Kerala",
        "subscribe_line": "Ask viewers to subscribe to Black File Malayalam.",
    },
    "midnight": {
        "name": "The Midnight World",
        "handle": "@The3AMWorldDocs",
        "language": "English",
        "script_rule": "Write all narration and on-screen text in clear, natural English.",
        "voice": "en-US-GuyNeural",
        "default_topic": "An unexplained mystery from around the world",
        "subscribe_line": "Ask viewers to subscribe to The Midnight World.",
    },
}

# Video
WIDTH, HEIGHT, FPS = 1920, 1080, 30
SCENE_PAD_SECONDS = 0.6          # silence after each scene's narration
GRADE_FILTER = "eq=contrast=1.08:saturation=0.85:brightness=-0.03,vignette=PI/5"
BGM_FILE = ASSETS_DIR / "bgm.mp3"  # optional: mixed in quietly if present
BGM_VOLUME = 0.10


def channel_config(key: str) -> dict:
    if key not in CHANNELS:
        raise SystemExit(f"Unknown channel '{key}'. Choose one of: {', '.join(CHANNELS)}")
    return CHANNELS[key]


def channel_dir(key: str) -> Path:
    d = OUTPUT_ROOT / key
    d.mkdir(parents=True, exist_ok=True)
    return d
