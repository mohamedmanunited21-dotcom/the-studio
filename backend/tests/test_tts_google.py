"""The Google key must travel in a header, and a working model is remembered."""
import base64
import json
import shutil

import pytest

from app import tts


class _Resp:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_key_in_header_and_model_remembered(monkeypatch, tmp_path):
    seen = []
    pcm = base64.b64encode(b"\0\0" * 24000).decode()

    def fake_urlopen(req, timeout=0):
        seen.append(req)
        if "3.8-flash-tts" in req.full_url:  # first model is unavailable
            raise tts.urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)
        body = {"candidates": [{"content": {"parts": [{"inlineData": {"data": pcm}}]}}]}
        return _Resp(json.dumps(body).encode())

    monkeypatch.setattr(tts.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(tts, "_last_good_model", None)
    monkeypatch.setattr(tts, "GEMINI_TTS_MODELS", ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts"])
    monkeypatch.setattr(tts.Path, "resolve", lambda self: tmp_path / "app" / "tts.py")  # keep the cache out of the repo
    tts._gemini_tts_synthesize("نص أول", "ar-XA-Chirp3-HD-Kore", 1.0, tmp_path / "a.wav", tmp_path, api_key="SECRET")
    assert all("SECRET" not in r.full_url for r in seen)
    assert all(r.get_header("X-goog-api-key") == "SECRET" for r in seen)
    assert tts._last_good_model == "gemini-2.5-flash-preview-tts"
    seen.clear()
    tts._gemini_tts_synthesize("نص ثان", "ar-XA-Chirp3-HD-Kore", 1.0, tmp_path / "b.wav", tmp_path, api_key="SECRET")
    assert len(seen) == 1 and "2.5-flash-preview-tts" in seen[0].full_url  # no wasted request on the dead model
