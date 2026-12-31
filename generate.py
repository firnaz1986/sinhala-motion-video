import asyncio
import base64
import json
import os
import subprocess
import wave
from google import genai
from google.genai import types
from playwright.async_api import async_playwright

VOICE_NAME = "Aoede"  # "Aoede" or "Kore" (female) | "Puck" or "Charon" (male)
FPS = 24
WIDTH = 1080
HEIGHT = 1920
WORDS_PER_CHUNK = 5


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
        "Read the following Sinhala story narration clearly, warmly, and dramatically "
        f"for an engaging short video reel:\n\n{text}"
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
    pcm_data = base64.b64decode(raw_audio) if isinstance(raw_audio, str) else raw_audio

    if not pcm_data:
        raise RuntimeError("Gemini TTS returned empty audio bytes.")

    with wave.open("narration.wav", "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_data)

    total_duration = get_audio_duration("narration.wav")
    print(f"Generated narration.wav ({total_duration:.2f}s)")

    words = text.split()
    total_weight = sum(len(w) + 1.5 for w in words) or 1

    word_timings = []
    current_time = 0.0
    for idx, w in enumerate(words):
        dur = ((len(w) + 1.5) / total_weight) * total_duration
        word_timings.append({
            "id": idx,
            "word": w,
            "start": current_time,
            "end": current_time + dur,
            "chunk": idx // WORDS_PER_CHUNK,
        })
        current_time += dur

    return word_timings, total_duration


def build_html(words_data, total_duration):
    chunks = {}
    for item in words_data:
        chunks.setdefault(item["chunk"], []).append(item)

    chunk_divs = []
    for c_idx, items in chunks.items():
        spans = " ".join(
            f'<span class="word" id="w-{it["id"]}">{it["word"]}</span>'
            for it in items
        )
        chunk_divs.append(f'<div class="caption-chunk" id="chunk-{c_idx}">{spans}</div>')

    captions_html = "\n".join(chunk_divs)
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
    background: linear-gradient(180deg, #0ea5e9 0%, #7dd3fc 42%, #fde68a 68%, #d97706 100%);
    position: relative;
  }}
  .title-badge {{
    position: absolute;
    top: 85px;
    left: 50%;
    transform: translateX(-50%);
    background: rgba(15, 23, 42, 0.78);
    color: #facc15;
    padding: 18px 42px;
    border-radius: 50px;
    font-size: 38px;
    font-weight: 900;
    border: 2px solid rgba(250, 204, 21, 0.5);
    box-shadow: 0 12px 30px rgba(0,0,0,0.3);
    white-space: nowrap;
    z-index: 10;
  }}
  svg.scene {{
    width: 100%;
    height: 100%;
    position: absolute;
    top: 0;
    left: 0;
  }}
  .caption-box {{
    position: absolute;
    bottom: 160px;
    left: 50%;
    transform: translateX(-50%);
    width: 90%;
    min-height: 180px;
    background: rgba(15, 23, 42, 0.86);
    border: 3px solid rgba(255, 255, 255, 0.18);
    border-radius: 32px;
    padding: 32px 36px;
    display: flex;
    align-items: center;
    justify-content: center;
    text-align: center;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
    z-index: 20;
  }}
  .caption-chunk {{
    display: none;
    line-height: 1.65;
  }}
  .caption-chunk.visible {{
    display: block;
  }}
  .word {{
    display: inline-block;
    font-size: 52px;
    font-weight: 900;
    color: rgba(255, 255, 255, 0.55);
    margin: 0 8px;
  }}
  .word.spoken {{
    color: #ffffff;
  }}
  .word.active {{
    color: #facc15;
    transform: scale(1.14);
    text-shadow: 0 0 24px rgba(250, 204, 21, 0.85);
  }}
