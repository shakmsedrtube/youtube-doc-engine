import json
import os
import time
from google import genai
from google.genai import errors

OUTPUT_FILE = "blackfile_episode.json"
MODELS_TO_TRY = [
    "gemini-3.8-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash",
]


def generate_with_retry(client: genai.Client, prompt: str) -> str:
    last_error = None

    for model_name in MODELS_TO_TRY:
        for attempt in range(1, 4):
            try:
                print(f"Trying model '{model_name}' (attempt {attempt}/3)...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                text = (response.text or "").strip()
                if text:
                    print(f"Success with model '{model_name}'.")
                    return text
            except errors.APIError as e:
                last_error = e
                code = getattr(e, "code", None)
                msg = str(e)
                print(f"APIError on {model_name} (code={code}): {msg}")
                if code in (503, 429, 500, 502, 504) or "503" in msg or "UNAVAILABLE" in msg:
                    wait_seconds = 6 * attempt
                    print(f"High demand/temporary error. Waiting {wait_seconds}s before retry...")
                    time.sleep(wait_seconds)
                else:
                    break
            except Exception as e:
                last_error = e
                print(f"Unexpected error on {model_name}: {e}")
                time.sleep(5)

    raise RuntimeError(f"All models/retries failed. Last error: {last_error}")


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set.")

    client = genai.Client(api_key=api_key)

    prompt = """
You are a documentary scriptwriter for "Black File Malayalam", a dark mystery and investigative storytelling channel in Malayalam.
Create a gripping documentary episode on a real or historical mysterious/investigative case, incident, or secret file.

Return ONLY valid JSON (no markdown fences, no extra text) with this exact structure:
{
  "title": "Catchy Malayalam documentary title",
  "hook": "Short dramatic opening hook in Malayalam",
  "dossier_cards": [
    "Key clue or timeline point 1 in Malayalam",
    "Key clue or timeline point 2 in Malayalam",
    "Key clue or timeline point 3 in Malayalam"
  ],
  "narration_malayalam": "Full engaging Malayalam voiceover narration script (around 150-250 words) suitable for a documentary video",
  "pixabay_keywords": [
    "dark forest mist",
    "old archive files",
    "night city street"
  ]
}
"""

    raw_text = generate_with_retry(client, prompt)

    if raw_text.startswith("```"):
        lines = raw_text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw_text = "\n".join(lines).strip()

    data = json.loads(raw_text)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print("Generated:", OUTPUT_FILE)
    print("Title:", data.get("title", ""))


if __name__ == "__main__":
    main()
