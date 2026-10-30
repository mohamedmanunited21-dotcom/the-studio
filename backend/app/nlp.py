"""Arabic direction heuristics and clearly labelled limited diacritization.

An optional CATT model can be enabled with DIACRITIZER=catt. It is NOT installed
by default, and its model weights are downloaded separately per CATT instructions.
"""
import os
import re
from functools import lru_cache

HARAKAT = re.compile(r"[\u064b-\u0652\u0670]")
AR_WORD = re.compile(r"[\u0621-\u064a]+(?:[\u064b-\u0652\u0670]+[\u0621-\u064a]*)*")
# Case endings (iʿrab) are deliberately omitted for nouns: they depend on the sentence
# role, which a word-level dictionary cannot know. Fixed adverbial forms are kept.
DICTIONARY = {
    "في": "فِي", "من": "مِنْ", "على": "عَلَى", "إلى": "إِلَى", "عن": "عَنْ",
    "هذا": "هَذَا", "هذه": "هَذِهِ", "ذلك": "ذَلِكَ", "الذي": "الَّذِي",
    "التي": "الَّتِي", "كان": "كَانَ", "كانت": "كَانَتْ", "هو": "هُوَ",
    "هي": "هِيَ", "نحن": "نَحْنُ", "أنا": "أَنَا", "أنت": "أَنْتَ",
    "اللغة": "اللُّغَة", "العربية": "الْعَرَبِيَّة", "صوت": "صَوْت",
    "النص": "النَّصّ", "النصوص": "النُّصُوص", "العالم": "الْعَالَم",
    "مرحبا": "مَرْحَبًا", "السلام": "السَّلَام", "عليكم": "عَلَيْكُمْ",
    "الله": "اللَّه", "اليوم": "الْيَوْم", "صباحا": "صَبَاحًا",
    "مساء": "مَسَاءً", "الخير": "الْخَيْر", "مصر": "مِصْر",
    "السودان": "السُّودَان", "السعودية": "السُّعُودِيَّة",
    "ذهب": "ذَهَبَ", "الطالب": "الطَّالِب", "المدرسة": "الْمَدْرَسَة",
    "جميل": "جَمِيل", "قصة": "قِصَّة", "أهلا": "أَهْلًا",
    "قلب": "قَلْب", "تبدأ": "تَبْدَأُ", "حكاية": "حِكَايَة", "الذهب": "الذَّهَب",
    "الأبيض": "الْأَبْيَض", "تمتد": "تَمْتَدُّ", "حقول": "حُقُول", "السمسم": "السِّمْسِم",
    "تحت": "تَحْتَ", "أشعة": "أَشِعَّة", "الشمس": "الشَّمْس", "ويحمل": "وَيَحْمِلُ",
    "المزارعون": "الْمُزَارِعُونَ", "أحلامهم": "أَحْلَامَهُمْ", "موسم": "مَوْسِم",
    "حصاد": "حَصَاد", "جديد": "جَدِيد", "هنا": "هُنَا", "تلتقي": "تَلْتَقِي",
    "الأرض": "الْأَرْض", "بالأمل": "بِالْأَمَل", "وتبدأ": "وَتَبْدَأُ", "رحلة": "رِحْلَة",
    "الحقل": "الْحَقْل", "بكم": "بِكُمْ", "استوديو": "اسْتُودْيُو", "العربي": "الْعَرَبِيّ",
}


def limited_diacritize(text: str, glossary: dict[str, str] | None = None, use_default: bool = True) -> tuple[str, int]:
    table = {**(DICTIONARY if use_default else {}), **(glossary or {})}
    replaced = 0
    def convert(match: re.Match[str]) -> str:
        nonlocal replaced
        word = match.group()
        if HARAKAT.search(word):
            return word  # manual diacritics always have precedence
        result = table.get(word)
        if result is not None:
            replaced += 1
            return result
        return word
    vocalized = AR_WORD.sub(convert, text)
    if use_default:
        vocalized = re.sub(r"\bمِنْ(\s+ال)", r"مِنَ\1", vocalized)
        vocalized = re.sub(r"\bعَنْ(\s+ال)", r"عَنِ\1", vocalized)
    return vocalized, replaced


def apply_glossary(text: str, glossary: dict[str, str] | None) -> str:
    """Apply only the user's pronunciation glossary (words with manual harakat are untouched)."""
    return limited_diacritize(text, glossary, use_default=False)[0] if glossary else text


@lru_cache(maxsize=1)
def _get_catt():
    from catt_tashkeel import CATTEncoderOnly
    return CATTEncoderOnly()


