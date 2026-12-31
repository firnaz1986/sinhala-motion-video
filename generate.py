import asyncio
import base64
import json
import os
import subprocess
import wave
from google import genai
from google.genai import types
from playwright.async_api import async_playwright

VOICE_NAME = "Aoede"  # Options: "Aoede", "Kore" (female) | "Puck", "Charon" (male)
FPS = 24
WIDTH = 1920
HEIGHT = 1080


def get_audio_duration(filename: str) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", filename
    ]
    return float(subprocess.check_output(cmd).decode().strip())


def generate_tts_and_timings(text: str):
    client = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options={"api_version": "v1beta"},
    )
    prompt = (
        "Read the following Sinhala text clearly, naturally, and expressively "
        f"at a steady narration pace:\n\n{text}"
    )

    response = client.models.generate_content(
        model="gemini-2.5-flash-preview-tts",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=VOICE_NAME
                    )
                )
            ),
        ),
    )

    part = response.candidates[0].content.parts[0]
    raw_audio = part.inline_data.data
    if isinstance(raw_audio, str):
        pcm_data = base64.b64decode(raw_audio)
    else:
        pcm_data = raw_audio

    if not pcm_data:
        raise RuntimeError("Gemini TTS returned empty audio bytes.")

    with wave.open("narration.wav", "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_data)

    total_duration = get_audio_duration("narration.wav")
    print(f"Generated narration.wav ({total_duration:.2f}s, {len(pcm_data)} bytes)")

    words = text.split()
    total_weight = sum(len(w) + 1.5 for w in words) or 1

    word_timings = []
    current_time = 0.0
    for w in words:
        dur = ((len(w) + 1.5) / total_weight) * total_duration
        word_timings.append({
            "word": w,
            "start": current_time,
            "end": current_time + dur,
        })
        current_time += dur

    return word_timings, total_duration


def build_html(words_data):
    spans = [
        f'<span class="word" id="w-{i}">{item["word"]}</span>'
        for i, item in enumerate(words_data)
    ]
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

    print("1. Generating Sinhala speech with Gemini 2.5 Flash TTS...")
    timings, audio_dur = generate_tts_and_timings(text)
    duration = audio_dur + 0.6
    total_frames = int(duration * FPS)

    with open("scene.html", "w", encoding="utf-8") as f:
        f.write(build_html(timings))

    print(f"2. Streaming {total_frames} frames directly into FFmpeg...")
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "mjpeg",
        "-framerate", str(FPS),
        "-i", "pipe:0",
        "-i", "narration.wav",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        "output.mp4"
    ]
    ffmpeg_proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            await page.goto(f"file://{os.path.abspath('scene.html')}", wait_until="networkidle")
            await page.evaluate("document.fonts.ready")

            for frame in range(total_frames):
                t = frame / FPS
                await page.evaluate(f"window.setTime({t})")
                img_bytes = await page.screenshot(type="jpeg", quality=92)
                ffmpeg_proc.stdin.write(img_bytes)

            await browser.close()

        ffmpeg_proc.stdin.close()
        stderr_output = ffmpeg_proc.stderr.read().decode("utf-8", errors="replace")
        ffmpeg_proc.wait()
        if ffmpeg_proc.returncode != 0:
            raise RuntimeError(f"FFmpeg failed:\n{stderr_output}")
    except BrokenPipeError:
        stderr_output = ffmpeg_proc.stderr.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"FFmpeg closed pipe early:\n{stderr_output}")

    print("Done! Saved output.mp4")


if __name__ == "__main__":
    asyncio.run(render_video())
