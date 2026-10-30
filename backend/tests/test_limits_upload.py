"""Long chapters are accepted locally, the public copy keeps a small limit, and files upload as multipart."""
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import library, main
from app.schemas import GenerateRequest


def test_text_limit_local_and_public(monkeypatch):
    long_text = "جملة طويلة للاختبار. " * 1000  # about 21,000 characters
    assert GenerateRequest(text=long_text)
    monkeypatch.setenv("PUBLIC_MODE", "1")
    with pytest.raises(ValidationError):
        GenerateRequest(text=long_text)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_multipart_upload(monkeypatch, tmp_path):
    registered = {}
    monkeypatch.setattr(library, "ASSETS", tmp_path)
    monkeypatch.setattr(library, "register_custom_asset", lambda **kw: registered.update(kw) or {"id": kw["asset_id"], **kw})
    wav = tmp_path / "in.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=300:d=1", str(wav)], check=True)
    client = TestClient(main.app)
    with wav.open("rb") as f:
        res = client.post("/api/library/upload-file", files={"file": ("rain.wav", f, "audio/wav")}, data={"kind": "effect", "label": "مطر"})
    assert res.status_code == 200, res.text
    assert registered["label"] == "مطر" and registered["origin"] == "uploaded"
    assert (tmp_path / "custom" / f"{registered['asset_id']}.wav").is_file()
    bad = client.post("/api/library/upload-file", files={"file": ("x.wav", b"tiny", "audio/wav")}, data={"kind": "effect"})
    assert bad.status_code == 400
