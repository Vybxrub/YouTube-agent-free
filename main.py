
import os
import json
import sys
from google import genai
from google.genai import types


def choose_model(client):
    preferred = [
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-3.1-flash-lite",
    ]

    available = []

    for model in client.models.list():
        name = getattr(model, "name", "") or ""
        actions = getattr(model, "supported_actions", []) or []

        if "generateContent" in actions and name:
            available.append(name.replace("models/", ""))

    for candidate in preferred:
        if candidate in available:
            print(f"Using available model: {candidate}")
            return candidate

    if available:
        print(f"Using available model: {available[0]}")
        return available[0]

    raise RuntimeError(
        "No model supporting generateContent was found. "
        "Check your API key and model access."
    )


def generate_script(topic, language="Urdu"):
    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing from GitHub Actions Secrets."
        )

    client = genai.Client(api_key=api_key)
    model_name = choose_model(client)

    prompt = f"""
Create an original YouTube Shorts script.

Topic: {topic}
Language: {language}
Target duration: 45 seconds.

Return only valid JSON with these keys:
title, description, narration, scenes.

scenes must be a list of objects containing:
visual_description, narration_part.

Use original wording. Keep historical claims factual.
Write narration naturally for voiceover.
Do not include markdown fences.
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
        raise RuntimeError("The AI returned an empty response.")

    result = json.loads(response.text)

    required = ["title", "description", "narration", "scenes"]
    missing = [key for key in required if key not in result]

    if missing:
        raise RuntimeError(
            "AI response is missing fields: " + ", ".join(missing)
        )

    return result


if __name__ == "__main__":
    topic = os.environ.get(
        "VIDEO_TOPIC",
        "Constantinople ki fatah"
    )

    try:
        result = generate_script(topic)
        print(json.dumps(result, ensure_ascii=False, indent=2))

        with open("script.json", "w", encoding="utf-8") as file:
            json.dump(result, file, ensure_ascii=False, indent=2)

        print("SUCCESS: Script saved to script.json")

    except Exception as error:
        print(f"ERROR: {type(error).__name__}: {error}")
        sys.exit(1)
            
