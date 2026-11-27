#!/usr/bin/env python3
"""Black File Malayalam - episode script generator (Gemini, gemini-3.8-flash only).

Uses the streaming endpoint so long Malayalam scripts don't hit a single
read timeout: the timeout applies to the gap between chunks, not the whole reply.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

MODEL = "gemini-3.8-flash"
API_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:streamGenerateContent?alt=sse"
)
OUTPUT_FILE = "blackfile_episode.json"

MAX_RETRIES = 3
BACKOFF_DELAYS = [3, 6, 12]   # seconds between attempts
CHUNK_TIMEOUT = 90            # max seconds of silence between streamed chunks
TOTAL_BUDGET = 9 * 60         # hard cap for the whole generation step (seconds)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}

PROMPT_TEMPLATE = """You are the head scriptwriter of "Black File Malayalam" (ബ്ലാക്ക് ഫയൽ മലയാളം),
a YouTube channel of investigative and mystery documentaries narrated in Malayalam.

Write one complete documentary episode on this topic: {topic}

Style:
- Investigative, suspenseful, cinematic storytelling in natural, spoken Malayalam (Malayalam script only, no Manglish).
- Open with a strong cold-open hook within the first 15 seconds.
- Build the case step by step: background, timeline, evidence, theories, unanswered questions.
- Stay factual. Clearly separate confirmed facts from theories or speculation. Do not invent names, dates or evidence.
- Treat victims and families respectfully; no graphic gore.
- End with a reflective conclusion and a call to subscribe to Black File Malayalam.
- Keep it to 8-12 scenes.

