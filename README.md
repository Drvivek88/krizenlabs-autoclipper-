# KriZenLabs AutoClip by Dr. Vivek

Local-first highlight clipper: link ya local video do, best moments ke
ready-to-post clips banao — captions, cover, title aur posting copy ke saath.
No subscription, sab kuch apne computer par chalta hai.
Original KriZenLabs implementation (navy `#0a192f` / orange `#ff7a1a`).

**v1.3 mein naya:** Fast mode (lambe video mein sirf audio + captions se moments, sirf chosen sections download), moment mix (balanced/action/dialogue), min/max clip length sentence-snap ke saath, facecam auto-detect, Hinglish captions, SRT export, heading duration. **v1.2 mein:** style presets + poori customization — koi bhi format
(9:16 / 16:9 / 1:1 / 4:5 / 4:3 / custom size), streamer layouts
(split / facecam corner / full screen), facecam position-size-border,
caption color-size-position-font-pill, title/footer position — aur apna
look **template** mein save karke baar-baar use karo.

## Download
**[One-Click Windows version download karo (311 MB)](https://drive.google.com/file/d/1Frk0c5RPB1jaPR5-D3H8iUAYDXkPqY9N/view?usp=drivesdk)** — kuch install nahi karna, zip kholo aur `KriZenLabs-AutoClip` par double-click karo, tool browser mein khul jayega.

Chhota code-only version (270 KB, Python + FFmpeg khud install karna hoga): [Google Drive](https://drive.google.com/file/d/1eYMzdZ3lW-rI8NO-XTZ9mGrYxOMsXs-f/view?usp=drivesdk)

## Kya karta hai
- **Ingest**: YouTube/other URL (yt-dlp) ya local video file
  (live-stream replay bhi URL/file se chalega).
- **Transcribe**: faster-whisper, word timestamps (Hindi/English auto,
  `--language hi|en` se force).
- **Best moments**: transparent scoring 0–100 — loudness, energy, speech
  density, hook words, laughter, exclamations — reasons `POSTING.md` mein.
- **Render**: chosen format/layout/style mein clips + cover (cover bhi
  usi format ka) + `POSTING.md` (title/description/hashtags) + `clips.json`.
- **Safety check**: truncated-audio source refuse karta hai.
- **Agent access**: `mcp_server.py` (MCP-style stdio, `make_clips` tool,
  `style` parameter ke saath).

## Chalana kaise hai / How to run
Is machine par ready: ffmpeg/ffprobe, Python 3 + Pillow, yt-dlp,
faster-whisper. Naye computer ke liye `INSTALL-HINDI.md` dekho.

```bash
cd krizenlabs-autoclip

# Web UI (sabse asaan — sliders/selects se customize karo)
python3 webui.py          # browser mein http://localhost:8765 kholo

# CLI
python3 autoclip.py "https://youtube.com/watch?v=..." -o my-clips -n 3
python3 autoclip.py /path/video.mp4 -o my-clips -n 4 --mode gaming
```

---

## Style kaise change karein (Hindi guide)

### 1. Ready-made style preset chuno
```bash
python3 autoclip.py video.mp4 --style bold-yellow     # bade peele captions
python3 autoclip.py video.mp4 --style neon-gaming     # cyan/magenta gaming look
python3 autoclip.py video.mp4 --style minimal-white   # clean, bina heavy bar
python3 autoclip.py video.mp4 --style podcast-clean   # soft podcast look
python3 autoclip.py video.mp4 --style krizenlabs      # default navy/orange
```
Web UI mein "Style preset" dropdown se chuno.

### 2. Apne colors — code chhoone ki zaroorat nahi
`styles.json` file kholo (Notepad/VS Code), kisi preset ka color badlo,
save karo — bas. Colors `#RRGGBB` format mein rakho, e.g. `"caption_color": "#FFD400"`.
Ya ek baar ke liye CLI se override karo:
```bash
python3 autoclip.py video.mp4 --caption-color "#00FFCC" --brand-color "#FF00E5"
python3 autoclip.py video.mp4 --footer-text "@YourChannel"
```

### 3. Format — kisi bhi size mein banao
```bash
python3 autoclip.py video.mp4 --format 9:16    # 1080x1920 Shorts/Reels
python3 autoclip.py video.mp4 --format 1:1     # 1080x1080 square
python3 autoclip.py video.mp4 --format 4:5     # 1080x1350 portrait
python3 autoclip.py video.mp4 --format 16:9    # 1920x1080 YouTube
python3 autoclip.py video.mp4 --format 4:3     # 1440x1080
python3 autoclip.py video.mp4 --size 1080x1350 # custom size WxH
```

### 4. Streamer layout — position / sizing
```bash
# Split: gameplay upar 60%, facecam neeche 40%
python3 autoclip.py stream.mp4 --layout split --split-ratio 60/40

# Facecam corner: chhota cam box bottom-right, 40% width, rounded, orange border
python3 autoclip.py stream.mp4 --layout facecam-corner --cam-pos bottom-right \
  --cam-size 40 --cam-rounded on --cam-border-color "#FF7A1A" --cam-border-width 4

# Facecam kahin aur / bada-chhota
python3 autoclip.py stream.mp4 --layout facecam-corner --cam-pos top-left --cam-size 25

# Sirf gameplay ya sirf facecam full screen
python3 autoclip.py stream.mp4 --layout gameplay-full
python3 autoclip.py stream.mp4 --layout facecam-full

# Source video mein facecam kahin aur hai to crop batao (x,y,w,h fractions)
python3 autoclip.py stream.mp4 --layout split --cam-crop 0.02,0.60,0.30,0.38
```
`--cam-pos`: top-left, top-right, bottom-left, bottom-right, top-center,
bottom-center. `--cam-size`: output width ka % (10–90).

### 5. Main video reframe
```bash
python3 autoclip.py video.mp4 --fit fill --zoom 120 --pos-x 30 --pos-y 50
python3 autoclip.py video.mp4 --layout blur-fill --blur 20   # halka blur
python3 autoclip.py video.mp4 --layout blur-fill --blur 0    # blur band
```
`--fit fill` = crop karke bharo, `--fit fit` = poora video dikhao.
`--pos-x/--pos-y` = focal point % (0=left/top, 50=centre, 100=right/bottom).

### 6. Captions apne hisaab se
```bash
python3 autoclip.py video.mp4 --caption-size xl --words-per-caption 1
python3 autoclip.py video.mp4 --caption-y 30        # neeche se 30% upar
python3 autoclip.py video.mp4 --caption-pos middle  # beech mein
python3 autoclip.py video.mp4 --caption-bg on --caption-bg-color "#000000" \
  --caption-bg-opacity 60                            # peeche pill/background
python3 autoclip.py video.mp4 --caption-outline-width 6 --caption-uppercase off
python3 autoclip.py video.mp4 --caption-font "Noto Sans Devanagari"  # Hindi ke liye
```
Installed fonts (is machine par verified): DejaVu Sans, DejaVu Serif,
DejaVu Sans Mono, Liberation Sans, Liberation Serif, Noto Sans,
Noto Sans Devanagari. Dusre computer par font na ho to system fallback
font lagega — DejaVu Sans sabse safe hai.

### 7. Title & footer
```bash
python3 autoclip.py video.mp4 --title-pos bottom --title-size l
python3 autoclip.py video.mp4 --title-pos off                  # title band
python3 autoclip.py video.mp4 --title-bar off                  # bar band, sirf text
python3 autoclip.py video.mp4 --footer-pos bottom-right --footer-size s
python3 autoclip.py video.mp4 --footer off                     # footer band
```

### 8. Apna look template mein save karo (sabse kaam ki cheez)
Ek baar apna perfect look banao, naam dekar save karo, phir har video par
wahi look ek command mein:
```bash
# Save karo (settings templates/my-gaming-look.json mein jayengi)
python3 autoclip.py stream.mp4 --layout facecam-corner --cam-pos bottom-right \
  --cam-size 40 --style neon-gaming --caption-y 25 --save-template my-gaming-look

# Dobara use karo
python3 autoclip.py dusra-stream.mp4 --template my-gaming-look

# Template ke upar ek cheez badalni hai to flag de do, flag jeetega
python3 autoclip.py dusra-stream.mp4 --template my-gaming-look --format 1:1
```
Web UI mein bhi "Templates" section hai — naam likho, **Template save karo**,
baad mein list se **Template load karo** — saare sliders/selects wapas
usi position par aa jayenge.

### Poora example — streamer ka apna look
```bash
python3 autoclip.py stream.mp4 -n 4 --format 9:16 --layout facecam-corner \
  --cam-pos bottom-right --cam-size 38 --cam-rounded on \
  --style bold-yellow --caption-y 28 --caption-bg on \
  --footer-text "@YourChannel" --save-template mera-look
```

### 9. Fast mode — lambe video ke liye (v1.3)
10 minute se lambe URL par tool khud **Fast mode** chala deta hai: poora
video download nahi hota — pehle sirf audio + YouTube captions aate hain,
moments chune jaate hain (loudness jump + raised voice + transcript
signals), phir sirf chune hue hisse download hote hain. Captions na milein
to audio par Whisper chalta hai.
```bash
python3 autoclip.py "https://youtube.com/watch?v=..." -n 4          # auto-fast
python3 autoclip.py "https://youtube.com/watch?v=..." --fast        # force fast
python3 autoclip.py "https://youtube.com/watch?v=..." --deep        # poora download
python3 autoclip.py stream.mp4 --mix action      # action/energy moments
python3 autoclip.py podcast.mp4 --mix dialogue   # baat-cheet wale moments
python3 autoclip.py video.mp4 --min-len 20 --max-len 45   # length control,
                                 # start/end sentence par snap hoga
```

### 10. Facecam auto-detect (v1.3)
```bash
python3 autoclip.py stream.mp4 --layout facecam-corner --cam-auto
python3 autoclip.py stream.mp4 --layout split --cam-auto
```
Tool sample frames mein streamer ka face dhoondh kar cam box khud set
karta hai (YuNet model + OpenCV chahiye; na mile to saaf message dekar
manual `--cam-crop` par fallback ho jata hai — galat box chup-chaap nahi lagta).

### 11. Hinglish captions + SRT + heading (v1.3)
```bash
python3 autoclip.py hindi-video.mp4 --caption-lang hinglish  # Roman Hindi
python3 autoclip.py hindi-video.mp4 --caption-lang hindi     # Devanagari
python3 autoclip.py video.mp4 --caption-lang english
python3 autoclip.py video.mp4 --heading-seconds 5  # title 5s dikhe, phir fade
```
Har clip ke saath **.srt subtitle file** bhi banti hai (YouTube/Instagram
par alag se upload karne ke liye), `POSTING.md` mein uska naam likha hota hai.


## Saare options
`python3 autoclip.py --help` — har flag ki detail wahan hai.
Galat value doge to saaf error milega (e.g. invalid color, size range se bahar).

## Honest limitations
Ye v1.2 mein **nahi** hai — baad ke phases, claim mat karo ki hai:
- Desktop app nahi hai (CLI + local web UI); audience ko Python + ffmpeg
  install karna hoga (`INSTALL-HINDI.md` mein steps hain)
- OBS/live capture, auto-posting, scheduling calendar, account connect nahi
- Style cloner nahi (reference video se look copy nahi hota) — presets +
  apne templates hain
- Face-tracking smart reframe nahi (facecam crop tumhe `--cam-crop` se
  batana hota hai; box ki position/size tum control karte ho)
- Scoring heuristic hai, LLM virality model nahi; titles transcript se aate hain
- Age-gated/private video ke liye file direct do — tool sign-in/age
  verification bypass nahi karta
