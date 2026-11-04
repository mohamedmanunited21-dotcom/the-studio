"""Arabic AI Voice Studio API. Set STUDIO_PASSWORD before exposing it publicly (see the login page below)."""
from pathlib import Path
import os
import shutil
import time
import uuid
import wave
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import base64
import hashlib
import hmac
import html as html_lib
import secrets
import urllib.parse

from .audio import ASSET_CATALOG, ASSETS, BUILTIN_LICENSE, concat_audio, get_catalog, make_silence, render, run
from .jobs import JobCancelled, JobStore
from .library import MAX_UPLOAD_BYTES, import_remote_audio, provider_status, import_uploaded_audio, import_uploaded_bytes, resolve_chosic_mp3, resolve_pixabay_mp3, search_free_audio
from .nlp import analyze_script, apply_glossary, diacritize, is_silence, max_passages, normalize_numbers, split_passages, split_with_cues, suggest_style
from .schemas import AnalyzeRequest, GenerateRequest, max_text_chars, ImportAssetRequest, TextPayload, UploadAssetRequest
from .tts import available_voices

app = FastAPI(title="Arabic AI Voice Studio API", version="0.1.0")
# Password protection for a hosted copy that only its owner uses: set STUDIO_PASSWORD.
# Visitors get the studio's own login page (not the browser's sign-in box, which some browsers and extensions
# dismiss); a correct password sets a signed cookie for 30 days. Scripts and tests may also send the password
# with HTTP Basic auth (any user name).
# Stripped: hosting dashboards often store a pasted value with a trailing newline or spaces.
STUDIO_PASSWORD = os.getenv("STUDIO_PASSWORD", "").strip()
# Alternative to STUDIO_PASSWORD: only the SHA-256 of the password, so it can live in render.yaml without the
# password itself. Either one turns protection on; a password matching either one is accepted.
STUDIO_PASSWORD_SHA256 = os.getenv("STUDIO_PASSWORD_SHA256", "").strip().lower()
PROTECTED = bool(STUDIO_PASSWORD or STUDIO_PASSWORD_SHA256)
# Arabic-Indic digits typed on an Arabic keyboard count as the same digits.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
OPEN_PATHS = {"/api/health", "/login"}  # the platform checks health without credentials
SESSION_COOKIE = "studio_session"
SESSION_DAYS = 30
_LOGIN_ATTEMPTS: dict[str, deque] = defaultdict(deque)
LOGIN_LIMIT = (10, 600)  # attempts per visitor per 10 minutes


def _same(a: str, b: str) -> bool:
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def _password_ok(supplied: str) -> bool:
    supplied = supplied.strip().translate(_DIGITS)
    if STUDIO_PASSWORD and _same(supplied, STUDIO_PASSWORD.translate(_DIGITS)):
        return True
    return bool(STUDIO_PASSWORD_SHA256) and _same(hashlib.sha256(supplied.encode("utf-8")).hexdigest(), STUDIO_PASSWORD_SHA256)


def _session_token() -> str:
    """Derived from the password settings, so changing them signs every device out."""
    key = f"{STUDIO_PASSWORD}|{STUDIO_PASSWORD_SHA256}".encode("utf-8")
    return hmac.new(key, b"studio-session-v1", hashlib.sha256).hexdigest()


def _password_matches(encoded: str) -> bool:
    """Browsers send Basic credentials as UTF-8 (current Chrome/Edge/Firefox) or Latin-1 (older ones)."""
    try:
        raw = base64.b64decode(encoded.strip())
    except Exception:
        return False
    for charset in ("utf-8", "latin-1"):
        try:
            supplied = raw.decode(charset).split(":", 1)[1]
        except (UnicodeDecodeError, IndexError):
            continue
        if _password_ok(supplied):
            return True
    return False


def _authorized(request: Request) -> bool:
    cookie = request.cookies.get(SESSION_COOKIE, "")
    if cookie and _same(cookie, _session_token()):
        return True
    header = request.headers.get("authorization", "")
    return header.startswith("Basic ") and _password_matches(header[6:])


