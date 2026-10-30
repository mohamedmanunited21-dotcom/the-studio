@echo off
chcp 65001 >nul
echo ===================================================
echo   Arabic AI Voice Studio — تشغيل الاستوديو الصوتي
echo ===================================================

set "PATH=%PATH%;C:\Program Files\eSpeak NG"
set "ENABLE_EDGE_TTS=1"
set "OUTPUT_DIR=%~dp0backend\outputs"

echo [1/2] جاري تشغيل الخادم الخلفي (Backend Port 8000)...
start "Arabic Voice Studio - Backend" /D "%~dp0backend" cmd /k "uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

echo [2/2] جاري تشغيل واجهة المستخدم (Frontend Port 3000)...
start "Arabic Voice Studio - Frontend" /D "%~dp0frontend" cmd /k "npm run dev -- --port 3000"

timeout /t 4 /nobreak >nul
start "" "http://localhost:3000"
echo تم تشغيل الاستوديو بنجاح على الرابط: http://localhost:3000
