
import os
import json
import sys
from google import genai
from google.genai import types


def choose_model(client):
    preferred = "gemini-3.5-flash-lite"

    available = []
    for model in client.models.list():
        name = getattr(model, "name", "") or ""
        actions = getattr(model, "supported_actions", []) or []

        if name and "generateContent" in actions:
            available.append(name.replace("models/", ""))

    if preferred in available:
        print(f"Using available model: {preferred}")
        return preferred

    raise RuntimeError(
        f"Model {preferred} unavailable. Available models: {available}"
    )


def generate_script(topic, language="Urdu"):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY GitHub Secret missing hai.")

    client = genai.Client(api_key=api_key)
    model_name = choose_model(client)

    prompt = f"""
Create an original YouTube Shorts script in {language}.
Topic: {topic}
Duration: about 45 seconds.
Return ONLY valid JSON with these keys:
"title", "description", "narration", "scenes".
"scenes" must be a list of objects with "visual_description"
and "narration_part".
Use natural Urdu narration and factual historical claims.
Do not include Markdown fences.
"""

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.7,
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini ne empty response diya.")

    result = json.loads(response.text)

    for key in ["title", "description", "narration", "scenes"]:
        if key not in result:
            raise RuntimeError(f"AI response mein {key} missing hai.")

    return result


if __name__ == "__main__":
    topic = os.environ.get("VIDEO_TOPIC", "Constantinople ki fatah")

    try:
        result = generate_script(topic)

        with open("script.json", "w", encoding="utf-8") as file:
            json.dump(result, file, ensure_ascii=False, indent=2)

        print("SUCCESS: script.json saved.")
        print("Title:", result["title"])

    except Exception as error:
        print(f"ERROR: {type(error).__name__}: {error}")
        sys.exit(1)
        