def diacritize(text: str, glossary: dict[str, str] | None = None) -> dict:
    text = normalize_numbers(text)
    if os.getenv("DIACRITIZER", "limited") == "catt":
        try:
            # Preserve segments already containing harakat (including user edits).
            # Token-based CATT output alignment is model-specific. Avoid overwriting
            # existing vocalized words: apply CATT only to paragraphs with no harakat.
            chunks = re.split(r"(\n+)", text)
            results = []
            for chunk in chunks:
                if not chunk or chunk.isspace() or HARAKAT.search(chunk):
                    results.append(chunk)
                else:
                    results.append(_get_catt().do_tashkeel(chunk, verbose=False))
            return {"text": "".join(results), "mode": "catt", "warning": "راجع التشكيل آليًا، خصوصًا الأسماء والحالات الإعرابية."}
        except Exception as exc:
            fallback, count = limited_diacritize(text, glossary)
            return {"text": fallback, "mode": "limited", "matches": count, "warning": f"تعذر تشغيل CATT ({type(exc).__name__})؛ تم تطبيق قاموس محدود فقط. راجع النص يدويًا."}
    output, count = limited_diacritize(text, glossary)
    return {"text": output, "mode": "limited", "matches": count, "warning": "التشكيل التجريبي يغطي كلمات محدودة فقط ولا يضيف حركات الإعراب الأخيرة؛ لا يُعد تشكيلاً آليًا كاملًا. يمكن تثبيت CATT اختياريًا أو تعديل النص يدويًا."}


STYLES = [
    (
        "ad",
        "إعلاني وترويجي حيوي",
        ["اشتري", "احصل", "خصم", "عرض", "منتج", "اطلب", "حصري", "الآن", "تبحث", "جديد", "مذاق", "فرصة", "استمتع", "خدمة", "تطبيق"],
        ["music_corporate", "music_hope", "music_ambient"],
        1.06,
    ),
    (
        "podcast",
        "حواري / مقدمة بودكاست",
        ["بودكاست", "حلقة", "نصحبكم", "جولة", "نستكشف", "أهلا بكم", "اهلا بكم", "مستمعينا", "برنامج", "ميكروفون", "حوار"],
        ["music_hope", "music_ambient", "music_corporate"],
        1.0,
    ),
    (
        "story",
        "سرد قصصي دافئ",
        ["كان", "كانت", "قصة", "حكاية", "فجأة", "يحكى", "ذات يوم", "المساء", "الليل", "الفوانيس", "العتيقة", "القديمة", "قرون", "المسافرين", "دروب", "همس", "حنين"],
        ["music_story", "music_ambient", "music_emotional"],
        0.95,
    ),
    (
        "documentary",
        "وثائقي تأملي وسينمائي",
        ["تاريخ", "الطبيعة", "السودان", "البيئة", "المزارع", "المزارعون", "حقول", "حصاد", "المحيط", "الحضارة", "رحلة", "العالم", "الأرض", "الشمس", "الذهب", "قرن", "كوكب"],
        ["music_documentary", "music_hope", "music_story"],
        0.96,
    ),
    (
        "mystery",
        "تشويقي وغامض",
        ["غموض", "سر", "أسرار", "خفي", "ظلام", "خطر", "فجأة", "صمت", "مجهول", "جريمة", "تحقيق", "خوف", "ترقب"],
        ["music_mystery", "music_documentary", "music_emotional"],
        0.94,
    ),
    (
        "epic",
        "ملحمي وحماسي",
        ["معركة", "نصر", "أبطال", "بطولة", "قوة", "مجد", "تحدي", "انطلاق", "مستقبل", "قمة", "عزيمة", "إرادة", "جيش", "فرسان"],
        ["music_epic", "music_documentary", "music_hope"],
        1.02,
    ),
    (
        "spiritual",
        "روحاني وتأملي هادئ",
        ["إيمان", "روح", "سلام", "سكينة", "تأمل", "دعاء", "رمضان", "مسجد", "نور", "طمانينة", "طمأنينة", "قلب", "صفاء"],
        ["music_spiritual", "music_ambient", "music_emotional"],
        0.93,
    ),
    (
        "news",
        "إخباري وتقريري رسمي",
        ["أعلنت", "صرح", "الوزارة", "خبر", "عاجل", "وكالة", "تقرير", "بيان", "قمة", "مؤتمر", "اقتصاد"],
        ["music_news", "music_corporate", "music_documentary"],
        1.02,
    ),
    (
        "education",
        "تعليمي ومعرفي واضح",
        ["نتعلم", "الدرس", "شرح", "الخطوة", "تعريف", "كيف", "مثال", "معرفة", "علوم", "تقنية", "الذكاء الاصطناعي"],
        ["music_ambient", "music_hope", "music_corporate"],
        1.0,
    ),
]

