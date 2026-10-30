import json
from concurrent.futures import ThreadPoolExecutor
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from threading import Lock

from .schemas import GenerateRequest
from .nlp import apply_glossary, normalize_numbers, split_passages, split_with_cues, is_silence, silence_ms, max_passages
from .tts import synthesize

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSET_CATALOG = [
    # Background Music (10 tracks)
    {"id": "music_ambient", "label": "خلفية سينمائية هادئة", "kind": "music", "category": "موسيقى سينمائية وهادئة", "file": "music_ambient.wav"},
    {"id": "music_hope", "label": "خلفية تفاؤل وإشراق", "kind": "music", "category": "موسيقى سينمائية وهادئة", "file": "music_hope.wav"},
    {"id": "music_documentary", "label": "خلفية وثائقية عميقة", "kind": "music", "category": "موسيقى وثائقية وإخبارية", "file": "music_documentary.wav"},
    {"id": "music_story", "label": "خلفية سرد قصصي دافئ", "kind": "music", "category": "موسيقى سينمائية وهادئة", "file": "music_story.wav"},
    {"id": "music_news", "label": "خلفية إخبارية رسمية", "kind": "music", "category": "موسيقى وثائقية وإخبارية", "file": "music_news.wav"},
    {"id": "music_mystery", "label": "خلفية غموض وتشويق", "kind": "music", "category": "موسيقى درامية وحماسية", "file": "music_mystery.wav"},
    {"id": "music_emotional", "label": "خلفية وجدانية عاطفية", "kind": "music", "category": "موسيقى درامية وحماسية", "file": "music_emotional.wav"},
    {"id": "music_epic", "label": "خلفية حماسية ملحمية", "kind": "music", "category": "موسيقى درامية وحماسية", "file": "music_epic.wav"},
    {"id": "music_spiritual", "label": "خلفية روحانية صافية", "kind": "music", "category": "موسيقى سينمائية وهادئة", "file": "music_spiritual.wav"},
    {"id": "music_corporate", "label": "خلفية إعلانية وتقنية", "kind": "music", "category": "موسيقى وثائقية وإخبارية", "file": "music_corporate.wav"},
    # Nature & Weather Effects (9 tracks)
    {"id": "rain", "label": "صوت مطر هادئ", "kind": "effect", "category": "طبيعة وطقس", "file": "rain.wav"},
    {"id": "heavy_rain", "label": "مطر غزير وعاصفة", "kind": "effect", "category": "طبيعة وطقس", "file": "heavy_rain.wav"},
    {"id": "thunder", "label": "هزيم رعد بعيد", "kind": "effect", "category": "طبيعة وطقس", "file": "thunder.wav"},
    {"id": "wind", "label": "رياح خفيفة", "kind": "effect", "category": "طبيعة وطقس", "file": "wind.wav"},
    {"id": "desert_wind", "label": "رياح الصحراء والرمال", "kind": "effect", "category": "طبيعة وطقس", "file": "desert_wind.wav"},
    {"id": "ocean_waves", "label": "أمواج البحر والشاطئ", "kind": "effect", "category": "طبيعة وطقس", "file": "ocean_waves.wav"},
    {"id": "river_stream", "label": "خرير جدول ماء جاري", "kind": "effect", "category": "طبيعة وطقس", "file": "river_stream.wav"},
    {"id": "birds", "label": "عصافير الصباح", "kind": "effect", "category": "طبيعة وطقس", "file": "birds.wav"},
    {"id": "night_crickets", "label": "سكون الليل والطبيعة", "kind": "effect", "category": "طبيعة وطقس", "file": "night_crickets.wav"},
    # Places & Ambience Effects (6 tracks)
    {"id": "campfire", "label": "نار المخيم وتفرقع الحطب", "kind": "effect", "category": "بيئات وأماكن", "file": "campfire.wav"},
    {"id": "cafe_ambience", "label": "أجواء مقهى هادئ", "kind": "effect", "category": "بيئات وأماكن", "file": "cafe_ambience.wav"},
    {"id": "city_traffic", "label": "أجواء المدينة والسيارات", "kind": "effect", "category": "بيئات وأماكن", "file": "city_traffic.wav"},
    {"id": "office_typing", "label": "كتابة لوحة مفاتيح ومكتب", "kind": "effect", "category": "بيئات وأماكن", "file": "office_typing.wav"},
    {"id": "footsteps", "label": "خطوات مشي منتظمة", "kind": "effect", "category": "بيئات وأماكن", "file": "footsteps.wav"},
    {"id": "horse_gallop", "label": "وقع حوافر الخيل", "kind": "effect", "category": "بيئات وأماكن", "file": "horse_gallop.wav"},
    # Cinematic & Dramatic Effects (7 tracks)
    {"id": "whoosh", "label": "انتقال هوائي سينمائي (Whoosh)", "kind": "effect", "category": "مؤثرات سينمائية ودرامية", "file": "whoosh.wav"},
    {"id": "deep_boom", "label": "ضربة سينمائية عميقة (Boom)", "kind": "effect", "category": "مؤثرات سينمائية ودرامية", "file": "deep_boom.wav"},
    {"id": "riser", "label": "تصاعد تشويقي (Tension Riser)", "kind": "effect", "category": "مؤثرات سينمائية ودرامية", "file": "riser.wav"},
    {"id": "clock_ticking", "label": "دقات ساعة للتشويق", "kind": "effect", "category": "مؤثرات سينمائية ودرامية", "file": "clock_ticking.wav"},
    {"id": "heartbeat", "label": "نبضات قلب درامية", "kind": "effect", "category": "مؤثرات سينمائية ودرامية", "file": "heartbeat.wav"},
    {"id": "chime_bell", "label": "رنين جرس تنبيه هادئ", "kind": "effect", "category": "مؤثرات سينمائية ودرامية", "file": "chime_bell.wav"},
    {"id": "vinyl_crackle", "label": "شريط كلاسيكي قديم (Vinyl)", "kind": "effect", "category": "مؤثرات سينمائية ودرامية", "file": "vinyl_crackle.wav"},
]
ASSET_MAP = {a["id"]: a for a in ASSET_CATALOG}
CUSTOM_MANIFEST = ASSETS / "custom" / "catalog.json"
BUILTIN_LICENSE = "مولّد داخل المشروع — CC0 (ملكية عامة)"
LEGACY_CC0_LABEL = "Free / CC0 Imported Audio"
_CATALOG_LOCK = Lock()


