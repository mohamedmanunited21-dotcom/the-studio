"""Honest TTS adapters: local eSpeak NG, optional SILMA and online demo Edge."""
import asyncio
import os
import re
from pathlib import Path
import shutil
import subprocess
import time
import base64
import logging
import json
import urllib.error
import urllib.request


def _load_env_file(env_path: Path | None = None) -> None:
    """Read backend/.env (git-ignored) so API keys never live in code. Real environment variables win."""
    env_path = env_path or Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            value = value.strip()
            if value[:1] in ("'", '"') and value[:1] in value[1:]:
                value = value[1:value.index(value[0], 1)]  # quoted: keep everything inside the quotes
            else:
                value = value.split(" #", 1)[0].split("\t#", 1)[0].strip()  # drop a trailing "# comment"
            os.environ.setdefault(key.strip(), value)


_load_env_file()

EDGE_VOICES = [
    {"id": "edge:ar-SA-HamedNeural", "label": "حامد — فصحى / السعودية (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-SA-ZariyahNeural", "label": "زارية — فصحى / السعودية (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-EG-ShakirNeural", "label": "شاكر — مصر (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-EG-SalmaNeural", "label": "سلمى — مصر (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-AE-HamdanNeural", "label": "حمدان — الإمارات (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-AE-FatimaNeural", "label": "فاطمة — الإمارات (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-QA-MoazNeural", "label": "معاذ — قطر (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-QA-AmalNeural", "label": "أمل — قطر (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-KW-FahedNeural", "label": "فهد — الكويت (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-KW-NouraNeural", "label": "نورة — الكويت (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-BH-AliNeural", "label": "علي — البحرين (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-BH-LailaNeural", "label": "ليلى — البحرين (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-OM-AbdullahNeural", "label": "عبدالله — عُمان (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-OM-AyshaNeural", "label": "عائشة — عُمان (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-YE-SalehNeural", "label": "صالح — اليمن (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-YE-MaryamNeural", "label": "مريم — اليمن (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-IQ-BasselNeural", "label": "باسل — العراق (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-IQ-RanaNeural", "label": "رنا — العراق (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-JO-TaimNeural", "label": "تيم — الأردن (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-JO-SanaNeural", "label": "سناء — الأردن (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-SY-LaithNeural", "label": "ليث — سوريا (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-SY-AmanyNeural", "label": "أماني — سوريا (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-LB-RamiNeural", "label": "رامي — لبنان (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-LB-LaylaNeural", "label": "ليلى — لبنان (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-LY-OmarNeural", "label": "عمر — ليبيا (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-LY-ImanNeural", "label": "إيمان — ليبيا (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-TN-HediNeural", "label": "هادي — تونس (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-TN-ReemNeural", "label": "ريم — تونس (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-DZ-IsmaelNeural", "label": "إسماعيل — الجزائر (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-DZ-AminaNeural", "label": "أمينة — الجزائر (نسائي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-MA-JamalNeural", "label": "جمال — المغرب (رجالي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-MA-MounaNeural", "label": "منى — المغرب (نسائي)", "provider": "edge", "natural": True},
]
ESPEAK_VOICES = [
    {"id": "espeak:ar", "label": "عربي أساسي — محرك آلي محلي (eSpeak)", "provider": "espeak", "natural": False},
    {"id": "espeak:ar+m3", "label": "عربي منخفض — محرك آلي محلي (eSpeak)", "provider": "espeak", "natural": False},
    {"id": "espeak:ar+f3", "label": "عربي مرتفع — محرك آلي محلي (eSpeak)", "provider": "espeak", "natural": False},
]
GOOGLE_VOICES = [
    {"id": "google:ar-XA-Chirp3-HD-Achird", "label": "Achird — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Algenib", "label": "Algenib — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Algieba", "label": "Algieba — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Alnilam", "label": "Alnilam — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Charon", "label": "Charon — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Enceladus", "label": "Enceladus — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Fenrir", "label": "Fenrir — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Iapetus", "label": "Iapetus — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Orus", "label": "Orus — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Puck", "label": "Puck — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Rasalgethi", "label": "Rasalgethi — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Sadachbia", "label": "Sadachbia — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Sadaltager", "label": "Sadaltager — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Schedar", "label": "Schedar — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Umbriel", "label": "Umbriel — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Zubenelgenubi", "label": "Zubenelgenubi — Google HD (رجالي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Achernar", "label": "Achernar — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Aoede", "label": "Aoede — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Autonoe", "label": "Autonoe — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Callirrhoe", "label": "Callirrhoe — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Despina", "label": "Despina — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Erinome", "label": "Erinome — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Gacrux", "label": "Gacrux — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Kore", "label": "Kore — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Laomedeia", "label": "Laomedeia — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Leda", "label": "Leda — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Pulcherrima", "label": "Pulcherrima — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Sulafat", "label": "Sulafat — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Vindemiatrix", "label": "Vindemiatrix — Google HD (نسائي)", "provider": "google", "natural": True},
    {"id": "google:ar-XA-Chirp3-HD-Zephyr", "label": "Zephyr — Google HD (نسائي)", "provider": "google", "natural": True},
]
SILMA_VOICES = [{"id": "silma:reference", "label": "SILMA — صوت مرجعي مرخص", "provider": "silma", "natural": True}]