@app.middleware("http")
async def require_password(request: Request, call_next):
    if not PROTECTED or request.url.path in OPEN_PATHS or _authorized(request):
        return await call_next(request)
    if request.method == "GET" and "text/html" in request.headers.get("accept", ""):
        target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(f"/login?next={urllib.parse.quote(target, safe='')}", status_code=303)
    # No WWW-Authenticate header on purpose: it would make the browser show its own sign-in box.
    return JSONResponse({"detail": "انتهت الجلسة. افتح الصفحة الرئيسية وسجّل الدخول من جديد."}, status_code=401)


_LOGIN_PAGE = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>تسجيل الدخول | استوديو الصوت العربي</title>
<style>
  :root { color-scheme: light dark; }
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 16px;
         font-family: "Segoe UI", Tahoma, system-ui, sans-serif; background: #f4efe6; color: #1f2a2a; }
  form { width: 100%; max-width: 360px; background: #fffdf8; border: 1px solid #e6dccb; border-radius: 16px;
         padding: 28px 24px; box-shadow: 0 8px 30px rgba(31, 42, 42, .08); }
  h1 { font-size: 21px; margin: 0 0 6px; }
  p { margin: 0 0 20px; color: #5d6b6b; font-size: 14px; }
  label { display: block; font-size: 14px; margin-bottom: 6px; }
  input { width: 100%; font-size: 17px; padding: 12px 14px; border: 1px solid #cbbfa8; border-radius: 10px;
          background: #fff; color: inherit; }
  input:focus { outline: 2px solid #136f63; border-color: #136f63; }
  button { width: 100%; margin-top: 16px; font-size: 17px; padding: 12px; border: 0; border-radius: 10px;
           background: #136f63; color: #fff; cursor: pointer; }
  .error { background: #fbe9e7; color: #9b2c1f; border-radius: 8px; padding: 10px 12px; font-size: 14px; margin-bottom: 14px; }
  @media (prefers-color-scheme: dark) {
    body { background: #151c1c; color: #eef3f2; }
    form { background: #1d2626; border-color: #2e3a3a; box-shadow: none; }
    p { color: #a8b5b4; }
    input { background: #121818; border-color: #3a4848; }
    .error { background: #3b1e1a; color: #f4b4a9; }
  }
</style></head>
<body><form method="post" action="/login">
  <h1>استوديو الصوت العربي</h1>
  <p>اكتب كلمة المرور للدخول. سيتذكرك هذا الجهاز لمدة 30 يومًا.</p>
  __ERROR__
  <label for="password">كلمة المرور</label>
  <input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
  <input type="hidden" name="next" value="__NEXT__">
  <button type="submit">دخول</button>
</form></body></html>"""


def _safe_next(target: str) -> str:
    # Only paths on this site: never redirect to another domain after login.
    return target if target.startswith("/") and not target.startswith("//") else "/"


def _login_page(next_path: str, error: str = "", status: int = 200) -> HTMLResponse:
    html = _LOGIN_PAGE.replace("__NEXT__", html_lib.escape(_safe_next(next_path), quote=True))
    html = html.replace("__ERROR__", f'<div class="error" role="alert">{html_lib.escape(error)}</div>' if error else "")
    return HTMLResponse(html, status_code=status, headers={"Cache-Control": "no-store"})


@app.get("/login")
def login_form(next: str = "/"):
    if not PROTECTED:
        return RedirectResponse("/", status_code=303)
    return _login_page(next)


@app.post("/login")
def login_submit(request: Request, password: str = Form(default=""), next: str = Form(default="/")):
    if not PROTECTED:
        return RedirectResponse("/", status_code=303)
    attempts = _LOGIN_ATTEMPTS[_visitor(request)]
    now = time.monotonic()
    while attempts and now - attempts[0] > LOGIN_LIMIT[1]:
        attempts.popleft()
    if len(attempts) >= LOGIN_LIMIT[0]:
        return _login_page(next, "محاولات كثيرة. انتظر عشر دقائق ثم حاول مرة أخرى.", 429)
    if not _password_ok(password):
        attempts.append(now)
        return _login_page(next, "كلمة المرور غير صحيحة. حاول مرة أخرى.")  # 200: a form error, not a broken page
    attempts.clear()
    response = RedirectResponse(_safe_next(next), status_code=303)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(SESSION_COOKIE, _session_token(), max_age=SESSION_DAYS * 86400,
                        httponly=True, secure=secure, samesite="lax", path="/")
    return response


app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")], allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
DATA = Path(os.getenv("OUTPUT_DIR", "/tmp/voice-studio-outputs"))
DATA.mkdir(parents=True, exist_ok=True)
EXECUTOR = ThreadPoolExecutor(max_workers=2)
JOBS = JobStore(DATA, ttl_seconds=int(float(os.getenv("JOB_TTL_HOURS", "24")) * 3600))


# Public sharing mode: set PUBLIC_MODE=1 when the app is reachable by strangers (tunnel / hosting).
# It removes everything that spends the owner's money or fetches arbitrary files for the visitor.
PUBLIC_MODE = os.getenv("PUBLIC_MODE") == "1"
# Per-visitor limits without the rest of public mode (for a hosted copy left open without a password).
RATE_LIMIT_ON = PUBLIC_MODE or os.getenv("RATE_LIMIT") == "1"
# Behind one hosting proxy (Render): the proxy appends the real client address as the LAST X-Forwarded-For
# entry; earlier entries come from the visitor and could be forged, so they are ignored.
BEHIND_PROXY = os.getenv("BEHIND_PROXY") == "1"
TRUSTED_PROXIES = {p.strip() for p in os.getenv("TRUSTED_PROXIES", "127.0.0.1,::1,localhost").split(",") if p.strip()}
RATE_LIMITS = {  # bucket -> (max requests, window seconds), per visitor
    "generate": (int(os.getenv("RATE_GENERATE_PER_HOUR", "12")), 3600),
    "text": (int(os.getenv("RATE_TEXT_PER_HOUR", "60")), 3600),
    "search": (int(os.getenv("RATE_SEARCH_PER_HOUR", "40")), 3600),
    "analyze": (int(os.getenv("RATE_ANALYZE_PER_HOUR", "1200")), 3600),  # called as the user types
}
_HITS: dict[tuple[str, str], deque] = defaultdict(deque)


def _visitor(request: Request) -> str:
    # Only trust proxy headers if the direct client IP is a known trusted proxy or loopback
    client_ip = request.client.host if request.client else "unknown"
    if BEHIND_PROXY:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded.strip():
            return forwarded.split(",")[-1].strip()
    if PUBLIC_MODE and (client_ip in TRUSTED_PROXIES or client_ip in ("127.0.0.1", "::1", "localhost")):
        for header in ("cf-connecting-ip", "x-forwarded-for"):
            value = request.headers.get(header)
            if value:
                return value.split(",")[0].strip()
    return client_ip


def _limit(request: Request, bucket: str) -> None:
    if not RATE_LIMIT_ON:
        return
    maximum, window = RATE_LIMITS[bucket]
    now = time.monotonic()
    hits = _HITS[(bucket, _visitor(request))]
    while hits and now - hits[0] > window:
        hits.popleft()
    if len(hits) >= maximum:
        raise HTTPException(429, "تجاوزتَ الحد المسموح للاستخدام في الساعة. جرّب بعد قليل.")
    hits.append(now)


def _public_blocked() -> None:
    if PUBLIC_MODE:
        raise HTTPException(403, "هذه الميزة معطّلة في النسخة التجريبية العامة.")


@app.get("/api/health")
def health():
    return {"status": "ok", "ffmpeg": shutil.which("ffmpeg") is not None, "espeak_ng": shutil.which("espeak-ng") is not None, "voices": len(available_voices())}


@app.get("/api/voices")
def voices():
    return {"voices": available_voices()}


@app.get("/api/assets")
def assets():
    catalog = get_catalog()
    return {
        "assets": [
            {
                "id": x["id"],
                "label": x["label"],
                "kind": x["kind"],
                "category": x.get("category", "عام"),
                "license": x.get("license", BUILTIN_LICENSE),
                "origin": x.get("origin", "procedural"),
                "source": x.get("source", ""),
                "source_url": x.get("source_url", ""),
            }
            for x in catalog
        ]
    }


@app.get("/api/assets/{asset_id}/preview")
def preview_asset(asset_id: str):
    catalog = get_catalog()
    asset = next((x for x in catalog if x["id"] == asset_id), None)
    if not asset or not (ASSETS / asset["file"]).is_file():
        raise HTTPException(404, "العنصر غير موجود")
    return FileResponse(ASSETS / asset["file"], media_type="audio/wav")


@app.get("/api/library/search")
def search_library(request: Request, q: str = "مؤثرات", provider: str = "all"):
    _limit(request, "search")
    try:
        return search_free_audio(q, provider=provider)
    except Exception as exc:
        raise HTTPException(502, str(exc)[:300])


@app.get("/api/config")
def get_config():
    return {
        "public_mode": PUBLIC_MODE,
        "exact_pauses_supported": True,
        "max_segments": max_passages(),
        "max_text_chars": max_text_chars(),
        "providers": provider_status(),
    }


@app.get("/api/library/chosic/{track_id}/stream")
def stream_chosic(track_id: str, request: Request):
    _limit(request, "search")
    try:
        mp3_url = resolve_chosic_mp3(track_id)
        return RedirectResponse(mp3_url)
    except Exception as exc:
        raise HTTPException(404, str(exc)[:200])


@app.get("/api/library/pixabay/{slug}/stream")
def stream_pixabay(slug: str, request: Request):
    _limit(request, "search")
    try:
        mp3_url = resolve_pixabay_mp3(slug)
        return RedirectResponse(mp3_url)
    except Exception as exc:
        raise HTTPException(404, str(exc)[:200])


@app.post("/api/library/import")
def import_library_item(payload: ImportAssetRequest):
    _public_blocked()
    try:
        item = import_remote_audio(
            payload.url, payload.label, payload.kind, payload.category,
            license_info=payload.license, source=payload.source, source_url=payload.source_url,
        )
        return {"status": "imported", "asset": item}
    except Exception as exc:
        raise HTTPException(400, str(exc)[:300])


@app.post("/api/library/upload")
def upload_library_item(payload: UploadAssetRequest):
    _public_blocked()
    try:
        item = import_uploaded_audio(payload.filename, payload.data_b64, payload.label, payload.kind, payload.category)
        return {"status": "uploaded", "asset": item}
    except Exception as exc:
        raise HTTPException(400, str(exc)[:300])


@app.post("/api/library/upload-file")
async def upload_library_file(
    file: UploadFile = File(...),
    label: str = Form(default="", max_length=100),
    kind: str = Form(default="effect", pattern="^(music|effect)$"),
    category: str = Form(default="ملفات مرفوعة", max_length=60),
):
    """Multipart upload: the file travels as raw bytes, about a third smaller than base64 inside JSON."""
    _public_blocked()
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "حجم الملف أكبر من 30 ميجابايت")
    try:
        item = import_uploaded_bytes(file.filename or "audio", data, label, kind, category)
        return {"status": "uploaded", "asset": item}
    except Exception as exc:
        raise HTTPException(400, str(exc)[:300])


@app.post("/api/diacritize")
def diacritize_endpoint(payload: TextPayload, request: Request):
    _limit(request, "text")
    return diacritize(payload.text, payload.glossary)


@app.post("/api/analyze")
def analyze_endpoint(payload: AnalyzeRequest, request: Request):
    """Cue counts, spoken text and estimated length, computed with the same rules the renderer uses."""
    _limit(request, "analyze")
    return analyze_script(payload.text, payload.speed, payload.comma_pause_ms, payload.sentence_pause_ms, payload.paragraph_pause_ms)


@app.post("/api/style")
def style_endpoint(payload: TextPayload, request: Request):
    _limit(request, "text")
    return suggest_style(payload.text)


def _worker(job_id: str, payload: GenerateRequest):
    try:
        JOBS.update(job_id, "processing")
        JOBS.heartbeat(job_id)
        result = render(
            payload,
            DATA / job_id,
            on_progress=lambda done, total: JOBS.set_progress(job_id, done / max(1, total)),
            should_cancel=lambda: JOBS.is_cancelled(job_id),
        )
        JOBS.update(job_id, "completed", duration_seconds=result["duration_seconds"], segments=result["segments"])
    except JobCancelled:
        shutil.rmtree(DATA / job_id, ignore_errors=True)
    except Exception as exc:
        JOBS.update(job_id, "failed", error=str(exc)[:350])


@app.post("/api/generate", status_code=202)
def generate(payload: GenerateRequest, request: Request):
    _limit(request, "generate")
    if not available_voices():
        raise HTTPException(503, "لا يوجد محرك صوت مجهز. ثبّت eSpeak NG أو فعّل موصلًا آخر.")
    if payload.voice not in {v["id"] for v in available_voices()}:
        raise HTTPException(422, "الصوت المختار غير متاح")

    # Pre-validate passages count and emptiness before accepting/queuing the job
    passages = [
        unit
        for unit in split_with_cues(payload.text, lambda chunk: split_passages(apply_glossary(normalize_numbers(chunk), payload.glossary)))
        if not is_silence(unit[1])
    ]
    if not passages:
        raise HTTPException(422, "النص المطلوب توليده فارغ.")
    if len(passages) > max_passages():
        raise HTTPException(
            422,
            f"النص يحتوي على {len(passages)} مقطعًا، بينما الحد الأقصى لكل عملية هو {max_passages()} مقطعًا. يرجى تقسيم النص إلى نصوص أصغر.",
        )

    catalog = get_catalog()
    valid_music = {"none"} | {x["id"] for x in catalog if x["kind"] == "music"}
    valid_effects = {"none"} | {x["id"] for x in catalog if x["kind"] == "effect"}
    if payload.music_id not in valid_music or payload.effect_id not in valid_effects:
        raise HTTPException(422, "اختيار موسيقى أو مؤثر غير صالح")
    JOBS.purge_expired()
    jid = str(uuid.uuid4())
    if not JOBS.create_if_capacity(jid, limit=2):
        raise HTTPException(429, "هناك عمليتان قيد التنفيذ. حاول مجددًا بعد اكتمالهما.")
    EXECUTOR.submit(_worker, jid, payload)
    return {"job_id": jid, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: uuid.UUID):
    record = JOBS.get(str(job_id))
    if not record:
        raise HTTPException(404, "العملية غير موجودة")
    return {"job_id": str(job_id), **record}


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: uuid.UUID):
    if not JOBS.cancel(str(job_id)):
        raise HTTPException(409, "لا يمكن إلغاء هذه العملية: انتهت أو غير موجودة")
    return {"job_id": str(job_id), "status": "cancelled"}


@app.get("/api/jobs/{job_id}/preview")
def preview_job(job_id: uuid.UUID):
    job = JOBS.get(str(job_id))
    if not job or job["status"] != "completed":
        raise HTTPException(404, "التسجيل غير جاهز")
    path = DATA / str(job_id) / "final.mp3"
    if not path.is_file():
        raise HTTPException(404, "التسجيل غير موجود")
    return FileResponse(path, media_type="audio/mpeg", content_disposition_type="inline")


@app.get("/api/download/{job_id}/credits")
def download_credits(job_id: uuid.UUID):
    job = JOBS.get(str(job_id))
    path = DATA / str(job_id) / "credits.txt"
    if not job or job["status"] != "completed" or not path.is_file():
        raise HTTPException(404, "ملف الحقوق غير موجود")
    return FileResponse(path, media_type="text/plain; charset=utf-8", filename=f"credits-{str(job_id)[:8]}.txt")


@app.get("/api/download/{job_id}/{format}")
def download(job_id: uuid.UUID, format: str):
    if format not in ("wav", "mp3"):
        raise HTTPException(400, "الصيغة غير مدعومة")
    job = JOBS.get(str(job_id))
    if not job or job["status"] != "completed":
        raise HTTPException(404, "الملف غير جاهز")
    path = DATA / str(job_id) / f"final.{format}"
    if not path.is_file():
        raise HTTPException(404, "الملف غير موجود")
    return FileResponse(path, media_type="audio/wav" if format == "wav" else "audio/mpeg", filename=f"arabic-voice-{str(job_id)[:8]}.{format}")


class MergeRequest(BaseModel):
    job_ids: list[uuid.UUID] = Field(min_length=1, max_length=40)
    gap_ms: int = Field(default=2000, ge=0, le=10000)


@app.post("/api/merge")
def merge_jobs(payload: MergeRequest, request: Request):
    """Join finished recordings (for example the chapters of a book) into one file, in the order given."""
    _limit(request, "generate")
    sources: list[Path] = []
    durations: list[float] = []
    for job_id in payload.job_ids:
        job = JOBS.get(str(job_id))
        if not job or job["status"] != "completed":
            raise HTTPException(404, f"التسجيل {str(job_id)[:8]} غير جاهز")
        wav_path = DATA / str(job_id) / "final.wav"
        if not wav_path.is_file():
            raise HTTPException(404, f"ملف التسجيل {str(job_id)[:8]} غير موجود")
        sources.append(wav_path)
        durations.append(float(job.get("duration_seconds") or 0))

    out_id = str(uuid.uuid4())
    out_dir = DATA / out_id
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        pieces: list[Path] = []
        starts: list[float] = []
        elapsed = 0.0
        gap = out_dir / "gap.wav"
        if payload.gap_ms:
            make_silence(gap, payload.gap_ms)
        for index, src in enumerate(sources):
            starts.append(round(elapsed, 2))
            copy = out_dir / f"part{index:02}.wav"  # concat reads names relative to the output folder
            shutil.copyfile(src, copy)
            with wave.open(str(copy), "rb") as f:
                length = f.getnframes() / f.getframerate()
            elapsed += length
            pieces.append(copy)
            if payload.gap_ms and index < len(sources) - 1:
                pieces.append(gap)
                elapsed += payload.gap_ms / 1000
        final_wav = out_dir / "final.wav"
        concat_audio(pieces, final_wav)
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(final_wav), "-codec:a", "libmp3lame", "-b:a", "192k", str(out_dir / "final.mp3")])
        with wave.open(str(final_wav), "rb") as f:
            total = round(f.getnframes() / f.getframerate(), 2)
        credits = [
            f"الجزء {i + 1}\n" + (DATA / str(jid) / "credits.txt").read_text(encoding="utf-8")
            for i, jid in enumerate(payload.job_ids)
            if (DATA / str(jid) / "credits.txt").is_file()
        ]
        if credits:
            (out_dir / "credits.txt").write_text("\n".join(credits), encoding="utf-8")
        for leftover in out_dir.glob("part*.wav"):
            leftover.unlink()
        gap.unlink(missing_ok=True)
        (out_dir / "concat.txt").unlink(missing_ok=True)
    except Exception as exc:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise HTTPException(500, f"تعذّر دمج الفصول: {str(exc)[:200]}")
    JOBS.create_completed(out_id, total, len(sources))
    return {
        "job_id": out_id,
        "status": "completed",
        "duration_seconds": total,
        "chapters": [{"index": i, "start_seconds": s} for i, s in enumerate(starts)],
    }


# Single-service hosting: serve the exported interface (frontend/out) from the same address as the API.
# Registered last, so every /api route above takes precedence.
_FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", "")) if os.getenv("FRONTEND_DIST") else None
if _FRONTEND_DIST and (_FRONTEND_DIST / "index.html").is_file():
    app.mount("/", StaticFiles(directory=_FRONTEND_DIST, html=True), name="interface")