# Scene & environment triggers mapping script keywords -> (Arabic cue label, built-in effect_ids, online search query)
SCENE_EFFECT_RULES = [
    (
        "صباح وإشراق وحقول طبيعية",
        ["شمس", "الشمس", "صباح", "صباحية", "إشراق", "فجر", "شروق", "حقول", "الحقل", "مزارع", "المزارعون", "حصاد", "السمسم", "شجر", "أشجار", "غابة", "ربيع", "عصافير", "طيور"],
        ["birds", "wind"],
        "عصافير الصباح طبيعة",
    ),
    (
        "أجواء المساء وسكون الليل",
        ["مساء", "المساء", "ليل", "الليل", "نجوم", "قمر", "سكون", "هدوء الليل", "فوانيس", "الفوانيس", "ظلام", "عتمة"],
        ["night_crickets", "wind"],
        "سكون الليل هادئ",
    ),
    (
        "نسمات الهواء والرياح",
        ["رياح", "ريح", "نسمة", "نسيم", "هبت", "هبّت", "تلال", "جبال", "وادي", "قمم", "فضاء"],
        ["wind", "desert_wind"],
        "رياح خفيفة نسيم",
    ),
    (
        "أجواء الصحراء والرمال",
        ["صحراء", "الصحراء", "رمال", "كثبان", "بادية", "قافلة", "خيمة"],
        ["desert_wind", "wind", "campfire"],
        "رياح الصحراء",
    ),
    (
        "المطر والعواصف الرعدية",
        ["مطر", "أمطار", "شتاء", "غيم", "غيوم", "سحاب", "رعد", "برق", "عاصفة", "غيث"],
        ["rain", "heavy_rain", "thunder"],
        "مطر هادئ",
    ),
    (
        "البحر والأمواج والأنهار",
        ["بحر", "البحر", "محيط", "شاطئ", "أمواج", "موج", "سفينة", "مركب", "نهر", "النيل", "جدول", "ماء", "مياه", "شلال"],
        ["ocean_waves", "river_stream"],
        "أمواج بحر",
    ),
    (
        "المقهى والقهوة واللقاءات",
        ["قهوة", "مقهى", "فنجان", "محمصة", "محمّصة", "كافيه", "شاي", "صباحية", "جلسة"],
        ["cafe_ambience", "birds"],
        "أجواء مقهى",
    ),
    (
        "المدينة القديمة والأسواق والدروب",
        ["مدينة", "المدينة", "أسواق", "الأسواق", "سوق", "دروب", "طريق", "شارع", "شوارع", "المسافرين", "سفر", "رحلة", "خطوات", "يمشي"],
        ["footsteps", "city_traffic", "vinyl_crackle"],
        "خطوات مشي",
    ),
    (
        "نار الموقد والمخيم والدفء",
        ["نار", "حطب", "موقد", "مدفأة", "مخيم", "دفء", "شمعة"],
        ["campfire", "night_crickets"],
        "نار وحطب",
    ),
    (
        "الخيل والفرسان والتاريخ",
        ["خيل", "خيول", "حصان", "فرس", "فرسان", "حوافر", "معركة", "سيف", "قلعة"],
        ["horse_gallop", "deep_boom"],
        "حوافر الخيل",
    ),
    (
        "التقنية والعمل والمستقبل",
        ["ذكاء", "الذكاء الاصطناعي", "تقنية", "تكنولوجيا", "مكتب", "شركة", "حاسوب", "كمبيوتر", "برمجة", "رقمي", "مستقبل"],
        ["office_typing", "whoosh", "chime_bell"],
        "انتقال هوائي",
    ),
    (
        "الوقت والترقب واللحظات الحاسمة",
        ["وقت", "زمن", "قرون", "القرون", "ساعة", "لحظة", "نبض", "قلب", "انتظار", "ترقب"],
        ["clock_ticking", "heartbeat", "riser"],
        "دقات ساعة",
    ),
]



# ---- scene detection --------------------------------------------------------------------------
# Words that are often figurative in Arabic ("في قلب السودان", "رحلة من الحقل إلى العالم"). They only count
# half, so a scene is never suggested from one of them alone.
_FIGURATIVE = {"رحلة", "طريق", "قلب", "وقت", "زمن", "ساعة", "لحظة", "نبض", "انتظار", "جلسة", "مستقبل", "فضاء", "دفء", "قرون"}
_ARABIC_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ف", "ب", "ك", "ل")
_ARABIC_WORD = re.compile(r"[\u0600-\u06FF]+")


def _strip_article(word: str) -> str:
    return word[2:] if word.startswith("ال") and len(word) > 3 else word


def _word_forms(token: str) -> list[str]:
    """The token itself plus the token without one attached prefix (و، ب، ال، وال ...)."""
    forms = [token]
    for prefix in _ARABIC_PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            forms.append(token[len(prefix):])
    return forms


def _trigger_hits(trigger: str, tokens: list[str], text: str) -> list[str]:
    """Words of the text that really are this trigger (whole word, optional prefix, short ending)."""
    if " " in trigger:
        return [trigger] if trigger in text else []
    stem = _strip_article(trigger)
    room = 3 if len(stem) >= 4 else 2
    return [t for t in tokens if any(f.startswith(stem) and len(f) - len(stem) <= room for f in _word_forms(t))]


