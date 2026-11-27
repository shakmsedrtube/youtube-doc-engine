import json
import os
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

PROMPT = """
You are the lead investigative documentary scriptwriter for 'Black File Malayalam' (@BlackFileML).
Create a high-RPM Malayalam documentary script in a fast-paced, data-driven Netflix / MagnatesMedia investigation style (NOT slow traditional crime storytelling).

Topic rules:
- Focus on major financial frauds, corporate collapses, tech/cyber heists, systemic loopholes, or high-stakes power plays.
- Avoid graphic gore or sensational murder narration.
- Start immediately with a shocking climax hook (big numbers, a sudden collapse, or a critical flaw), followed by a clear Blueprint Breakdown (how it was planned -> the system loophole -> how one mistake exposed it).
- Include brief on-screen Dossier / Data callouts (figures, years, key terms) and English stock footage keywords for Pixabay.

Return ONLY valid JSON with this exact structure:
{
  "title": "Catchy Malayalam documentary title",
  "hook": "First 10-second shocking Malayalam hook",
  "narration_malayalam": "Full engaging Malayalam voiceover script (approx 350-500 words)",
  "dossier_cards": [
    {"label": "Short label", "value": "Key figure or fact"}
  ],
  "pixabay_queries": ["3 to 5 concise English search terms for stock videos/images"]
}
"""

def generate_episode(topic: str | None = None) -> dict:
    user_input = (
        f"Topic: {topic}"
        if topic
        else "Pick a compelling, well-documented financial fraud, corporate downfall, or systemic investigation case."
    )
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=f"{PROMPT}\n\n{user_input}",
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.7,
        ),
    )
    return json.loads(response.text)

if __name__ == "__main__":
    data = generate_episode()
    with open("blackfile_episode.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Saved blackfile_episode.json:", data.get("title"))