def get_catalog() -> list[dict]:
    items = list(ASSET_CATALOG)
    with _CATALOG_LOCK:
        if CUSTOM_MANIFEST.is_file():
            try:
                custom_items = json.loads(CUSTOM_MANIFEST.read_text(encoding="utf-8"))
                if isinstance(custom_items, list):
                    for c in custom_items:
                        if c.get("license") == LEGACY_CC0_LABEL:  # older imports were all labelled CC0 by mistake
                            c = {**c, "license": "غير محددة (استيراد سابق) — راجع المصدر قبل أي استخدام تجاري", "origin": "imported"}
                        if (ASSETS / c.get("file", "")).is_file():
                            items.append(c)
                            ASSET_MAP[c["id"]] = c
            except Exception:
                pass
    return items


def register_custom_asset(
    asset_id: str, label: str, kind: str, category: str, rel_file: str, license_info: str,
    origin: str = "imported", source: str = "", source_url: str = "",
) -> dict:
    CUSTOM_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with _CATALOG_LOCK:
        existing: list[dict] = []
        if CUSTOM_MANIFEST.is_file():
            try:
                existing = json.loads(CUSTOM_MANIFEST.read_text(encoding="utf-8"))
            except Exception:
                existing = []
        entry = {
            "id": asset_id,
            "label": label,
            "kind": kind,
            "category": category,
            "file": rel_file,
            "license": license_info,
            "origin": origin,
        }
        if source:
            entry["source"] = source
        if source_url:
            entry["source_url"] = source_url
        existing = [x for x in existing if x.get("id") != asset_id]
        existing.insert(0, entry)
        # Atomic write via temporary file
        tmp_manifest = CUSTOM_MANIFEST.with_suffix(".json.tmp")
        tmp_manifest.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_manifest, CUSTOM_MANIFEST)
        ASSET_MAP[asset_id] = entry
    return entry