def _scene_matches(clean_text: str) -> list[dict]:
    """Score every scene rule by the distinct words that support it; weak (figurative) words count half."""
    tokens = _ARABIC_WORD.findall(clean_text)
    found: list[dict] = []
    for label, triggers, fx_ids, query in SCENE_EFFECT_RULES:
        words: dict[str, float] = {}
        for trigger in triggers:
            for hit in _trigger_hits(trigger, tokens, clean_text):
                weight = 0.5 if _strip_article(trigger) in _FIGURATIVE else 1.0
                words[hit] = max(words.get(hit, 0.0), weight)
        if words:
            found.append({
                "label": label, "fx": fx_ids, "query": query, "words": list(words),
                "score": sum(words.values()), "strong": sum(1 for w in words.values() if w >= 1.0),
            })
    if not found:
        return []
    best = max(item["score"] for item in found)
    short_text = len(tokens) <= 25
    accepted = [
        item for item in found
        if item["strong"] >= 1 and item["score"] >= 0.3 * best and (item["score"] >= 2 or short_text)
    ]
    accepted.sort(key=lambda item: item["score"], reverse=True)
    return accepted


def suggest_style(text: str) -> dict:
    clean_text = HARAKAT.sub("", text).lower()

    # 1. Score narrative/genre style
    scored_styles = []
    for key, name, words, music_list, rec_speed in STYLES:
        hits = [w for w in words if w in clean_text]
        scored_styles.append((len(hits), key, name, music_list, rec_speed, hits))

    scored_styles.sort(key=lambda item: item[0], reverse=True)
    best_score, best_key, best_name, best_music_list, rec_speed, matched_style_words = scored_styles[0]

    if best_score == 0:
        best_key = "story"
        best_name = "سرد عربي متوازن"
        best_music_list = ["music_ambient", "music_story", "music_hope"]
        rec_speed = 1.0

    # 2. Detect environmental & scene cues for sound effects
    detected_cues: list[str] = []
    recommended_effects: list[str] = []
    search_queries: list[str] = []

    cue_reasons: list[dict] = []
    for match in _scene_matches(clean_text):
        detected_cues.append(match["label"])
        cue_reasons.append({"cue": match["label"], "words": match["words"][:6]})
        for fx in match["fx"]:
            if fx not in recommended_effects:
                recommended_effects.append(fx)
        if match["query"] not in search_queries:
            search_queries.append(match["query"])

    # Fallback effects & search queries based on narrative genre if no explicit physical object was mentioned
    genre_fallback_fx = {
        "ad": (["whoosh", "cafe_ambience", "chime_bell"], ["إعلان تجاري", "انتقال هوائي"]),
        "podcast": (["whoosh", "chime_bell", "cafe_ambience"], ["مقدمة بودكاست", "موسيقى هادئة"]),
        "story": (["night_crickets", "wind", "campfire", "vinyl_crackle"], ["سرد قصصي", "موسيقى هادئة"]),
        "documentary": (["birds", "wind", "river_stream", "deep_boom"], ["وثائقي سينمائي", "طبيعة"]),
        "mystery": (["clock_ticking", "heartbeat", "riser", "wind"], ["غموض", "تشويق"]),
        "epic": (["deep_boom", "riser", "horse_gallop"], ["موسيقى حماسية", "طبول"]),
        "spiritual": (["wind", "birds", "river_stream"], ["تأمل", "موسيقى هادئة"]),
        "news": (["whoosh", "clock_ticking"], ["أخبار", "إيقاع"]),
        "education": (["chime_bell", "office_typing", "whoosh"], ["موسيقى هادئة", "تعليمي"]),
    }
    fallback_fx, fallback_queries = genre_fallback_fx.get(best_key, (["wind", "birds"], ["موسيقى هادئة"]))
    # Genre defaults only fill the gap: a clear scene (fields, market, rain ...) is not diluted with unrelated sounds.
    if len(recommended_effects) < 2:
        for fx in fallback_fx:
            if fx not in recommended_effects:
                recommended_effects.append(fx)
    if len(search_queries) < 2:
        for fq in fallback_queries:
            if fq not in search_queries:
                search_queries.append(fq)

    if not detected_cues:
        detected_cues.append(best_name)

    primary_music = best_music_list[0] if best_music_list else "music_ambient"
    primary_effect = recommended_effects[0] if recommended_effects else "none"

    cue_summary = "، ".join(detected_cues[:4])
    explanation = (
        f"تم تحليل النص واكتشاف المشاهد التالية: ({cue_summary}). "
        f"ننصح بأسلوب «{best_name}». اختر ما يناسبك من الخلفيات والمؤثرات المرشّحة أدناه؛ لا يُفعَّل شيء تلقائيًا."
    )

    return {
        "id": best_key,
        "name": best_name,
        "music_id": primary_music,
        "effect_id": primary_effect,
        "recommended_music_ids": best_music_list[:3],
        "recommended_effect_ids": recommended_effects[:4],
        "detected_cues": detected_cues[:5],
        "cue_reasons": cue_reasons[:5],
        "search_queries": search_queries[:4],
        "recommended_speed": rec_speed,
        "confidence": "heuristic-high" if (best_score >= 2 or len(detected_cues) >= 2) else "heuristic-medium",
        "explanation": explanation,
        "voice_tone_controlled": False,
    }