</style>
</head>
<body>
  <div class="title-badge">☀️ හිරු එළිය විකුණූ දිවයින</div>

  <svg class="scene" viewBox="0 0 1080 1920" xmlns="http://w3.org">
    <!-- Sun & Rotating Rays -->
    <g id="sun-group" transform="translate(860, 320)">
      <g id="sun-rays">
        <circle cx="0" cy="0" r="135" fill="none" stroke="#fef08a" stroke-width="10" stroke-dasharray="22 18" opacity="0.85"/>
        <circle cx="0" cy="0" r="165" fill="none" stroke="#fde047" stroke-width="6" stroke-dasharray="14 26" opacity="0.6"/>
      </g>
      <circle cx="0" cy="0" r="95" fill="#facc15"/>
      <!-- Sunny Smiling Face -->
      <circle cx="-28" cy="-15" r="9" fill="#1e293b"/>
      <circle cx="28" cy="-15" r="9" fill="#1e293b"/>
      <path d="M -30 20 Q 0 50 30 20" stroke="#1e293b" stroke-width="8" fill="none" stroke-linecap="round"/>
    </g>

    <!-- Drifting Clouds -->
    <g id="cloud1" transform="translate(180, 290)" opacity="0.9">
      <circle cx="0" cy="0" r="48" fill="#ffffff"/>
      <circle cx="45" cy="-12" r="58" fill="#ffffff"/>
      <circle cx="95" cy="4" r="44" fill="#ffffff"/>
    </g>
    <g id="cloud2" transform="translate(520, 430)" opacity="0.75">
      <circle cx="0" cy="0" r="38" fill="#ffffff"/>
      <circle cx="38" cy="-10" r="46" fill="#ffffff"/>
      <circle cx="76" cy="4" r="34" fill="#ffffff"/>
    </g>

    <!-- Distant Hills (Shifts from dry brown to lush green) -->
    <path id="hills" d="M 0 1120 Q 260 920 560 1080 T 1080 1020 L 1080 1400 L 0 1400 Z" fill="#b45309"/>

    <!-- Ocean Waves -->
    <rect x="0" y="1220" width="1080" height="220" fill="#0284c7"/>
    <path id="wave1" d="M -60 1260 Q 120 1235 300 1260 T 660 1260 T 1020 1260 T 1380 1260" stroke="#7dd3fc" stroke-width="8" fill="none"/>
    <path id="wave2" d="M -60 1320 Q 120 1295 300 1320 T 660 1320 T 1020 1320 T 1380 1320" stroke="#bae6fd" stroke-width="6" fill="none"/>

    <!-- Mannar Windmills (Rotating Blades) -->
    <g transform="translate(210, 1080)">
      <rect x="-8" y="-220" width="16" height="220" fill="#f8fafc"/>
      <g id="blades-1" transform="translate(0, -220)">
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff"/>
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff" transform="rotate(120)"/>
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff" transform="rotate(240)"/>
        <circle cx="0" cy="0" r="14" fill="#334155"/>
      </g>
    </g>

    <g transform="translate(420, 1040) scale(0.82)">
      <rect x="-8" y="-220" width="16" height="220" fill="#f8fafc"/>
      <g id="blades-2" transform="translate(0, -220)">
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff"/>
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff" transform="rotate(120)"/>
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff" transform="rotate(240)"/>
        <circle cx="0" cy="0" r="14" fill="#334155"/>
      </g>
    </g>

    <g transform="translate(600, 1090) scale(0.68)">
      <rect x="-8" y="-220" width="16" height="220" fill="#f8fafc"/>
      <g id="blades-3" transform="translate(0, -220)">
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff"/>
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff" transform="rotate(120)"/>
        <path d="M 0 0 L -10 -150 L 10 -150 Z" fill="#ffffff" transform="rotate(240)"/>
        <circle cx="0" cy="0" r="14" fill="#334155"/>
      </g>
    </g>

    <!-- Foreground Ground & Solar Panel ("Sunny") -->
    <path d="M 0 1370 Q 540 1320 1080 1370 L 1080 1920 L 0 1920 Z" fill="#15803d"/>

    <!-- Sunny Talking Solar Panel Character -->
    <g id="sunny-panel" transform="translate(830, 1340)">
      <rect x="-12" y="40" width="24" height="90" fill="#475569"/>
      <g id="sunny-head">
        <rect x="-110" y="-85" width="220" height="145" rx="18" fill="#1d4ed8" stroke="#93c5fd" stroke-width="8"/>
        <line x1="-110" y1="-12" x2="110" y2="-12" stroke="#60a5fa" stroke-width="3"/>
        <line x1="0" y1="-85" x2="0" y2="60" stroke="#60a5fa" stroke-width="3"/>
        <circle cx="-38" cy="-35" r="10" fill="#ffffff"/>
        <circle cx="38" cy="-35" r="10" fill="#ffffff"/>
        <path d="M -32 15 Q 0 42 32 15" stroke="#facc15" stroke-width="8" fill="none" stroke-linecap="round"/>
      </g>
    </g>

    <!-- Character 1: Grandpa (සීයා) with Waving/Nodding Head -->
    <g id="grandpa" transform="translate(270, 1460)">
      <!-- Body & Sarong -->
      <rect x="-55" y="-40" width="110" height="130" rx="28" fill="#f8fafc"/>
      <rect x="-52" y="80" width="104" height="140" rx="12" fill="#0f766e"/>
      <!-- Waving Arm -->
      <path id="grandpa-arm" d="M 50 -20 Q 110 -60 125 -105" stroke="#d97706" stroke-width="22" fill="none" stroke-linecap="round"/>
      <!-- Head Group (Animates rotation/nod) -->
      <g id="grandpa-head" transform="translate(0, -45)">
        <circle cx="0" cy="-58" r="56" fill="#d97706"/>
        <!-- White Hair & Beard -->
        <path d="M -56 -65 Q 0 -130 56 -65" fill="#e2e8f0"/>
        <path d="M -42 -35 Q 0 18 42 -35 Z" fill="#f1f5f9"/>
        <!-- Glasses & Eyes -->
