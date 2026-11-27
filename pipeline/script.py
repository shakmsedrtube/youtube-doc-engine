"""Step 1: generate the episode script -> output/<channel>/episode.json"""

import re

from .common import log, write_json
from .config import channel_config, channel_dir
from .gemini import GeminiError, generate_json

PROMPT = """You are the head scriptwriter of the YouTube documentary channel "{name}".
Language: {language}. {script_rule}

Write one complete investigative / mystery documentary episode on this topic: {topic}

Rules:
- Strong cold-open hook in the first scene.
- Build the case step by step: background, timeline, evidence, theories, open questions.
- Stay factual. Clearly separate confirmed facts from theories. Do not invent names, dates or evidence.
- Respectful toward victims and families; no graphic gore.
- Last scene: reflective conclusion. {subscribe_line}
- 8 to 12 scenes. Each scene's narration about 60-110 words.
- "query" must be a short ENGLISH stock-footage search term (1-3 words, generic, e.g. "foggy forest", "police lights", "old newspaper").

Return ONLY valid JSON, no markdown, exactly this structure:
{{
  "title": "YouTube title in {language}",
  "title_en": "YouTube title in English",
  "description": "YouTube description in {language}",
  "tags": ["tag"],
  "thumbnail_text": "2-5 punchy words in {language}",
  "scenes": [
    {{
      "narration": "voice-over text in {language}",
      "visual": "what is shown on screen (English)",
      "query": "stock footage search term (English)",
      "on_screen_text": "short overlay text in {language}"
    }}
  ],
  "sources_note": "what should be fact-checked before publishing"
}}
"""

STOPWORDS = {"a", "an", "the", "of", "at", "in", "on", "with", "and", "to", "for", "from", "by", "shot", "close", "up"}


def _fallback_query(visual: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z]+", visual or "") if w.lower() not in STOPWORDS]
    return " ".join(words[:3]).lower() or "dark night"


def normalize(raw: dict, channel: str, topic: str) -> dict:
    scenes = []
    for s in raw.get("scenes") or []:
        if not isinstance(s, dict):
            continue
        narration = str(s.get("narration") or s.get("narration_ml") or "").strip()
        if not narration:
            continue
        visual = str(s.get("visual") or s.get("visual_description") or "").strip()
        query = str(s.get("query") or "").strip() or _fallback_query(visual)
        scenes.append({
            "n": len(scenes) + 1,
            "narration": narration,
            "visual": visual,
            "query": query,
            "on_screen_text": str(s.get("on_screen_text") or "").strip(),
        })
    if len(scenes) < 3:
        raise GeminiError(f"model returned only {len(scenes)} usable scenes")

    cfg = channel_config(channel)
    return {
        "channel": channel,
        "channel_name": cfg["name"],
        "language": cfg["language"],
        "topic": topic,
        "title": str(raw.get("title") or "").strip(),
        "title_en": str(raw.get("title_en") or "").strip(),
        "description": str(raw.get("description") or "").strip(),
        "tags": [str(t) for t in raw.get("tags") or [] if str(t).strip()],
        "thumbnail_text": str(raw.get("thumbnail_text") or "").strip(),
        "sources_note": str(raw.get("sources_note") or "").strip(),
        "scenes": scenes,
    }


def run(channel: str, topic: str | None) -> None:
    cfg = channel_config(channel)
    topic = (topic or "").strip() or cfg["default_topic"]
    log(f"[script] {cfg['name']} | topic: {topic}")
    prompt = PROMPT.format(topic=topic, **{k: cfg[k] for k in ("name", "language", "script_rule", "subscribe_line")})
    episode = normalize(generate_json(prompt), channel, topic)
    out = channel_dir(channel) / "episode.json"
    write_json(out, episode)
    log(f"[script] saved {out} ({len(episode['scenes'])} scenes)")
