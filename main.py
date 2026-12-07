
import os
import json
import sys
import time
from google import genai
from google.genai import types


def choose_models(client):
    preferred = [
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
    ]

    available = []
    for model in client.models.list():
        name = getattr(model, "name", "") or ""
        actions = getattr(model, "supported_actions", []) or []

        if name and "generateContent" in actions:
            available.append(name.replace("models/", ""))

    selected = [m for m in preferred if m in available]

    if not selected:
        raise RuntimeError(
            f"No preferred model available. Available models: {available}"
        )

    print("Models to try:", selected)
    return selected


def generate_script(topic, language="Urdu"):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY GitHub Secret missing hai.")

    client = genai.Client(api_key=api_key)

    prompt = f"""
Create an original YouTube Shorts script in {language}.
Topic: {topic}
Duration: about 45 seconds.
Return ONLY valid JSON with keys:
"title", "description", "narration", "scenes".
"scenes" must be a list of objects containing
"visual_description" and "narration_part".
Use natural Urdu narration and factual claims.
Do not include Markdown fences.
"""

    models = choose_models(client)
    last_error = None

    for model_name in models:
        for attempt in range(3):
            try:
                print(
                    f"Trying {model_name}, attempt {attempt + 1}/3"
                )

                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.7,
                    ),
                )

                if not response.text:
                    raise RuntimeError("Gemini returned an empty response.")

                result = json.loads(response.text)

                for key in ["title", "description", "narration", "scenes"]:
                    if key not in result:
                        raise RuntimeError(f"Missing field: {key}")

                return result

            except Exception as error:
                last_error = error
                message = str(error)
                print(f"Attempt failed: {type(error).__name__}: {message}")

                temporary = any(
                    code in message for code in
                    ["503", "429", "500", "UNAVAILABLE", "RESOURCE_EXHAUSTED"]
                )

                if temporary and attempt < 2:
                    time.sleep(10 * (attempt + 1))
                    continue

                if temporary:
                    break

                raise

    raise RuntimeError(f"All model attempts failed. Last error: {last_error}")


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
        
