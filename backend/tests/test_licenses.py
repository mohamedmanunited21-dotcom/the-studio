"""Imported sounds keep their real license, and each recording ships with a credits file."""
import json

from app import audio
from app.schemas import GenerateRequest


def test_legacy_cc0_label_is_not_shown_as_cc0(monkeypatch, tmp_path):
    (tmp_path / "custom").mkdir()
    (tmp_path / "custom" / "x.wav").write_bytes(b"RIFF")
    manifest = tmp_path / "custom" / "catalog.json"
    manifest.write_text(json.dumps([{"id": "custom_effect_x", "label": "مطر", "kind": "effect", "category": "c",
                                     "file": "custom/x.wav", "license": audio.LEGACY_CC0_LABEL, "origin": "imported-cc0"}]), encoding="utf-8")
    monkeypatch.setattr(audio, "ASSETS", tmp_path)
    monkeypatch.setattr(audio, "CUSTOM_MANIFEST", manifest)
    item = next(x for x in audio.get_catalog() if x["id"] == "custom_effect_x")
    assert "CC0" not in item["license"]


def test_register_keeps_license_and_source(monkeypatch, tmp_path):
    monkeypatch.setattr(audio, "CUSTOM_MANIFEST", tmp_path / "catalog.json")
    entry = audio.register_custom_asset("custom_effect_y", "رعد", "effect", "c", "custom/y.wav",
                                        license_info="CC-BY 4.0", source="Freesound.org", source_url="https://freesound.org/s/1/")
    assert entry["license"] == "CC-BY 4.0" and entry["source_url"].endswith("/s/1/")


def test_credits_file_lists_tracks(tmp_path):
    req = GenerateRequest(text="نص", music_id="music_epic", effect_id="rain")
    audio.write_credits(req, tmp_path / "credits.txt")
    text = (tmp_path / "credits.txt").read_text(encoding="utf-8")
    assert "خلفية حماسية ملحمية" in text and "صوت مطر هادئ" in text and "CC0" in text
