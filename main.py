
import os
import json
import sys
import time
from google import genai
from google.genai import types


PREFERRED_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
]


def choose_models(client):
    available = []

    try:
        for model in client.models.list():
            name = (getattr(model, "name", "") or "").replace(
                "models/", ""
            )
            actions = getattr(model, "supported_actions", []) or []

            if name and (
                not actions or "generateContent" in actions
            ):
                available.append(name)

    except Exception as error:
        print("Model list unavailable:", str(error))

    selected = [
        name for name in PREFERRED_MODELS
        if name in available
    ]

    # Try current preferred model names even if model listing fails.
    if not selected and not available:
        selected = PREFERRED_MODELS.copy()

    # If preferred models are not listed, try other listed models.
    if not selected and available:
        selected = available

    if not selected:
        raise RuntimeError(
            "No usable Gemini models found. Check your API key "
            "and available models in Google AI Studio."
        )

    print("Models to try:", selected)
    return selected


def generate_script(topic, language="Urdu"):
    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY GitHub Secret missing hai."
        )

    client = genai.Client(api_key=api_key)

    prompt = f"""
You are a professional Urdu YouTube documentary scriptwriter.

VIDEO TOPIC: {topic}
LANGUAGE: {language}
DURATION: approximately 45-60 seconds.

IMPORTANT:
- Stay strictly on the requested topic.
- If the topic is historical, explain real historical events.
- Do not invent dates, quotations, people, or facts.
- Write narration in natural Urdu script, not Roman Urdu.
- Make the opening engaging and the ending memorable.
- Create exactly 6 scenes in chronological or logical order.
- Each visual_description must be in English.
- Visuals should describe cinematic, realistic historical or
  documentary imagery suitable for vertical 9:16 video.
- Each narration_part must be in Urdu script.
- narration must contain the complete narration in scene order.
- Do not include Markdown fences or extra text.

Return valid JSON with exactly these keys:
"title", "description", "narration", "scenes"

Each scene must contain:
"visual_description", "narration_part"

Example structure:
{{
  "title": "عنوان",
  "description": "ویڈیو کی تفصیل",
  "narration": "مکمل اردو وائس اوور",
  "scenes": [
    {{
      "visual_description": "Cinematic documentary image...",
      "narration_part": "اردو وائس اوور کا حصہ"
    }}
  ]
}}
"""

    models = choose_models(client)
    last_error = None

    for model_name in models:
        for attempt in range(2):
            try:
                print(
                    f"Trying {model_name}, "
                    f"attempt {attempt + 1}/2"
                )

                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.5,
                    ),
                )

                if not response.text:
                    raise RuntimeError(
                        "Gemini returned an empty response."
                    )

                result = json.loads(response.text)

                required = [
                    "title", "description",
                    "narration", "scenes"
                ]

                for key in required:
                    if key not in result:
                        raise RuntimeError(
                            f"Missing field: {key}"
                        )

                if not isinstance(result["scenes"], list):
                    raise RuntimeError(
                        "'scenes' must be a list."
                    )

                if not result["scenes"]:
                    raise RuntimeError(
                        "Gemini returned no scenes."
                    )

                for index, scene in enumerate(result["scenes"]):
                    for key in [
                        "visual_description",
                        "narration_part"
                    ]:
                        if not isinstance(scene.get(key), str):
                            raise RuntimeError(
                                f"Scene {index + 1}: "
                                f"missing or invalid {key}"
                            )

                if not isinstance(result["narration"], str):
                    raise RuntimeError(
                        "'narration' must be text."
                    )

                print("SUCCESS: Script generated.")
                print("Model used:", model_name)
                print("Scenes:", len(result["scenes"]))
                return result

            except Exception as error:
                last_error = error
                message = str(error)
                print(
                    f"Model {model_name} failed: "
                    f"{type(error).__name__}: {message}"
                )

                upper_message = message.upper()

                model_unavailable = any(
                    term in upper_message
                    for term in [
                        "404",
                        "NOT_FOUND",
                        "MODEL_NOT_FOUND",
                        "UNSUPPORTED",
                    ]
                )

                temporary = any(
                    term in upper_message
                    for term in [
                        "429",
                        "500",
                        "503",
                        "UNAVAILABLE",
                        "RESOURCE_EXHAUSTED",
                        "INTERNAL",
                    ]
                )

                if model_unavailable:
                    print("Trying the next model...")
                    break

                if temporary and attempt == 0:
                    print("Temporary error; waiting 5 seconds...")
                    time.sleep(5)
                    continue

                # Do not hide invalid keys or other configuration errors.
                if not temporary:
                    raise

                break

    raise RuntimeError(
        "All attempted Gemini models failed. "
        f"Last error: {last_error}"
    )


if __name__ == "__main__":
    topic = os.environ.get(
        "VIDEO_TOPIC",
        "Constantinople ki fatah"
    )

    try:
        result = generate_script(topic)

        with open("script.json", "w", encoding="utf-8") as file:
            json.dump(
                result,
                file,
                ensure_ascii=False,
                indent=2
            )

        print("SUCCESS: script.json saved.")
        print("Title:", result["title"])

    except Exception as error:
        print(f"ERROR: {type(error).__name__}: {error}")
        sys.exit(1)
                    
