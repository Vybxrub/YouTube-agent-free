
import os
import json
import sys
import time
import requests

API_URL = "https://api.apinex.bond/v1/chat/completions"
MODEL = "free/deepseek-v4.1-flash"


def generate_script(topic, language="Urdu"):
    api_key = os.environ.get("APINEX_API_KEY")

    if not api_key:
        raise RuntimeError(
            "APINEX_API_KEY GitHub Secret missing hai."
        )

    prompt = f"""
You are a professional Urdu YouTube documentary scriptwriter.

VIDEO TOPIC: {topic}
LANGUAGE: {language}
DURATION: approximately 45-60 seconds.

Instructions:
- Stay strictly on the requested topic.
- Historical facts must be accurate. Never invent dates or quotes.
- Write natural Urdu in Urdu script, not Roman Urdu.
- Create exactly 6 scenes in chronological or logical order.
- Make the opening engaging and ending memorable.
- Each visual_description must be in English.
- Visuals must describe cinematic, realistic documentary images
  suitable for a vertical 9:16 video.
- Each narration_part must be in Urdu script.
- narration must contain the complete narration in scene order.
- Return valid JSON only, without Markdown fences.

Required JSON structure:
{{
  "title": "Urdu video title",
  "description": "Urdu video description",
  "narration": "Complete Urdu narration",
  "scenes": [
    {{
      "visual_description": "Cinematic documentary image in English",
      "narration_part": "Urdu narration for this scene"
    }}
  ]
}}
"""

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You create accurate Urdu documentary scripts. "
                    "Return only valid JSON."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.5,
        "max_tokens": 5000,
    }

    last_error = None

    for attempt in range(2):
        try:
            print(f"Requesting script from APInex ({attempt + 1}/2)...")

            response = requests.post(
                API_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=120,
            )

            if response.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(
                    f"Temporary API error {response.status_code}: "
                    f"{response.text[:500]}"
                )

            response.raise_for_status()
            data = response.json()

            choices = data.get("choices", [])
            if not choices:
                raise RuntimeError(
                    f"APInex returned no choices: {str(data)[:500]}"
                )

            content = choices[0].get("message", {}).get("content", "")

            if isinstance(content, list):
                content = "".join(
                    part.get("text", "")
                    for part in content
                    if isinstance(part, dict)
                )

            content = content.strip()

            if content.startswith("```"):
                content = content.split("\n", 1)[-1]
                if content.endswith("```"):
                    content = content[:-3].strip()

            result = json.loads(content)

            required = ["title", "description", "narration", "scenes"]
            for key in required:
                if key not in result:
                    raise RuntimeError(f"Missing JSON field: {key}")

            if not isinstance(result["title"], str):
                raise RuntimeError("'title' must be text.")

            if not isinstance(result["description"], str):
                raise RuntimeError("'description' must be text.")

            if not isinstance(result["narration"], str):
                raise RuntimeError("'narration' must be text.")

            scenes = result["scenes"]

            if not isinstance(scenes, list) or len(scenes) != 6:
                raise RuntimeError(
                    f"Expected exactly 6 scenes; received "
                    f"{len(scenes) if isinstance(scenes, list) else 'invalid data'}."
                )

            for index, scene in enumerate(scenes, start=1):
                if not isinstance(scene, dict):
                    raise RuntimeError(f"Scene {index} is invalid.")

                for key in ["visual_description", "narration_part"]:
                    if not isinstance(scene.get(key), str):
                        raise RuntimeError(
                            f"Scene {index}: missing or invalid {key}."
                        )

            if not result["narration"].strip():
                raise RuntimeError("Narration is empty.")

            print("SUCCESS: Script generated.")
            print("Model:", MODEL)
            print("Scenes:", len(scenes))
            return result

        except Exception as error:
            last_error = error
            print(f"Attempt {attempt + 1} failed: {error}")

            if attempt == 0:
                print("Retrying in 5 seconds...")
                time.sleep(5)

    raise RuntimeError(f"Script generation failed: {last_error}")


if __name__ == "__main__":
    topic = os.environ.get(
        "VIDEO_TOPIC",
        "Constantinople ki fatah"
    )

    try:
        result = generate_script(topic)

        with open("script.json", "w", encoding="utf-8") as file:
            json.dump(result, file, ensure_ascii=False, indent=2)

        print("SUCCESS: script.json saved.")
        print("Title:", result["title"])

    except Exception as error:
        print(f"ERROR: {type(error).__name__}: {error}")
        sys.exit(1)
        
