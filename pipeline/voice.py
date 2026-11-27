"""Step 3: text-to-speech per scene (edge-tts) -> output/<channel>/audio/ + audio.json"""

import asyncio
import time

import edge_tts

from .common import fail, log, media_duration, read_json, write_json
from .config import channel_config, channel_dir

ATTEMPTS = 3
TTS_TIMEOUT = 120


async def _tts(text: str, voice: str, dest: str) -> None:
    await asyncio.wait_for(edge_tts.Communicate(text, voice=voice).save(dest), timeout=TTS_TIMEOUT)


def speak(text: str, voice: str, dest) -> None:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            asyncio.run(_tts(text, voice, str(dest)))
            if dest.exists() and dest.stat().st_size > 0:
                return
            raise RuntimeError("empty audio file")
        except Exception as e:  # edge-tts raises several exception types
            log(f"[voice] attempt {attempt}/{ATTEMPTS} failed: {e}")
            if attempt < ATTEMPTS:
                time.sleep(3 * attempt)
    fail(f"TTS failed for {dest.name}")


def run(channel: str) -> None:
    cfg = channel_config(channel)
    out = channel_dir(channel)
    episode = read_json(out / "episode.json")
    audio_dir = out / "audio"
    audio_dir.mkdir(exist_ok=True)

    result = {}
    total = 0.0
    for scene in episode["scenes"]:
        n = scene["n"]
        dest = audio_dir / f"scene_{n:02d}.mp3"
        speak(scene["narration"], cfg["voice"], dest)
        dur = media_duration(dest)
        if dur <= 0:
            fail(f"could not read duration of {dest.name}")
        result[str(n)] = {"file": dest.name, "duration": round(dur, 3)}
        total += dur
        log(f"[voice] scene {n}: {dur:.1f}s")
    write_json(out / "audio.json", result)
    log(f"[voice] total narration {total / 60:.1f} min with voice {cfg['voice']}")
