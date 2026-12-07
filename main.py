import os
import json
from google import genai

def generate_script(topic, language="Urdu"):
    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY secret missing")

    client = genai.Client(api_key=api_key)

    prompt = f"""
Create an original YouTube Shorts script.

Topic: {topic}
Language: {language}
Duration: 45 seconds

Return valid JSON with these keys:
title, description, narration, scenes

Scenes must be a list of objects with:
visual_description, narration_part

Use original wording. Do not invent factual claims.
"""

    response = client.models.generate_content(
        
model="gemini-3.1-flash-lite",
        contents=prompt
    )

    text = response.text.strip()
    text = text.removeprefix("```json").removesuffix("```").strip()
    return json.loads(text)


if __name__ == "__main__":
    topic = os.environ.get("VIDEO_TOPIC", "Constantinople ki fatah")
    result = generate_script(topic)
    print(json.dumps(result, ensure_ascii=False, indent=2))
  
