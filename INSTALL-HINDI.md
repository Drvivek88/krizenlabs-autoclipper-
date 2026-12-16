# KriZenLabs AutoClip by Dr. Vivek — Install Guide (Hindi)

Ye tool tumhare apne computer par chalta hai. Koi subscription nahi,
video kahin upload nahi hota. Pehli baar setup mein 10–15 minute lagenge.

## Step 1 — Python install karo
1. https://www.python.org/downloads/ se Python 3.11 ya usse naya download karo.
2. Install karte waqt **"Add python.exe to PATH"** wala box zaroor tick karo.
3. Check: Command Prompt / Terminal mein likho `python --version`
   (Mac/Linux par `python3 --version`). Version dikhna chahiye.

## Step 2 — FFmpeg install karo
- **Windows:** https://www.gyan.dev/ffmpeg/builds/ se "release essentials"
  zip download karo, extract karo, aur uske `bin` folder ko PATH mein add karo.
  Ya asaan tareeka: Command Prompt mein `winget install Gyan.FFmpeg`
- **Mac:** Terminal mein `brew install ffmpeg`
- **Linux (Ubuntu/Debian):** `sudo apt install ffmpeg`
- Check: `ffmpeg -version` chalana chahiye.

## Step 3 — Tool ke packages install karo
Tool wale folder mein Command Prompt/Terminal kholo aur chalao:
```
pip install -r requirements.txt
```
(Mac/Linux par `pip3 install -r requirements.txt`)
Isse yt-dlp, faster-whisper aur Pillow install honge.
Pehli baar clip banate waqt Whisper ka chhota model (~150 MB) download hoga,
isliye pehli baar internet chahiye.

## Step 4 — Tool chalao
- **Windows:** `START-Windows.bat` par double-click karo.
- **Mac/Linux:** Terminal mein `./start-mac-linux.sh`
- Phir browser mein kholo: **http://localhost:8765**
- Video ka link ya file ka path daalo, format/layout/style chuno,
  **Make clips** dabao. Clips usi page par milenge, download kar lo.

## Lambe video (podcast/stream) ke liye Fast mode
10 minute se lambe YouTube link par tool khud Fast mode chalata hai —
poora video download nahi hota, sirf audio + captions se best moments
chun kar wahi hisse download hote hain. Kuch extra install nahi karna.

## Facecam auto-detect (optional)
Streamer ka cam box khud dhoondhne ke liye OpenCV + YuNet model chahiye:
```
pip install opencv-python-headless
```
aur `face_yunet.onnx` model (OpenCV Zoo se) tool ke `models/` folder mein
rakho, ya `AUTOCLIP_YUNET_MODEL` env var mein uska path do. Ye na ho to
tool saaf bata dega aur manual cam crop use karega — baaki sab chalega.

## Apna look save karna hai?
Web UI ke neeche **Templates** section hai — apni settings set karo,
naam likho, **Template save karo**. Agli baar list se load kar lo,
saari settings wapas aa jayengi. Detail `README.md` mein hai.

## Problem aaye to
- **"python is not recognized"** — Python install karte waqt PATH wala
  box tick nahi hua. Python dobara install karo, box tick karke.
- **"ffmpeg is not recognized"** — FFmpeg PATH mein nahi hai (Step 2 dobara).
- **Age-gated / private video download nahi ho raha** — tool sign-in bypass
  nahi karta. Video file download karke uska path do, ya dusra link do.
- **Pehli clip slow hai** — Whisper model download + transcription mein
  time lagta hai, ye normal hai.

— KriZenLabs AutoClip by Dr. Vivek
