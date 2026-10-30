"""Free Sound Effects & Music Library connector:
- Chosic Arabic Sound Effects & Free Music (https://www.chosic.com/ar/free-music/مؤثرات-صوتية/)
- Ende.app Sound Effects & Cinematic Audio (https://ende.app/ar/genres/soundeffects)
- Wikimedia Commons CC0 / Public Domain Audio
- Openverse (api.openverse.org): CC0 / CC BY / CC BY-SA audio, commercial use + modification only
- Local file upload (for files downloaded from Pixabay Sound Effects, Chosic, Ende.app, etc.)
"""
import base64
import html as html_lib
import ipaddress
import json
import re
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import os
from functools import lru_cache
from threading import Lock

from .audio import ASSETS, register_custom_asset

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,audio/*;q=0.8,*/*;q=0.7",
    "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
}
WIKI_USER_AGENT = "ArabicAIVoiceStudio/1.0 (Local Educational MVP; CC0 Audio Connector)"

_SEARCH_CACHE: dict[tuple[str, str, int], tuple[float, dict]] = {}
_SEARCH_CACHE_LOCK = Lock()
_SEARCH_TTL = 600.0  # 10 minutes cache to avoid redundant external network storms


DISABLED_PROVIDER_MESSAGE = (
    "هذه المنصة معطّلة: ليس لها واجهة برمجية رسمية، والجلب منها يكون بتقليد المتصفح. "
    "لتفعيلها على مسؤوليتك أضف ALLOW_SCRAPING=1 إلى backend/.env. "
    "ولـ Freesound يمكنك بدلًا من ذلك إضافة FREESOUND_API_KEY المجاني من freesound.org/apiv2/apply."
)


def scraping_allowed() -> bool:
    return os.getenv("ALLOW_SCRAPING", "0") == "1"


def _require_scraping() -> None:
    if not scraping_allowed():
        raise RuntimeError(DISABLED_PROVIDER_MESSAGE)


