"""Browser tests only: run the real API with a tone generator instead of a speech service.

Everything else (text processing, jobs, mixing, loudness, downloads, the sound library) is the real code.
Usage: python e2e/fake_api.py   (listens on 127.0.0.1:8000)
"""
import os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import audio, main, tts

VOICES = [{"id": "edge:ar-SA-HamedNeural", "label": "حامد (اختبار)", "provider": "edge", "natural": True}]

def fake(text, voice, speed, wav, work):
    time.sleep(0.15)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=f=220:d={max(0.4, len(text) / 15):.2f}",
                    "-ac", "1", "-ar", "24000", str(wav)], check=True)

audio.synthesize = fake
main.available_voices = lambda: VOICES
tts.available_voices = lambda: VOICES
import uvicorn
uvicorn.run(main.app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")), log_level="warning")
