@echo off
cd /d "%~dp0"
title FPL AI Manager V1.7
if not exist ".venv\Scripts\python.exe" (
    echo Jalankan INSTALL_DAN_JALANKAN.bat terlebih dahulu.
    pause
    exit /b 1
)
echo Buka http://localhost:8501 pada browser.
echo Jangan tutup jendela ini saat memakai aplikasi.
echo Tekan Ctrl+C untuk berhenti.
start "" "http://localhost:8501"
".venv\Scripts\python.exe" -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
if errorlevel 1 pause
