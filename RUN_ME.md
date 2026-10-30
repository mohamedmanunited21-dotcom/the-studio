# Arabic AI Voice Studio — تشغيل الموقع على جهازك

## المتطلبات
- Python 3.11 أو أحدث
- Node.js 22 أو أحدث
- ffmpeg (مطلوب) و eSpeak NG (اختياري، أصوات احتياطية)

## التشغيل (ويندوز)

### 1) الخادم الخلفي
```bash
cd backend
pip install -r requirements.txt
pip install edge-tts curl_cffi
set ENABLE_EDGE_TTS=1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2) الواجهة (نافذة ثانية)
```bash
cd frontend
npm install
npm run dev -- --port 3000
```

### 3) افتح المتصفح
http://localhost:3000   (استخدم `localhost` وليس `127.0.0.1`)

أو شغّل الملف `start_studio.bat` بعد تثبيت المتطلبات.

## الأصوات
- أصوات Edge (32 صوتًا عربيًا) تعمل بلا مفتاح وتحتاج اتصالًا بالإنترنت.
- أصوات Google HD اختيارية: أنشئ `backend/.env` وضع فيه `GOOGLE_TTS_API_KEY=مفتاحك`
  (لا تشارك هذا الملف مع أحد).

## ملاحظات
- هذا الأرشيف لا يحتوي ملف `.env` ولا أي مفاتيح.
- للنشر العام المؤقت استخدم `start_public.bat` (يحتاج أداة cloudflared في `scripts/bin`).
