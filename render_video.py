import os
import json
import asyncio
import subprocess
import shutil
from PIL import Image, ImageDraw, ImageFont
import edge_tts
import arabic_reshaper
from bidi.algorithm import get_display

WIDTH, HEIGHT = 1080, 1920

def urdu_shape(text):
    return get_display(arabic_reshaper.reshape(str(text)))

def make_card(title):
    image = Image.new("RGB", (WIDTH, HEIGHT), (16, 28, 48))
    draw = ImageDraw.Draw(image)

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    title_font = ImageFont.truetype(font_path, 66)
    label_font = ImageFont.truetype(font_path, 36)

    draw.text(
        (WIDTH // 2, 420),
        urdu_shape("آپ کی نئی ویڈیو"),
        font=label_font,
        fill=(230, 190, 90),
        anchor="mm",
        direction="rtl"
    )

    shaped_title = urdu_shape(title)
    draw.multiline_text(
        (WIDTH // 2, 850),
        shaped_title,
        font=title_font,
        fill="white",
        anchor="mm",
        align="center",
        spacing=25,
        direction="rtl"
    )

    draw.text(
        (WIDTH // 2, 1450),
        "AI GENERATED VIDEO",
        font=label_font,
        fill=(180, 200, 220),
        anchor="mm"
    )

    image.save("video_card.png")

async def make_voice(text):
    voice = os.environ.get("URDU_VOICE", "ur-PK-UzmaNeural")
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save("voiceover.mp3")

def main():
    if not os.path.exists("script.json"):
        raise FileNotFoundError(
            "script.json nahi mili. Pehle AI script generation step chalao."
        )

    with open("script.json", "r", encoding="utf-8") as f:
        script = json.load(f)

    title = script["title"]
    narration = script["narration"]

    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg installed nahi hai.")

    make_card(title)
    asyncio.run(make_voice(narration))

    subprocess.run([
        "ffmpeg", "-y",
        "-loop", "1",
        "-framerate", "25",
        "-i", "video_card.png",
        "-i", "voiceover.mp3",
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-shortest",
        "-movflags", "+faststart",
        "output.mp4"
    ], check=True)

    print("SUCCESS: output.mp4 ban gayi!")

if __name__ == "__main__":
    main()
                                                   
