"""Step 4: build the final video -> output/<channel>/final.mp4 + captions.srt

Each scene clip = its stock media (looped video or slow Ken Burns zoom on a photo,
or a dark card if none) with a light cinematic grade, cut to the narration length.
Clips are concatenated, optional assets/bgm.mp3 is mixed in quietly, and an SRT
caption file is written alongside.
"""

import re
from pathlib import Path

from .common import log, media_duration, read_json, run_ffmpeg
from .config import BGM_FILE, BGM_VOLUME, FPS, GRADE_FILTER, HEIGHT, SCENE_PAD_SECONDS, WIDTH, channel_dir

ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS),
          "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2"]
FIT = (f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
       f"crop={WIDTH}:{HEIGHT},setsar=1")


def _scene_clip(media: Path | None, mtype: str | None, audio: Path, dur: float, dest: Path) -> None:
    frames = int(dur * FPS) + 1
    if media is not None and mtype == "video":
        video_in = ["-stream_loop", "-1", "-i", str(media)]
        vf = f"{FIT},fps={FPS},{GRADE_FILTER}"
    elif media is not None and mtype == "image":
        video_in = ["-loop", "1", "-i", str(media)]
        big_w, big_h = WIDTH * 3 // 2, HEIGHT * 3 // 2
        vf = (f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},"
              f"zoompan=z='min(zoom+0.0005,1.18)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},setsar=1,{GRADE_FILTER}")
    else:
        video_in = ["-f", "lavfi", "-i", f"color=c=0x0b0b10:s={WIDTH}x{HEIGHT}:r={FPS}"]
        vf = "setsar=1,vignette=PI/4"

    run_ffmpeg([
        *video_in, "-i", str(audio),
        "-filter_complex", f"[0:v]{vf}[v];[1:a]apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
        *ENCODE, str(dest),
    ])


def _fmt_ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _caption_chunks(text: str, max_chars: int = 80) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", text) if s.strip()]
    chunks = []
    for s in sentences:
        while len(s) > max_chars:
            cut = s.rfind(" ", 0, max_chars)
            cut = cut if cut > 20 else max_chars
            chunks.append(s[:cut].strip())
            s = s[cut:].strip()
        if s:
            chunks.append(s)
    return chunks or [text]


def write_srt(scenes: list[dict], timings: list[tuple[float, float]], dest: Path) -> None:
    lines, idx = [], 1
    for scene, (start, speech) in zip(scenes, timings):
        chunks = _caption_chunks(scene["narration"])
        total_chars = sum(len(c) for c in chunks) or 1
        t = start
        for c in chunks:
            d = speech * len(c) / total_chars
            lines += [str(idx), f"{_fmt_ts(t)} --> {_fmt_ts(t + d)}", c, ""]
            idx += 1
            t += d
    dest.write_text("\n".join(lines), encoding="utf-8")


def run(channel: str) -> None:
    out = channel_dir(channel)
    episode = read_json(out / "episode.json")
    audio = read_json(out / "audio.json")
    media = read_json(out / "media.json") if (out / "media.json").exists() else {}
    clips_dir = out / "clips"
    clips_dir.mkdir(exist_ok=True)

    clips, timings, t = [], [], 0.0
    for scene in episode["scenes"]:
        n = str(scene["n"])
        a = audio[n]
        speech = float(a["duration"])
        dur = speech + SCENE_PAD_SECONDS
        m = media.get(n)
        mpath = out / "media" / m["file"] if m else None
        if mpath is not None and not mpath.exists():
            mpath = None
        clip = clips_dir / f"scene_{int(n):02d}.mp4"
        log(f"[render] scene {n}: {dur:.1f}s ({m['type'] if mpath else 'dark card'})")
        _scene_clip(mpath, m["type"] if mpath else None, out / "audio" / a["file"], dur, clip)
        clips.append(clip)
        timings.append((t, speech))
        t += dur

    concat_list = clips_dir / "list.txt"
    concat_list.write_text("".join(f"file '{c.resolve()}'\n" for c in clips), encoding="utf-8")
    joined = out / "joined.mp4"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(joined)], timeout=900)

    final = out / "final.mp4"
    if BGM_FILE.exists():
        log("[render] mixing background music")
        run_ffmpeg([
            "-i", str(joined), "-stream_loop", "-1", "-i", str(BGM_FILE),
            "-filter_complex", f"[1:a]volume={BGM_VOLUME}[b];[0:a][b]amix=inputs=2:duration=first:normalize=0[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(final),
        ], timeout=900)
        joined.unlink(missing_ok=True)
    else:
        joined.replace(final)

    write_srt(episode["scenes"], timings, out / "captions.srt")
    log(f"[render] done: {final} ({media_duration(final) / 60:.1f} min) + captions.srt")
