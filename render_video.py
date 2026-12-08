
import os
import re
import json
import html
import base64
import asyncio
import shutil
import subprocess
import requests

from PIL import Image, ImageDraw, ImageFont, ImageOps
import edge_tts
import arabic_reshaper
from bidi.algorithm import get_display


WIDTH, HEIGHT = 1080, 1920
FPS = 25
VOICE_FILE = "voiceover.mp3"
SUBTITLE_FILE = "subtitles.srt"
OUTPUT_FILE = "output.mp4"
SCENE_DIR = "scene_cards"
ATTRIBUTION_FILE = "image_attributions.txt"

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
APINEX_IMAGE_API = "https://api.apinex.bond/v1/images/generations"

STOP_WORDS = {
    "with", "from", "that", "this", "their", "there",
    "cinematic", "realistic", "ultra", "detailed",
    "scene", "shot", "camera", "lighting", "style",
    "dramatic", "atmosphere", "composition", "image",
    "historical", "beautiful", "high", "quality",
    "wide", "angle", "view", "showing", "shows",
    "3d", "render", "rendered", "portrait", "vertical",
}


def urdu_shape(text):
    return get_display(arabic_reshaper.reshape(str(text)))


def get_font(size, bold=False):
    candidates = []

    if bold:
        candidates.append(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        )

    candidates += [
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    ]

    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue

    return ImageFont.load_default()


def clean_metadata(value):
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    return html.unescape(value).strip()


def search_query(description, title):
    text = f"{description} {title}".lower()
    text = re.sub(r"[^a-z0-9 ]", " ", text)

    words = []
    for word in text.split():
        if (
            len(word) > 3
            and word not in STOP_WORDS
            and word not in words
        ):
            words.append(word)

    return " ".join(words[:6])


def generate_apinex_image(description, title, index):
    """Try APInex image generation for a limited number of scenes."""

    try:
        limit = max(
            0, int(os.environ.get("APINEX_IMAGE_LIMIT", "1"))
        )
    except ValueError:
        limit = 1

    if index > limit:
        return None, None

    api_key = os.environ.get("APINEX_API_KEY", "").strip()
    model = os.environ.get(
        "APINEX_IMAGE_MODEL", "free/nano-banana-2"
    ).strip()

    if not api_key:
        print("APInex skipped: APINEX_API_KEY secret is missing.")
        return None, None

    prompt = (
        "Create one historically grounded cinematic documentary still. "
        f"Video topic: {title}. Scene: {description}. "
        "Show a clear visual moment relevant to this scene. "
        "Use historically plausible clothing, architecture, tools "
        "and materials. Vertical 9:16 composition, photorealistic "
        "cinematic lighting, natural colors, detailed environment. "
        "No text, captions, logos or watermark."
    )

    try:
        print(
            f"Trying APInex image generation for scene {index} "
            f"using model {model}..."
        )

        response = requests.post(
            APINEX_IMAGE_API,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "prompt": prompt,
                "size": "1024x1792",
                "aspect_ratio": "9:16",
                "response_format": "b64_json",
                "n": 1,
            },
            timeout=150,
        )

        if not response.ok:
            # Never print the API key in logs.
            body = response.text.replace(
                api_key, "[REDACTED]"
            )[:350]

            print(
                f"APInex request failed: HTTP "
                f"{response.status_code}. Response: {body}"
            )
            return None, None

        payload = response.json()
        data = payload.get("data") or []

        if not data or not isinstance(data[0], dict):
            print("APInex returned no image data.")
            return None, None

        item = data[0]
        encoded = item.get("b64_json")

        if encoded:
            image_bytes = base64.b64decode(
                encoded, validate=True
            )
        elif item.get("url"):
            image_response = requests.get(
                item["url"], timeout=60
            )
            image_response.raise_for_status()
            image_bytes = image_response.content
        else:
            print("APInex response has no usable image.")
            return None, None

        os.makedirs(SCENE_DIR, exist_ok=True)

        path = os.path.join(
            SCENE_DIR, f"apinex_{index:02d}.png"
        )

        with open(path, "wb") as file:
            file.write(image_bytes)

        with Image.open(path) as image:
            image.verify()

        print(
            f"APInex image generated successfully for scene {index}."
        )

        return path, {
            "query": f"AI-generated scene image: {description}",
            "source": "Generated through APInex image API",
            "artist": "AI-generated",
            "license": "Review APInex/model terms before publishing",
        }

    except Exception as error:
        print(
            f"APInex image error for scene {index}: "
            f"{type(error).__name__}: {error}"
        )
        return None, None


