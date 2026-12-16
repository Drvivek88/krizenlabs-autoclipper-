#!/bin/bash
# KriZenLabs AutoClip by Dr. Vivek — Mac/Linux starter
cd "$(dirname "$0")" || exit 1
echo "============================================"
echo " KriZenLabs AutoClip by Dr. Vivek"
echo "============================================"
PY="$(command -v python3 || command -v python)"
if [ -z "$PY" ]; then
  echo "[ERROR] Python nahi mila. https://www.python.org/downloads/ se install karo."
  echo "Detail INSTALL-HINDI.md mein hai."
  exit 1
fi
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[ERROR] FFmpeg nahi mila."
  echo "Mac: brew install ffmpeg   |   Ubuntu/Debian: sudo apt install ffmpeg"
  echo "Detail INSTALL-HINDI.md mein hai."
  exit 1
fi
if ! "$PY" -c "import yt_dlp, faster_whisper, PIL" >/dev/null 2>&1; then
  echo "Pehli baar setup: packages install ho rahe hain, thoda wait karo..."
  "$PY" -m pip install -r requirements.txt || {
    echo "[ERROR] Packages install nahi hue. Internet check karke dobara chalao."
    exit 1
  }
fi
echo ""
echo "Tool chal raha hai. Browser mein kholo: http://localhost:8765"
echo "Band karne ke liye Ctrl+C dabao."
echo ""
exec "$PY" webui.py
