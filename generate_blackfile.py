#!/usr/bin/env python3
"""Black File Malayalam - episode script generator (Gemini, gemini-3.8-flash only)."""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

MODEL = "gemini-3.8-flash"
API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
OUTPUT_FILE = "blackfile_episode.json"

MAX_RETRIES = 3
BACKOFF_DELAYS = [3, 6, 12]  # seconds
REQUEST_TIMEOUT = 120  # seconds per HTTP call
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
  "description_ml": "string (Malayalam YouTube description)",
  "tags": ["string"],
  "thumbnail_text": "string (short, punchy Malayalam)",
  "sources_note": "string (which kinds of sources should be verified before publishing)"
}}
"""


def build_payload(topic: str) -> bytes:
    body = {
        "contents": [{"role": "user", "parts": [{"text": PROMPT_TEMPLATE.format(topic=topic)}]}],
        "generationConfig": {
            "temperature": 0.8,
            "responseMimeType": "application/json",
        },
    }
    return json.dumps(body, ensure_ascii=False).encode("utf-8")


def call_gemini(api_key: str, payload: bytes) -> dict:
    """POST to gemini-3.8-flash with bounded retries on 429/5xx and network errors."""
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        req = urllib.request.Request(
            API_URL,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        )
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:500]
            last_error = f"HTTP {e.code}: {detail}"
            if e.code not in RETRYABLE_STATUS and not (500 <= e.code < 600):
                raise RuntimeError(f"Non-retryable error from {MODEL}: {last_error}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last_error = f"Network error: {e}"

        if attempt < MAX_RETRIES:
            delay = BACKOFF_DELAYS[attempt - 1]
            print(f"[{MODEL}] attempt {attempt}/{MAX_RETRIES} failed ({last_error}); retrying in {delay}s",
                  file=sys.stderr)
            time.sleep(delay)
        else:
            print(f"[{MODEL}] attempt {attempt}/{MAX_RETRIES} failed ({last_error})", file=sys.stderr)

    raise RuntimeError(f"{MODEL} failed after {MAX_RETRIES} attempts: {last_error}")


def extract_text(response: dict) -> str:
    candidates = response.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"No candidates in response: {json.dumps(response)[:500]}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        reason = candidates[0].get("finishReason", "unknown")
        raise RuntimeError(f"Empty response text (finishReason={reason})")
    return text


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


def main() -> int:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GEMINI_API_KEY is not set.", file=sys.stderr)
        return 1

    topic = (" ".join(sys.argv[1:]).strip()
             or os.environ.get("BLACKFILE_TOPIC", "").strip()
             or "An unsolved mystery from Kerala")

    print(f"Generating Black File Malayalam episode with {MODEL} | topic: {topic}")
    try:
        response = call_gemini(api_key, build_payload(topic))
        raw = strip_code_fences(extract_text(response))
        episode = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"ERROR: Model output is not valid JSON: {e}", file=sys.stderr)
        return 1
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(episode, f, ensure_ascii=False, indent=2)

    print(f"Saved {OUTPUT_FILE} ({len(episode.get('scenes', []))} scenes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
