@echo off
title KriZenLabs AutoClip by Dr. Vivek
cd /d "%~dp0"
echo ============================================
echo  KriZenLabs AutoClip by Dr. Vivek
echo ============================================
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python nahi mila.
  echo https://www.python.org/downloads/ se Python install karo,
  echo install karte waqt "Add python.exe to PATH" tick karo.
  echo Detail INSTALL-HINDI.md mein hai.
  pause
  exit /b 1
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [ERROR] FFmpeg nahi mila.
  echo Command Prompt mein chalao: winget install Gyan.FFmpeg
  echo Detail INSTALL-HINDI.md mein hai.
  pause
  exit /b 1
)
python -c "import yt_dlp, faster_whisper, PIL" >nul 2>nul
if errorlevel 1 (
  echo Pehli baar setup: packages install ho rahe hain, thoda wait karo...
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [ERROR] Packages install nahi hue. Internet check karke dobara chalao.
    pause
    exit /b 1
  )
)
echo.
echo Tool chal raha hai. Browser mein kholo: http://localhost:8765
echo Band karne ke liye is window mein Ctrl+C dabao.
echo.
start http://localhost:8765
python webui.py
pause
