import asyncio
import json
import os
import subprocess
import edge_tts
from playwright.async_api import async_playwright

VOICE = "si-LK-ThiliniNeural"  # Change to "si-LK-SameeraNeural" for male voice
FPS = 30
WIDTH = 1920
HEIGHT = 1080


async def generate_tts_and_timings(text: str):
    communicate = edge_tts.Communicate(text, VOICE, boundary="WordBoundary")
    word_timings = []
    with open("narration.mp3", "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_sec = chunk["offset"] / 10_000_000
                dur_sec = chunk["duration"] / 10_000_000
                word_timings.append({
                    "word": chunk["text"],
                    "start": start_sec,
                    "end": start_sec + dur_sec,
                })
    return word_timings


def get_audio_duration(filename: str) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", filename
    ]
    return float(subprocess.check_output(cmd).decode().strip())


def build_html(words_data):
    spans = []
    for i, item in enumerate(words_data):
        spans.append(f'<span class="word" id="w-{i}">{item["word"]}</span>')
    words_html = " ".join(spans)
    timings_json = json.dumps(words_data, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="si">
<head>
<meta charset="UTF-8">
<style>
  @import url('https://googleapis.com');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {WIDTH}px;
    height: {HEIGHT}px;
    overflow: hidden;
    font-family: 'Noto Sans Sinhala', sans-serif;
    background: radial-gradient(circle at 20% 20%, #1e293b, #0f172a 70%, #020617);
    display: flex;
    align-items: center;
    justify-content: center;
    position: relative;
  }}
  .orb {{
    position: absolute;
    border-radius: 50%;
    filter: blur(90px);
    opacity: 0.45;
  }}
  .orb1 {{ width: 520px; height: 520px; background: #3b82f6; top: -80px; left: -60px; }}
  .orb2 {{ width: 480px; height: 480px; background: #8b5cf6; bottom: -100px; right: -40px; }}
  .card {{
    position: relative;
    z-index: 2;
    width: 82%;
    padding: 70px 80px;
    background: rgba(15, 23, 42, 0.72);
    border: 2px solid rgba(255, 255, 255, 0.12);
    border-radius: 36px;
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.6);
    text-align: center;
    line-height: 1.75;
  }}
  .word {{
    display: inline-block;
    font-size: 64px;
    font-weight: 800;
    color: rgba(255, 255, 255, 0.45);
    margin: 0 10px;
    transition: transform 0.12s ease, color 0.12s ease;
  }}
  .word.spoken {{
    color: rgba(255, 255, 255, 0.92);
  }}
  .word.active {{
    color: #facc15;
    transform: scale(1.12);
    text-shadow: 0 0 28px rgba(250, 204, 21, 0.65);
  }}
</style>
</head>
<body>
  <div class="orb orb1" id="orb1"></div>
  <div class="orb orb2" id="orb2"></div>
  <div class="card">
    {words_html}
  </div>
  <script>
    const timings = {timings_json};
    window.setTime = (t) => {{
      const orb1 = document.getElementById('orb1');
      const orb2 = document.getElementById('orb2');
      orb1.style.transform = `translate(${{Math.sin(t * 1.2) * 60}}px, ${{Math.cos(t * 0.9) * 40}}px)`;
      orb2.style.transform = `translate(${{Math.cos(t * 1.1) * -60}}px, ${{Math.sin(t * 0.8) * -40}}px)`;

      timings.forEach((item, idx) => {{
        const el = document.getElementById('w-' + idx);
        el.classList.remove('active', 'spoken');
        if (t >= item.start && t <= item.end + 0.08) {{
          el.classList.add('active');
        }} else if (t > item.end + 0.08) {{
          el.classList.add('spoken');
        }}
      }});
    }};
  </script>
</body>
</html>"""


async def render_video():
    with open("script.txt", "r", encoding="utf-8") as f:
        text = f.read().strip()

    print("1. Generating Sinhala speech & word timings...")
    timings = await generate_tts_and_timings(text)
    duration = get_audio_duration("narration.mp3") + 0.6
    total_frames = int(duration * FPS)

    with open("scene.html", "w", encoding="utf-8") as f:
        f.write(build_html(timings))

    os.makedirs("frames", exist_ok=True)
    print(f"2. Rendering {total_frames} motion frames...")

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        await page.goto(f"file://{os.path.abspath('scene.html')}", wait_until="networkidle")
        await page.evaluate("document.fonts.ready")

        for frame in range(total_frames):
            t = frame / FPS
            await page.evaluate(f"window.setTime({t})")
            await page.screenshot(path=f"frames/frame_{frame:05d}.png")

        await browser.close()

    print("3. Combining frames & audio with FFmpeg...")
    subprocess.run([
        "ffmpeg", "-y",
        "-framerate", str(FPS),
        "-i", "frames/frame_%05d.png",
        "-i", "narration.mp3",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        "output.mp4"
    ], check=True)
    print("Done! Saved output.mp4")


if __name__ == "__main__":
    asyncio.run(render_video())
 