def find_commons_image(description, title, index):
    # First try APInex for the configured test image limit.
    image_path, attribution = generate_apinex_image(
        description, title, index
    )

    if image_path:
        return image_path, attribution

    # If APInex is unavailable, try Wikimedia Commons.
    queries = [
        search_query(description, title),
        search_query(title, ""),
    ]

    for query in queries:
        if not query:
            continue

        try:
            params = {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": query,
                "gsrnamespace": 6,
                "gsrlimit": 8,
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiurlwidth": 1600,
            }

            response = requests.get(
                COMMONS_API,
                params=params,
                headers={
                    "User-Agent": "UrduDocumentaryVideoBuilder/1.1"
                },
                timeout=25,
            )
            response.raise_for_status()

            pages = response.json().get(
                "query", {}
            ).get("pages", {})

            if not pages:
                continue

            for page in pages.values():
                infos = page.get("imageinfo", [])

                if not infos:
                    continue

                info = infos[0]
                mime = info.get("mime", "")

                if not mime.startswith("image/"):
                    continue

                if mime in ("image/svg+xml", "image/tiff"):
                    continue

                image_url = (
                    info.get("thumburl") or info.get("url")
                )

                if not image_url:
                    continue

                image_response = requests.get(
                    image_url,
                    headers={
                        "User-Agent": "UrduDocumentaryVideoBuilder/1.1"
                    },
                    timeout=40,
                )
                image_response.raise_for_status()

                source_path = os.path.join(
                    SCENE_DIR, f"source_{index:02d}.img"
                )

                with open(source_path, "wb") as file:
                    file.write(image_response.content)

                with Image.open(source_path) as test_image:
                    test_image.verify()

                metadata = info.get("extmetadata", {})

                artist = clean_metadata(
                    metadata.get("Artist", {}).get("value", "")
                )

                license_name = clean_metadata(
                    metadata.get("LicenseShortName", {}).get(
                        "value", "License not listed"
                    )
                )

                source_page = info.get(
                    "descriptionurl", image_url
                )

                return source_path, {
                    "query": query,
                    "source": source_page,
                    "artist": artist or "Not listed",
                    "license": license_name,
                }

        except Exception as error:
            print(
                f"Commons search failed for scene {index}, "
                f"query '{query}': "
                f"{type(error).__name__}: {error}"
            )

    return None, None