def _clean_for_tts(text: str, is_neural: bool) -> str:
    """Fix phonetic clashes (التقاء الساكنين) and partial-diacritic stalls before synthesis."""
    import re
    cleaned = text.strip()
    # Fix sukoon before definite article 'ال' (التقاء الساكنين)
    cleaned = re.sub(r"\bمِنْ\s+(?=ال)", "مِنَ ", cleaned)
    cleaned = re.sub(r"\bعَنْ\s+(?=ال)", "عَنِ ", cleaned)
    cleaned = re.sub(r"\bمِنْ\s+(?=ٱل)", "مِنَ ", cleaned)
    if is_neural:
        # Neural TTS handles full sentence prosody best when words don't have isolated
        # partial dictionary diacritics lacking case endings (which force unnatural stops).
        # Keep user's explicit full vocalization, but strip trailing standalone clause punctuation
        # that can cause neural TTS to read punctuation names or clip endings.
        cleaned = re.sub(r"[،؛:]+\s*$", "", cleaned).strip()
    return cleaned or text.strip()


CACHE_DIR = Path(__file__).resolve().parent.parent / "assets" / "tts_cache"
CACHE_MAX_FILES = int(os.getenv("TTS_CACHE_MAX_FILES", "3000"))


def _cache_file(*parts: object) -> Path:
    import hashlib
    key = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:24]
    return CACHE_DIR / f"{key}.wav"


def _cache_get(path: Path, dest: Path) -> bool:
    if path.is_file() and path.stat().st_size > 1000:
        shutil.copyfile(path, dest)
        os.utime(path)  # recently used files survive pruning
        return True
    return False


def _cache_put(src: Path, path: Path) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        shutil.copyfile(src, tmp)
        os.replace(tmp, path)
        files = sorted(CACHE_DIR.glob("*.wav"), key=lambda f: f.stat().st_mtime)
        for old in files[: max(0, len(files) - CACHE_MAX_FILES)]:
            old.unlink(missing_ok=True)
    except OSError:
        pass  # the cache is an optimisation; never fail a render because of it


def _get_google_api_keys() -> list[str]:
    """Retrieve all configured Google TTS API keys across comma-separated values and numbered env vars."""
    keys: list[str] = []
    env_val = os.getenv("GOOGLE_TTS_API_KEY", "")
    if env_val:
        for part in re.split(r"[,;\s\n]+", env_val):
            k = part.strip().strip('"').strip("'")
            if k and k not in keys:
                keys.append(k)
    for var, val in sorted(os.environ.items()):
        if var.startswith("GOOGLE_TTS_API_KEY_") and val:
            for part in re.split(r"[,;\s\n]+", val):
                k = part.strip().strip('"').strip("'")
                if k and k not in keys:
                    keys.append(k)
    return keys


def available_voices() -> list[dict]:
    voices: list[dict] = []
    if os.getenv("ENABLE_EDGE_TTS", "1") != "0":
        try:
            import edge_tts  # noqa: F401
            voices += EDGE_VOICES
        except ImportError:
            pass
    if _get_google_api_keys() and os.getenv("PUBLIC_MODE") != "1":
        voices = GOOGLE_VOICES + voices
    if os.getenv("ENABLE_SILMA_TTS") == "1" and os.getenv("SILMA_REF_FILE"):
        try:
            import silma_tts  # noqa: F401
            if Path(os.environ["SILMA_REF_FILE"]).is_file() and os.getenv("SILMA_REF_TEXT"):
                voices += SILMA_VOICES
        except ImportError:
            pass
    if shutil.which("espeak-ng"):
        voices += ESPEAK_VOICES.copy()
    return voices