ABBREVIATIONS = {"د.", "أ.", "م.", "أ.د.", "ا.د.", "Dr.", "Mr.", "Mrs.", "Ms.", "St."}
CLAUSE_END = ("،", ",", ":", "؛")


def _merge_abbreviations(sentences: list[str]) -> list[str]:
    """Re-join pieces that were split after an abbreviation such as 'د.'."""
    merged: list[str] = []
    carry = ""
    for piece in sentences:
        piece = f"{carry} {piece}" if carry else piece
        carry = piece if piece.split()[-1] in ABBREVIATIONS else ""
        if not carry:
            merged.append(piece)
    if carry:
        merged.append(carry)
    return merged


def split_passages(text: str) -> list[tuple[str, str]]:
    """Return (content, pause_kind_after) preserving paragraph vs sentence breaks."""
    units: list[tuple[str, str]] = []
    for paragraph in re.split(r"\n\s*\n+", text):
        if not paragraph.strip():
            continue
        # Single newlines count as sentence boundaries, not silent paragraph breaks.
        sentences = re.split(r"(?<=[.!؟!؛،,:])\s+|\n+", paragraph.strip())
        cleaned = _merge_abbreviations([s.strip() for s in sentences if s.strip()])
        for j, sentence in enumerate(cleaned):
            units.append((sentence, ("comma" if sentence.endswith(CLAUSE_END) else "sentence") if j < len(cleaned) - 1 else "paragraph"))
    if units:
        units[-1] = (units[-1][0], "none")
    return units


# ---------------------------------------------------------------- performance cues
# A line that is only "(...)" is a stage direction (as in books prepared for narration), never spoken text.
# Pause cues ("وقفة قصيرة", "صمت: أربع ثوانٍ") become real silence; tone cues ("بصوت أخفض") are dropped.
_CUE_LINE = re.compile(r"^\s*[\(（]\s*([^()（）\n]{1,140}?)\s*[\)）]\s*$")
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0670\u0640]")
_NUM_WORDS = {"ثلاثة": 3, "ثلاث": 3, "أربعة": 4, "أربع": 4, "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6,
              "سبعة": 7, "سبع": 7, "ثمانية": 8, "ثماني": 8, "ثمان": 8, "تسعة": 9, "تسع": 9, "عشرة": 10, "عشر": 10}
_SILENCE_PREFIX = "silence:"


def parse_cue(inner: str) -> tuple[str, int]:
    """Return ("pause", milliseconds) or ("tone", 0) for the text inside a direction line."""
    s = _TASHKEEL.sub("", inner)
    if not re.search(r"وقف|صمت|سكت", s):
        return "tone", 0
    ms: int | None = None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:ثانية|ثواني|ثوان|ث\b)", s)
    if m:
        ms = int(float(m.group(1).replace(",", ".")) * 1000)
    elif re.search(r"ثانيتان|ثانيتين", s):
        ms = 2000
    else:
        for word, count in _NUM_WORDS.items():
            if re.search(rf"(?<![\u0600-\u06FF]){word}\s*(?:ثوان|ثواني|ثانية)", s):
                ms = count * 1000
                break
    if ms is None:
        ms = 600 if "قصير" in s else (2500 if "ختام" in s else 1200)
    return "pause", max(200, min(ms, 10000))


def max_passages() -> int:
    """Passages allowed per recording: book chapters need many; the public copy keeps the small limit."""
    return int(os.getenv("MAX_PASSAGES") or (35 if os.getenv("PUBLIC_MODE") == "1" else 1500))


def is_silence(kind: str) -> bool:
    return kind.startswith(_SILENCE_PREFIX)


def silence_ms(kind: str) -> int:
    return int(kind[len(_SILENCE_PREFIX):])


def split_with_cues(text: str, splitter) -> list[tuple[str, str]]:
    """Like split_passages, but direction lines become ("", "silence:<ms>") units or are removed."""
    units: list[tuple[str, str]] = []
    block: list[str] = []

    def flush() -> None:
        chunk = "\n".join(block).strip()
        block.clear()
        if chunk:
            units.extend(splitter(chunk))

    for line in text.splitlines():
        match = _CUE_LINE.match(line)
        if not match:
            block.append(line)
            continue
        kind, ms = parse_cue(match.group(1))
        if kind == "tone":
            block.append("")  # keep the paragraph break, say nothing
            continue
        flush()
        if units and not is_silence(units[-1][1]):
            units[-1] = (units[-1][0], "none")  # the cue replaces the normal pause
        units.append(("", f"{_SILENCE_PREFIX}{ms}"))
    flush()
    if units and not is_silence(units[-1][1]):
        units[-1] = (units[-1][0], "none")
    return units


