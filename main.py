
import os
import json
import sys
import time
from google import genai
from google.genai import types


def choose_models(client):
    preferred = [
        "gemini-2.5-flash",
        "gemini-2.0-flash",
    ]

    try:
        available = []
        for model in client.models.list():
            name = getattr(model, "name", "") or ""
            actions = getattr(model, "supported_actions", []) or []

            if name and (
                "generateContent" in actions
                or not actions
            ):
                clean_name = name.replace("models/", "")
                if "flash" in clean_name.lower():
                    available.append(clean_name)

        selected = [
            model for model in preferred
            if model in available
        ]

        if selected:
            return selected

        if available:
            return available[:3]

    except Exception as error:
        print("Model listing unavailable:", str(error))

    # Fallback: try common models directly.
    return preferred


def generate_script(topic, language="Urdu"):
    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY GitHub Secret missing hai."
        )

    client = genai.Client(api_key=api_key)

    prompt = f"""
You are a professional historical documentary writer
and cinematic 3D scene planner.

USER TOPIC: {topic}
LANGUAGE: {language}
VIDEO LENGTH: approximately 45-60 seconds.

STRICT REQUIREMENTS:
1. Stay focused on the exact user topic.
2. If the topic is historical, write factual history.
3. Never replace history with motivational content.
4. Write natural, easy-to-understand Urdu narration.
5. Use Urdu script for narration, not Roman Urdu.
6. Make 6 separate cinematic scenes.
7. Every visual_description must be in English.
8. Describe realistic 3D historical environments,
   characters, clothing, architecture, lighting,
   atmosphere, camera movement and composition.
9. Avoid modern objects in historical scenes.
10. Each narration_part must match its scene.
11. Keep the complete narration close to 45-60 seconds.
12. Do not claim that images have already been generated.
13. Do not include copyrighted characters or imitate a
    living artist's exact style.

Return ONLY valid JSON in this exact structure:
{{
  "title": "Urdu video title",
  "description": "Urdu video description",
  "narration": "Complete Urdu voiceover",
  "scenes": [
    {{
      "visual_description": "Detailed English cinematic 3D visual prompt",
      "narration_part": "Urdu narration for this scene"
    }}
  ]
}}

No Markdown fences. No text outside JSON.
"""

    models = choose_models(client)
    last_error = None

    for model_name in models:
        for attempt in range(3):
            try:
                print(
                    f"Trying {model_name}, "
                    f"attempt {attempt + 1}/3"
                )

                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.4,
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
                        raise ValueError(
                            f"Missing field: {key}"
                        )

                if not isinstance(result["scenes"], list):
                    raise ValueError(
                        "'scenes' must be a list."
                    )

                if not result["scenes"]:
                    raise ValueError(
                        "Gemini returned no scenes."
                    )

                for index, scene in enumerate(
                    result["scenes"], start=1
                ):
                    if not isinstance(scene, dict):
                        raise ValueError(
                            f"Scene {index} is invalid."
                        )

                    for key in [
                        "visual_description",
                        "narration_part"
                    ]:
                        if not isinstance(
                            scene.get(key), str
                        ) or not scene[key].strip():
                            raise ValueError(
                                f"Scene {index}: "
                                f"missing {key}."
                            )

                if not result["narration"].strip():
                    raise ValueError(
                        "Narration is empty."
                    )

                return result

            except Exception as error:
                last_error = error
                message = str(error)

                print(
                    f"Attempt failed: "
                    f"{type(error).__name__}: {message}"
                )

                temporary_codes = [
                    "429", "500", "502", "503",
                    "504", "UNAVAILABLE",
                    "RESOURCE_EXHAUSTED"
                ]

                temporary = any(
                    code in message.upper()
                    for code in temporary_codes
                )

                if temporary and attempt < 2:
                    time.sleep(5 * (attempt + 1))
                    continue

                if temporary:
                    break

                # Try another model if this model fails.
                break

    raise RuntimeError(
        f"Script generation failed. Last error: {last_error}"
    )


if __name__ == "__main__":
    topic = os.environ.get(
        "VIDEO_TOPIC",
        "Constantinople ki fatah"
    ).strip()

    if not topic:
        print("ERROR: Video topic khaali hai.")
        sys.exit(1)

    try:
        result = generate_script(topic)

        with open(
            "script.json", "w", encoding="utf-8"
        ) as file:
            json.dump(
                result,
                file,
                ensure_ascii=False,
                indent=2
            )

        print("SUCCESS: script.json saved.")
        print("Title:", result["title"])
        print("Scenes:", len(result["scenes"]))

    except Exception as error:
        print(
            f"ERROR: {type(error).__name__}: {error}"
        )
        sys.exit(1)
        