def make_fallback_image(title, description, index):
    # Only used when APInex and Commons both fail.
    image = Image.new(
        "RGB", (WIDTH, HEIGHT), (18, 25, 35)
    )

    draw = ImageDraw.Draw(image)

    draw.rectangle(
        (45, 45, WIDTH - 45, HEIGHT - 45),
        outline=(80, 91, 104),
        width=3,
    )

    label_font = get_font(34)
    title_font = get_font(48, bold=True)

    draw.text(
        (WIDTH // 2, 110),
        urdu_shape(f"منظر {index}"),
        font=label_font,
        fill=(230, 201, 150),
        anchor="mm",
    )

    safe_title = str(title).strip()[:100]

    draw.multiline_text(
        (WIDTH // 2, HEIGHT // 2),
        urdu_shape(safe_title),
        font=title_font,
        fill="white",
        anchor="mm",
        align="center",
        spacing=20,
    )

    path = os.path.join(
        SCENE_DIR, f"scene_{index:02d}.jpg"
    )

    image.save(path, quality=92)
    return path


def make_scene_card(source_path, title, index):
    if not source_path:
        return make_fallback_image(title, "", index)

    with Image.open(source_path) as original:
        image = ImageOps.exif_transpose(
            original
        ).convert("RGB")

        image = ImageOps.fit(
            image,
            (WIDTH, HEIGHT),
            method=Image.Resampling.LANCZOS,
        )

    # Reserve the bottom area for subtitles.
    overlay = Image.new(
        "RGBA", image.size, (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(overlay)

    draw.rectangle(
        (0, 0, WIDTH, 105),
        fill=(0, 0, 0, 90),
    )

    image = Image.alpha_composite(
        image.convert("RGBA"), overlay
    )

    draw = ImageDraw.Draw(image)

    draw.text(
        (WIDTH // 2, 53),
        urdu_shape(f"منظر {index}"),
        font=get_font(28),
        fill=(242, 211, 160),
        anchor="mm",
    )

    path = os.path.join(
        SCENE_DIR, f"scene_{index:02d}.jpg"
    )

    image.convert("RGB").save(path, quality=94)
    return path


async def create_voice(narration):
    # Keep the existing Urdu voice unchanged.
    voice = os.environ.get(
        "URDU_VOICE", "ur-PK-UzmaNeural"
    )

    communicate = edge_tts.Communicate(
        narration, voice=voice
    )

    await communicate.save(VOICE_FILE)


def get_audio_duration(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    duration = float(result.stdout.strip())

    if duration <= 0:
        raise RuntimeError("Audio duration invalid hai.")

    return duration


def srt_time(seconds):
    total_ms = max(0, round(seconds * 1000))

    hours, remainder = divmod(total_ms, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, milliseconds = divmod(remainder, 1000)

    return (
        f"{hours:02}:{minutes:02}:{secs:02},"
        f"{milliseconds:03}"
    )


def write_subtitles(narration, duration):
    words = narration.split()

    if not words:
        raise RuntimeError(
            "Narration se subtitles nahi ban sakin."
        )

    chunks = [
        " ".join(words[i:i + 6])
        for i in range(0, len(words), 6)
    ]

    weights = [
        len(chunk.split()) for chunk in chunks
    ]

    total_words = sum(weights)
    cursor = 0.0

    with open(
        SUBTITLE_FILE, "w", encoding="utf-8"
    ) as file:
        for number, (chunk, weight) in enumerate(
            zip(chunks, weights), start=1
        ):
            start = cursor
            cursor += duration * weight / total_words
            end = min(duration, cursor)

            file.write(f"{number}\n")
            file.write(
                f"{srt_time(start)} --> {srt_time(end)}\n"
            )
            file.write(chunk + "\n\n")


def write_attributions(items):
    with open(
        ATTRIBUTION_FILE, "w", encoding="utf-8"
    ) as file:
        file.write(
            "Image sources and licence information\n"
            "Review each source and its licence before reuse.\n\n"
        )

        if not items:
            file.write(
                "No external images were downloaded.\n"
            )

        for index, item in enumerate(items, start=1):
            file.write(f"Scene {index}\n")
            file.write(f"Search: {item['query']}\n")
            file.write(f"Source: {item['source']}\n")
            file.write(f"Artist: {item['artist']}\n")
            file.write(f"Licence: {item['license']}\n\n")


def escape_filter_path(path):
    return (
        os.path.abspath(path)
        .replace("\\", "/")
        .replace(":", r"\:")
    )


def render_video(cards, scene_weights, duration):
    if not cards:
        raise RuntimeError(
            "Video ke liye koi scene nahi mila."
        )

    total_weight = sum(scene_weights) or len(cards)

    scene_durations = [
        duration * weight / total_weight
        for weight in scene_weights
    ]

    inputs = []
    filters = []

    for index, (card, seconds) in enumerate(
        zip(cards, scene_durations)
    ):
        inputs += [
            "-loop", "1",
            "-framerate", str(FPS),
            "-i", card,
        ]

        drift = 6 if index % 2 == 0 else -6

        filters.append(
            f"[{index}:v]"
            "scale=1200:2134:force_original_aspect_ratio=increase,"
            "crop=1200:2134,"
            "zoompan="
            "z='min(zoom+0.0005,1.10)':"
            f"x='iw/2-(iw/zoom/2)+{drift}*sin(on/45)':"
            "y='ih/2-(ih/zoom/2)':"
            f"d=1:s={WIDTH}x{HEIGHT}:fps={FPS},"
            f"trim=duration={seconds:.4f},"
            "setpts=PTS-STARTPTS,setsar=1,"
            "format=yuv420p"
            f"[v{index}]"
        )

    joined = "".join(
        f"[v{index}]"
        for index in range(len(cards))
    )

    filters.append(
        f"{joined}concat=n={len(cards)}:v=1:a=0[base]"
    )

    subtitle_path = escape_filter_path(
        SUBTITLE_FILE
    )

    filters.append(
        f"[base]subtitles='{subtitle_path}':"
        "force_style='FontName=Noto Naskh Arabic,"
        "FontSize=24,Alignment=2,MarginV=155,"
        "Outline=2,Shadow=1,"
        "PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000'[vout]"
    )

    command = [
        "ffmpeg", "-y",
        *inputs,
        "-i", VOICE_FILE,
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", f"{len(cards)}:a",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        OUTPUT_FILE,
    ]

    subprocess.run(command, check=True)


def main():
    if not os.path.isfile("script.json"):
        raise FileNotFoundError(
            "script.json nahi mili. Pehle main.py run karo."
        )

    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg installed nahi hai.")

    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe installed nahi hai.")

    with open(
        "script.json", "r", encoding="utf-8"
    ) as file:
        script = json.load(file)

    title = str(
        script.get("title", "Urdu Documentary")
    ).strip()

    narration = str(
        script.get("narration", "")
    ).strip()

    scenes = script.get("scenes", [])

    if not narration:
        raise RuntimeError(
            "script.json mein narration khaali hai."
        )

    if not isinstance(scenes, list):
        raise RuntimeError(
            "script.json ka scenes field list nahi hai."
        )

    if not scenes:
        scenes = [{
            "visual_description": title,
            "narration_part": narration,
        }]

    # Remove old scene cards before generating new ones.
    if os.path.isdir(SCENE_DIR):
        shutil.rmtree(SCENE_DIR)

    os.makedirs(SCENE_DIR, exist_ok=True)

    cards = []
    weights = []
    attributions = []

    for index, scene in enumerate(
        scenes, start=1
    ):
        if not isinstance(scene, dict):
            scene = {}

        visual = str(
            scene.get("visual_description", title)
        ).strip()

        scene_text = str(
            scene.get("narration_part", "")
        ).strip()

        print(
            f"Preparing scene {index}/{len(scenes)}"
        )

        source_path, attribution = find_commons_image(
            visual, title, index
        )

        if source_path:
            print(
                f"Image source ready for scene {index}."
            )
        else:
            print(
                f"WARNING: No image found for scene {index}; "
                "using fallback card."
            )

        cards.append(
            make_scene_card(
                source_path, title, index
            )
        )

        weights.append(
            max(1, len(scene_text.split()))
        )

        if attribution:
            attributions.append(attribution)

    write_attributions(attributions)

    print("Creating Urdu voiceover...")
    asyncio.run(create_voice(narration))

    duration = get_audio_duration(VOICE_FILE)

    print(f"Voice duration: {duration:.1f} seconds")

    write_subtitles(narration, duration)

    print(
        "Rendering video with smooth motion and Urdu subtitles..."
    )

    render_video(cards, weights, duration)

    if (
        not os.path.isfile(OUTPUT_FILE)
        or os.path.getsize(OUTPUT_FILE) < 100000
    ):
        raise RuntimeError(
            "output.mp4 nahi bani ya bohat chhoti hai."
        )

    print(f"SUCCESS: {OUTPUT_FILE} created.")
    print(f"Duration: {duration:.1f} seconds")
    print(f"Scenes: {len(cards)}")
    print(f"Image credits: {ATTRIBUTION_FILE}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            f"ERROR: {type(error).__name__}: {error}"
        )
        raise
    
