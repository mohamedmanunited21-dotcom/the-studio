import os
from typing import Literal

from pydantic import BaseModel, Field, field_validator


def max_text_chars() -> int:
    """Characters allowed per request: long book chapters locally, a small limit for the public copy."""
    return int(os.getenv("MAX_TEXT_CHARS") or (6000 if os.getenv("PUBLIC_MODE") == "1" else 60000))


class TextPayload(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    # Pronunciation glossary: plain Arabic word -> vocalized/respelled form.
    glossary: dict[str, str] | None = Field(default=None, max_length=200)

    @field_validator("text")
    @classmethod
    def check_length(cls, value: str) -> str:
        if len(value) > max_text_chars():
            raise ValueError(f"النص أطول من الحد المسموح ({max_text_chars()} حرف). قسّمه إلى أجزاء.")
        return value

    @field_validator("glossary")
    @classmethod
    def check_glossary(cls, value):
        if value is None:
            return None
        clean = {}
        for word, pronunciation in value.items():
            word, pronunciation = word.strip(), pronunciation.strip()
            if not word or not pronunciation or len(word) > 60 or len(pronunciation) > 120:
                raise ValueError("قاموس النطق: كلمة أو نطق فارغ أو طويل جدًا")
            clean[word] = pronunciation
        return clean or None


class GenerateRequest(TextPayload):
    voice: str = "espeak:ar"
    speed: float = Field(default=1.0, ge=0.7, le=1.4)
    comma_pause_ms: int = Field(default=180, ge=0, le=1200)
    sentence_pause_ms: int = Field(default=380, ge=0, le=2000)
    paragraph_pause_ms: int = Field(default=850, ge=0, le=4000)
    music_id: str = "none"
    effect_id: str = "none"
    music_gain: float = Field(default=0.18, ge=0, le=0.6)
    effect_gain: float = Field(default=0.1, ge=0, le=0.4)
    effect_offset_ms: int = Field(default=0, ge=0, le=600000)
    exact_pauses: bool = Field(default=False)
    # Music plays alone this long before the first word (radio-style intro) and after the last one.
    music_intro_ms: int = Field(default=0, ge=0, le=15000)
    music_outro_ms: int = Field(default=2500, ge=0, le=15000)
    # Final loudness: podcast -16 LUFS, youtube -14, broadcast -23 (EBU R128), off = engine level.
    loudness: Literal["podcast", "youtube", "broadcast", "off"] = "podcast"
    
    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.replace("\x00", "").strip()
        if not value:
            raise ValueError("النص فارغ")
        return value


class ImportAssetRequest(BaseModel):
    url: str = Field(min_length=8, max_length=1000)
    label: str = Field(min_length=1, max_length=100)
    kind: str = Field(default="effect", pattern="^(music|effect)$")
    category: str = Field(default="مستوردة", max_length=60)
    license: str = Field(default="", max_length=200)
    source: str = Field(default="", max_length=100)
    source_url: str = Field(default="", max_length=1000)


class UploadAssetRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    data_b64: str = Field(min_length=100, max_length=45_000_000)
    label: str = Field(default="", max_length=100)
    kind: str = Field(default="effect", pattern="^(music|effect)$")
    category: str = Field(default="ملفات مرفوعة (Pixabay/Chosic/Ende)", max_length=60)




class AnalyzeRequest(TextPayload):
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    comma_pause_ms: int = Field(default=180, ge=0, le=5000)
    sentence_pause_ms: int = Field(default=380, ge=0, le=5000)
    paragraph_pause_ms: int = Field(default=850, ge=0, le=10000)