# ---------------------------------------------------------------- numbers -> spoken Arabic
# Words are written without final case endings (same policy as DICTIONARY). Gender
# agreement with the counted noun is not modelled: counts use the masculine forms.
_ONES = ["صِفْر", "وَاحِد", "اثْنَان", "ثَلَاثَة", "أَرْبَعَة", "خَمْسَة", "سِتَّة", "سَبْعَة", "ثَمَانِيَة", "تِسْعَة"]
_TEENS = {10: "عَشَرَة", 11: "أَحَدَ عَشَرَ", 12: "اثْنَا عَشَرَ", 13: "ثَلَاثَةَ عَشَرَ", 14: "أَرْبَعَةَ عَشَرَ",
          15: "خَمْسَةَ عَشَرَ", 16: "سِتَّةَ عَشَرَ", 17: "سَبْعَةَ عَشَرَ", 18: "ثَمَانِيَةَ عَشَرَ", 19: "تِسْعَةَ عَشَرَ"}
_TENS = {20: "عِشْرُون", 30: "ثَلَاثُون", 40: "أَرْبَعُون", 50: "خَمْسُون", 60: "سِتُّون", 70: "سَبْعُون", 80: "ثَمَانُون", 90: "تِسْعُون"}
_HUNDREDS = {1: "مِئَة", 2: "مِئَتَان", 3: "ثَلَاثُمِئَة", 4: "أَرْبَعُمِئَة", 5: "خَمْسُمِئَة", 6: "سِتُّمِئَة", 7: "سَبْعُمِئَة", 8: "ثَمَانُمِئَة", 9: "تِسْعُمِئَة"}
# (value, singular, dual, plural for counts 3-10, accusative singular for counts 11-99)
_SCALES = [
    (10**9, "مِلْيَار", "مِلْيَارَان", "مِلْيَارَات", "مِلْيَارًا"),
    (10**6, "مِلْيُون", "مِلْيُونَان", "مَلَايِين", "مِلْيُونًا"),
    (10**3, "أَلْف", "أَلْفَان", "آلَاف", "أَلْفًا"),
]
_MAX_SPOKEN = 10**12 - 1


def _below_100(n: int) -> str:
    if n < 10:
        return _ONES[n]
    if n < 20:
        return _TEENS[n]
    unit, ten = n % 10, n // 10 * 10
    return f"{_ONES[unit]} وَ{_TENS[ten]}" if unit else _TENS[ten]


def _below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = [p for p in (_HUNDREDS.get(hundreds), _below_100(rest) if rest else None) if p]
    return " وَ".join(parts)


def int_to_arabic_words(n: int) -> str:
    """Cardinal number -> vocalized Arabic words. Beyond 999 billion, digits are read one by one."""
    if n < 0:
        return "سَالِب " + int_to_arabic_words(-n)
    if n == 0:
        return _ONES[0]
    if n > _MAX_SPOKEN:
        return digits_to_words(str(n))
    parts = []
    for value, single, dual, plural, accusative in _SCALES:
        group, n = divmod(n, value)
        if not group:
            continue
        tail = group % 100
        if group == 1:
            parts.append(single)
        elif group == 2:
            parts.append(dual)
        elif 3 <= tail <= 10:
            parts.append(f"{_below_1000(group)} {plural}")
        elif tail >= 11:
            parts.append(f"{_below_1000(group)} {accusative}")
        else:
            words = _below_1000(group)
            if tail == 2:  # e.g. 102 thousand: the dual loses its nun before the counted noun
                words = words[: -len("اثْنَان")] + "اثْنَا"
            parts.append(f"{words} {single}")
    if n:
        parts.append(_below_1000(n))
    return " وَ".join(parts)


def digits_to_words(digits: str) -> str:
    return " ".join(_ONES[int(d)] for d in digits)


_NUMBER_TRANSLATION = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫٪", "01234567890123456789,.%")
_NUMBER = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(\s*%)?(?!\d)")


def _spell_number(match: re.Match[str]) -> str:
    whole, fraction, percent = match.group(1).replace(",", ""), match.group(2), match.group(3)
    if (len(whole) > 1 and whole.startswith("0") and fraction is None) or len(whole) > 12:
        words = digits_to_words(whole)  # phone numbers, codes, huge values
    else:
        words = int_to_arabic_words(int(whole))
    if fraction:
        words += " فَاصِلَة " + digits_to_words(fraction)
    if percent:
        words += " فِي الْمِئَة"
    return words


# ---- ordinals, times, dates, money, fractions, negatives -------------------------------------------
_ORD_M = ["", "الْأَوَّل", "الثَّانِي", "الثَّالِث", "الرَّابِع", "الْخَامِس", "السَّادِس", "السَّابِع", "الثَّامِن", "التَّاسِع", "الْعَاشِر"]
_ORD_F = ["", "الْأُولَى", "الثَّانِيَة", "الثَّالِثَة", "الرَّابِعَة", "الْخَامِسَة", "السَّادِسَة", "السَّابِعَة", "الثَّامِنَة", "التَّاسِعَة", "الْعَاشِرَة"]
_ORD_TENS = {20: "الْعِشْرُون", 30: "الثَّلَاثُون", 40: "الْأَرْبَعُون", 50: "الْخَمْسُون"}