def write_credits(req: GenerateRequest, path: Path) -> None:
    """Plain-text attribution for every music and effect track used, to ship with the recording."""
    get_catalog()
    lines = ["حقوق وإشارات الموسيقى والمؤثرات", "=" * 32, ""]
    used = [(name, ASSET_MAP.get(asset_id)) for name, asset_id in (("الموسيقى", req.music_id), ("المؤثر", req.effect_id)) if asset_id != "none"]
    if not used:
        lines.append("لا توجد موسيقى أو مؤثرات في هذا التسجيل.")
    for role, asset in used:
        if not asset:
            continue
        lines.append(f"{role}: {asset['label']}")
        lines.append(f"  الرخصة: {asset.get('license', BUILTIN_LICENSE)}")
        if asset.get("source"):
            lines.append(f"  المصدر: {asset['source']}")
        if asset.get("source_url"):
            lines.append(f"  الرابط: {asset['source_url']}")
        lines.append("")
    lines.append("الصوت المنطوق: مولّد آليًا عبر محرك الصوت المختار؛ راجع شروط استخدام مزوّد الصوت.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(cmd: list[str], timeout: int = 120) -> None:
    process = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if process.returncode != 0:
        raise RuntimeError(f"فشلت معالجة FFmpeg: {process.stderr[-900:]}")


def normalize_audio(src: Path, dst: Path) -> None:
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dst)])


def make_silence(path: Path, milliseconds: int) -> None:
    count = int(24000 * milliseconds / 1000)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\0\0" * count)


def concat_audio(pieces: list[Path], dst: Path) -> None:
    # Generate ffconcat file within controlled temp directory (never user supplied paths).
    concat_file = dst.parent / "concat.txt"
    concat_file.write_text("ffconcat version 1.0\n" + "".join(f"file '{p.name}'\n" for p in pieces), encoding="utf-8")
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "1", "-i", str(concat_file), "-c:a", "pcm_s16le", str(dst)])


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as f:
        return f.getnframes() / f.getframerate()


def mix(narration: Path, req: GenerateRequest, output: Path) -> None:
    get_catalog()
    music = ASSET_MAP.get(req.music_id) if req.music_id != "none" else None
    effect = ASSET_MAP.get(req.effect_id) if req.effect_id != "none" else None
    if req.music_id != "none" and (music is None or music["kind"] != "music"):
        raise ValueError("موسيقى غير معروفة")
    if req.effect_id != "none" and (effect is None or effect["kind"] != "effect"):
        raise ValueError("مؤثر غير معروف")
    if not music and not effect:
        normalize_audio(narration, output)
        return
    # With music, the recording gets an optional intro before the first word and a tail after the last one,
    # during which the music plays alone and then fades out instead of stopping dead on the last syllable.
    intro_ms = req.music_intro_ms if music else 0
    outro_ms = req.music_outro_ms if music else 0
    total = wav_seconds(narration) + (intro_ms + outro_ms) / 1000
    fade_out = max(0.3, min(3.0, outro_ms / 1000))
    fade_in = min(1.5, intro_ms / 1000) if intro_ms else 0.05
    tail = f"afade=t=in:d={fade_in:.3f},afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out:.3f}"

    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(narration)]
    voice = "[0:a]aformat=sample_rates=24000:channel_layouts=mono"
    if intro_ms:
        voice += f",adelay={intro_ms}:all=1"
    if outro_ms:
        voice += f",apad=pad_dur={outro_ms / 1000:.3f}"
    filters = [voice + (",asplit=2[voice][key]" if music else "[voice]")]
    streams = ["[voice]"]
    idx = 1
    if music:
        command += ["-stream_loop", "-1", "-i", str(ASSETS / music["file"])]
        filters.append(f"[{idx}:a]aformat=sample_rates=24000:channel_layouts=mono,volume={req.music_gain}[bg]")
        filters.append(f"[bg][key]sidechaincompress=threshold=0.015:ratio=12:attack=20:release=450,{tail}[ducked]")
        streams.append("[ducked]")
        idx += 1
    if effect:
        command += ["-stream_loop", "-1", "-i", str(ASSETS / effect["file"])]
        offset = req.effect_offset_ms + intro_ms  # the offset counts from the first word
        delay = f"adelay={offset}:all=1," if offset else ""
        fx_tail = f",afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out:.3f}" if music else ""
        filters.append(f"[{idx}:a]aformat=sample_rates=24000:channel_layouts=mono,{delay}volume={req.effect_gain}{fx_tail}[fx]")
        streams.append("[fx]")
    filters.append("".join(streams) + f"amix=inputs={len(streams)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[out]")
    command += ["-filter_complex", ";".join(filters), "-map", "[out]", "-c:a", "pcm_s16le", "-ar", "24000", "-ac", "1", "-shortest", str(output)]
    run(command, timeout=180)


