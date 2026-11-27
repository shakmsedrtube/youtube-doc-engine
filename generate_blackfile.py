import json
import os
from google import genai

OUTPUT_FILE = "blackfile_episode.json"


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

    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
    )

    raw_text = (response.text or "").strip()

    # Clean markdown code fences if the model includes them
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