def validate_safe_url(url: str) -> str:
    """SSRF Protection: Ensure URL uses http/https and strictly rejects loopback, private, link-local, or multicast IPs."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("البروتوكول غير صالح؛ يُسمح فقط بـ http و https")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("عنوان الخادم مفقود في الرابط")
    hostname_lower = hostname.lower()
    if (
        hostname_lower in ("localhost", "127.0.0.1", "::1", "0.0.0.0")
        or hostname_lower.endswith(".local")
        or hostname_lower.endswith(".internal")
        or hostname_lower.endswith(".localhost")
    ):
        raise ValueError("غير مسموح بالوصول إلى عناوين الشبكة المحلية أو الداخلية (SSRF Protection)")
    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except Exception as exc:
        raise ValueError(f"تعذر استبانة عنوان المضيف: {exc}")
    for item in addr_info:
        ip_str = item[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except Exception:
            continue
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError(f"غير مسموح بالوصول إلى عناوين الشبكة الخاصة ({ip_str}) - حماية SSRF")
    return url

AR_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")

# Multi-word Arabic phrases mapped to accurate English audio search queries
AR_PHRASE_MAP: dict[str, str] = {
    "سرد قصصي": "warm storytelling ambient acoustic background",
    "سرد قصص": "warm storytelling ambient acoustic",
    "قصة قصيرة": "storytelling warm calm ambient",
    "قصص أطفال": "gentle fairytale music box ambient",
    "فيلم وثائقي": "documentary cinematic atmosphere",
    "وثائقي سينمائي": "cinematic documentary ambient",
    "مقدمة بودكاست": "podcast intro chill ambient",
    "إعلان تجاري": "upbeat corporate commercial",
    "خلفية موسيقية": "calm ambient background music",
    "موسيقى تصويرية": "cinematic soundtrack ambient",
    "موسيقى هادئة": "calm peaceful ambient piano",
    "موسيقى حزينة": "sad emotional piano strings",
    "موسيقى حماسية": "epic cinematic action drums",
    "أمواج بحر": "ocean waves beach water",
    "امواج بحر": "ocean waves beach water",
    "أمواج البحر": "ocean waves beach water",
    "نار وحطب": "campfire crackling fire wood",
    "تفرقع الحطب": "campfire crackling fire",
    "عصافير الصباح": "morning birds singing nature",
    "هدوء الليل": "night crickets calm ambience",
    "سكون الليل": "night crickets peaceful ambience",
    "رياح الصحراء": "desert wind sand atmosphere",
    "مطر غزير": "heavy rain storm",
    "مطر هادئ": "gentle rain nature",
    "أجواء مقهى": "coffee shop cafe ambience",
    "خطوات مشي": "footsteps walking",
    "حوافر الخيل": "horse galloping hooves",
    "دقات ساعة": "clock ticking",
    "نبضات قلب": "heartbeat pulse",
    "ضربة سينمائية": "cinematic boom impact",
    "انتقال هوائي": "cinematic whoosh transition",
    "لوحة مفاتيح": "keyboard typing office",
}

# Comprehensive single-word Arabic -> English audio search dictionary
AR_SEARCH_MAP: dict[str, str] = {
    # Genres & Storytelling Styles
    "سرد": "storytelling calm ambient acoustic",
    "قصصي": "storytelling warm acoustic ambient",
    "قصصية": "storytelling warm acoustic ambient",
    "قصة": "storytelling warm ambient",
    "قصص": "storytelling ambient",
    "حكاية": "storytelling acoustic ambient",
    "حكايات": "storytelling acoustic ambient",
    "رواية": "storytelling atmospheric ambient",
    "وثائقي": "documentary cinematic atmosphere",
    "وثائقية": "documentary cinematic atmosphere",
    "سينمائي": "cinematic soundtrack atmosphere",
    "سينمائية": "cinematic soundtrack atmosphere",
    "إعلان": "upbeat commercial corporate",
    "اعلان": "upbeat commercial corporate",
    "إعلاني": "upbeat commercial corporate",
    "اعلاني": "upbeat commercial corporate",
    "تجاري": "corporate upbeat commercial",
    "بودكاست": "podcast chill lofi ambient",
    "إذاعة": "broadcast radio intro",
    "راديو": "radio broadcast intro",
    "أخبار": "news broadcast intro",
    "اخبار": "news broadcast intro",
    "إخباري": "news broadcast pulse",
    "اخباري": "news broadcast pulse",
    "تقرير": "documentary news background",
    "شعر": "emotional oud flute ambient",
    "قصيدة": "emotional oud ambient",
    "أدبي": "warm acoustic ambient",
    "تاريخ": "historical oriental cinematic",
    "تاريخي": "historical ancient cinematic",
    "تاريخية": "historical ancient cinematic",
    "تراث": "traditional oriental oud",
    "تراثي": "traditional oriental oud",
    "قديم": "vintage old atmosphere",
    "قديمة": "vintage old atmosphere",
    "عتيق": "ancient vintage atmosphere",
    "عتيقة": "ancient vintage atmosphere",
    "أسطورة": "fantasy mystical ambient",
    "خيال": "sci-fi futuristic ambient",
    "فضاء": "space cosmic ambient drone",
    "تعليم": "gentle soft background",
    "تعليمي": "gentle soft background",
    "شرح": "soft calm background",
    "ديني": "spiritual peaceful ambient",
    "روحاني": "spiritual peaceful meditation ambient",
    "روحانية": "spiritual peaceful meditation ambient",
    "إسلامي": "spiritual peaceful vocal hum ambient",
    "رمضان": "oriental warm spiritual",
    # Moods & Emotions
    "هادئة": "calm ambient peaceful",
    "هادئ": "calm ambient peaceful",
    "هدوء": "calm peaceful ambient",
    "سكينة": "peaceful serene ambient",
    "سلام": "peaceful calm ambient",
    "تأمل": "meditation peaceful ambient",
    "تأملي": "meditation calm ambient",
    "استرخاء": "relax chill ambient",
    "دافئ": "warm acoustic ambient",
    "دافئة": "warm acoustic ambient",
    "حنين": "nostalgic warm piano",
    "شوق": "emotional nostalgic violin",
    "حزين": "sad emotional piano",
    "حزينة": "sad emotional piano",
    "حزن": "sad melancholic piano",
    "مؤثر": "emotional touching piano",
    "عاطفي": "emotional warm strings",
    "وجداني": "emotional ambient piano",
    "بكاء": "crying sad",
    "أمل": "hopeful inspiring ambient",
    "امل": "hopeful inspiring ambient",
    "تفاؤل": "inspiring hopeful acoustic",
    "إشراق": "bright morning hopeful",
    "اشراق": "bright morning hopeful",
    "فرح": "happy joyful upbeat",
    "سعيد": "happy cheerful upbeat",
    "سعادة": "happy joyful acoustic",
    "بهجة": "cheerful joyful",
    "احتفال": "celebration festive applause",
    "حماسي": "epic action cinematic drums",
    "حماسية": "epic action cinematic drums",
    "حماس": "epic energetic drums",
    "ملحمي": "epic orchestral trailer",
    "ملحمية": "epic orchestral trailer",
    "قوة": "powerful epic impact",
    "نصر": "victory triumphant epic",
    "بطولة": "heroic epic orchestral",
    "تشويق": "suspense tension thriller",
    "مشوق": "suspense tension riser",
    "غموض": "mystery dark ambient",
    "غامض": "mysterious dark drone",
    "توتر": "tension suspense pulse",
    "ترقب": "suspense ticking tension",
    "خطر": "danger dark tension",
    "رعب": "horror dark eerie",
    "مخيف": "scary eerie horror",
    "خوف": "scary dark suspense",
    "درامي": "dramatic cinematic strings",
    "درامية": "dramatic cinematic strings",
    "دراما": "dramatic emotional soundtrack",
    # Weather & Nature
    "مطر": "rain",
    "أمطار": "rain shower",
    "امطار": "rain shower",
    "غيث": "gentle rain",
    "عاصفة": "storm thunder wind",
    "برق": "lightning thunder",
    "رعد": "thunder",
    "رياح": "wind",
    "ريح": "wind breeze",
    "نسمة": "gentle breeze wind",
    "نسيم": "gentle breeze wind",
    "هواء": "wind air",
    "بحر": "ocean waves",
    "محيط": "ocean deep waves",
    "شاطئ": "beach ocean waves",
    "امواج": "ocean waves",
    "أمواج": "ocean waves",
    "موج": "ocean waves",
    "ماء": "water stream",
    "مياه": "water flowing",
    "نهر": "river water flowing",
    "جدول": "stream water brook",
    "شلال": "waterfall water",
    "صحراء": "desert wind sand",
    "رمال": "desert wind",
    "غابة": "forest nature birds",
    "أشجار": "trees wind rustling",
    "شجر": "trees leaves wind",
    "طبيعة": "nature birds breeze",
    "حقل": "countryside nature birds breeze",
    "حقول": "countryside nature birds breeze",
    "مزرعة": "farm countryside nature birds",
    "مزارع": "countryside nature birds",
    "زراعة": "countryside nature morning",
    "حصاد": "countryside warm acoustic",
    "ريف": "countryside village nature",
    "قرية": "village countryside ambience",
    "جبل": "mountain wind nature",
    "جبال": "mountain wind echo",
    "تلال": "hills gentle wind nature",
    "وادي": "valley wind nature",
    "شمس": "morning birds bright nature",
    "صباح": "morning birds singing",
    "صباحية": "morning birds cafe",
    "فجر": "dawn birds peaceful",
    "شروق": "sunrise morning birds",
    "مساء": "evening crickets calm wind",
    "غروب": "sunset calm ambient",
    "ليل": "night crickets owl",
    "نجوم": "night peaceful ambient",
    "قمر": "night calm ambient",
    "نار": "fire crackling",
    "حطب": "campfire wood crackling",
    "موقد": "fireplace crackling",
    "فانوس": "fire flame gentle",
    "فوانيس": "evening street ambience",
    # Places & Urban Ambience
    "مقهى": "cafe coffee shop ambience",
    "قهوة": "coffee pouring cafe ambience",
    "فنجان": "coffee cup saucer",
    "سوق": "market bazaar crowd",
    "أسواق": "market crowd footsteps",
    "اسواق": "market crowd footsteps",
    "مدينة": "city urban ambience",
    "شارع": "street city ambience",
    "شوارع": "street city traffic",
    "طريق": "road footsteps travel",
    "درب": "footsteps stone path",
    "دروب": "footsteps old street",
    "بيت": "room ambience home",
    "منزل": "home quiet ambience",
    "مكتب": "office typing ambience",
    "مطار": "airport terminal announcement",
    "محطة": "train station ambience",
    "ميناء": "harbor seagulls ship",
    # Animals, Actions, Objects & Instruments
    "طيور": "birds singing",
    "طير": "birds chirping",
    "عصافير": "birds singing",
    "عصفور": "bird chirping",
    "حمام": "pigeon wings",
    "صقر": "eagle hawk cry",
    "ذئب": "wolf howl",
    "أسد": "lion roar",
    "قطة": "cat meow purr",
    "كلب": "dog bark",
    "خيل": "horse gallop",
    "خيول": "horses galloping",
    "حصان": "horse hooves",
    "حوافر": "horse hooves gallop",
    "جمل": "camel desert",
    "إبل": "camel desert",
    "خطوات": "footsteps walking",
    "مشي": "footsteps walking",
    "ركض": "running footsteps",
    "جري": "running footsteps",
    "جرس": "bell chime",
    "أجراس": "bells chimes",
    "ساعة": "clock ticking",
    "قلب": "heartbeat",
    "نبض": "heartbeat pulse",
    "تنفس": "breathing breath",
    "جمهور": "crowd applause",
    "تصفيق": "applause clapping",
    "ضحك": "laughter laughing",
    "أطفال": "children playing",
    "طفل": "child baby laugh",
    "سيارة": "car engine driving",
    "سيارات": "city traffic cars",
    "قطار": "train railway",
    "طائرة": "airplane jet flyby",
    "سفينة": "ship ocean horn",
    "قارب": "boat water row",
    "باب": "door open close",
    "نافذة": "window wind",
    "كتابة": "keyboard typing",
    "كيبورد": "keyboard typing",
    "ورق": "paper page turn",
    "كتاب": "book page turn",
    "صفحة": "page turn paper",
    "قلم": "pen writing paper",
    "هاتف": "phone ring",
    "تلفون": "telephone ring",
    "كاميرا": "camera shutter click",
    "سيف": "sword clash blade",
    "معركة": "battle swords war",
    "حرب": "war battle explosion",
    "انفجار": "explosion boom",
    "بيانو": "piano",
    "جيتار": "acoustic guitar",
    "عود": "oud oriental",
    "ناي": "flute ney",
    "طبول": "drums percussion",
    "طبل": "drums percussion",
    "إيقاع": "percussion rhythm beat",
    "كمان": "violin strings",
    "أوركسترا": "orchestral strings cinematic",
    "موسيقى": "ambient background music",
    "مؤثرات": "cinematic whoosh transition",
    "انتقال": "whoosh transition swoosh",
}

ENDE_ROUTE_MAP = {
    "سرد": ["genres/ambient", "genres/acoustic", "moods/calm"],
    "قصصي": ["genres/ambient", "genres/acoustic", "moods/calm"],
    "قصة": ["genres/ambient", "genres/acoustic", "moods/calm"],
    "حكاية": ["genres/ambient", "genres/acoustic"],
    "وثائقي": ["genres/cinematic", "genres/ambient", "topics/nature"],
    "إعلان": ["genres/pop", "genres/acoustic", "moods/happy"],
    "بودكاست": ["genres/lounge-relax", "genres/ambient"],
    "تاريخي": ["genres/world", "topics/history", "genres/cinematic"],
    "تراث": ["genres/world", "topics/history"],
    "روحاني": ["topics/meditation", "genres/ambient", "moods/calm"],
    "مؤثرات": ["genres/soundeffects"],
    "soundeffects": ["genres/soundeffects"],
    "بحر": ["albums/sounds-of-the-sea", "topics/nature"],
    "امواج": ["albums/sounds-of-the-sea", "topics/nature"],
    "أمواج": ["albums/sounds-of-the-sea", "topics/nature"],
    "ماء": ["albums/sounds-of-the-sea", "topics/nature"],
    "مطر": ["topics/nature", "genres/ambient"],
    "رعد": ["topics/nature", "genres/soundeffects"],
    "رياح": ["albums/lost-place-atmospheres", "topics/nature"],
    "ليل": ["albums/lost-place-atmospheres", "moods/calm"],
    "مساء": ["moods/calm", "genres/ambient"],
    "صباح": ["topics/nature", "moods/happy"],
    "غابة": ["topics/nature", "genres/ambient"],
    "طبيعة": ["topics/nature", "genres/ambient"],
    "حقل": ["topics/nature", "genres/acoustic"],
    "حقول": ["topics/nature", "genres/acoustic"],
    "طيور": ["topics/nature"],
    "عصافير": ["topics/nature"],
    "جرس": ["albums/cartoon-elements", "genres/soundeffects"],
    "ضحك": ["albums/cartoon-elements", "topics/comedy"],
    "سينمائي": ["genres/cinematic", "albums/cinema-blockbuster-trailer"],
    "cinematic": ["genres/cinematic", "albums/cinema-blockbuster-trailer"],
    "هادئة": ["genres/ambient", "moods/calm"],
    "هادئ": ["genres/ambient", "moods/calm"],
    "هدوء": ["genres/ambient", "moods/calm"],
    "ambient": ["genres/ambient", "moods/calm"],
    "حزين": ["moods/sad", "moods/melancholic"],
    "حزينة": ["moods/sad", "moods/melancholic"],
    "حماسي": ["moods/epic", "topics/action"],
    "ملحمي": ["moods/epic", "genres/cinematic"],
    "درامي": ["moods/dramatic", "topics/drama"],
    "غموض": ["albums/lost-place-atmospheres", "moods/dramatic"],
    "تشويق": ["topics/action", "genres/cinematic"],
    "بيانو": ["genres/piano", "moods/calm"],
    "piano": ["genres/piano"],
    "استرخاء": ["genres/lounge-relax", "topics/meditation"],
    "تأمل": ["topics/meditation", "genres/ambient"],
    "شرقية": ["genres/world", "topics/asia-oriental"],
    "عود": ["genres/world", "topics/history"],
    "ناي": ["genres/world", "topics/nature"],
    "طبول": ["topics/action", "genres/cinematic"],
    "عالمية": ["genres/world"],
    "أكوستيك": ["genres/acoustic"],
    "كلاسيكية": ["genres/classical"],
}

EXTERNAL_FREE_LIBRARIES = [
    {
        "name": "Pixabay Sound Effects — مؤثرات بيكساباي الصوتية (90,000+ مؤثر)",
        "url": "https://pixabay.com/sound-effects/",
        "license": "Pixabay Content License (مجاني تجاريًا وبدون حقوق)",
        "description": "مربوط مباشرة بالبحث والاستماع والاستيراد الفوري أدناه — أكثر من 90,000 مؤثر صوتي مجاني عالي الجودة.",
        "integrated": True,
    },
    {
        "name": "Freesound.org — موسوعة المؤثرات الصوتية التعاونية (650,000+ مؤثر)",
        "url": "https://freesound.org/",
        "license": "Creative Commons (CC0 / CC-BY)",
        "description": "مربوط مباشرة بالبحث والاستماع والاستيراد الفوري أدناه — أضخم أرشيف تعاوني للمؤثرات الصوتية والتسجيلات الميدانية.",
        "integrated": True,
    },
    {
        "name": "BBC Sound Effects — أرشيف بي بي سي الصوتي (33,000+ مؤثر)",
        "url": "https://sound-effects.bbcrewind.co.uk/",
        "license": "BBC RemArc License (مجاني للاستخدام الشخصي والتعليمي والإبداعي)",
        "description": "مربوط مباشرة بالبحث والاستماع والاستيراد الفوري أدناه — يضم أكثر من 33,000 مؤثر صوتي احترافي من أرشيف BBC.",
        "integrated": True,
    },
    {
        "name": "Mixkit Free Sound Effects — مؤثرات ميكس كيت المجانية",
        "url": "https://mixkit.co/free-sound-effects/",
        "license": "Mixkit Free License (مجاني تجاريًا وبدون إسناد)",
        "description": "مربوط مباشرة بالبحث والاستماع والاستيراد الفوري أدناه — آلاف المؤثرات الصوتية الاحترافية للمونتاج والبودكاست.",
        "integrated": True,
    },
    {
        "name": "ZapSplat — مكتبة زاب سبلات الصوتية (150,000+ مؤثر)",
        "url": "https://www.zapsplat.com/sound-effect-categories/",
        "license": "ZapSplat Free License",
        "description": "مربوط مباشرة بالبحث والاستماع والاستيراد الفوري أدناه — أكثر من 150,000 مؤثر صوتي احترافي لمختلف التصنيفات.",
        "integrated": True,
    },
    {
        "name": "Ende.app — مؤثرات صوتية وسينمائية",
        "url": "https://ende.app/ar/genres/soundeffects",
        "license": "مجاني بدون تسجيل (Ende Free License)",
        "description": "مربوط مباشرة بالبحث والاستماع والاستيراد الفوري أدناه — مؤثرات صوتية وموسيقى تصويرية مجانية.",
        "integrated": True,
    },
    {
        "name": "Chosic — مؤثرات صوتية وموسيقى مجانية",
        "url": "https://www.chosic.com/ar/free-music/%D9%85%D8%A4%D8%AB%D8%B1%D8%A7%D8%AA-%D8%B5%D9%88%D8%AA%D9%8A%D8%A9/",
        "license": "Public Domain / CC0 / Free",
        "description": "مربوط مباشرة بالبحث والاستيراد الفوري أدناه — مكتبة عربية للمؤثرات الصوتية والموسيقى المجانية.",
        "integrated": True,
    },
    {
        "name": "Wikimedia Commons CC0 Audio",
        "url": "https://commons.wikimedia.org/wiki/Category:CC-Zero_audio_files",
        "license": "CC0 1.0 (ملكية عامة - بدون حقوق نشر)",
        "description": "مربوط مباشرة بالبحث والاستيراد الفوري أدناه — آلاف الأصوات المجانية بترخيص الملكية العامة.",
        "integrated": True,
    },
    {
        "name": "Adobe Audition Free SFX — حزم أدوبي أوديشن الصوتية المجانية",
        "url": "https://www.adobe.com/products/audition/offers/adobeauditiondlcsfx.html",
        "license": "Adobe Royalty-Free License (مجاني تمامًا وبدون حقوق)",
        "description": "آلاف المؤثرات الصوتية غير المضغوطة من أدوبي مقسمة حسب الفئة (طبيعة، حيوانات، خطوات، أجواء، سينمائي).",
        "integrated": False,
    },
    {
        "name": "Sonniss GameAudio GDC — أرشيف سونيس الضخم (مئات الجيجابايت)",
        "url": "https://sonniss.com/gameaudiogdc/",
        "license": "Royalty-Free Commercial (مجاني تجاريًا وبدون إسناد)",
        "description": "حزم سنوية مجانية ضخمة عالية الدقة للمؤثرات السينمائية والألعاب بدون أي قيود ملكية.",
        "integrated": False,
    },
    {
        "name": "SoundsCrate SFX — مؤثرات هوليوودية ومونتاج",
        "url": "https://soundscrate.com/sfx/sound-effects",
        "license": "SoundsCrate Free & Pro",
        "description": "مكتبة مؤثرات صوتية سينمائية ومؤثرات خيال علمي وحركة؛ يمكنك تحميل أي ملف ورفعه مباشرة للاستوديو.",
        "integrated": False,
    },
    {
        "name": "Bensound — موسيقى ومؤثرات صوتية للمونتاج",
        "url": "https://www.bensound.com/sound-effects",
        "license": "Bensound Free / Commercial License",
        "description": "موسيقى تصويرية ومؤثرات صوتية منتقاة بعناية لصناع المحتوى واليوتيوب والبودكاست.",
        "integrated": False,
    },
    {
        "name": "ElevenLabs Sound Effects — توليد مؤثرات بالذكاء الاصطناعي",
        "url": "https://elevenlabs.io/sound-effects",
        "license": "ElevenLabs AI Audio",
        "description": "توليد مؤثرات صوتية مخصصة بالذكاء الاصطناعي وتصفح مكتبة المؤثرات الجاهزة.",
        "integrated": False,
    },
    {
        "name": "PremiumBeat 280+ Free SFX — حقيبة المؤثرات المجانية",
        "url": "https://www.premiumbeat.com/blog/280-free-sound-effects/",
        "license": "Royalty-Free (مجاني للمشاريع التجارية والشخصية)",
        "description": "أكثر من 280 مؤثرًا صوتيًا مجانيًا عالي الجودة من Shutterstock / PremiumBeat.",
        "integrated": False,
    },
    {
        "name": "Uppbeat Free Sound Effects Guide & Library",
        "url": "https://uppbeat.io/blog/sound-effects/free-sound-effects-websites",
        "license": "Uppbeat Free Tier",
        "description": "دليل ومكتبة المؤثرات الصوتية المجانية لصناع المحتوى والبودكاست.",
        "integrated": False,
    },
    {
        "name": "Epidemic Sound Effects",
        "url": "https://www.epidemicsound.com/sound-effects/",
        "license": "Epidemic Sound Catalog",
        "description": "كتالوج ضخم يضم أكثر من 90,000 مؤثر صوتي احترافي للإنتاج الإعلامي والسينمائي.",
        "integrated": False,
    },
    {
        "name": "Artlist SFX",
        "url": "https://artlist.io/sfx",
        "license": "Artlist SFX Catalog",
        "description": "مكتبة مؤثرات صوتية سينمائية عالية الجودة للأفلام الوثائقية والإعلانات.",
        "integrated": False,
    },
    {
        "name": "Soundstripe Sound Effects",
        "url": "https://www.soundstripe.com/library/sound-effects",
        "license": "Soundstripe Library",
        "description": "مكتبة مؤثرات صوتية احترافية للمونتاج والإنتاج الصوتي.",
        "integrated": False,
    },
    {
        "name": "Sounddogs — أرشيف المؤثرات الهوليوودية",
        "url": "https://sounddogs.com/",
        "license": "Sounddogs Commercial SFX",
        "description": "من أقدم وأكبر مكتبات المؤثرات الصوتية الاحترافية على الإنترنت.",
        "integrated": False,
    },
    {
        "name": "Sound Ideas — المكتبة العالمية للمؤثرات الصوتية",
        "url": "https://sound-ideas.com/",
        "license": "Sound Ideas Broadcast Catalog",
        "description": "مكتبة عالمية شهيرة للإذاعات والاستوديوهات السينمائية.",
        "integrated": False,
    },
    {
        "name": "Pro Sound Effects",
        "url": "https://www.prosoundeffects.com/",
        "license": "Pro Sound Effects Library",
        "description": "مكتبات صوتية احترافية حائزة على جوائز لمهندسي الصوت والأفلام.",
        "integrated": False,
    },
    {
        "name": "Magnific Audio Sound Effects",
        "url": "https://www.magnific.com/audio/sound-effects",
        "license": "Magnific Audio",
        "description": "أدوات ومؤثرات صوتية حديثة للإنتاج الرقمي.",
        "integrated": False,
    },
    {
        "name": "Reddit r/VideoEditing Audio Wiki — دليل المصادر الصوتية المجانية",
        "url": "https://www.reddit.com/r/VideoEditing/wiki/index/",
        "license": "Community Curated Directory",
        "description": "الدليل المرجعي الشامل لمجتمع المونتاج لأفضل مصادر الصوت والموسيقى الخالية من حقوق النشر.",
        "integrated": False,
    },
]


def _lookup_arabic_token(word: str) -> str | None:
    """Match an Arabic word against AR_SEARCH_MAP with morphological prefix/suffix stripping."""
    clean = AR_DIACRITICS_RE.sub("", re.sub(r"[^\w\u0600-\u06FF]", "", word)).strip()
    if not clean:
        return None
    if clean in AR_SEARCH_MAP:
        return AR_SEARCH_MAP[clean]

    # Normalize hamza / alef / teh marbuta variants
    norm = clean.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    for k, v in AR_SEARCH_MAP.items():
        k_norm = k.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
        if norm == k_norm:
            return v

    # Strip common Arabic prefixes: وال, فال, بال, كال, لل, ال, و, ف, ب, ل
    for prefix in ("وال", "فال", "بال", "كال", "لل", "ال", "و", "ف", "ب", "ل"):
        if clean.startswith(prefix) and len(clean) - len(prefix) >= 3:
            stem = clean[len(prefix) :]
            if stem in AR_SEARCH_MAP:
                return AR_SEARCH_MAP[stem]
            # Also check feminine/plural endings on stem
            for suffix in ("ات", "ون", "ين", "ان", "ية", "ة", "ه", "ها", "هم"):
                if stem.endswith(suffix) and len(stem) - len(suffix) >= 3:
                    base = stem[: -len(suffix)]
                    if base in AR_SEARCH_MAP:
                        return AR_SEARCH_MAP[base]
                    if (base + "ة") in AR_SEARCH_MAP:
                        return AR_SEARCH_MAP[base + "ة"]

    # Strip common suffixes directly
    for suffix in ("ات", "ون", "ين", "ان", "ية", "ة", "ه", "ها", "هم", "كم"):
        if clean.endswith(suffix) and len(clean) - len(suffix) >= 3:
            base = clean[: -len(suffix)]
            if base in AR_SEARCH_MAP:
                return AR_SEARCH_MAP[base]
            if (base + "ة") in AR_SEARCH_MAP:
                return AR_SEARCH_MAP[base + "ة"]

    return None


def _translate_query(query: str) -> str:
    """Translate Arabic audio search queries & multi-word phrases into accurate English audio keywords."""
    q = AR_DIACRITICS_RE.sub("", query.strip())
    if not q or q in ("الكل", "مؤثرات", "مؤثرات صوتية", "all", "sound effects"):
        return "nature atmosphere"

    # 1. Exact phrase match
    if q in AR_PHRASE_MAP:
        return AR_PHRASE_MAP[q]

    # 2. Sub-phrase match
    matched_phrases: list[str] = []
    remaining = q
    for phrase, eng_phrase in AR_PHRASE_MAP.items():
        if phrase in remaining:
            matched_phrases.append(eng_phrase)
            remaining = remaining.replace(phrase, " ")

    # 3. Token-by-token lookup with Arabic stem normalization
    expanded: list[str] = list(matched_phrases)
    for word in remaining.split():
        clean = re.sub(r"[^\w\u0600-\u06FF-]", "", word)
        if not clean:
            continue
        mapped = _lookup_arabic_token(clean)
        if mapped:
            expanded.append(mapped)
        elif re.search(r"[a-zA-Z]{2,}", clean):
            # Keep English words entered by the user
            expanded.append(clean.lower())

    if not expanded:
        # Substring fallback inside AR_SEARCH_MAP keys
        for ar_key, en_val in AR_SEARCH_MAP.items():
            if len(ar_key) >= 3 and ar_key in q:
                expanded.append(en_val)

    if not expanded:
        return "calm ambient nature"

    # Deduplicate while preserving order and cap to 5 focused keywords so search engines return high-precision matches
    deduped: list[str] = []
    for chunk in " ".join(expanded).split():
        w = chunk.lower().strip()
        if w and w not in deduped:
            deduped.append(w)
    return " ".join(deduped[:5])


# Unrelated noisy SFX keywords that should be excluded unless explicitly requested in the query
_NOISE_WORDS = {
    "dog", "bark", "barking", "puppy", "fart", "burp", "belch", "vomit", "scream",
    "zombie", "monster", "alien", "cartoon", "boing", "honk", "clown", "siren", "police",
    "aircraft", "taxi away", "warm up", "engines", "tractor", "chainsaw", "lawnmower", "drill",
    "كلب", "نباح", "كارتون", "كرتون", "صفارة", "شرطة",
}


def _is_relevant_result(item: dict, eng_query: str, raw_query: str) -> bool:
    """Filter out unrelated noisy results (e.g. dog bark, aircraft warm-up, or cartoon bells when searching for storytelling/ambient)."""
    title_lower = (item.get("title") or "").lower()
    q_combined = f"{eng_query} {raw_query}".lower()

    # Check if result contains a noise keyword that the user did NOT ask for
    for nw in _NOISE_WORDS:
        if nw in title_lower and nw not in q_combined:
            return False

    # Specifically block random "bell" / "جرس" results when user didn't ask for bell/chime/alarm
    if ("bell" in title_lower or "جرس" in title_lower) and not any(
        b in q_combined for b in ("bell", "chime", "جرس", "أجراس", "تنبيه", "ساعة", "مدرسة", "كنيسة")
    ):
        return False

    return True


@lru_cache(maxsize=256)
def resolve_pixabay_mp3(slug: str) -> str:
    """Resolve a Pixabay Sound Effects slug (e.g. nature-calming-rain-257596) to its direct cdn.pixabay.com MP3 URL."""
    _require_scraping()
    from curl_cffi import requests as cffi_requests

    clean_slug = slug.strip("/").split("/")[-1]
    detail_url = f"https://pixabay.com/sound-effects/{clean_slug}/"
    resp = cffi_requests.get(detail_url, impersonate="chrome120", timeout=15)
    mp3s = re.findall(r"https://cdn\.pixabay\.com/(?:download/)?audio/[^\x22\x27\s<>]+\.mp3(?:\?[^\x22\x27\s<>]+)?", resp.text)
    if not mp3s:
        raise ValueError("لم يتم العثور على رابط MP3 المباشر في Pixabay")
    return html_lib.unescape(mp3s[0])


def search_pixabay(query: str, limit: int = 16) -> list[dict]:
    """Search Pixabay Sound Effects (https://pixabay.com/sound-effects/) directly using Chrome TLS impersonation."""
    _require_scraping()
    from curl_cffi import requests as cffi_requests

    eng_q = _translate_query(query)
    primary_kw = " ".join(eng_q.split()[:3])
    search_url = f"https://pixabay.com/sound-effects/search/{urllib.parse.quote(primary_kw)}/"

    resp = cffi_requests.get(search_url, impersonate="chrome120", timeout=15)
    page_html = resp.text

    results = []
    seen = set()
    for match in re.finditer(
        r'href="/sound-effects/([a-z0-9-]+-\d+)/"\s+class="title--[^"]+">([^<]+)</a>',
        page_html,
    ):
        slug, raw_title = match.groups()
        if slug in seen:
            continue
        seen.add(slug)
        title = html_lib.unescape(raw_title).strip()
        snippet = page_html[match.end() : match.end() + 1400]
        dur_match = re.search(r'class="duration--[^"]+">([^<]+)</div>', snippet)
        theme_match = re.search(r'class="theme--[^"]+">([^<]+)</a>', snippet)
        dur_str = dur_match.group(1).strip() if dur_match else ""
        theme_str = html_lib.unescape(theme_match.group(1)).strip() if theme_match else ""
        dur_sec = 0
        if dur_str and ":" in dur_str:
            parts = dur_str.split(":")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                dur_sec = int(parts[0]) * 60 + int(parts[1])
        candidate = {
            "id": f"pixabay_{slug}",
            "title": f"{title}" + (f" [{theme_str}]" if theme_str else "") + (f" ({dur_str})" if dur_str else ""),
            "url": f"/api/library/pixabay/{slug}/stream",
            "mime": "audio/mpeg",
            "size_kb": round(dur_sec * 16.0, 1) if dur_sec else 0,
            "license": "Pixabay License (Free)",
            "source": "Pixabay Sound Effects",
            "duration_seconds": dur_sec or None,
        }
        if _is_relevant_result(candidate, eng_q, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


def search_bbc(query: str, limit: int = 16) -> list[dict]:
    """Search BBC Rewind Sound Effects Archive (https://sound-effects.bbcrewind.co.uk/) via official JSON API."""
    eng_q = _translate_query(query)
    # BBC SFX is a field recording archive; strip music/abstract words like "warm", "storytelling", "acoustic"
    bbc_words = [
        w for w in eng_q.split()
        if w not in ("warm", "storytelling", "soundtrack", "corporate", "podcast", "lofi", "acoustic", "ambient", "background", "music")
    ]
    bbc_query = " ".join(bbc_words[:3]) if bbc_words else "evening nature atmosphere"

    payload = {
        "criteria": {
            "from": 0,
            "size": min(max(limit, 8), 30),
            "query": bbc_query,
            "tags": None,
            "categories": None,
            "durations": None,
            "continents": None,
            "sortBy": None,
            "source": None,
            "recordist": None,
            "habitat": None,
        }
    }
    req = urllib.request.Request(
        "https://sound-effects-api.bbcrewind.co.uk/api/sfx/search",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            **BROWSER_HEADERS,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": "https://sound-effects.bbcrewind.co.uk",
            "Referer": "https://sound-effects.bbcrewind.co.uk/",
        },
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    results = []
    for item in data.get("results", []):
        sfx_id = str(item.get("id", "")).strip()
        if not sfx_id:
            continue
        file_name = item.get("file", {}).get("small", {}).get("name") or sfx_id
        desc = (item.get("description") or f"BBC Sound Effect {sfx_id}").strip()
        dur_ms = float(item.get("duration") or 0)
        dur_s = round(dur_ms / 1000.0) if dur_ms > 100 else round(dur_ms)
        mp3_bytes = int((item.get("fileSizes") or {}).get("mp3FileSize") or 0)
        cats = [c.get("className") for c in (item.get("categories") or []) if c.get("className")]
        cat_label = f" [{cats[0]}]" if cats else ""
        candidate = {
            "id": f"bbc_{sfx_id}",
            "title": f"{desc[:82]}{cat_label} ({dur_s}s)",
            "url": f"https://sound-effects-media.bbcrewind.co.uk/mp3/{file_name}.mp3",
            "mime": "audio/mpeg",
            "size_kb": round(mp3_bytes / 1024.0, 1) if mp3_bytes else round(dur_s * 16.0, 1),
            "license": "BBC RemArc — للاستخدام الشخصي والتعليمي فقط، غير تجاري",
            "source": "BBC Sound Effects",
            "page_url": f"https://sound-effects.bbcrewind.co.uk/search?q={sfx_id}",
            "duration_seconds": dur_s,
        }
        if _is_relevant_result(candidate, eng_q, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


@lru_cache(maxsize=128)
def resolve_chosic_mp3(track_id: str) -> str:
    """Resolve a Chosic track ID to its direct wp-content/uploads/...mp3 URL."""
    _require_scraping()
    dl_url = f"https://www.chosic.com/ar/download-audio-ar/{track_id}/"
    req = urllib.request.Request(dl_url, headers={**BROWSER_HEADERS, "Referer": "https://www.chosic.com/"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        page_html = resp.read().decode("utf-8", "ignore")
    mp3s = re.findall(r"https://www\.chosic\.com/wp-content/uploads/[^\x22\x27\s<>]+\.mp3", page_html)
    if not mp3s:
        raise ValueError("لم يتم العثور على رابط MP3 المباشر في Chosic")
    return mp3s[0]


def _extract_chosic_tracks(page_html: str, seen: set[str], limit: int, eng_q: str = "", raw_q: str = "") -> list[dict]:
    results = []
    for match in re.finditer(
        r'href="(https://www\.chosic\.com/(?:ar/)?download-audio(?:-ar)?/(\d+)/)"[^>]*>([^<]+)</a>',
        page_html,
    ):
        _, track_id, raw_title = match.groups()
        title = html_lib.unescape(raw_title).strip()
        if not title or title.lower() in ("download", "تحميل", "تنزيل") or track_id in seen:
            continue
        seen.add(track_id)
        snippet = page_html[match.end() : match.end() + 900]
        dur_match = re.search(r'<div class="time-full">([^<]+)</div>', snippet)
        dur_str = dur_match.group(1).strip() if dur_match else ""
        is_pd = "fa-creative-commons-pd" in snippet or "بدون حقوق" in snippet or "Public Domain" in snippet
        candidate = {
            "id": f"chosic_{track_id}",
            "title": f"{title}" + (f" ({dur_str})" if dur_str else ""),
            "url": f"/api/library/chosic/{track_id}/stream",
            "mime": "audio/mpeg",
            "size_kb": 0,
            "license": "Public Domain / CC0" if is_pd else "Chosic Free Audio",
            "source": "Chosic.com",
        }
        if _is_relevant_result(candidate, eng_q, raw_q):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


def search_chosic(query: str, limit: int = 16) -> list[dict]:
    """Search Chosic Free Music & Sound Effects using translated English keyword (no unrelated static fallback)."""
    _require_scraping()
    q = query.strip()
    eng_q = _translate_query(q)
    seen: set[str] = set()
    results: list[dict] = []

    # Try the primary translated keyword on Chosic's search endpoint
    keywords_to_try = [w for w in eng_q.split() if len(w) >= 3][:2] or ["ambient"]
    for kw in keywords_to_try:
        if len(results) >= limit:
            break
        kw_url = "https://www.chosic.com/free-music/all/?keyword=" + urllib.parse.quote(kw)
        try:
            req = urllib.request.Request(kw_url, headers=BROWSER_HEADERS)
            with urllib.request.urlopen(req, timeout=10) as resp:
                kw_html = resp.read().decode("utf-8", "ignore")
            results.extend(_extract_chosic_tracks(kw_html, seen, limit - len(results), eng_q, q))
        except Exception:
            pass

    return results[:limit]


def search_ende(query: str, limit: int = 16) -> list[dict]:
    """Fetch matching sound effects and cinematic tracks from Ende.app without dumping unrelated cartoon SFX."""
    _require_scraping()
    q = AR_DIACRITICS_RE.sub("", query.strip().lower())
    eng_q = _translate_query(q)
    routes: list[str] = []
    for key, mapped_routes in ENDE_ROUTE_MAP.items():
        if key in q or key in eng_q.lower():
            for r in mapped_routes:
                if r not in routes:
                    routes.append(r)

    # Default to calm/ambient/cinematic routes rather than cartoon soundeffects when no specific route matched
    if not routes:
        routes = ["genres/ambient", "genres/cinematic"]

    eng_terms = [w.lower() for w in eng_q.split() if len(w) > 2 and w.lower() not in ("sound", "effects")]
    all_parsed: list[dict] = []
    seen_ids: set[str] = set()

    for route in routes[:2]:
        url = f"https://ende.app/ar/{route}"
        try:
            req = urllib.request.Request(url, headers=BROWSER_HEADERS)
            with urllib.request.urlopen(req, timeout=10) as resp:
                page_html = resp.read().decode("utf-8", "ignore")
        except Exception:
            continue

        blocks = page_html.split("musicPlayer(")[1:]
        for b in blocks:
            m = re.search(r"^\s*(\d+),\s*'(https://ende\.app/storage/mp3low/[^']+\.mp3)',\s*(\d+)", b)
            t = re.search(r'alt="([^"]+)"\s+class="ap-cover-img"', b)
            if not m or not t:
                continue
            track_id, mp3_url, duration_s = m.groups()
            if track_id in seen_ids:
                continue
            seen_ids.add(track_id)
            title = html_lib.unescape(t.group(1)).strip()
            tags = " ".join(re.findall(r'<span class="ap-subline-tag">([^<]+)</span>', b))
            item = {
                "id": f"ende_{track_id}",
                "title": f"{title} ({duration_s}s)" + (f" — {tags[:38]}" if tags else ""),
                "url": mp3_url,
                "mime": "audio/mpeg",
                "size_kb": round(int(duration_s) * 16, 1),
                "license": "Ende.app Free",
                "source": "Ende.app",
                "duration_seconds": int(duration_s),
                "_search_blob": f"{title} {tags}".lower(),
            }
            if _is_relevant_result(item, eng_q, query):
                all_parsed.append(item)

    if eng_terms:
        matched = [x for x in all_parsed if any(term in x["_search_blob"] for term in eng_terms)]
        # Only include route items if the route itself was specifically selected from ENDE_ROUTE_MAP
        chosen = matched if matched else all_parsed[: max(2, limit // 2)]
    else:
        chosen = all_parsed

    results = []
    for item in chosen[:limit]:
        item.pop("_search_blob", None)
        results.append(item)
    return results


def search_wikimedia(query: str, limit: int = 14) -> list[dict]:
    """Search Wikimedia Commons for Public Domain / CC0 audio files."""
    search_terms = _translate_query(query)
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"filetype:audio {search_terms}",
        "gsrnamespace": "6",
        "gsrlimit": str(min(max(limit, 6), 25)),
        "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata",
        "format": "json",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": WIKI_USER_AGENT})
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    pages = data.get("query", {}).get("pages", {})
    results = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = info.get("mime", "")
        if not any(fmt in mime for fmt in ("audio/", "ogg", "wav", "mpeg", "flac")):
            continue
        size = info.get("size", 0)
        if size > 25 * 1024 * 1024 or size < 2000:
            continue
        meta = info.get("extmetadata", {})
        license_short = meta.get("LicenseShortName", {}).get("value", "CC0 / Public Domain")
        raw_title = page.get("title", "").replace("File:", "")
        clean_title = re.sub(r"\.(ogg|oga|wav|mp3|flac)$", "", raw_title, flags=re.IGNORECASE).replace("_", " ")
        candidate = {
            "id": f"wiki_{page.get('pageid', uuid.uuid4().hex[:8])}",
            "title": clean_title[:75],
            "url": info.get("url", ""),
            "mime": mime,
            "size_kb": round(size / 1024, 1),
            "license": license_short or "CC0 / Public Domain",
            "source": "Wikimedia Commons",
            "page_url": info.get("descriptionurl", ""),
        }
        if _is_relevant_result(candidate, search_terms, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


def _freesound_license(url: str, username: str) -> str:
    u = (url or "").lower()
    if "publicdomain/zero" in u:
        return "CC0 1.0 (ملكية عامة)"
    found = re.search(r"/(\d\.\d)/?", u)
    version = f" {found.group(1)}" if found else ""
    if "/by-nc" in u:
        return f"CC BY-NC{version} — غير تجاري، يشترط ذكر {username}"
    if "/by/" in u:
        return f"CC BY{version} — يشترط ذكر {username}"
    if "sampling+" in u:
        return f"Sampling+ — يشترط ذكر {username}"
    return f"Creative Commons — راجع صفحة الصوت ({username})"


def search_freesound_api(query: str, limit: int = 16) -> list[dict]:
    """Freesound's official API (free key from https://freesound.org/apiv2/apply). Gives the real license of each sound."""
    eng_q = _translate_query(query)
    params = {
        "query": " ".join(eng_q.split()[:3]),
        "fields": "id,name,previews,license,username,duration",
        "page_size": str(min(max(limit, 6), 30)),
    }
    req = urllib.request.Request(
        "https://freesound.org/apiv2/search/text/?" + urllib.parse.urlencode(params),
        headers={"Authorization": f"Token {os.environ['FREESOUND_API_KEY']}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    results = []
    for item in data.get("results", []):
        previews = item.get("previews") or {}
        preview = previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3")
        if not preview:
            continue
        dur_s = round(float(item.get("duration") or 0))
        username = item.get("username") or "?"
        candidate = {
            "id": f"freesound_{item.get('id')}",
            "title": f"{(item.get('name') or 'Freesound')[:70]} — {username}" + (f" ({dur_s}s)" if dur_s else ""),
            "url": preview,
            "mime": "audio/mpeg",
            "size_kb": round(dur_s * 16.0, 1) if dur_s else 0,
            "license": _freesound_license(item.get("license", ""), username),
            "source": "Freesound.org",
            "page_url": f"https://freesound.org/s/{item.get('id')}/",
            "duration_seconds": dur_s or None,
        }
        if _is_relevant_result(candidate, eng_q, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


def search_freesound(query: str, limit: int = 16) -> list[dict]:
    """Search Freesound.org: the official API when a key is set, otherwise (only if allowed) its web pages."""
    if os.getenv("FREESOUND_API_KEY"):
        return search_freesound_api(query, limit)
    _require_scraping()
    from curl_cffi import requests as cffi_requests

    eng_q = _translate_query(query)
    primary_kw = " ".join(eng_q.split()[:3])
    search_url = "https://freesound.org/search/?q=" + urllib.parse.quote(primary_kw)
    resp = cffi_requests.get(search_url, impersonate="chrome120", timeout=15)
    page_html = resp.text

    results = []
    seen = set()
    for match in re.finditer(
        r'data-mp3="(https://cdn\.freesound\.org/previews/\d+/(\d+)_\d+-[a-z]+\.mp3)"[\s\S]{0,600}?data-title="([^"]+)"\s+data-duration="([^"]+)"',
        page_html,
    ):
        mp3_lq, sound_id, raw_title, raw_dur = match.groups()
        if sound_id in seen:
            continue
        seen.add(sound_id)
        hq_mp3 = mp3_lq.replace("-lq.mp3", "-hq.mp3")
        title = html_lib.unescape(raw_title).strip()
        try:
            dur_s = max(1, round(float(raw_dur)))
        except Exception:
            dur_s = 0
        candidate = {
            "id": f"freesound_{sound_id}",
            "title": f"{title}" + (f" ({dur_s}s)" if dur_s else ""),
            "url": hq_mp3,
            "mime": "audio/mpeg",
            "size_kb": round(dur_s * 20.0, 1) if dur_s else 0,
            # Freesound licenses differ per sound (CC0, CC-BY, CC-BY-NC); the page states which one.
            "license": "Creative Commons — تختلف لكل ملف، راجع صفحة الصوت",
            "source": "Freesound.org",
            "page_url": f"https://freesound.org/s/{sound_id}/",
            "duration_seconds": dur_s or None,
        }
        if _is_relevant_result(candidate, eng_q, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


def search_mixkit(query: str, limit: int = 16) -> list[dict]:
    """Search Mixkit Free Sound Effects (https://mixkit.co/free-sound-effects/)."""
    _require_scraping()
    from curl_cffi import requests as cffi_requests

    eng_q = _translate_query(query)
    kw = eng_q.split()[0].strip().lower() if eng_q.split() else "nature"
    if kw in ("storytelling", "documentary"):
        kw = "ambient"

    urls_to_try = [
        f"https://mixkit.co/free-sound-effects/{urllib.parse.quote(kw)}/",
        f"https://mixkit.co/free-sound-effects/discover/{urllib.parse.quote(kw)}/",
    ]
    page_html = ""
    for u in urls_to_try:
        try:
            resp = cffi_requests.get(u, impersonate="chrome120", timeout=12)
            if resp.status_code == 200 and "assets.mixkit.co/active_storage/sfx/" in resp.text:
                page_html = resp.text
                break
        except Exception:
            continue

    if not page_html:
        return []

    results = []
    seen = set()
    for match in re.finditer(
        r'data-audio-player-preview-url-value="(https://assets\.mixkit\.co/active_storage/sfx/\d+/\d+-preview\.mp3)"\s+data-audio-player-item-id-value="(\d+)"',
        page_html,
    ):
        mp3_url, item_id = match.groups()
        if item_id in seen:
            continue
        seen.add(item_id)
        snippet = page_html[match.end() : match.end() + 1400]
        t_match = re.search(r'<h2 class="item-grid-card__title">\s*([^<\n]+)\s*</h2>', snippet)
        title = html_lib.unescape(t_match.group(1)).strip() if t_match else f"Mixkit Sound Effect #{item_id}"
        candidate = {
            "id": f"mixkit_{item_id}",
            "title": title,
            "url": mp3_url,
            "mime": "audio/mpeg",
            "size_kb": 0,
            "license": "Mixkit Free License",
            "source": "Mixkit.co",
        }
        if _is_relevant_result(candidate, eng_q, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


def search_zapsplat(query: str, limit: int = 16) -> list[dict]:
    """Search ZapSplat Free Sound Effects (https://www.zapsplat.com/sound-effect-categories/)."""
    _require_scraping()
    from curl_cffi import requests as cffi_requests

    eng_q = _translate_query(query)
    primary_kw = " ".join(eng_q.split()[:2])
    url = f"https://www.zapsplat.com/?s={urllib.parse.quote(primary_kw)}&post_type=music&zp_post_types=0"
    resp = cffi_requests.get(url, impersonate="chrome120", timeout=15)
    page_html = resp.text

    results = []
    seen = set()
    for match in re.finditer(
        r'data-id="(\d+)"\s+data-mp3="(https://www\.zapsplat\.com/wp-content/uploads/[^"]+\.mp3)"\s+data-premium="[^"]*"\s+data-duration="(\d+)"',
        page_html,
    ):
        track_id, mp3_url, dur_str = match.groups()
        if track_id in seen:
            continue
        seen.add(track_id)
        dur_s = int(dur_str) if dur_str.isdigit() else 0
        fname = mp3_url.rsplit("/", 1)[-1].replace(".mp3", "")
        clean_name = re.sub(r"^(?:zapsplat_pack_|zapsplat_)", "", fname).replace("_preview", "").replace("_", " ").strip().title()
        candidate = {
            "id": f"zapsplat_{track_id}",
            "title": f"{clean_name}" + (f" ({dur_s}s)" if dur_s else ""),
            "url": mp3_url,
            "mime": "audio/mpeg",
            "size_kb": round(dur_s * 16.0, 1) if dur_s else 0,
            "license": "ZapSplat Free",
            "source": "ZapSplat.com",
            "duration_seconds": dur_s or None,
        }
        if _is_relevant_result(candidate, eng_q, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


OPENVERSE_USER_AGENT = "ArabicAIVoiceStudio/1.0 (local MVP; Openverse connector)"
OPENVERSE_LICENSES = {
    "cc0": "CC0", "pdm": "Public Domain", "by": "CC BY", "by-sa": "CC BY-SA",
}


def search_openverse(query: str, limit: int = 16) -> list[dict]:
    """Search Openverse (https://api.openverse.org/) - official API, no key needed for light use."""
    eng_q = _translate_query(query)
    primary_kw = " ".join(eng_q.split()[:3])
    params = {
        "q": primary_kw,
        "license_type": "commercial,modification",
        "page_size": str(min(max(limit, 6), 20)),
        "mature": "false",
    }
    url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": OPENVERSE_USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise RuntimeError("تجاوزت حد الطلبات المجاني في Openverse. حاول بعد قليل.") from exc
        raise RuntimeError(f"تعذر البحث في Openverse (HTTP {exc.code}).") from exc

    results = []
    for item in data.get("results", []):
        audio_url = (item.get("url") or "").strip()
        licence = (item.get("license") or "").lower()
        if not audio_url.startswith("https://") or licence not in OPENVERSE_LICENSES:
            continue
        version = (item.get("license_version") or "").strip()
        licence_label = OPENVERSE_LICENSES[licence] + (f" {version}" if version and licence.startswith("by") else "")
        creator = (item.get("creator") or "").strip()
        dur_ms = float(item.get("duration") or 0)
        dur_s = round(dur_ms / 1000.0) if dur_ms else 0
        title = (item.get("title") or "Untitled").strip()
        credit = f" — {creator}" if creator else ""
        suffix = f" ({licence_label})" if licence.startswith("by") else ""
        shown = f"{title[:60]}{credit[:24]}{suffix}"
        candidate = {
            "id": f"openverse_{item.get('id', uuid.uuid4().hex[:8])}",
            "title": shown + (f" [{dur_s}s]" if dur_s else ""),
            "url": audio_url,
            "mime": "audio/mpeg",
            "size_kb": round((item.get("filesize") or 0) / 1024.0, 1) if item.get("filesize") else 0,
            "license": licence_label,
            "source": f"Openverse • {item.get('source', '')}".strip(" •"),
            "page_url": (item.get("foreign_landing_url") or "").strip(),
            "duration_seconds": dur_s or None,
        }
        if _is_relevant_result(candidate, eng_q, query):
            results.append(candidate)
        if len(results) >= limit:
            break
    return results


# Sites without a public API are read by downloading their web pages while posing as a browser. That breaks
# whenever the site changes and may break its terms of use, so it is off unless ALLOW_SCRAPING=1 in .env.
SCRAPED_PROVIDERS = ("pixabay", "mixkit", "zapsplat", "chosic", "ende")
ALL_PROVIDERS = ("openverse", "wikimedia", "bbc", "freesound") + SCRAPED_PROVIDERS


def provider_status() -> dict[str, bool]:
    """Which search providers are usable on this server right now."""
    allowed = scraping_allowed()
    status = {p: True for p in ("openverse", "wikimedia", "bbc")}
    status["freesound"] = bool(os.getenv("FREESOUND_API_KEY")) or allowed
    status.update({p: allowed for p in SCRAPED_PROVIDERS})
    return status


def search_free_audio(query: str, provider: str = "all", limit: int = 32) -> dict:
    """Search across Openverse, Pixabay, Freesound, BBC, Mixkit, ZapSplat, Ende.app, Chosic.com, and Wikimedia Commons CC0 in parallel."""
    from concurrent.futures import ThreadPoolExecutor

    clean_query = query.strip()
    cache_key = (clean_query.lower(), provider, limit, scraping_allowed(), bool(os.getenv("FREESOUND_API_KEY")))
    now = time.monotonic()
    with _SEARCH_CACHE_LOCK:
        if cache_key in _SEARCH_CACHE:
            ts, cached_res = _SEARCH_CACHE[cache_key]
            if now - ts < _SEARCH_TTL:
                return cached_res

    results: list[dict] = []
    errors: list[str] = []

    enabled = provider_status()
    if provider != "all" and not enabled.get(provider, False):
        raise RuntimeError(DISABLED_PROVIDER_MESSAGE)
    providers = [p for p in ALL_PROVIDERS if enabled[p]] if provider == "all" else [provider]
    per_source = 5 if provider == "all" else limit

    fn_map = {
        "openverse": search_openverse,
        "pixabay": search_pixabay,
        "freesound": search_freesound,
        "bbc": search_bbc,
        "mixkit": search_mixkit,
        "zapsplat": search_zapsplat,
        "ende": search_ende,
        "chosic": search_chosic,
        "wikimedia": search_wikimedia,
    }

    with ThreadPoolExecutor(max_workers=len(providers)) as pool:
        future_map = {
            p: pool.submit(fn_map[p], clean_query, per_source)
            for p in providers
            if p in fn_map
        }
        for p in providers:
            fut = future_map.get(p)
            if not fut:
                continue
            try:
                results.extend(fut.result(timeout=16))
            except Exception as exc:
                errors.append(f"{p}: {exc}")

    # Rank results whose titles contain any of the translated English keywords at the very top
    eng_q = _translate_query(clean_query)
    eng_tokens = [w.lower() for w in eng_q.split() if len(w) >= 3]
    if eng_tokens:
        results.sort(
            key=lambda item: sum(1 for tok in eng_tokens if tok in (item.get("title") or "").lower()),
            reverse=True,
        )

    if not results and errors:
        raise RuntimeError("تعذر الجلب من المصادر الخارجية: " + " | ".join(errors))

    response_data = {
        "query": clean_query,
        "provider": provider,
        "translated_query": eng_q,
        "results": results[:limit],
        "directories": EXTERNAL_FREE_LIBRARIES,
        "providers": provider_status(),
    }

    with _SEARCH_CACHE_LOCK:
        _SEARCH_CACHE[cache_key] = (now, response_data)

    return response_data


def _resolve_import_url(url: str) -> str:
    """Resolve page URLs from Pixabay, Freesound, Mixkit, ZapSplat, BBC Sound Effects, Ende.app, or Chosic into direct audio URLs."""
    from curl_cffi import requests as cffi_requests

    u = url.strip()
    m_pix_local = re.search(r"/api/library/pixabay/([a-z0-9-]+-\d+)/stream", u)
    if m_pix_local:
        return resolve_pixabay_mp3(m_pix_local.group(1))
    m_pix = re.search(r"pixabay\.com/sound-effects/([a-z0-9-]+-\d+)", u)
    if m_pix:
        return resolve_pixabay_mp3(m_pix.group(1))
    m_local = re.search(r"/api/library/chosic/(\d+)/stream", u)
    if m_local:
        return resolve_chosic_mp3(m_local.group(1))
    m_chosic = re.search(r"chosic\.com/(?:ar/)?download-audio(?:-ar)?/(\d+)", u)
    if m_chosic:
        return resolve_chosic_mp3(m_chosic.group(1))
    if "bbcrewind.co.uk" in u and not u.endswith(".mp3"):
        m_bbc = re.search(r"([A-Za-z0-9_]{6,16})", urllib.parse.urlparse(u).query or u.split("/")[-1])
        if m_bbc:
            sfx_id = m_bbc.group(1).replace("q=", "")
            return f"https://sound-effects-media.bbcrewind.co.uk/mp3/{sfx_id}.mp3"
    if scraping_allowed() and "freesound.org/" in u and not u.endswith((".mp3", ".ogg", ".wav")):
        validate_safe_url(u)
        resp = cffi_requests.get(u, impersonate="chrome120", timeout=15)
        m_fs = re.search(r"https://cdn\.freesound\.org/previews/\d+/\d+_\d+-[a-z]+\.mp3", resp.text)
        if m_fs:
            return m_fs.group(0).replace("-lq.mp3", "-hq.mp3")
    if scraping_allowed() and "mixkit.co/" in u and not u.endswith((".mp3", ".wav")):
        validate_safe_url(u)
        resp = cffi_requests.get(u, impersonate="chrome120", timeout=15)
        m_mk = re.search(r"https://assets\.mixkit\.co/active_storage/sfx/\d+/\d+-preview\.mp3", resp.text)
        if m_mk:
            return m_mk.group(0)
    if scraping_allowed() and "zapsplat.com/" in u and not u.endswith((".mp3", ".wav")):
        validate_safe_url(u)
        resp = cffi_requests.get(u, impersonate="chrome120", timeout=15)
        m_zs = re.search(r"https://www\.zapsplat\.com/wp-content/uploads/[^\x22\x27\s<>]+\.mp3", resp.text)
        if m_zs:
            return m_zs.group(0)
    if scraping_allowed() and "ende.app/" in u and not u.endswith(".mp3"):
        validate_safe_url(u)
        req = urllib.request.Request(u, headers=BROWSER_HEADERS)
        with urllib.request.urlopen(req, timeout=12) as resp:
            page_html = resp.read().decode("utf-8", "ignore")
        m_ende = re.search(r"https://ende\.app/storage/mp3low/[^'\"]+\.mp3", page_html)
        if m_ende:
            return m_ende.group(0)
    return u


UNKNOWN_LICENSE = "غير محددة — راجع رخصة المصدر قبل أي استخدام تجاري"


def import_remote_audio(
    url: str, label: str, kind: str, category: str = "مستوردة",
    license_info: str = "", source: str = "", source_url: str = "",
) -> dict:
    """Download a free remote audio file from Pixabay, Freesound, BBC, Mixkit, ZapSplat, Ende.app, Chosic, or Wikimedia, normalize to 24kHz WAV, and add to catalog."""
    from curl_cffi import requests as cffi_requests

    if kind not in ("music", "effect"):
        raise ValueError("نوع الملف يجب أن يكون music أو effect")

    # Resolve URL and enforce SSRF validation
    resolved_url = _resolve_import_url(url)
    validate_safe_url(resolved_url)

    custom_dir = ASSETS / "custom"
    custom_dir.mkdir(parents=True, exist_ok=True)
    asset_id = f"custom_{kind}_{uuid.uuid4().hex[:8]}"
    temp_download = custom_dir / f"{asset_id}_raw"
    final_wav = custom_dir / f"{asset_id}.wav"

    headers = {**BROWSER_HEADERS}
    if "chosic.com" in resolved_url:
        headers["Referer"] = "https://www.chosic.com/"
    elif "ende.app" in resolved_url:
        headers["Referer"] = "https://ende.app/"
    elif "zapsplat.com" in resolved_url:
        headers["Referer"] = "https://www.zapsplat.com/"
    elif "wikimedia.org" in resolved_url:
        headers["User-Agent"] = WIKI_USER_AGENT

    MAX_BYTES = 25 * 1024 * 1024
    total_bytes = 0

    try:
        try:
            if not scraping_allowed():
                raise RuntimeError("plain download")  # skip browser impersonation; use the standard client below
            # Stream response in 64KB chunks to prevent unbounded memory consumption
            c_resp = cffi_requests.get(resolved_url, headers=headers, impersonate="chrome120", timeout=30, stream=True)
            c_resp.raise_for_status()
            if hasattr(c_resp, "url") and str(c_resp.url) != resolved_url:
                validate_safe_url(str(c_resp.url))
            with open(temp_download, "wb") as f:
                for chunk in c_resp.iter_content(chunk_size=65536):
                    if chunk:
                        total_bytes += len(chunk)
                        if total_bytes > MAX_BYTES:
                            raise ValueError("تجاوز حجم الملف الحد الأقصى المسموح به (25 ميجابايت)")
                        f.write(chunk)
        except Exception as curl_err:
            if "تجاوز حجم الملف" in str(curl_err):
                raise
            # Fallback to streaming via urllib
            validate_safe_url(resolved_url)
            req = urllib.request.Request(resolved_url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                final_url = resp.geturl()
                if final_url != resolved_url:
                    validate_safe_url(final_url)
                with open(temp_download, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > MAX_BYTES:
                            raise ValueError("تجاوز حجم الملف الحد الأقصى المسموح به (25 ميجابايت)")
                        f.write(chunk)

        if total_bytes < 500:
            raise ValueError("الملف الصوتي فارغ أو تالف")

        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(temp_download),
                "-t", "60",
                "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
                str(final_wav),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception as exc:
        final_wav.unlink(missing_ok=True)
        raise RuntimeError(f"فشل تنزيل أو تحويل المؤثر الصوتي: {exc}") from exc
    finally:
        temp_download.unlink(missing_ok=True)

    return register_custom_asset(
        asset_id=asset_id,
        label=label.strip()[:70] or "مؤثر مستورد",
        kind=kind,
        category=category,
        rel_file=f"custom/{asset_id}.wav",
        license_info=license_info.strip() or UNKNOWN_LICENSE,
        origin="imported",
        source=source.strip(),
        source_url=(source_url or url).strip(),
    )


MAX_UPLOAD_BYTES = 30 * 1024 * 1024


def import_uploaded_audio(filename: str, data_b64: str, label: str, kind: str, category: str = "ملفات مرفوعة") -> dict:
    """Import an audio file sent as base64 inside JSON (kept for older clients; prefer the multipart upload)."""
    if "," in data_b64 and data_b64.strip().startswith("data:"):
        data_b64 = data_b64.split(",", 1)[1]
    return import_uploaded_bytes(filename, base64.b64decode(data_b64), label, kind, category)


def import_uploaded_bytes(filename: str, raw_bytes: bytes, label: str, kind: str, category: str = "ملفات مرفوعة") -> dict:
    """Import an audio file (MP3/WAV/OGG/M4A) uploaded from the user's computer."""
    if kind not in ("music", "effect"):
        raise ValueError("نوع الملف يجب أن يكون music أو effect")
    if len(raw_bytes) < 500 or len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("حجم الملف غير صالح (الحد الأقصى 30 ميجابايت)")

    custom_dir = ASSETS / "custom"
    custom_dir.mkdir(parents=True, exist_ok=True)
    asset_id = f"upload_{kind}_{uuid.uuid4().hex[:8]}"
    temp_upload = custom_dir / f"{asset_id}_upload"
    final_wav = custom_dir / f"{asset_id}.wav"

    try:
        temp_upload.write_bytes(raw_bytes)
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(temp_upload),
                "-t", "90",
                "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
                str(final_wav),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception as exc:
        final_wav.unlink(missing_ok=True)
        raise RuntimeError(f"تعذر تحويل الملف الصوتي المرفوع: {exc}") from exc
    finally:
        temp_upload.unlink(missing_ok=True)

    clean_label = label.strip() or re.sub(r"\.[a-zA-Z0-9]+$", "", filename).replace("_", " ").replace("-", " ").strip()
    return register_custom_asset(
        asset_id=asset_id,
        label=clean_label[:70] or "ملف صوتي مرفوع",
        kind=kind,
        category=category,
        rel_file=f"custom/{asset_id}.wav",
        license_info="ملف رفعه المستخدم — التحقق من رخصته مسؤوليته",
        origin="uploaded",
        source=filename,
    )