_DEFAULT_GEMINI_TTS_MODELS = [
    "gemini-3.8-flash-tts",
    "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
]
# Override with GEMINI_TTS_MODELS=model-a,model-b in backend/.env when Google renames or retires a model.
GEMINI_TTS_MODELS = [m.strip() for m in os.getenv("GEMINI_TTS_MODELS", "").split(",") if m.strip()] or _DEFAULT_GEMINI_TTS_MODELS
# Style instruction sent before the text, in Google's documented "{instruction}: {text}" form.
GEMINI_TTS_INSTRUCTION = os.getenv("GEMINI_TTS_INSTRUCTION", "اقرأ النص التالي باللغة العربية الفصحى بوضوح")
_last_good_model: str | None = None  # the model that answered last time is tried first


def _models_in_order() -> list[str]:
    if _last_good_model in GEMINI_TTS_MODELS:
        return [_last_good_model] + [m for m in GEMINI_TTS_MODELS if m != _last_good_model]
    return list(GEMINI_TTS_MODELS)


FEMALE_GOOGLE_VOICES = {
    "Achernar", "Aoede", "Autonoe", "Callirrhoe", "Despina", "Erinome",
    "Gacrux", "Kore", "Laomedeia", "Leda", "Pulcherrima", "Sulafat", "Vindemiatrix", "Zephyr",
}


def _gemini_tts_synthesize(text: str, voice_name: str, speed: float, wav_path: Path, work: Path, api_key: str | None = None) -> None:
    import wave

    short_voice = voice_name.split("-")[-1] if "-" in voice_name else voice_name

    # Check local TTS cache first to save API quota and return instant previews
    cached_wav = _cache_file(short_voice, round(speed, 2), GEMINI_TTS_INSTRUCTION, text.strip())
    if _cache_get(cached_wav, wav_path):
        return

    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": f"{GEMINI_TTS_INSTRUCTION}: {text}" if GEMINI_TTS_INSTRUCTION else text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": short_voice}}},
        },
    }).encode("utf-8")

    keys = [api_key] if api_key else _get_google_api_keys()
    if not keys:
        raise RuntimeError("لم يتم العثور على مفتاح Google TTS API.")

    global _last_good_model
    payload = None
    last_http_code = 0

    # Try each available API key in the pool (e.g. from multiple accounts)
    for current_key in keys:
        if payload is not None:
            break
        for model_name in _models_in_order():
            # The key travels in a header, never in the URL, so it cannot leak into proxy or server logs.
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json", "x-goog-api-key": current_key})
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    _last_good_model = model_name
                    break
            except urllib.error.HTTPError as exc:
                last_http_code = exc.code
                if exc.code in (429, 500, 503, 404):
                    # Quota exceeded on this key or model, try next model or next account key
                    continue
                raise RuntimeError(f"تعذر توليد الصوت من Google Gemini TTS (HTTP {exc.code}).") from exc
            except (urllib.error.URLError, TimeoutError):
                continue

    if payload is None:
        # Seamless neural fallback if all Gemini TTS keys/models are rate-limited
        if last_http_code == 429:
            fallback_edge = "edge:ar-SA-ZariyahNeural" if short_voice in FEMALE_GOOGLE_VOICES else "edge:ar-SA-HamedNeural"
            synthesize(text, fallback_edge, speed, wav_path, work)
            return
        raise RuntimeError("تعذر الاتصال بخدمة Google TTS. تحقق من اتصال الإنترنت.")

    try:
        b64_audio = payload["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("لم تُرجع Google أي صوت لهذا النص.") from exc

    pcm_bytes = base64.b64decode(b64_audio)
    raw = work / "google_gemini_raw.wav"
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm_bytes)

    af = f"atempo={max(0.5, min(2.0, speed))}" if abs(speed - 1.0) > 0.02 else "anull"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw), "-af", af, "-ac", "1", "-ar", "24000", str(wav_path)],
        check=True, timeout=120,
    )
    _cache_put(wav_path, cached_wav)