def ordinal(n: int, feminine: bool = False) -> str | None:
    """1..59 -> definite ordinal (الأول، الحادي عشر، الثالث والعشرون). None when out of range."""
    if not 1 <= n <= 59:
        return None
    base = _ORD_F if feminine else _ORD_M
    if n <= 10:
        return base[n]
    if n < 20:
        unit = n - 10
        first = ("الْحَادِيَة" if feminine else "الْحَادِي") if unit == 1 else base[unit]
        return f"{first} {'عَشْرَة' if feminine else 'عَشَر'}"
    unit, ten = n % 10, n // 10 * 10
    if not unit:
        return _ORD_TENS[ten]
    first = ("الْحَادِيَة" if feminine else "الْحَادِي") if unit == 1 else base[unit]
    return f"{first} وَ{_ORD_TENS[ten]}"


# Nouns read with an ordinal after them: "الفصل 3" -> "الفصل الثالث". True = feminine noun.
_ORDINAL_NOUNS = {
    "الفصل": False, "الجزء": False, "الباب": False, "الدرس": False, "الطابق": False, "الصف": False,
    "المركز": False, "القرن": False, "المستوى": False, "اليوم": False, "الأسبوع": False, "الشهر": False,
    "الحلقة": True, "المرحلة": True, "الدورة": True, "السنة": True, "الطبعة": True, "النسخة": True, "الصفحة": True,
}
_ORDINAL_RE = re.compile(r"(?<![\u0600-\u06FF])([وفبل]?)(" + "|".join(_ORDINAL_NOUNS) + r")\s+(\d{1,2})(?![\d.,:/])")

_HOURS = ["", "الْوَاحِدَة", "الثَّانِيَة", "الثَّالِثَة", "الرَّابِعَة", "الْخَامِسَة", "السَّادِسَة", "السَّابِعَة",
          "الثَّامِنَة", "التَّاسِعَة", "الْعَاشِرَة", "الْحَادِيَة عَشْرَة", "الثَّانِيَة عَشْرَة"]
_TIME_RE = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")


def _minutes(m: int) -> str:
    if m in (1, 2):
        return "دَقِيقَة" if m == 1 else "دَقِيقَتَان"
    if 3 <= m <= 10:
        return f"{_below_100(m)} دَقَائِق"
    return f"{_below_100(m)} دَقِيقَة"


def _spell_time(match: re.Match[str]) -> str:
    hour, minute = int(match.group(1)), int(match.group(2))
    evening = hour > 12
    h12 = hour % 12 or 12
    if minute in (40, 45):  # "إلا ثلثًا / إلا ربعًا" counts toward the next hour
        h12 = h12 % 12 + 1
        words = f"{_HOURS[h12]} إِلَّا {'رُبْعًا' if minute == 45 else 'ثُلُثًا'}"
    else:
        tail = {0: "", 15: " وَالرُّبْع", 20: " وَالثُّلُث", 30: " وَالنِّصْف"}.get(minute)
        words = _HOURS[h12] + (tail if tail is not None else f" وَ{_minutes(minute)}")
    return words + (" مَسَاءً" if evening else "")


_MONTHS = ["يَنَايِر", "فِبْرَايِر", "مَارِس", "أَبْرِيل", "مَايُو", "يُونْيُو", "يُولْيُو", "أُغُسْطُس", "سِبْتَمْبِر", "أُكْتُوبَر", "نُوفَمْبِر", "دِيسَمْبِر"]
_DATE_RE = re.compile(r"(?<![\d/.\-])(\d{1,2})([/\-.])(\d{1,2})\2(\d{4})(?![\d/.\-])")


def _spell_date(match: re.Match[str]) -> str:
    day, month, year = int(match.group(1)), int(match.group(3)), int(match.group(4))
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return match.group(0)
    return f"{ordinal(day)} مِنْ {_MONTHS[month - 1]} عَام {int_to_arabic_words(year)}"


# Currency: (singular, dual, plural 3-10, accusative 11-99)
_CURRENCIES = {
    "$": ("دُولَار", "دُولَارَان", "دُولَارَات", "دُولَارًا"),
    "€": ("يُورُو", "يُورُو", "يُورُو", "يُورُو"),
    "£": ("جُنَيْه إِسْتَرْلِينِي", "جُنَيْهَان إِسْتَرْلِينِيَّان", "جُنَيْهَات إِسْتَرْلِينِيَّة", "جُنَيْهًا إِسْتَرْلِينِيًّا"),
    "﷼": ("رِيَال", "رِيَالَان", "رِيَالَات", "رِيَالًا"),
    "ر.س": ("رِيَال", "رِيَالَان", "رِيَالَات", "رِيَالًا"),
}
_AMOUNT = r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?"
_SYMS = "|".join(re.escape(c) for c in sorted(_CURRENCIES, key=len, reverse=True))
_MONEY_BEFORE = re.compile(rf"({_SYMS})\s?{_AMOUNT}(?!\d)")
_MONEY_AFTER = re.compile(rf"(?<![\d.]){_AMOUNT}\s?({_SYMS})")


