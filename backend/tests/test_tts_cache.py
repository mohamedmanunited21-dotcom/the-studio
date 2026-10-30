"""Edge speech is cached: the same text, voice and speed are synthesized only once."""
import shutil
import subprocess
import sys
import types

import pytest

from app import tts


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_edge_cache_hits_and_prunes(monkeypatch, tmp_path):
    calls = []

    class FakeCommunicate:
        def __init__(self, text, voice, rate):
            calls.append(text)

        async def save(self, path):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=300:d=1", str(path)], check=True)

    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=FakeCommunicate))
    monkeypatch.setattr(tts, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(tts, "CACHE_MAX_FILES", 2)
    monkeypatch.setattr(tts, "available_voices", lambda: [{"id": "edge:ar-SA-HamedNeural"}])

    def say(text, name):
        work = tmp_path / name
        work.mkdir()
        tts.synthesize(text, "edge:ar-SA-HamedNeural", 1.0, work / "out.wav", work)
        return work / "out.wav"

    first = say("مرحبا", "a")
    second = say("مرحبا", "b")
    assert calls == ["مرحبا"] and first.read_bytes() == second.read_bytes()
    say("نص آخر", "c")
    say("نص ثالث", "d")
    assert len(list((tmp_path / "cache").glob("*.wav"))) == 2  # oldest entry pruned


def test_env_file_strips_trailing_comments(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text('ALLOW_SCRAPING=1                       # turn scraping on\nKEY_A="a # not a comment"\nKEY_B=plain\n', encoding="utf-8")
    for key in ("ALLOW_SCRAPING", "KEY_A", "KEY_B"):
        monkeypatch.delenv(key, raising=False)
    tts._load_env_file(env)
    import os
    assert os.environ["ALLOW_SCRAPING"] == "1"
    assert os.environ["KEY_A"] == "a # not a comment"
    assert os.environ["KEY_B"] == "plain"