def _google_synthesize(text: str, voice_name: str, speed: float, wav_path: Path, work: Path) -> None:
    keys = _get_google_api_keys()
    if not keys:
        raise RuntimeError("لم يتم العثور على مفتاح Google TTS API.")
    # If any key is a Gemini API key (e.g. starting with AQ. or AI Studio format), use Gemini TTS pool
    if any(k.startswith("AQ.") for k in keys) or os.getenv("USE_GEMINI_TTS", "1") == "1":
        _gemini_tts_synthesize(text, voice_name, speed, wav_path, work)
        return
    api_key = keys[0]
    body = json.dumps({
        "input": {"text": text},
        "voice": {"languageCode": "ar-XA", "name": voice_name},
        "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000, "speakingRate": max(0.25, min(2.0, speed))},
    }).encode("utf-8")
    request = urllib.request.Request(
        "https://texttospeech.googleapis.com/v1/text:synthesize", data=body, method="POST",
        headers={"Content-Type": "application/json", "X-Goog-Api-Key": api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403):
            # Fallback to Gemini 2.5 Flash TTS endpoint for AI Studio keys
            _gemini_tts_synthesize(text, voice_name, speed, wav_path, work, api_key)
            return
        if exc.code == 429:
            raise RuntimeError("تجاوزت حد الاستخدام في Google Text-to-Speech. حاول لاحقًا أو اختر صوتًا آخر.") from exc
        raise RuntimeError(f"تعذر توليد الصوت من Google (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("تعذر الاتصال بخدمة Google Text-to-Speech. تحقق من اتصال الإنترنت.") from exc
    audio = payload.get("audioContent")
    if not audio:
        raise RuntimeError("لم تُرجع Google أي صوت لهذا النص.")
    raw = work / "google_speech.wav"
    raw.write_bytes(base64.b64decode(audio))
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw), "-ac", "1", "-ar", "24000", str(wav_path)], check=True, timeout=120)


def synthesize(text: str, voice_id: str, speed: float, wav_path: Path, work: Path) -> None:
    if voice_id not in {v["id"] for v in available_voices()}:
        raise ValueError("الصوت غير متاح على هذا الخادم. راجع قائمة الأصوات وإعداداتها.")
    if voice_id.startswith("espeak:"):
        clean_text = _clean_for_tts(text, is_neural=False)
        source = work / "tts_input.txt"
        source.write_text(clean_text, encoding="utf-8")
        # Use slower base rate (130 wpm instead of 155) and smoother word gap (-g 6) for clearer Arabic
        subprocess.run(
            ["espeak-ng", "-v", voice_id.split(":", 1)[1], "-s", str(int(130 * speed)), "-g", "6", "-b", "1", "-f", str(source), "-w", str(wav_path)],
            check=True, capture_output=True, text=True, timeout=120,
        )
    elif voice_id.startswith("google:"):
        _google_synthesize(_clean_for_tts(text, is_neural=True), voice_id[7:], speed, wav_path, work)
    elif voice_id.startswith("edge:"):
        import edge_tts
        clean_text = _clean_for_tts(text, is_neural=True)
        output = work / "speech.mp3"
        rate = round((speed - 1) * 100)
        # Same text, voice and speed give the same audio: re-rendering after changing only the music is instant.
        cached = _cache_file("edge", voice_id, rate, clean_text)
        if _cache_get(cached, wav_path):
            return
        # A book chapter makes dozens of connections in a row; one network hiccup must not lose the whole chapter.
        last_error: Exception | None = None
        for attempt in range(4):
            try:
                asyncio.run(edge_tts.Communicate(clean_text, voice=voice_id[5:], rate=f"{rate:+d}%").save(str(output)))
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                logging.getLogger("uvicorn.error").warning("edge-tts attempt %d/4 failed for %s: %r", attempt + 1, voice_id, exc)
                if attempt < 3:
                    time.sleep(1.5 * (attempt + 1))
        if last_error is not None:
            raise RuntimeError("تعذر توليد الصوت من خدمة Edge: هذا الصوت غير متوفر حاليًا أو لا يوجد اتصال بالإنترنت. اختر صوتًا آخر.") from last_error
        # Trim excessive leading/trailing silence added by Edge TTS so inter-clause pauses sound natural
        trim_filter = (
            "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-48dB,"
            "areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-48dB,areverse"
        )
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(output), "-af", trim_filter, "-ac", "1", "-ar", "24000", str(wav_path)],
            check=True, timeout=120,
        )
        if wav_path.is_file() and wav_path.stat().st_size > 1000:
            _cache_put(wav_path, cached)
    elif voice_id == "silma:reference":
        # Explicit consent for the supplied reference is required in deployment policy.
        from silma_tts.api import SilmaTTS
        model = SilmaTTS()
        model.infer(ref_file=os.environ["SILMA_REF_FILE"], ref_text=os.environ["SILMA_REF_TEXT"], gen_text=text, file_wave=str(wav_path), speed=speed)
    if not wav_path.exists() or wav_path.stat().st_size < 100:
        raise RuntimeError("لم يتم توليد ملف صوت صالح")

