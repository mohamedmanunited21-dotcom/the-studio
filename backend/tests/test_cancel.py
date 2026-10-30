"""Cancelling a running job through the API stops the render and keeps the job cancelled."""
import shutil
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from app import audio, main


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_cancel_running_job(monkeypatch):
    calls = []

    def slow_tts(text, voice, speed, wav, work):
        calls.append(text)
        time.sleep(0.4)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=0.5",
                        "-ac", "1", "-ar", "24000", str(wav)], check=True)

    monkeypatch.setattr(audio, "synthesize", slow_tts)
    monkeypatch.setattr(main, "available_voices", lambda: [{"id": "espeak:ar"}])
    monkeypatch.setenv("SYNTH_WORKERS", "1")
    client = TestClient(main.app)
    text = " ".join(f"جملة رقم {i}." for i in range(30))
    started = client.post("/api/generate", json={"text": text, "voice": "espeak:ar", "exact_pauses": True})
    assert started.status_code == 202
    job_id = started.json()["job_id"]
    time.sleep(0.6)
    assert client.post(f"/api/jobs/{job_id}/cancel").status_code == 200
    time.sleep(1.0)
    made = len(calls)
    time.sleep(1.0)
    assert len(calls) == made < 30  # the render stopped instead of running all 30 passages
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "cancelled"
    assert client.post(f"/api/jobs/{job_id}/cancel").status_code == 409