LOUDNESS_TARGETS = {"podcast": -16.0, "youtube": -14.0, "broadcast": -23.0}


def master_loudness(src: Path, dst: Path, target: str) -> None:
    """Two-pass EBU R128 loudness normalization, so every recording has the same perceived level."""
    if target not in LOUDNESS_TARGETS:
        shutil.copyfile(src, dst)
        return
    lufs = LOUDNESS_TARGETS[target]
    spec = f"loudnorm=I={lufs}:TP=-1.5:LRA=11"
    probe = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(src), "-af", spec + ":print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, timeout=300,
    )
    measured = None
    try:
        block = probe.stderr[probe.stderr.rindex("{"):probe.stderr.rindex("}") + 1]
        measured = json.loads(block)
        float(measured["input_i"])  # "-inf" for pure silence
    except (ValueError, KeyError, TypeError):
        measured = None
    if measured is None or measured["input_i"] in ("-inf", "inf"):
        shutil.copyfile(src, dst)  # silence or unmeasurable audio: leave it as it is
        return
    spec += (
        f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}:measured_LRA={measured['input_lra']}"
        f":measured_thresh={measured['input_thresh']}:offset={measured['target_offset']}:linear=true"
    )
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af", spec, "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)], timeout=300)


SENTENCE_GROUP_CHARS = 450  # about 30 seconds of speech per request


def _group_for_synthesis(passages: list[tuple[str, str]], req: GenerateRequest) -> list[tuple[str, str]]:
    """If exact_pauses is True, keep every single passage separated to insert exact millisecond silences.
    Otherwise, group for neural TTS natural Arabic prosody and quota optimization."""
    if getattr(req, "exact_pauses", False):
        return passages

    if req.voice.startswith("google:"):
        grouped_google: list[tuple[str, str]] = []
        buf: list[str] = []
        buf_len = 0
        for text, pause_kind in passages:
            buf.append(text)
            buf_len += len(text)
            if pause_kind in ("paragraph", "none") or buf_len >= 900:
                grouped_google.append((" ".join(buf), pause_kind))
                buf = []
                buf_len = 0
        if buf:
            grouped_google.append((" ".join(buf), "none"))
        return grouped_google

    if not req.voice.startswith("edge:") or req.comma_pause_ms > 250:
        return passages
    # Natural mode: one request per few sentences instead of one per sentence. Far fewer calls (a book chapter
    # drops from ~100 to ~15) and the voice phrases the sentences together. Skipped when the user asked for
    # long sentence pauses, because those are inserted between requests.
    if req.sentence_pause_ms <= 450:
        merged: list[tuple[str, str]] = []
        pending: list[str] = []
        size = 0
        for text, pause_kind in passages:
            pending.append(text)
            size += len(text) + 1
            if pause_kind in ("paragraph", "none") or size >= SENTENCE_GROUP_CHARS:
                merged.append((" ".join(pending), pause_kind))
                pending = []
                size = 0
        if pending:
            merged.append((" ".join(pending), "none"))
        return merged
    grouped: list[tuple[str, str]] = []
    buffer: list[str] = []
    for text, pause_kind in passages:
        buffer.append(text)
        if pause_kind != "comma":
            grouped.append((" ".join(buffer), pause_kind))
            buffer = []
    if buffer:
        grouped.append((" ".join(buffer), "none"))
    return grouped


