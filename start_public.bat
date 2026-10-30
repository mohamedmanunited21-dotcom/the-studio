@echo off
chcp 65001 >nul
echo ===================================================
echo   نشر نسخة تجريبية عامة من الاستوديو (رابط مؤقت)
echo ===================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_public.ps1" %*
echo.
echo لإيقاف الرابط شغّل stop_public.bat
pause
