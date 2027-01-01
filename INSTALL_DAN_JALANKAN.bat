@echo off
cd /d "%~dp0"
title FPL AI Manager - Instalasi
echo.
echo FPL AI Manager V1.7 - Instalasi gratis
echo Membutuhkan Python 3.13 dan koneksi internet.
echo.
if not exist ".venv\Scripts\python.exe" (
    py -3.13 -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo.
echo Instalasi selesai. Membuka aplikasi...
call JALANKAN.bat
exit /b %errorlevel%
:failed
echo.
echo Instalasi gagal. Kirim screenshot jendela ini untuk bantuan.
pause
exit /b 1
