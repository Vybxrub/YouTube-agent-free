
import os
import json
import asyncio
import subprocess
import shutil
import re
import textwrap

from PIL import Image, ImageDraw, ImageFont
import edge_tts
import arabic_reshaper
from bidi.algorithm import get_display


WIDTH, HEIGHT = 1080, 1920
FPS = 25
OUTPUT = "output.mp4"
VOICE_FILE = "voiceover.mp3"
SUBTITLE_FILE = "subtitles.srt"
SCENE_DIR = "scene_cards"

BG_COLORS = [
    (16, 28, 48),
    (35, 24, 48),
    (18, 42, 52),
    (46, 31, 22),
    (25, 35, 60),
    (32, 28, 40),
]


def urdu_shape(text):
    text = str(text)
    return get_display(arabic_reshaper.reshape(text))


def get_font(size):
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    ]

    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass

    return ImageFont.load_default()


def wrap_words(text, max_chars=24):
    words = str(text).split()
    lines = []
    current = ""

    for word in words:
        trial = f"{current} {word}".strip()
        if len(trial) > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = trial

    if current:
        lines.append(current)

    return "\n".join(lines)


def make_scene_card(title, description, index):
    os.makedirs(SCENE_DIR, exist_ok=True)

    image = Image.new("RGB", (WIDTH, HEIGHT), BG_COLORS[index % len(BG_COLORS)])
    draw = ImageDraw.Draw(image)

    # Decorative cinematic frame
    margin = 55
    draw.rounded_rectangle(
        (margin, margin, WIDTH - margin, HEIGHT - margin),
        radius=35,
        outline=(218, 177, 92),
        width=4,
    )

    # Scene number
    label_font = get_font(38)
    title_font = get_font(68)
    desc_font = get_font(48)

    draw.text(
        (WIDTH // 2, 180),
        urdu_shape(f"منظر {index + 1}"),
        font=label_font,
        fill=(235, 194, 112),
        anchor="mm",
        direction="rtl",
    )

    # Main title
    title_lines = wrap_words(title, 20)
    draw.multiline_text(
        (WIDTH // 2, 570),
        urdu_shape(title_lines),
        font=title_font,
        fill=(255, 255, 255),
        anchor="mm",
        align="center",
        spacing=25,
        direction="rtl",
    )

    # Scene description
    desc_lines = wrap_words(description, 25)
    draw.multiline_text(
        (WIDTH // 2, 1050),
        urdu_shape(desc_lines),
        font=desc_font,
        fill=(220, 226, 235),
        anchor="mm",
        align="center",
        spacing=22,
        direction="rtl",
    )

    # Bottom accent
    draw.line(
        (WIDTH // 2 - 120, 1500, WIDTH // 2 + 120, 1500),
        fill=(218, 177, 92),
        width=5,
    )

    path = os.path.join(SCENE_DIR, f"scene_{index + 1:02d}.png")
    image.save(path)
    return path


def srt_timestamp(seconds):
    milliseconds = int(round(seconds * 1000))
    hours = milliseconds // 3600000
    milliseconds %= 3600000
    minutes = milliseconds // 60000
    milliseconds %= 60000
    secs = milliseconds // 1000
    milliseconds %= 1000

    return (
        f"{hours:02}:{minutes:02}:{secs:02},"
        f"{milliseconds:03}"
    )


def split_subtitle_text(text, max_words=7):
    words = str(text).split()
    chunks = []

    for start in range(0, len(words), max_words):
        chunks.append(" ".join(words[start:start + max_words]))

    return chunks or [""]


def make_subtitles(narration, duration, scene_parts):
    # Divide narration into readable chunks.
    chunks = split_subtitle_text(narration, 7)
    if not chunks:
        return

    # Approximate timings based on text length.
    weights = [max(1, len(chunk.split())) for chunk in chunks]
    total_weight = sum(weights)

    cursor = 0.0
    entries = []

    for chunk, weight in zip(chunks, weights):
        start = cursor
        cursor += duration * weight / total_weight
        end = min(duration, cursor)

        entries.append((start, end, chunk))

    with open(SUBTITLE_FILE, "w", encoding="utf-8") as f:
        for i, (start, end, text) in enumerate(entries, 1):
            f.write(f"{i}\n")
            f.write(
                f"{srt_timestamp(start)} --> "
                f"{srt_timestamp(end)}\n"
            )
            f.write(text + "\n\n")


async def make_voice(text):
    voice = os.environ.get("URDU_VOICE", "ur-PK-UzmaNeural")
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(VOICE_FILE)


def get_audio_duration(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    return max(1.0, float(result.stdout.strip()))


def escape_filter_path(path):
    return os.path.abspath(path).replace("\\", "/").replace(":", r"\:")


def render_video(cards, duration):
    if not cards:
        raise RuntimeError("Koi scene card generate nahi hui.")

    # Give each scene an equal share of the narration duration.
    scene_duration = duration / len(cards)
    filter_parts = []
    inputs = []

    for i, card in enumerate(cards):
        inputs.extend(["-loop", "1", "-framerate", str(FPS), "-i", card])

        frames = max(1, int(scene_duration * FPS))
        # Subtle alternating pan direction and slow zoom.
        if i % 2 == 0:
            x_expr = "iw/2-(iw/zoom/2)+8*sin(on/35)"
        else:
            x_expr = "iw/2-(iw/zoom/2)-8*sin(on/35)"

        filter_parts.append(
            f"[{i}:v]"
            f"scale=1200:2134,"
            f"zoompan=z='min(zoom+0.0007,1.08)':"
            f"x='{x_expr}':"
            f"y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
            f"setsar=1,format=yuv420p[v{i}]"
        )

    concat_inputs = "".join(f"[v{i}]" for i in range(len(cards)))
    filter_parts.append(
        f"{concat_inputs}concat=n={len(cards)}:v=1:a=0[base]"
    )

    # Burn Urdu subtitles into the video.
    subtitle_path = escape_filter_path(SUBTITLE_FILE)
    filter_parts.append(
        f"[base]subtitles='{subtitle_path}':"
        f"force_style='FontName=DejaVu Sans,"
        f"FontSize=22,Alignment=2,MarginV=150,"
        f"Outline=2,Shadow=1,"
        f"PrimaryColour=&H00FFFFFF,"
        f"OutlineColour=&H00000000'[vout]"
    )

    command = [
        "ffmpeg", "-y",
        *inputs,
        "-i", VOICE_FILE,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-map", f"{len(cards)}:a",
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        OUTPUT,
    ]

    subprocess.run(command, check=True)


def main():
    if not os.path.exists("script.json"):
        raise FileNotFoundError(
            "script.json nahi mili. Pehle main.py run karo."
        )

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("FFmpeg aur ffprobe installed hone chahiye.")

    with open("script.json", "r", encoding="utf-8") as f:
        script = json.load(f)

    title = script.get("title", "Urdu Documentary")
    narration = script.get("narration", "").strip()
    scenes = script.get("scenes", [])

    if not narration:
        raise RuntimeError("script.json mein narration khaali hai.")

    if not scenes:
        scenes = [{
            "visual_description": title,
            "narration_part": narration,
        }]

    # Create separate scene cards.
    cards = []
    for i, scene in enumerate(scenes):
        description = scene.get("visual_description", title)
        cards.append(make_scene_card(title, description, i))

    # Generate narration.
    asyncio.run(make_voice(narration))
    duration = get_audio_duration(VOICE_FILE)

    # Generate Urdu subtitle file and render.
    make_subtitles(
        narration,
        duration,
        [s.get("narration_part", "") for s in scenes],
    )

    render_video(cards, duration)
    print(f"SUCCESS: {OUTPUT} created; duration={duration:.1f}s")


if __name__ == "__main__":
    main()
    