Return ONLY valid JSON (no markdown, no code fences) with exactly this structure:
{{
  "channel": "Black File Malayalam",
  "topic": "string",
  "title_ml": "string (Malayalam YouTube title)",
  "title_en": "string (English YouTube title)",
  "hook": "string (Malayalam cold-open narration)",
  "scenes": [
    {{
      "scene_number": 1,
      "section": "string (e.g. Hook, Background, Timeline, Evidence, Theories, Conclusion)",
      "narration_ml": "string (Malayalam voice-over)",
      "visual_description": "string (English, what to show on screen)",
      "on_screen_text": "string (short Malayalam text overlay)",
      "duration_seconds": 30
    }}
  ],
  "conclusion": "string (Malayalam)",
  "narration_malayalam": "string (the COMPLETE voice-over: hook + every scene's narration_ml + conclusion, in order, as one Malayalam text)",
  "pixabay_queries": ["string (6-10 short ENGLISH stock-footage search terms, 1-3 words each, e.g. 'dark forest', 'old newspaper', 'police lights')"],
  "description_ml": "string (Malayalam YouTube description)",
  "tags": ["string"],
  "thumbnail_text": "string (short, punchy Malayalam)",
  "sources_note": "string (which kinds of sources should be verified before publishing)"
}}
"""


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def build_payload(topic: str) -> bytes:
    body = {
        "contents": [{"role": "user", "parts": [{"text": PROMPT_TEMPLATE.format(topic=topic)}]}],
        "generationConfig": {
            "temperature": 0.8,
            "responseMimeType": "application/json",
        },
    }
    return json.dumps(body, ensure_ascii=False).encode("utf-8")


def stream_once(api_key: str, payload: bytes) -> str:
    """One streamed request; returns the full concatenated text."""
    req = urllib.request.Request(
        API_URL,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
    )
    pieces = []
    finish_reason = None
    with urllib.request.urlopen(req, timeout=CHUNK_TIMEOUT) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if not data or data == "[DONE]":
                continue
            chunk = json.loads(data)
            if "error" in chunk:
                raise RuntimeError(f"Stream error: {json.dumps(chunk['error'])[:500]}")
            for cand in chunk.get("candidates") or []:
                for part in (cand.get("content") or {}).get("parts") or []:
                    if part.get("text") and not part.get("thought"):
                        pieces.append(part["text"])
                finish_reason = cand.get("finishReason") or finish_reason

    text = "".join(pieces).strip()
    if not text:
        raise RuntimeError(f"Empty response text (finishReason={finish_reason})")
    if finish_reason and finish_reason not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
        log(f"[{MODEL}] warning: finishReason={finish_reason}")
    return text


def call_gemini(api_key: str, payload: bytes) -> str:
    """Bounded retries on 429/5xx, timeouts and network errors."""
    started = time.monotonic()
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        log(f"[{MODEL}] attempt {attempt}/{MAX_RETRIES} ...")
        try:
            return stream_once(api_key, payload)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:300].replace("\n", " ")
            last_error = f"HTTP {e.code}: {detail}"
            if e.code not in RETRYABLE_STATUS and not (500 <= e.code < 600):
                raise RuntimeError(f"Non-retryable error from {MODEL}: {last_error}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last_error = f"Network error: {e}"
        except (json.JSONDecodeError, RuntimeError) as e:
            last_error = f"Bad stream: {e}"

        elapsed = time.monotonic() - started
        if attempt >= MAX_RETRIES:
            log(f"[{MODEL}] attempt {attempt}/{MAX_RETRIES} failed ({last_error})")
            break
        delay = BACKOFF_DELAYS[attempt - 1]
        if elapsed + delay > TOTAL_BUDGET:
            log(f"[{MODEL}] time budget exhausted after {elapsed:.0f}s ({last_error})")
            break
        log(f"[{MODEL}] attempt {attempt}/{MAX_RETRIES} failed ({last_error}); retrying in {delay}s")
        time.sleep(delay)

    raise RuntimeError(f"{MODEL} failed after {attempt} attempt(s): {last_error}")


def strip_code_fences(text: str) -> str:
    text = text.strip()
    fenced = re.match(r"^```[a-zA-Z0-9_-]*\s*\n?(.*?)\n?```\s*$", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    # Fallback: keep only the outermost JSON object if extra prose surrounds it
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start:end + 1]
    return text


def ensure_pipeline_fields(episode: dict) -> dict:
    """Guarantee the fields fetch_media.py and build_blackfile_video.py read."""
    scenes = episode.get("scenes") or []

    if not str(episode.get("narration_malayalam") or "").strip():
        parts = [episode.get("hook", "")]
        parts += [s.get("narration_ml", "") for s in scenes if isinstance(s, dict)]
        parts.append(episode.get("conclusion", ""))
        episode["narration_malayalam"] = "\n\n".join(p.strip() for p in parts if p and p.strip())

    queries = [q.strip() for q in episode.get("pixabay_queries") or [] if isinstance(q, str) and q.strip()]
    if not queries:
        for s in scenes:
            desc = (s.get("visual_description") or "") if isinstance(s, dict) else ""
            stop = {"a", "an", "the", "of", "at", "in", "on", "with", "and", "to", "for", "from", "by", "shot", "close", "up"}
            words = [w for w in re.findall(r"[A-Za-z]+", desc) if w.lower() not in stop]
            if words:
                queries.append(" ".join(words[:3]).lower())
    if not queries:
        queries = ["dark night", "mystery", "old documents", "rain window", "kerala village"]
    episode["pixabay_queries"] = list(dict.fromkeys(queries))[:10]
    return episode


def main() -> int:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        log("ERROR: GEMINI_API_KEY is not set.")
        return 1

    topic = (" ".join(sys.argv[1:]).strip()
             or os.environ.get("BLACKFILE_TOPIC", "").strip()
             or "An unsolved mystery from Kerala")

    log(f"Generating Black File Malayalam episode with {MODEL} | topic: {topic}")
    try:
        raw = strip_code_fences(call_gemini(api_key, build_payload(topic)))
        episode = ensure_pipeline_fields(json.loads(raw))
    except json.JSONDecodeError as e:
        log(f"ERROR: Model output is not valid JSON: {e}")
        return 1
    except RuntimeError as e:
        log(f"ERROR: {e}")
        return 1

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(episode, f, ensure_ascii=False, indent=2)

    log(f"Saved {OUTPUT_FILE} ({len(episode.get('scenes', []))} scenes, "
        f"{len(episode['pixabay_queries'])} media queries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