def counted(n: int, forms: tuple[str, str, str, str]) -> str:
    """A number followed by its counted noun with Arabic agreement (one, two, 3-10, 11-99, hundreds)."""
    singular, dual, plural, accusative = forms
    if n == 1:
        return f"{singular} وَاحِد"
    if n == 2:
        return dual
    tail = n % 100
    if 3 <= tail <= 10:
        return f"{int_to_arabic_words(n)} {plural}"
    if 11 <= tail <= 99:
        return f"{int_to_arabic_words(n)} {accusative}"
    return f"{int_to_arabic_words(n)} {singular}"


def _spell_money(whole: str, fraction: str | None, symbol: str) -> str:
    forms = _CURRENCIES[symbol]
    amount = int(whole.replace(",", ""))
    if fraction and int(fraction):
        return f"{int_to_arabic_words(amount)} فَاصِلَة {digits_to_words(fraction)} {forms[0]}"
    return counted(amount, forms)


_FRACTIONS = {"1/2": "نِصْف", "1/3": "ثُلُث", "2/3": "ثُلُثَان", "1/4": "رُبْع", "3/4": "ثَلَاثَة أَرْبَاع",
              "½": "نِصْف", "⅓": "ثُلُث", "⅔": "ثُلُثَان", "¼": "رُبْع", "¾": "ثَلَاثَة أَرْبَاع"}
_FRACTION_RE = re.compile(r"(?<![\d/])(1/2|1/3|2/3|1/4|3/4)(?![\d/])|[½⅓⅔¼¾]")
# "10-20" is a range; arithmetic such as "5-3=2" is left alone.
_RANGE_RE = re.compile(r"(?<![\d.,])(\d+)\s?[-–]\s?(\d+)(?![\d.,]|\s?=)")
_NEGATIVE_RE = re.compile(r"(?:(?<=^)|(?<=[\s(\[«\"']))[-−](?=\d)")


def normalize_numbers(text: str) -> str:
    """Replace digits with spoken Arabic: dates, times, money, fractions, ordinals after known nouns,
    negatives, then any remaining number (decimals, thousands separators and %)."""
    text = text.translate(_NUMBER_TRANSLATION)
    text = _DATE_RE.sub(_spell_date, text)
    text = _TIME_RE.sub(_spell_time, text)
    text = _MONEY_BEFORE.sub(lambda m: _spell_money(m.group(2), m.group(3), m.group(1)), text)
    text = _MONEY_AFTER.sub(lambda m: _spell_money(m.group(1), m.group(2), m.group(3)), text)
    text = _FRACTION_RE.sub(lambda m: _FRACTIONS[m.group(0)], text)
    text = _ORDINAL_RE.sub(lambda m: f"{m.group(1)}{m.group(2)} {ordinal(int(m.group(3)), _ORDINAL_NOUNS[m.group(2)]) or m.group(3)}", text)
    text = _RANGE_RE.sub(lambda m: f"{m.group(1)} إِلَى {m.group(2)}", text)
    text = _NEGATIVE_RE.sub("سَالِب ", text)
    return _NUMBER.sub(_spell_number, text)


# ---------------------------------------------------------------- script analysis for the editor
SECONDS_PER_WORD = 0.5  # rough Arabic narration pace at 1x


def analyze_script(text: str, speed: float = 1.0, comma_ms: int = 180, sentence_ms: int = 380, paragraph_ms: int = 850) -> dict:
    """What the renderer will do with this script: performance cues, the spoken text and an estimated length.
    The editor shows this instead of re-implementing the cue rules, so both always agree."""
    pauses = notes = 0
    pause_ms = 0
    spoken_lines: list[str] = []
    for line in text.splitlines():
        match = _CUE_LINE.match(line)
        if not match:
            spoken_lines.append(line)
            continue
        kind, ms = parse_cue(match.group(1))
        if kind == "tone":
            notes += 1
        else:
            pauses += 1
            pause_ms += ms
    spoken_text = "\n".join(spoken_lines).strip()
    units = split_with_cues(text, lambda chunk: split_passages(normalize_numbers(chunk)))
    words = sum(len(unit[0].split()) for unit in units if not is_silence(unit[1]))
    gap = {"comma": comma_ms, "sentence": sentence_ms, "paragraph": paragraph_ms}
    gaps_ms = sum(gap.get(unit[1], 0) for unit in units)
    seconds = words * SECONDS_PER_WORD / max(0.1, speed) + (gaps_ms + pause_ms) / 1000
    return {
        "pauses": pauses,
        "notes": notes,
        "pause_seconds": round(pause_ms / 1000, 2),
        "spoken_text": spoken_text,
        "passages": sum(1 for unit in units if not is_silence(unit[1])),
        "estimated_seconds": round(seconds, 1),
    }
