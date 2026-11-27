import asyncio
import json
import os
from pathlib import Path
import subprocess
import edge_tts

EPISODE_FILE = "blackfile_episode.json"
MEDIA_DIR = Path("media")
VOICE_FILE = "voice.mp3"
BGM_FILE = "bgm.mp3"
OUTPUT_FILE = "blackfile_output.mp4"


async def text_to_speech(text: str, out_path: str, voice: str = "ml-IN-SobhanaNeural") -> None:
    communicate = edge_tts.Communicate(text, voice=voice)
    await communicate.save(out_path)


def collect_media() -> list[Path]:
    if not MEDIA_DIR.exists():
        return []
    files = sorted(
        [p for p in MEDIA_DIR.iterdir() if p.suffix.lower() in {".mp4", ".jpg", ".jpeg", ".png"}]
    )
    return files


def build_video() -> None:
    with open(EPISODE_FILE, "r", encoding="utf-8") as f:
        episode = json.load(f)

    script_text = episode.get("narration_malayalam") or episode.get("hook", "")
    asyncio.run(text_to_speech(script_text, VOICE_FILE))

    media_files = collect_media()
    if not media_files:
        raise RuntimeError("No media files found in 'media/'. Run fetch_media.py first.")

    list_path = Path("inputs.txt")
    with open(list_path, "w", encoding="utf-8") as lf:
        for m in media_files:
            lf.write(f"file '{m.resolve()}'\n")
            if m.suffix.lower() in {".jpg", ".jpeg", ".png"}:
                lf.write("duration 5\n")

    base_video = "base_video.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_path),
            "-i", VOICE_FILE,
            "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
            "-c:v", "libx264", "-c:a", "aac", "-shortest",
            base_video,
        ],
        check=True,
    )

    if Path(BGM_FILE).exists():
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", base_video, "-i", BGM_FILE,
                "-filter_complex", "[1:a]volume=0.12[bgm];[0:a][bgm]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac",
                OUTPUT_FILE,
            ],
            check=True,
        )
    else:
        os.replace(base_video, OUTPUT_FILE)

    print("Rendered:", OUTPUT_FILE)


if __name__ == "__main__":
    build_video()
