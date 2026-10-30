"""Only providers with official APIs run by default; scraping needs ALLOW_SCRAPING=1."""
import json

import pytest

from app import library


def test_default_providers_skip_scraping(monkeypatch):
    monkeypatch.delenv("ALLOW_SCRAPING", raising=False)
    monkeypatch.delenv("FREESOUND_API_KEY", raising=False)
    status = library.provider_status()
    assert status["openverse"] and status["wikimedia"] and status["bbc"]
    assert not any(status[p] for p in ("pixabay", "mixkit", "zapsplat", "chosic", "ende", "freesound"))
    with pytest.raises(RuntimeError, match="ALLOW_SCRAPING"):
        library.search_free_audio("مطر", provider="pixabay")
    with pytest.raises(RuntimeError):
        library.search_pixabay("rain")


def test_scraping_switch_and_freesound_key(monkeypatch):
    monkeypatch.setenv("ALLOW_SCRAPING", "1")
    assert library.provider_status()["pixabay"]
    monkeypatch.setenv("ALLOW_SCRAPING", "0")
    monkeypatch.setenv("FREESOUND_API_KEY", "k")
    status = library.provider_status()
    assert status["freesound"] and not status["pixabay"]


def test_freesound_api_reads_real_license(monkeypatch):
    monkeypatch.setenv("FREESOUND_API_KEY", "secret")
    seen = {}

    class Resp:
        def read(self):
            return json.dumps({"results": [
                {"id": 1, "name": "rain on roof", "username": "ann", "duration": 12.3,
                 "license": "http://creativecommons.org/licenses/by/4.0/", "previews": {"preview-hq-mp3": "https://cdn.freesound.org/a.mp3"}},
                {"id": 2, "name": "rain loop", "username": "bob", "duration": 5,
                 "license": "http://creativecommons.org/publicdomain/zero/1.0/", "previews": {"preview-hq-mp3": "https://cdn.freesound.org/b.mp3"}},
            ]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        seen["auth"] = req.get_header("Authorization")
        return Resp()

    monkeypatch.setattr(library.urllib.request, "urlopen", fake_urlopen)
    items = library.search_freesound("rain", 5)
    assert seen["auth"] == "Token secret"
    assert items[0]["license"].startswith("CC BY 4.0") and "ann" in items[0]["license"]
    assert items[1]["license"].startswith("CC0")
    assert items[0]["page_url"] == "https://freesound.org/s/1/"