def render(req: GenerateRequest, out_folder: Path, on_progress=None, should_cancel=None) -> dict:
    from .jobs import JobCancelled

    def check_cancel() -> None:
        if should_cancel and should_cancel():
            raise JobCancelled()

    out_folder.mkdir(parents=True, exist_ok=True)
    passages = split_with_cues(req.text, lambda chunk: split_passages(apply_glossary(normalize_numbers(chunk), req.glossary)))
    spoken = [p for p in passages if not is_silence(p[1])]
    if not spoken:
        raise ValueError("النص فارغ")
    # Whole book chapters need many passages; the public copy keeps the small limit.
    if len(spoken) > max_passages():
        raise ValueError(f"قسّم النص إلى مشاريع أصغر ({max_passages()} مقطعًا بحد أقصى)")
    synth_units: list[tuple[str, str]] = []
    run_units: list[tuple[str, str]] = []
    for unit in passages:
        if is_silence(unit[1]):
            synth_units += _group_for_synthesis(run_units, req)
            run_units = []
            synth_units.append(unit)
        else:
            run_units.append(unit)
    synth_units += _group_for_synthesis(run_units, req)
    with tempfile.TemporaryDirectory(prefix="voice-render-") as td:
        temp = Path(td)
        # Each passage is a separate request to the voice service, so run several at once.
        # Every task gets its own work folder: engines write fixed file names (speech.mp3, tts_input.txt, ...).
        workers = max(1, int(os.getenv("SYNTH_WORKERS") or (2 if os.getenv("PUBLIC_MODE") == "1" else 4)))
        todo = [i for i, (_, kind) in enumerate(synth_units) if not is_silence(kind)]
        done_count = 0
        count_lock = Lock()

        def synth_one(i: int) -> Path:
            check_cancel()  # stop before spending another request on a cancelled job
            work = temp / f"w{i:03}"
            work.mkdir()
            raw = work / "raw.wav"
            normalized = temp / f"v{i:03}.wav"
            synthesize(synth_units[i][0], req.voice, req.speed, raw, work)
            if req.voice.startswith(("edge:", "google:")):
                shutil.move(str(raw), str(normalized))  # these engines already return 24 kHz mono PCM
            else:
                normalize_audio(raw, normalized)  # eSpeak and any other engine: bring to 24 kHz mono
            return normalized

        def on_done(_future) -> None:
            nonlocal done_count
            with count_lock:
                done_count += 1
                finished = done_count
            if on_progress:
                on_progress(finished, len(todo))

        normalized_by_index: dict[int, Path] = {}
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {i: pool.submit(synth_one, i) for i in todo}
            for future in futures.values():
                future.add_done_callback(on_done)
            try:
                for i, future in futures.items():
                    normalized_by_index[i] = future.result()
            except Exception:
                for future in futures.values():
                    future.cancel()
                raise

        check_cancel()
        pieces = []
        for i, (text, pause_kind) in enumerate(synth_units):
            if is_silence(pause_kind):
                cue = temp / f"c{i:03}.wav"
                make_silence(cue, silence_ms(pause_kind))
                pieces.append(cue)
                continue
            pieces.append(normalized_by_index[i])
            ms = {"paragraph": req.paragraph_pause_ms, "sentence": req.sentence_pause_ms, "comma": req.comma_pause_ms}.get(pause_kind, 0)
            if ms:
                silence = temp / f"s{i:03}.wav"
                make_silence(silence, ms)
                pieces.append(silence)
        narration = temp / "narration.wav"
        concat_audio(pieces, narration)
        mixed = temp / "mixed.wav"
        mix(narration, req, mixed)
        wav = out_folder / "final.wav"
        master_loudness(mixed, wav, req.loudness)
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "192k", str(out_folder / "final.mp3")])
        write_credits(req, out_folder / "credits.txt")
        with wave.open(str(wav), "rb") as f:
            duration = round(f.getnframes() / f.getframerate(), 2)
        return {"duration_seconds": duration, "segments": len(spoken)}

