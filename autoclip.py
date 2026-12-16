#!/usr/bin/env python3
"""KriZenLabs AutoClip by Dr. Vivek — local-first highlight clipper (v1.3).

Original implementation. Pipeline: ingest (URL/local) -> transcribe
(word timestamps) -> transparent highlight scoring -> vertical/landscape
renders with burned word-synced captions -> covers + POSTING.md.
Styles: presets in styles.json (edit colors there, no code needed) plus
CLI overrides (--style, --caption-color, --caption-size, ...).
"""
import argparse, hashlib, json, math, os, re, shutil, subprocess, sys, time, wave
from array import array
from pathlib import Path

BRAND = "KriZenLabs AutoClip by Dr. Vivek"
NAVY, ORANGE = (10, 25, 47), (255, 122, 26)
HOME = Path.home()
def _discover(env_var, patterns, which=None):
    """Find a helper binary: env var > PATH > common venv locations.
    Set AUTOCLIP_YTDLP / AUTOCLIP_WHISPER_PYTHON to override."""
    out = []
    if os.environ.get(env_var):
        out.append(Path(os.environ[env_var]).expanduser())
    if which and shutil.which(which):
        out.append(Path(shutil.which(which)))
    for pat in patterns:
        out += sorted(HOME.glob(pat))
    return out
YTDLP_CANDIDATES = _discover("AUTOCLIP_YTDLP",
                             [".*/venv/bin/yt-dlp", "workspace/.venv*/bin/yt-dlp",
                              ".venv*/bin/yt-dlp"], which="yt-dlp")
WHISPER_PY_CANDIDATES = _discover("AUTOCLIP_WHISPER_PYTHON",
                                  ["workspace/.venv*/bin/python",
                                   ".venv*/bin/python", ".*/venv/bin/python"])
HOOK_WORDS = set("wow omg crazy insane unbelievable secret never always stop wait look watch "
                 "best worst first free money win lost fail epic funny shocked amazing "
                 "bro dude let's go no way what why how".split())
LAUGH = re.compile(r"\b(ha){2,}\b|\blol\b|\blmao\b|😂|🤣", re.I)

# ---- Style system (v1.1) -------------------------------------------------
# v1 look = "krizenlabs" preset below. Presets live in styles.json next to
# this file so colors can be edited without touching code.
CAPTION_SIZES = {"s": 48, "m": 64, "l": 80, "xl": 96}  # px at 1080x1920
STYLE_DEFAULTS = {
    "label": "KriZenLabs (navy/orange, default)",
    "caption_color": "#FFFFFF", "caption_outline_color": "#000000",
    "caption_outline": 4, "caption_size": "m", "caption_pos": "bottom",
    "words_per_caption": 3, "title_bar": True, "title_bar_color": "#0A192F",
    "title_color": "#FFFFFF", "footer": True, "footer_text": BRAND,
    "footer_color": "#FF7A1A", "brand_color": "#FF7A1A",
    "cover_bg_color": "#0A192F", "cover_accent_color": "#FF7A1A",
    "cover_title_color": "#FFFFFF",
}
HEX_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")

def parse_hex(value, what="color"):
    """'#FF7A1A' -> (255,122,26). Clear error on anything else."""
    if not isinstance(value, str) or not HEX_RE.match(value.strip()):
        raise ValueError(f"invalid {what}: {value!r} — use hex like #FF7A1A")
    v = value.strip().lstrip("#")
    return tuple(int(v[i:i+2], 16) for i in (0, 2, 4))

def hex_norm(value, what="color"):
    r, g, b = parse_hex(value, what)
    return f"#{r:02X}{g:02X}{b:02X}"

def ass_color(value, alpha=0x00, what="color"):
    """ASS colour is &HAABBGGRR (alpha 00=opaque, FF=transparent)."""
    r, g, b = parse_hex(value, what)
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"

def validate_style(st, where="style"):
    for k in ("caption_color", "caption_outline_color", "title_bar_color",
              "title_color", "footer_color", "brand_color", "cover_bg_color",
              "cover_accent_color", "cover_title_color"):
        st[k] = hex_norm(st[k], f"{where} {k}")
    if st["caption_size"] not in CAPTION_SIZES:
        raise ValueError(f"invalid {where} caption_size: {st['caption_size']!r} "
                         f"— choose s, m, l or xl")
    if st["caption_pos"] not in ("bottom", "middle"):
        raise ValueError(f"invalid {where} caption_pos: {st['caption_pos']!r} "
                         f"— choose bottom or middle")
    if int(st["words_per_caption"]) not in (1, 2, 3, 5):
        raise ValueError(f"invalid {where} words_per_caption: "
                         f"{st['words_per_caption']!r} — choose 1, 2, 3 or 5")
    st["words_per_caption"] = int(st["words_per_caption"])
    st["caption_outline"] = max(0, min(12, int(st["caption_outline"])))
    st["title_bar"] = bool(st["title_bar"]); st["footer"] = bool(st["footer"])
    st["footer_text"] = str(st["footer_text"])
    return st

def load_style(name=None, style_file=None, overrides=None):
    """Resolve preset (styles.json) + CLI overrides into one style dict."""
    path = Path(style_file).expanduser() if style_file else \
        Path(__file__).with_name("styles.json")
    presets, default = {}, "krizenlabs"
    if path.exists():
        try:
            data = json.loads(path.read_text())
        except Exception as e:
            raise ValueError(f"style file {path} is not valid JSON: {e}")
        presets = data.get("presets") or {}
        default = data.get("default_style") or default
        if not presets:
            raise ValueError(f"style file {path} has no \"presets\" — "
                             f"see the bundled styles.json for the format")
    elif style_file:
        raise ValueError(f"style file not found: {path}")
    name = name or default
    if presets and name not in presets:
        raise ValueError(f"unknown style {name!r} — available: "
                         + ", ".join(sorted(presets)))
    st = dict(STYLE_DEFAULTS)
    st.update(presets.get(name) or {})
    st["name"] = name
    for k, v in (overrides or {}).items():
        if v is not None:
            st[k] = v
    # --brand-color drives footer + cover accent unless set separately
    if overrides and overrides.get("brand_color"):
        if not overrides.get("footer_color"):
            st["footer_color"] = st["brand_color"]
        st["cover_accent_color"] = st["brand_color"]
    return validate_style(st, f"style {name!r}")


# ---- Format / layout / template system (v1.2) ----------------------------
FORMATS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080),
           "4:5": (1080, 1350), "4:3": (1440, 1080)}
LAYOUTS = ("blur-fill", "split", "facecam-corner", "gameplay-full",
           "facecam-full")
CAM_POSITIONS = ("top-left", "top-right", "bottom-left", "bottom-right",
                 "top-center", "bottom-center")
# Fonts actually installed on this machine (fc-list verified). On another
# machine a missing font falls back in ffmpeg/fontconfig; DejaVu Sans is
# the safe default.
CAPTION_FONTS = ("DejaVu Sans", "DejaVu Serif", "DejaVu Sans Mono",
                 "Liberation Sans", "Liberation Serif", "Noto Sans",
                 "Noto Sans Devanagari")
TITLE_SIZES = {"s": 40, "m": 54, "l": 68, "xl": 84}
FOOTER_SIZES = {"s": 24, "m": 30, "l": 38, "xl": 48}
LAYOUT_DEFAULTS = {
    "format": "9:16", "size": None, "layout": None,  # None = from --mode
    "cam_pos": "bottom-right", "cam_size": 35, "cam_crop": "0.68,0.62,0.32,0.38",
    "cam_border_color": "#FF7A1A", "cam_border_width": 4, "cam_rounded": False,
    "split_ratio": 60, "fit": None, "zoom": 100, "pos_x": 50, "pos_y": 50,
    "title_pos": "top", "title_size": "m",
    "caption_y": None, "caption_bg": False, "caption_bg_color": "#000000",
    "caption_bg_opacity": 60, "caption_outline_width": None,
    "caption_uppercase": True, "caption_font": "DejaVu Sans",
    "footer_pos": "bottom-center", "footer_size": "m", "blur": 40,
    "heading_seconds": None,
}
STYLE_KEYS = [k for k in STYLE_DEFAULTS if k != "label"]
LAYOUT_KEYS = list(LAYOUT_DEFAULTS)
RUN_KEYS = ["mode", "platform", "clips", "clip_len", "model", "language",
            "speed", "min_len", "max_len", "cam_auto", "caption_lang", "mix"]

def _num(value, what, lo, hi, cast=float):
    try:
        v = cast(value)
    except (TypeError, ValueError):
        raise ValueError(f"invalid {what}: {value!r} — number {lo}-{hi} do")
    if not lo <= v <= hi:
        raise ValueError(f"invalid {what}: {value!r} — {lo} se {hi} ke beech rakho")
    return v

def parse_size(value):
    m = re.fullmatch(r"\s*(\d{3,4})x(\d{3,4})\s*", str(value))
    if not m:
        raise ValueError(f"invalid --size: {value!r} — WxH format do, e.g. 1080x1350")
    w, h = int(m.group(1)), int(m.group(2))
    if w % 2 or h % 2 or not (240 <= w <= 3840 and 240 <= h <= 3840):
        raise ValueError(f"invalid --size: {value!r} — dono even numbers, 240-3840")
    return w, h

def parse_split_ratio(value):
    """60, '60' or '60/40' -> gameplay height % (60)."""
    s = str(value).strip()
    if "/" in s:
        a, _, b = s.partition("/")
        try:
            a, b = float(a), float(b)
        except ValueError:
            raise ValueError(f"invalid --split-ratio: {value!r} — e.g. 60/40 ya 60")
        if a + b <= 0:
            raise ValueError(f"invalid --split-ratio: {value!r} — e.g. 60/40 ya 60")
        value = a / (a + b) * 100
    return _num(value, "--split-ratio", 10, 90)

def validate_layout(cfg):
    if cfg["format"] not in FORMATS:
        raise ValueError(f"invalid --format: {cfg['format']!r} — choose "
                         + ", ".join(FORMATS) + " (ya --size WxH)")
    if cfg["size"]:
        parse_size(cfg["size"])
    if cfg["layout"] is not None and cfg["layout"] not in LAYOUTS:
        raise ValueError(f"invalid --layout: {cfg['layout']!r} — choose "
                         + ", ".join(LAYOUTS))
    if cfg["cam_pos"] not in CAM_POSITIONS:
        raise ValueError(f"invalid --cam-pos: {cfg['cam_pos']!r} — choose "
                         + ", ".join(CAM_POSITIONS))
    cfg["cam_size"] = _num(cfg["cam_size"], "--cam-size", 10, 90)
    cfg["cam_border_color"] = hex_norm(cfg["cam_border_color"], "--cam-border-color")
    cfg["cam_border_width"] = int(_num(cfg["cam_border_width"],
                                       "--cam-border-width", 0, 20))
    cfg["cam_rounded"] = bool(cfg["cam_rounded"])
    cfg["split_ratio"] = parse_split_ratio(cfg["split_ratio"])
    if cfg["fit"] is not None and cfg["fit"] not in ("fill", "fit"):
        raise ValueError(f"invalid --fit: {cfg['fit']!r} — fill ya fit")
    cfg["zoom"] = _num(cfg["zoom"], "--zoom", 50, 300)
    cfg["pos_x"] = _num(cfg["pos_x"], "--pos-x", 0, 100)
    cfg["pos_y"] = _num(cfg["pos_y"], "--pos-y", 0, 100)
    if cfg["title_pos"] not in ("top", "bottom", "off"):
        raise ValueError(f"invalid --title-pos: {cfg['title_pos']!r} — top/bottom/off")
    if cfg["title_size"] not in TITLE_SIZES:
        raise ValueError(f"invalid --title-size: {cfg['title_size']!r} — s/m/l/xl")
    if cfg["caption_y"] is not None:
        cfg["caption_y"] = _num(cfg["caption_y"], "--caption-y", 0, 100)
    cfg["caption_bg"] = bool(cfg["caption_bg"])
    cfg["caption_bg_color"] = hex_norm(cfg["caption_bg_color"], "--caption-bg-color")
    cfg["caption_bg_opacity"] = _num(cfg["caption_bg_opacity"],
                                     "--caption-bg-opacity", 0, 100)
    if cfg["caption_outline_width"] is not None:
        cfg["caption_outline_width"] = int(_num(
            cfg["caption_outline_width"], "--caption-outline-width", 0, 12))
    cfg["caption_uppercase"] = bool(cfg["caption_uppercase"])
    if cfg["caption_font"] not in CAPTION_FONTS:
        raise ValueError(f"invalid --caption-font: {cfg['caption_font']!r} — "
                         f"installed fonts: " + ", ".join(CAPTION_FONTS))
    if cfg["footer_pos"] not in ("bottom-left", "bottom-right",
                                  "bottom-center", "top-right", "off"):
        raise ValueError(f"invalid --footer-pos: {cfg['footer_pos']!r} — "
                         "bottom-left/bottom-right/bottom-center/top-right/off")
    if cfg["footer_size"] not in FOOTER_SIZES:
        raise ValueError(f"invalid --footer-size: {cfg['footer_size']!r} — s/m/l/xl")
    cfg["blur"] = _num(cfg["blur"], "--blur", 0, 50)
    if cfg.get("heading_seconds") is not None:
        cfg["heading_seconds"] = _num(cfg["heading_seconds"],
                                      "--heading-seconds", 2, 60)
    # cam-crop fractions
    try:
        cx, cy, cw, ch = (float(x) for x in str(cfg["cam_crop"]).split(","))
    except ValueError:
        raise ValueError(f"invalid --cam-crop: {cfg['cam_crop']!r} — x,y,w,h fractions")
    if not (0 <= cx < 1 and 0 <= cy < 1 and 0 < cw <= 1 and 0 < ch <= 1
            and cx + cw <= 1.01 and cy + ch <= 1.01):
        raise ValueError(f"invalid --cam-crop: {cfg['cam_crop']!r} — "
                         "x,y,w,h fractions 0-1, frame ke andar")
    cfg["cam_crop_tuple"] = (cx, cy, cw, ch)
    return cfg

def output_size(cfg):
    return parse_size(cfg["size"]) if cfg["size"] else FORMATS[cfg["format"]]

def templates_dir():
    d = Path(__file__).with_name("templates"); d.mkdir(exist_ok=True); return d

def template_path(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}", str(name)):
        raise ValueError(f"invalid template name: {name!r} — letters/numbers/-/_ only")
    return templates_dir() / f"{name}.json"

def load_template(name):
    p = template_path(name)
    if not p.exists():
        have = sorted(x.stem for x in templates_dir().glob("*.json"))
        raise ValueError(f"template {name!r} nahi mila — saved templates: "
                         + (", ".join(have) or "(koi nahi)"))
    try:
        data = json.loads(p.read_text())
    except Exception as e:
        raise ValueError(f"template {p} valid JSON nahi hai: {e}")
    return data.get("settings") or {}

def save_template(name, settings):
    p = template_path(name)
    p.write_text(json.dumps({"name": name, "brand": BRAND,
                             "settings": settings}, indent=2,
                            ensure_ascii=False) + "\n")
    return p

def resolve_settings(explicit, template_name=None, style_file=None):
    """explicit = {key: value-or-None} from CLI/UI. Precedence:
    defaults < template < explicit. Returns (style, layout, run_opts,
    flat_settings_for_saving)."""
    merged = {}
    if template_name:
        merged.update(load_template(template_name))
    for k, v in explicit.items():
        if v is not None:
            merged[k] = v
    style_over = {k: merged[k] for k in STYLE_KEYS if k in merged}
    # caption outline width lives in layout keys but drives the style
    style = load_style(merged.get("style"), style_file, style_over)
    layout = dict(LAYOUT_DEFAULTS)
    layout.update({k: merged[k] for k in LAYOUT_KEYS if k in merged})
    layout = validate_layout(layout)
    if layout["caption_outline_width"] is not None:
        style["caption_outline"] = layout["caption_outline_width"]
    min_len = merged.get("min_len"); max_len = merged.get("max_len")
    if min_len is not None:
        min_len = _num(min_len, "--min-len", 5, 180)
    if max_len is not None:
        max_len = _num(max_len, "--max-len", 5, 300)
    if min_len is not None and max_len is not None and min_len > max_len:
        raise ValueError(f"--min-len ({min_len}) --max-len ({max_len}) se bada hai")
    clip_len = merged.get("clip_len")
    if clip_len is None and min_len is not None and max_len is not None:
        clip_len = (min_len + max_len) / 2
    run_opts = {"mode": merged.get("mode") or "vertical",
                "platform": merged.get("platform") or "shorts",
                "clips": int(merged.get("clips") or 3),
                "clip_len": float(clip_len or 30),
                "model": merged.get("model") or "base",
                "language": merged.get("language"),
                "speed": merged.get("speed") or "auto",
                "min_len": min_len, "max_len": max_len,
                "cam_auto": bool(merged.get("cam_auto")),
                "caption_lang": merged.get("caption_lang") or "auto",
                "mix": merged.get("mix") or "balanced"}
    if run_opts["speed"] not in ("auto", "fast", "deep"):
        raise ValueError(f"invalid speed: {run_opts['speed']!r} — fast/deep")
    if run_opts["caption_lang"] not in ("auto", "hinglish", "hindi", "english"):
        raise ValueError(f"invalid --caption-lang: {run_opts['caption_lang']!r} "
                         "— auto/hinglish/hindi/english")
    if run_opts["mix"] not in ("balanced", "action", "dialogue"):
        raise ValueError(f"invalid --mix: {run_opts['mix']!r} "
                         "— balanced/action/dialogue")
    if run_opts["mode"] not in ("vertical", "gaming", "landscape"):
        raise ValueError(f"invalid --mode: {run_opts['mode']!r}")
    if run_opts["platform"] not in ("shorts", "reels", "tiktok"):
        raise ValueError(f"invalid --platform: {run_opts['platform']!r}")
    # layout default derives from mode; format default from mode too
    if layout["layout"] is None:
        layout["layout"] = {"vertical": "blur-fill", "gaming": "split",
                            "landscape": "gameplay-full"}[run_opts["mode"]]
    if "format" not in merged and "size" not in merged \
            and run_opts["mode"] == "landscape":
        layout["format"] = "16:9"
    if layout["fit"] is None:
        layout["fit"] = "fit" if layout["layout"] == "blur-fill" \
            or run_opts["mode"] == "landscape" else "fill"
    flat = {"style": style["name"]}
    flat.update({k: style[k] for k in STYLE_KEYS})
    flat.update({k: layout[k] for k in LAYOUT_KEYS})
    flat.update(run_opts)
    return style, layout, run_opts, flat


# ---- v1.3: Hinglish, sentence snap, SRT, fast-mode helpers --------------
# Original Devanagari -> Roman (Hinglish) transliterator. Handles matras,
# halant, anusvara/chandrabindu, nukta and common-word spellings people
# actually type (nahi, main, kya...). No external dependency.
_DEVA_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
                "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
                "ऑ": "o", "ऍ": "e"}
_DEVA_MATRAS = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
                "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
                "ॉ": "o", "ॅ": "e"}
_DEVA_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng", "च": "ch",
              "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny", "ट": "t", "ठ": "th",
              "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d",
              "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh",
              "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
              "ष": "sh", "स": "s", "ह": "h", "ळ": "l"}
_DEVA_NUKTA = {"क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "d",
               "ढ़": "dh", "फ़": "f"}
_HINGLISH_WORDS = {"नहीं": "nahi", "मैं": "main", "तुम": "tum", "आप": "aap",
                   "क्या": "kya", "और": "aur", "है": "hai", "हैं": "hain",
                   "था": "tha", "थी": "thi", "मेरा": "mera", "तेरा": "tera",
                   "का": "ka", "की": "ki", "के": "ke", "को": "ko",
                   "से": "se", "में": "mein", "पर": "par", "भी": "bhi",
                   "तो": "to", "ही": "hi", "ये": "ye", "यह": "yeh",
                   "वो": "vo", "वह": "vah", "आज": "aaj", "कल": "kal",
                   "बहुत": "bahut", "अच्छा": "accha", "ठीक": "theek",
                   "मतलब": "matlab", "कैसे": "kaise", "क्यों": "kyon",
                   "जब": "jab", "तब": "tab", "अब": "ab", "फिर": "phir",
                   "लेकिन": "lekin", "क्योंकि": "kyunki", "होगा": "hoga",
                   "करो": "karo", "कर": "kar", "रहा": "raha", "रही": "rahi",
                   "गया": "gaya", "गई": "gayi", "दोस्तों": "doston",
                   "दोस्त": "dost", "भाई": "bhai", "यार": "yaar",
                   "देखो": "dekho", "सुनो": "suno", "बताओ": "batao",
                   "चाहिए": "chahiye", "सकते": "sakte", "हूँ": "hoon",
                   "हो": "ho", "हम": "hum", "उस": "us", "इस": "is",
                   "एक": "ek", "दो": "do", "तीन": "teen", "चार": "chaar",
                   "पाँच": "paanch", "खेल": "khel", "वीडियो": "video",
                   "लोग": "log", "बात": "baat", "काम": "kaam",
                   "पता": "pata", "कहाँ": "kahan", "दिन": "din", "रात": "raat", "पैसा": "paisa",
                   "पैसे": "paise", "घर": "ghar", "बड़ा": "bada",
                   "छोटा": "chhota", "नया": "naya", "पुराना": "purana"}

def _deva_word(word):
    if word in _HINGLISH_WORDS:
        return _HINGLISH_WORDS[word]
    out, i, n = [], 0, len(word)
    while i < n:
        ch = word[i]
        two = word[i:i + 2]
        if two in _DEVA_NUKTA:            # consonant + nukta
            base, i = _DEVA_NUKTA[two], i + 2
            out.append(base)
            if i < n and word[i] in _DEVA_MATRAS:
                out.append(_DEVA_MATRAS[word[i]]); i += 1
            elif i < n and word[i] == "्":
                i += 1
            elif i < n:
                out.append("a")
            continue
        if ch in _DEVA_CONS:
            out.append(_DEVA_CONS[ch]); i += 1
            if i < n and word[i] == "़":   # stray nukta
                i += 1
            if i < n and word[i] in _DEVA_MATRAS:
                out.append(_DEVA_MATRAS[word[i]]); i += 1
            elif i < n and word[i] == "्":  # halant: no inherent vowel
                i += 1
            elif i < n and word[i] not in "ंँः":
                out.append("a")
            continue
        if ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch]); i += 1; continue
        if ch in _DEVA_MATRAS:
            out.append(_DEVA_MATRAS[ch]); i += 1; continue
        if ch in "ंँ":
            out.append("n"); i += 1; continue
        if ch == "ः":
            out.append("h"); i += 1; continue
        if ch == "्":
            i += 1; continue
        out.append(ch); i += 1
    s = "".join(out)
    # natural Hinglish: drop a trailing inherent 'a' on longer words
    if len(s) > 3 and s.endswith("a") and not s.endswith(("aa", "ya")):
        s = s[:-1]
    return s

def hinglish(text):
    """Devanagari text -> Roman Hinglish. Non-Devanagari passes through."""
    return re.sub(r"[ऀ-ॿ]+", lambda m: _deva_word(m.group(0)), str(text))

def has_devanagari(text):
    return bool(re.search(r"[ऀ-ॿ]", str(text)))

def transform_words(words, caption_lang):
    """Apply caption language to transcript words (returns new list)."""
    if caption_lang != "hinglish":
        return words
    return [{**w, "word": hinglish(w["word"])} for w in words]

def sentences_from_words(words):
    """Group words into sentences (punctuation or >1.2s gap)."""
    sents, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if re.search(r"[.!?।]$", w["word"].strip()) or nxt is None \
                or nxt["start"] - w["end"] > 1.2:
            sents.append({"start": cur[0]["start"], "end": cur[-1]["end"],
                          "text": " ".join(x["word"] for x in cur)})
            cur = []
    return sents

def snap_clip(clip, sentences, min_len, max_len, duration):
    """Snap clip start/end to sentence boundaries, length in [min,max]."""
    if not sentences:
        return clip
    start, end = clip["start"], clip["end"]
    # start: sentence boundary nearest to (not after) clip start, else next
    starts = [s["start"] for s in sentences]
    before = [s for s in starts if s <= start + 0.01]
    cand_start = before[-1] if before else starts[0]
    if start - cand_start <= 4:
        start = cand_start
    ends = [s["end"] for s in sentences if s["end"] > start]
    desired = min(max(end, start + min_len), start + max_len)
    inside = [e for e in ends if start + min_len <= e <= start + max_len]
    if inside:
        cand_end = min(inside, key=lambda e: abs(e - desired))
        end = cand_end if abs(cand_end - desired) <= 5 else desired
    else:
        end = desired
    start = max(0.0, start)
    end = min(duration, max(end, start + 1))
    return {**clip, "start": round(start, 2), "end": round(end, 2)}

def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def write_srt(path, words, clip, words_per_caption=3, uppercase=False):
    seg = [x for x in words if clip["start"] <= x["start"] < clip["end"]]
    lines, idx = [], 1
    for i in range(0, len(seg), words_per_caption):
        chunk = seg[i:i + words_per_caption]
        s = max(0, chunk[0]["start"] - clip["start"])
        e = min(clip["end"] - clip["start"],
                chunk[-1]["end"] - clip["start"] + 0.08)
        if e <= s:
            continue
        text = " ".join(x["word"].strip() for x in chunk)
        lines += [str(idx), f"{srt_time(s)} --> {srt_time(e)}",
                  text.upper() if uppercase else text, ""]
        idx += 1
    path.write_text("\n".join(lines), encoding="utf-8")
    return idx - 1

def parse_json3_subs(path):
    """YouTube json3 captions -> word list (word timing when present)."""
    data = json.loads(Path(path).read_text(encoding="utf-8", errors="ignore"))
    words = []
    for ev in data.get("events", []):
        segs = ev.get("segs") or []
        t0 = ev.get("tStartMs", 0) / 1000
        dur = ev.get("dDurationMs", 2000) / 1000
        texts = [(s.get("utf8") or "") for s in segs]
        if any("tOffsetMs" in s for s in segs):
            for s in segs:
                txt = (s.get("utf8") or "").strip()
                if txt:
                    st = t0 + s.get("tOffsetMs", 0) / 1000
                    for j, tok in enumerate(txt.split()):
                        words.append({"word": tok, "start": round(st + j * 0.25, 3),
                                      "end": round(st + j * 0.25 + 0.3, 3)})
        else:
            toks = " ".join(texts).split()
            if toks:
                step = dur / len(toks)
                for j, tok in enumerate(toks):
                    words.append({"word": tok, "start": round(t0 + j * step, 3),
                                  "end": round(t0 + (j + 1) * step, 3)})
    return words

def parse_vtt_subs(path):
    """WebVTT captions -> word list (words spread across each cue)."""
    text = Path(path).read_text(encoding="utf-8", errors="ignore")
    words = []
    cue = re.compile(r"(\d+):(\d+):([\d.]+)\s*-->\s*(\d+):(\d+):([\d.]+)\s*\n"
                     r"((?:.+\n?)+?)(?=\n\n|\Z)")
    for m in cue.finditer(text):
        t0 = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        t1 = int(m.group(4)) * 3600 + int(m.group(5)) * 60 + float(m.group(6))
        body = re.sub(r"<[^>]+>", "", m.group(7)).strip()
        toks = body.split()
        if not toks or t1 <= t0:
            continue
        step = (t1 - t0) / len(toks)
        for j, tok in enumerate(toks):
            words.append({"word": tok, "start": round(t0 + j * step, 3),
                          "end": round(t0 + (j + 1) * step, 3)})
    # auto-subs repeat rolling lines; drop exact time+word duplicates
    seen, out = set(), []
    for w in words:
        k = (round(w["start"], 1), w["word"].lower())
        if k not in seen:
            seen.add(k); out.append(w)
    return out

def energy_jumps(energy, bucket=0.5):
    """Per-bucket loudness jump vs the previous ~10s baseline (0..1)."""
    out, win = [], max(1, int(10 / bucket))
    for i, e in enumerate(energy):
        base = energy[max(0, i - win):i]
        baseline = sum(base) / len(base) if base else e
        out.append(max(0.0, min(1.0, (e - baseline * 1.4) * 2)))
    return out

def detect_facecam(video, duration, work):
    """--cam-auto: find the streamer facecam box from sample frames.
    Returns (x,y,w,h) fractions for --cam-crop, or None with a printed
    reason (caller falls back to manual --cam-crop)."""
    model = os.environ.get("AUTOCLIP_YUNET_MODEL") or ""
    candidates = [Path(model)] if model else [
        Path(__file__).parent / "models/face_yunet.onnx"]
    model_path = next((p for p in candidates if p and p.exists()), None)
    if not model_path:
        print("cam-auto: YuNet model (face_yunet.onnx) nahi mila — "
              "manual --cam-crop use hoga. Model AUTOCLIP_YUNET_MODEL "
              "env var se de sakte ho.")
        return None
    worker = Path(__file__).with_name("cam_detect_worker.py")
    frames = []
    work.mkdir(parents=True, exist_ok=True)
    for i, frac in enumerate((0.1, 0.3, 0.5, 0.7, 0.9)):
        f = work / f"camframe-{i}.jpg"
        try:
            run(["ffmpeg", "-y", "-v", "error", "-ss", duration * frac,
                 "-i", video, "-frames:v", "1", "-q:v", "4", f])
            frames.append(f)
        except Exception:
            pass
    if not frames:
        print("cam-auto: sample frames nahi nikle — manual --cam-crop use hoga.")
        return None
    pys = [p for p in WHISPER_PY_CANDIDATES if p.exists()] + [Path(sys.executable)]
    dets = None
    for py in pys:
        r = subprocess.run([str(py), str(worker), str(model_path)]
                           + [str(f) for f in frames],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            try:
                dets = json.loads(r.stdout.strip().splitlines()[-1])["detections"]
                break
            except Exception:
                pass
    if dets is None:
        print("cam-auto: OpenCV (cv2) kisi python mein nahi mila — "
              "pip install opencv-python-headless, ya manual --cam-crop do.")
        return None
    if not dets:
        print("cam-auto: sample frames mein koi face nahi mila — "
              "manual --cam-crop use hoga.")
        return None
    # cluster detections by centre; prefer a consistent, edge-ish, smallish
    # box (streamer facecam) over a big centred face (talking head)
    clusters = []
    for d in dets:
        cx, cy = d["x"] + d["w"] / 2, d["y"] + d["h"] / 2
        for c in clusters:
            if abs(cx - c["cx"]) < 0.12 and abs(cy - c["cy"]) < 0.12:
                c["items"].append(d)
                c["cx"] = sum(x["x"] + x["w"] / 2 for x in c["items"]) / len(c["items"])
                c["cy"] = sum(x["y"] + x["h"] / 2 for x in c["items"]) / len(c["items"])
                break
        else:
            clusters.append({"cx": cx, "cy": cy, "items": [d]})
    def cluster_score(c):
        items = c["items"]
        w = sum(x["w"] for x in items) / len(items)
        edge = min(c["cx"], 1 - c["cx"], c["cy"], 1 - c["cy"])
        return len(items) * 2 + (1.5 if 0.02 < w < 0.28 else 0) \
            + (1.0 if edge < 0.30 else 0)
    best = max(clusters, key=cluster_score)
    items = best["items"]
    fx = sorted(x["x"] for x in items)[len(items) // 2]
    fy = sorted(x["y"] for x in items)[len(items) // 2]
    fw = sorted(x["w"] for x in items)[len(items) // 2]
    fh = sorted(x["h"] for x in items)[len(items) // 2]
    # expand the face box to a facecam box (head + shoulders + room)
    x = max(0.0, fx - fw * 1.4); y = max(0.0, fy - fh * 0.5)
    w = min(1 - x, fw * 3.4); h = min(1 - y, fh * 2.6)
    box = (round(x, 3), round(y, 3), round(w, 3), round(h, 3))
    print(f"cam-auto: face mila {len(items)}/{len(frames)} frames mein, "
          f"facecam box x,y,w,h = {box}")
    return box

def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], **kw)
    if r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}): {cmd[0]}")
    return r

def probe(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height,duration", "-of", "json", str(path)])
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), {})
    return {"duration": float(d["format"]["duration"]), "width": v.get("width", 0),
            "height": v.get("height", 0), "has_audio": bool(a),
            "audio_duration": float(a.get("duration") or 0)}

def ingest(src, work):
    work.mkdir(parents=True, exist_ok=True)
    if re.match(r"https?://", src):
        ytdlp = next((p for p in YTDLP_CANDIDATES if Path(p).exists()), None)
        # audience machines: yt-dlp pip package may not be on PATH
        ytdlp_cmd = [ytdlp] if ytdlp else [sys.executable, "-m", "yt_dlp"]
        out = work / "source.mp4"
        if not out.exists():
            try:
                run(ytdlp_cmd + ["-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
                                 "--merge-output-format", "mp4",
                                 "-o", str(out), src])
            except Exception as e:
                raise RuntimeError(
                    f"video download failed ({e}). Age-gated/private video "
                    f"hai to file direct do; yt-dlp missing hai to "
                    f"pip install -r requirements.txt chalao.")
        return out
    p = Path(src).expanduser()
    if not p.exists():
        raise RuntimeError(f"input file not found: {p}")
    return p

def extract_wav(video, work):
    wav = work / "audio.wav"
    if not wav.exists():
        run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vn", "-ac", "1",
             "-ar", "16000", "-c:a", "pcm_s16le", wav])
    return wav

def transcribe(wav, work, model="base", language=None):
    cache = work / f"transcript-{model}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    worker = Path(__file__).with_name("transcribe_worker.py")
    candidates = [p for p in WHISPER_PY_CANDIDATES if p.exists()]
    if Path(sys.executable) not in candidates:
        candidates.append(Path(sys.executable))
    last_err = None
    for py in candidates:  # first python that has faster-whisper wins
        cmd = [py, worker, wav, cache, model] + ([language] if language else [])
        try:
            run(cmd)
            return json.loads(cache.read_text())
        except Exception as e:
            last_err = e
    print(f"WARNING: transcription failed ({last_err}); "
          f"continuing energy-only, no captions. "
          f"pip install -r requirements.txt chalao.")
    data = {"language": language or "unknown", "words": [], "segments": []}
    cache.write_text(json.dumps(data)); return data

def energy_series(wav, bucket=0.5, raw=False):
    """RMS loudness per bucket (stdlib only). Normalised 0..1 unless raw."""
    with wave.open(str(wav)) as w:
        n, rate = w.getnframes(), w.getframerate()
        samples = array("h"); samples.frombytes(w.readframes(n))
    per = max(1, int(rate * bucket)); vals = []
    for i in range(0, len(samples), per):
        chunk = samples[i:i + per]
        vals.append(math.sqrt(sum(s * s for s in chunk) / max(1, len(chunk))) / 32768)
    if raw:
        return vals, bucket
    peak = max(vals) if vals else 1.0
    return [v / peak if peak else 0 for v in vals], bucket

# --mix weights: (energy_mean, energy_peak, loudness_jump, voice_band,
#                 speech_density, hook_words, exclamations, laughter)
MIX_WEIGHTS = {
    "balanced": (22, 15, 13, 5, 20, 15, 5, 5),
    "action":   (30, 25, 25, 0, 8, 4, 4, 4),
    "dialogue": (10, 8, 5, 12, 30, 25, 5, 5),
}

def score_windows(words, energy, bucket, duration, clip_len, mix="balanced",
                  jumps=None, voice=None):
    """Score candidate windows. jumps/voice are fast-mode audio signals
    (loudness jump vs baseline, raised-voice band share); without them
    their weight folds into energy so deep mode keeps v1 behaviour."""
    wts = list(MIX_WEIGHTS.get(mix, MIX_WEIGHTS["balanced"]))
    if jumps is None:
        wts[0] += wts[2]; wts[2] = 0
    if voice is None:
        wts[0] += wts[3]; wts[3] = 0
    starts = [i * 5 for i in range(int(max(0, duration - clip_len) // 5) + 1)] or [0]
    scored = []
    for s in starts:
        e = min(duration, s + clip_len)
        seg = [w for w in words if s <= w["start"] < e]
        text = " ".join(w["word"] for w in seg).lower()
        lo, hi = int(s / bucket), int(e / bucket)
        eb = energy[lo:hi] or [0]
        e_mean, e_peak = sum(eb) / len(eb), max(eb)
        jump_peak = max(jumps[lo:hi] or [0]) if jumps else 0
        voice_mean = (sum(voice[lo:hi]) / max(1, len(voice[lo:hi]))
                      if voice else 0)
        density = len(seg) / max(1, e - s)                      # words/sec
        hooks = sum(1 for t in re.findall(r"[a-z']+", text) if t in HOOK_WORDS)
        excl = text.count("!") + text.count("?")
        laughs = len(LAUGH.findall(text))
        parts = [e_mean, e_peak, jump_peak, min(voice_mean, 1),
                 min(density / 2.5, 1), min(hooks / 6, 1),
                 min(excl / 3, 1), min(laughs / 2, 1)]
        score = sum(w * p for w, p in zip(wts, parts))
        reasons = []
        if jump_peak > 0.5: reasons.append("loudness jump vs baseline")
        if e_peak > 0.8: reasons.append("loud reaction peak")
        if e_mean > 0.45: reasons.append("sustained high energy")
        if voice and voice_mean > 0.55: reasons.append("raised voice")
        if density > 1.8: reasons.append("dense, fast speech")
        if hooks: reasons.append(f"{hooks} hook word(s)")
        if laughs: reasons.append("laughter detected")
        if excl: reasons.append("exclamations/questions")
        if not reasons: reasons.append("best available window")
        scored.append({"start": round(s, 2), "end": round(e, 2),
                       "score": round(min(score, 100), 1), "reasons": reasons,
                       "text": " ".join(w["word"] for w in seg).strip()})
    scored.sort(key=lambda x: -x["score"])
    picked = []
    for c in scored:  # non-overlapping selection
        if all(c["end"] <= p["start"] or c["start"] >= p["end"] for p in picked):
            picked.append(c)
    return sorted(picked, key=lambda x: x["start"]), scored


def make_title(text, idx):
    sents = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip()) > 12]
    if sents:
        best = max(sents, key=lambda s: sum(t in HOOK_WORDS for t in s.lower().split()))
        t = re.sub(r"\s+", " ", best).strip(" ,-")
        if len(t) > 58:
            t = t[:58].rsplit(" ", 1)[0].rstrip(" ,-") + "…"
        return t[0].upper() + t[1:]
    return f"Best Moment #{idx}"

def ass_time(t):
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"

def write_ass(path, words, clip, title, w, h, style=None, layout=None):
    st = style or load_style()
    lay = layout or validate_layout(dict(LAYOUT_DEFAULTS, layout="blur-fill",
                                         fit="fit"))
    scale = min(w, h) / 1080
    cap_size = round(CAPTION_SIZES[st["caption_size"]] * scale
                     * (0.7 if w > h else 1))
    if lay["caption_y"] is not None:
        cap_align, cap_margin = 2, int(h * lay["caption_y"] / 100)
    elif st["caption_pos"] == "middle":
        cap_align, cap_margin = 5, 0
    else:
        cap_align, cap_margin = 2, int(h * 0.16)
    if lay["caption_bg"]:  # pill behind captions
        cap_border, cap_outline = 3, 12
        alpha = round(255 * (1 - lay["caption_bg_opacity"] / 100))
        cap_back = ass_color(lay["caption_bg_color"], alpha, "caption_bg_color")
        cap_outline_color = cap_back
    else:
        cap_border, cap_outline = 1, st["caption_outline"]
        cap_back, cap_outline_color = "&H64000000", ass_color(
            st["caption_outline_color"])
    if st["title_bar"]:
        title_border, title_outline = 3, 14
        title_back = ass_color(st["title_bar_color"], 0x40, "title_bar_color")
    else:
        title_border, title_outline, title_back = 1, 4, "&HFF000000"
    title_align, title_margin = (8, 70) if lay["title_pos"] == "top" else (2, 130)
    footer_align = {"bottom-left": 1, "bottom-center": 2, "bottom-right": 3,
                    "top-right": 9}.get(lay["footer_pos"], 2)
    font = lay["caption_font"]
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{cap_size},{ass_color(st['caption_color'])},&H0000FFFF,{cap_outline_color},{cap_back},-1,0,0,0,100,100,0,0,{cap_border},{cap_outline},1,{cap_align},60,60,{cap_margin},1
Style: Title,{font},{round(TITLE_SIZES[lay['title_size']] * scale)},{ass_color(st['title_color'])},&H0000FFFF,&H00000000,{title_back},-1,0,0,0,100,100,0,0,{title_border},{title_outline},0,{title_align},50,50,{title_margin},1
Style: Brand,{font},{round(FOOTER_SIZES[lay['footer_size']] * scale)},{ass_color(st['footer_color'])},&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,2,0,{footer_align},40,40,36,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    dur = clip["end"] - clip["start"]
    esc = lambda s: s.replace("{", "(").replace("}", ")").replace("\n", " ")
    lines = []
    if lay["title_pos"] != "off":
        head_s = lay.get("heading_seconds")
        title_end = min(dur, head_s) if head_s else dur
        fade = r"{\fad(0,400)}" if head_s and head_s < dur else ""
        lines.append(f"Dialogue: 0,{ass_time(0)},{ass_time(title_end)},Title,,0,0,0,,"
                     f"{fade}{esc(title.upper())}")
    if st["footer"] and st["footer_text"] and lay["footer_pos"] != "off":
        lines.append(f"Dialogue: 0,{ass_time(0)},{ass_time(dur)},Brand,,0,0,0,,"
                     f"{esc(st['footer_text'])}")
    seg = [x for x in words if clip["start"] <= x["start"] < clip["end"]]
    per = st["words_per_caption"]
    for i in range(0, len(seg), per):  # word-synced caption chunks
        chunk = seg[i:i + per]
        s = max(0, chunk[0]["start"] - clip["start"])
        e = min(dur, chunk[-1]["end"] - clip["start"] + 0.08)
        if e > s:
            text = " ".join(x["word"].strip() for x in chunk)
            if lay["caption_uppercase"]:
                text = text.upper()
            lines.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Cap,,0,0,0,,"
                         + esc(text))
    path.write_text(head + "\n".join(lines) + "\n")

def _even(v):
    return max(2, int(round(v / 2)) * 2)

def _region_chain(src_w, src_h, rw, rh, lay, fit=None):
    """ffmpeg chain fitting a src_w x src_h picture into rw x rh.
    fit='fill' crops (pos_x/pos_y = focal point), 'fit' pads black.
    zoom % scales the picture before crop/pad."""
    fit = fit or lay["fit"]
    zoom = lay["zoom"] / 100
    if fit == "fill":
        sc = max(rw / src_w, rh / src_h) * zoom
        sw, sh = _even(src_w * sc), _even(src_h * sc)
        sw, sh = max(sw, rw), max(sh, rh)
        x = int((sw - rw) * lay["pos_x"] / 100)
        y = int((sh - rh) * lay["pos_y"] / 100)
        return f"scale={sw}:{sh},crop={rw}:{rh}:{x}:{y}"
    sc = min(rw / src_w, rh / src_h) * zoom
    sw, sh = _even(src_w * sc), _even(src_h * sc)
    if sw <= rw and sh <= rh:
        x = int((rw - sw) * lay["pos_x"] / 100)
        y = int((rh - sh) * lay["pos_y"] / 100)
        return f"scale={sw}:{sh},pad={rw}:{rh}:{x}:{y}:black"
    x = int((sw - rw) * lay["pos_x"] / 100)
    y = int((sh - rh) * lay["pos_y"] / 100)
    return f"scale={sw}:{sh},crop={rw}:{rh}:{x}:{y}"

def _cam_chain(src_w, src_h, box_w, lay):
    """Facecam crop scaled to box_w wide, optional border + rounded corners.
    Returns (chain, box_w, box_h)."""
    cx, cy, cw, ch = lay["cam_crop_tuple"]
    crop_w, crop_h = max(2, int(src_w * cw)), max(2, int(src_h * ch))
    box_h = _even(box_w * crop_h / crop_w)
    chain = (f"crop={crop_w}:{crop_h}:{int(src_w*cx)}:{int(src_h*cy)},"
             f"scale={box_w}:{box_h}")
    bw = lay["cam_border_width"]
    if bw:
        color = "0x" + lay["cam_border_color"].lstrip("#")
        chain += f",pad={box_w+2*bw}:{box_h+2*bw}:{bw}:{bw}:{color}"
        box_w, box_h = box_w + 2 * bw, box_h + 2 * bw
    if lay["cam_rounded"]:
        r = max(8, min(48, box_w // 8))
        chain += (",format=yuva420p,geq=lum='lum(X,Y)':cb='cb(X,Y)':"
                  "cr='cr(X,Y)':a='if(gt(pow(max(0,abs(X-W/2)-(W/2-%d)),2)"
                  "+pow(max(0,abs(Y-H/2)-(H/2-%d)),2),%d),0,255)'"
                  % (r, r, r * r))
    return chain, box_w, box_h

def _cam_xy(pos, W, H, bw, bh):
    m = max(12, int(24 * min(W, H) / 1080))
    x = {"left": m, "right": W - bw - m, "center": (W - bw) // 2}
    y = {"top": m, "bottom": H - bh - m}
    vert, _, horiz = pos.partition("-")
    return x[horiz], y[vert]

def render(src, clip, title, words, out, mode, cam_crop=None, style=None,
           layout=None, src_size=(1920, 1080)):
    st = style or load_style()
    lay = layout or resolve_settings({"mode": mode,
                                      "cam_crop": ",".join(map(str, cam_crop))
                                      if cam_crop else None})[1]
    W, H = output_size(lay)
    src_w, src_h = src_size
    ass = out.with_suffix(".ass")
    write_ass(ass, words, clip, title, W, H, style=st, layout=lay)
    kind = lay["layout"]
    if kind == "split":
        top_h = _even(H * lay["split_ratio"] / 100)
        bot_h = H - top_h
        game = _region_chain(src_w, src_h, W, top_h, lay)
        cx, cy, cw, ch = lay["cam_crop_tuple"]
        cam_src = (max(2, int(src_w * cw)), max(2, int(src_h * ch)))
        cam = (f"crop={cam_src[0]}:{cam_src[1]}:{int(src_w*cx)}:{int(src_h*cy)},"
               + _region_chain(cam_src[0], cam_src[1], W, bot_h, lay,
                               fit="fill"))
        vf = (f"[0:v]split=2[game][cam];[game]{game}[gt];[cam]{cam}[cb];"
              f"[gt][cb]vstack,ass={ass}[v]")
    elif kind == "facecam-corner":
        base = _region_chain(src_w, src_h, W, H, lay)
        box_w = _even(W * lay["cam_size"] / 100)
        cam, bw, bh = _cam_chain(src_w, src_h, box_w, lay)
        x, y = _cam_xy(lay["cam_pos"], W, H, bw, bh)
        vf = (f"[0:v]split=2[main][cam];[main]{base}[bg];[cam]{cam}[cb];"
              f"[bg][cb]overlay={x}:{y},ass={ass}[v]")
    elif kind == "facecam-full":
        cx, cy, cw, ch = lay["cam_crop_tuple"]
        cam_src = (max(2, int(src_w * cw)), max(2, int(src_h * ch)))
        chain = (f"crop={cam_src[0]}:{cam_src[1]}:{int(src_w*cx)}:"
                 f"{int(src_h*cy)}," + _region_chain(cam_src[0], cam_src[1],
                                                      W, H, lay))
        vf = f"[0:v]{chain},ass={ass}[v]"
    elif kind == "gameplay-full":
        vf = f"[0:v]{_region_chain(src_w, src_h, W, H, lay)},ass={ass}[v]"
    else:  # blur-fill
        # blur at quarter size then scale up: same look, much faster
        bw, bh = _even(W // 4), _even(H // 4)
        blur = (f"gblur=sigma={max(1, lay['blur'] / 4):g},scale={W}:{H},"
                if lay["blur"] > 0 else f"scale={W}:{H},")
        bg = _region_chain(src_w, src_h, bw, bh, lay, fit="fill")
        if lay["fit"] == "fill":
            fg = _region_chain(src_w, src_h, W, H, lay, fit="fill")
            vf = f"[0:v]{fg},ass={ass}[v]"
        else:
            sc = min(W / src_w, H / src_h) * lay["zoom"] / 100
            fw, fh = _even(src_w * sc), _even(src_h * sc)
            x = int((W - fw) * lay["pos_x"] / 100)
            y = int((H - fh) * lay["pos_y"] / 100)
            vf = (f"[0:v]split=2[bg][fg];[bg]{bg},{blur}eq=brightness=-0.08[b];"
                  f"[fg]scale={fw}:{fh}[f];[b][f]overlay={x}:{y},ass={ass}[v]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", clip["start"], "-to",
           clip["end"], "-i", src, "-filter_complex", vf, "-map", "[v]",
           "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", out]
    run(cmd)


FONT_CANDIDATES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/Arial Bold.ttf",
                   "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                   "/Library/Fonts/Arial Bold.ttf"]

def cover_font(ImageFont, size):
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()

def make_cover(src, clip, title, out, style=None, layout=None):
    st = style or load_style()
    lay = layout or validate_layout(dict(LAYOUT_DEFAULTS, layout='blur-fill', fit='fit'))
    frame = out.with_suffix(".frame.jpg")
    run(["ffmpeg", "-y", "-v", "error", "-ss", clip["start"] + min(2, (clip["end"]-clip["start"])/3),
         "-i", src, "-frames:v", "1", "-q:v", "3", frame])
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
        W, H = output_size(lay)
        sc = min(W, H) / 1080
        img = Image.open(frame).convert("RGB")
        bg = img.resize((W, int(W * img.height / img.width)))
        if bg.height < H: bg = bg.resize((int(H * img.width / img.height), H))
        bg = bg.crop(((bg.width-W)//2, (bg.height-H)//2, (bg.width+W)//2, (bg.height+H)//2)).filter(ImageFilter.GaussianBlur(30))
        dark = Image.new("RGB", (W, H), parse_hex(st["cover_bg_color"]))
        canvas = Image.blend(bg, dark, 0.45)
        fg = img.resize((W, int(W * img.height / img.width)))
        fg_y = (H - fg.height)//2 - int(120*sc)
        canvas.paste(fg, (0, fg_y))
        d = ImageDraw.Draw(canvas)
        font = lambda s: cover_font(ImageFont, s)
        d.rectangle([0, 0, W, max(6,int(18*sc))], fill=parse_hex(st["cover_accent_color"]))
        words, lines, cur = title.upper().split(), [], ""
        for wd in words:
            if len(cur + " " + wd) > 18 and cur: lines.append(cur); cur = wd
            else: cur = (cur + " " + wd).strip()
        if cur: lines.append(cur)
        y = max(H - int(520*sc) if H >= W else H - int(300*sc),
                min(fg_y + fg.height + int(24*sc), H - int(240*sc)))
        for ln in lines[:4]:
            d.text((W//2, y), ln, font=font(max(28,int(72*sc))),
                   fill=parse_hex(st["cover_title_color"]), anchor="ma",
                   stroke_width=3, stroke_fill="black"); y += int(86*sc)
        if st["footer"] and st["footer_text"] and lay["footer_pos"] != "off":
            d.text((W//2, H - int(110*sc)), st["footer_text"], font=font(max(20,int(38*sc))),
                   fill=parse_hex(st["cover_accent_color"]), anchor="ma")
        canvas.save(out, quality=90)
    except ImportError:
        shutil.copy(frame, out)
    frame.unlink(missing_ok=True)

def posting_md(clips, platform, src_name):
    tags = {"shorts": "#Shorts #viral #clips", "reels": "#reels #viral #clips",
            "tiktok": "#fyp #viral #clips"}.get(platform, "#viral #clips")
    out = [f"# {BRAND} — Posting Pack\n", f"Source: `{src_name}` · Platform: {platform}\n"]
    for c in clips:
        out += [f"## Clip {c['index']}: {c['title']}",
                f"- File: `{c['file']}` · Cover: `{c['cover']}` · SRT: `{c.get('srt','')}`",
                f"- Source time: {c['start']:.1f}s–{c['end']:.1f}s · Score: {c['score']}/100 "
                f"({'; '.join(c['reasons'])})",
                f"\n**Title:** {c['title']}",
                f"\n**Description:** {c['title']} — full moment in the clip. "
                f"Made with {BRAND}.",
                f"\n**Hashtags:** {tags} #KriZenLabs\n"]
    return "\n".join(out)

def _ytdlp_cmd():
    ytdlp = next((p for p in YTDLP_CANDIDATES if Path(p).exists()), None)
    return [str(ytdlp)] if ytdlp else [sys.executable, "-m", "yt_dlp"]

def _timed(timings, key, fn):
    t0 = time.time()
    out = fn()
    timings[key] = round(time.time() - t0, 1)
    return out

def url_metadata(url):
    r = subprocess.run(_ytdlp_cmd() + ["--dump-single-json", "--skip-download",
                                       "--no-warnings", url],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("video info nahi mili — link check karo. "
                           "Age-gated/private hai to file direct do. "
                           f"({(r.stderr or '')[-200:]})")
    d = json.loads(r.stdout)
    return {"title": d.get("title") or url, "duration": float(d.get("duration") or 0),
            "width": d.get("width") or 1920, "height": d.get("height") or 1080}

def fetch_captions(url, work, caption_lang):
    """Fast mode: YouTube captions -> words, or None if unavailable."""
    langs = {"hinglish": "hi.*,en.*", "hindi": "hi.*,en.*",
             "english": "en.*,hi.*"}.get(caption_lang, "hi.*,en.*")
    for old in work.glob("subs.*"):
        old.unlink()
    r = subprocess.run(_ytdlp_cmd() + ["--skip-download", "--write-auto-subs",
                                       "--write-subs", "--sub-langs", langs,
                                       "--sub-format", "json3/vtt",
                                       "--no-warnings",
                                       "-o", str(work / "subs"), url],
                       capture_output=True, text=True)
    files = sorted(work.glob("subs.*"),
                   key=lambda p: (0 if ".hi" in p.name else 1, p.name))
    if caption_lang == "english":
        files.sort(key=lambda p: (0 if ".en" in p.name else 1, p.name))
    for f in files:
        try:
            words = parse_json3_subs(f) if f.suffix == ".json3" \
                else parse_vtt_subs(f)
        except Exception:
            continue
        if len(words) >= 10:
            print(f"Captions: {f.name} se {len(words)} words (whisper skip)")
            return words
    print("Captions: YouTube par nahi mile — audio par whisper chalega")
    return None

def voice_band_series(wav, work, energy_raw, bucket):
    """Raised-voice share: RMS in 300-3400Hz band vs total RMS per bucket."""
    band = work / "audio-voice.wav"
    if not band.exists():
        run(["ffmpeg", "-y", "-v", "error", "-i", wav,
             "-af", "highpass=f=300,lowpass=f=3400", band])
    voice_raw, _ = energy_series(band, bucket, raw=True)
    out = []
    for i, total in enumerate(energy_raw):
        v = voice_raw[i] if i < len(voice_raw) else 0
        out.append(min(1.0, v / total) if total > 0.001 else 0.0)
    return out

def download_section(url, clip, work, idx, pad=2.0):
    """Fast mode: download only the chosen section (+padding)."""
    sec_start = max(0.0, clip["start"] - pad)
    sec_end = clip["end"] + pad
    out = work / f"section-{idx:02d}.mp4"
    if not out.exists():
        run(_ytdlp_cmd() + ["--download-sections",
                            f"*{sec_start:.2f}-{sec_end:.2f}",
                            "--force-keyframes-at-cuts",
                            "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
                            "--merge-output-format", "mp4",
                            "--no-warnings", "-o", str(out), url])
    return out, sec_start

def pipeline(src, outdir, clips_n=3, clip_len=30, mode="vertical", platform="shorts",
             model="base", language=None, cam_crop=None, style=None,
             layout=None, settings=None, speed="auto", min_len=None,
             max_len=None, cam_auto=False, caption_lang="auto", mix="balanced"):
    if style is None or layout is None:
        style, layout, _, _ = resolve_settings({"mode": mode})
    W, H = output_size(layout)
    is_url = bool(re.match(r"https?://", str(src)))
    timings, t_all = {}, time.time()
    print(f"Style: {style['name']} · format {layout['format']} {W}x{H} · "
          f"layout {layout['layout']} · captions {style['caption_color']} "
          f"size={style['caption_size']} words={style['words_per_caption']} "
          f"· mix={mix} caption-lang={caption_lang}")
    outdir = Path(outdir).expanduser(); work = outdir / "work"
    outdir.mkdir(parents=True, exist_ok=True); work.mkdir(exist_ok=True)
    # stale-cache guard: same outdir, different source -> drop old caches
    marker = work / ".source-id"
    if marker.exists() and marker.read_text().strip() != str(src):
        print("Output folder mein purane source ka cache hai — saaf kar raha hoon")
        for pat in ("audio.wav", "audio-voice.wav", "transcript-*.json",
                    "subs.*", "fast-audio.*", "section-*.mp4", "source.mp4"):
            for f in work.glob(pat):
                f.unlink()
    marker.write_text(str(src))

    # ---- decide fast vs deep ----
    meta = None
    if is_url:
        meta = _timed(timings, "metadata_s", lambda: url_metadata(src))
        print(f"Video: {meta['title']} · {meta['duration']:.0f}s")
    fast = speed == "fast" or (speed == "auto" and is_url
                               and meta and meta["duration"] > 600)
    print(f"Mode: {'FAST (audio-first, sirf chosen sections download)' if fast else 'DEEP (full video)'}"
          + (" — 10min se lamba URL, auto-fast" if fast and speed == "auto" else ""))
    whisper_lang = language or {"hinglish": "hi", "hindi": "hi",
                                "english": "en"}.get(caption_lang)

    video = None
    if fast and is_url:
        duration = meta["duration"]
        src_size = (meta["width"], meta["height"])
        audio = work / "fast-audio.m4a"
        if not audio.exists():
            _timed(timings, "audio_download_s", lambda: run(
                _ytdlp_cmd() + ["-f", "ba/bestaudio/b", "--no-warnings",
                                "-o", str(audio), src]))
        wav = _timed(timings, "audio_extract_s",
                     lambda: extract_wav(audio, work))
        words = _timed(timings, "captions_s",
                       lambda: fetch_captions(src, work, caption_lang))
        if words is None:
            tr = _timed(timings, "transcribe_s",
                        lambda: transcribe(wav, work, model, whisper_lang))
            words = tr.get("words", [])
    else:
        video = _timed(timings, "ingest_s", lambda: ingest(src, work))
        info = probe(video)
        duration, src_size = info["duration"], (info["width"], info["height"])
        print(f"Source: {video} · {duration:.1f}s · {src_size[0]}x{src_size[1]}")
        if not info["has_audio"]:
            raise RuntimeError("source has no audio track — cannot score/transcribe.")
        if info["audio_duration"] and info["audio_duration"] < duration - 3:
            raise RuntimeError(f"source audio is truncated ({info['audio_duration']:.1f}s of "
                               f"{duration:.1f}s video) — re-download/replace the file.")
        wav = extract_wav(video, work)
        # local fast path: sidecar .srt beside the file skips whisper
        words = None
        if fast and not is_url:
            sidecar = Path(src).expanduser().with_suffix(".srt")
            if sidecar.exists():
                words = parse_vtt_subs(sidecar)
                print(f"Captions: sidecar {sidecar.name} se {len(words)} words")
        if words is None:
            tr = _timed(timings, "transcribe_s",
                        lambda: transcribe(wav, work, model, whisper_lang))
            words = tr.get("words", [])
    print(f"Transcript: {len(words)} words")
    words = transform_words(words, caption_lang)
    if caption_lang == "hindi" and layout["caption_font"] == "DejaVu Sans" \
            and any(has_devanagari(w["word"]) for w in words[:50]):
        layout = {**layout, "caption_font": "Noto Sans Devanagari"}
        print("Caption font: Noto Sans Devanagari (Hindi text ke liye)")

    # ---- score + snap ----
    def _score():
        energy, bucket = energy_series(wav)
        jumps = voice = None
        if fast:
            jumps = energy_jumps(energy, bucket)
            try:
                raw, _ = energy_series(wav, bucket, raw=True)
                voice = voice_band_series(wav, work, raw, bucket)
            except Exception as e:
                print(f"voice-band skip ({e})")
        target = max(10, min(clip_len, duration))
        picked, _ = score_windows(words, energy, bucket, duration, target,
                                  mix=mix, jumps=jumps, voice=voice)
        return picked
    picked = _timed(timings, "scoring_s", _score)
    picked = sorted(picked, key=lambda x: -x["score"])[:clips_n]
    lo = min_len or max(5, clip_len * 0.6)
    hi = max_len or max(clip_len * 1.4, lo)
    sentences = sentences_from_words(words)
    picked = [snap_clip(c, sentences, lo, hi, duration) for c in picked]
    picked.sort(key=lambda x: x["start"])
    for c in picked:
        print(f"Moment {c['start']:.1f}-{c['end']:.1f}s "
              f"({c['end']-c['start']:.1f}s) score={c['score']} "
              f"({'; '.join(c['reasons'])})")

    # ---- facecam auto-detect ----
    if cam_auto and layout["layout"] in ("split", "facecam-corner",
                                         "facecam-full"):
        probe_src = video
        if probe_src is None:  # fast URL: use first section once downloaded
            probe_src, _ = download_section(src, picked[0], work, 1)
        box = _timed(timings, "cam_auto_s",
                     lambda: detect_facecam(probe_src, probe(probe_src)["duration"]
                                            if video else picked[0]["end"]
                                            - picked[0]["start"] + 4, work))
        if box:
            layout = {**layout, "cam_crop": ",".join(map(str, box)),
                      "cam_crop_tuple": box}

    # ---- render chosen clips ----
    results = []
    for i, clip in enumerate(picked, 1):
        title = make_title(clip["text"], i)
        if caption_lang == "hinglish":
            title = hinglish(title)
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or f"clip-{i}"
        fname, cover, srt = f"{i:02d}_{slug}.mp4", f"{i:02d}_{slug}.jpg", f"{i:02d}_{slug}.srt"
        print(f"[{i}/{len(picked)}] {clip['start']:.1f}-{clip['end']:.1f}s "
              f"score={clip['score']} title={title!r}")
        if fast and is_url:
            section, sec_start = _timed(
                timings, f"section{i}_download_s",
                lambda: download_section(src, clip, work, i))
            rclip = {**clip, "start": clip["start"] - sec_start,
                     "end": clip["end"] - sec_start}
            rwords = [{**w, "start": w["start"] - sec_start,
                       "end": w["end"] - sec_start} for w in words]
            rsrc, rsize = section, src_size
            info_s = probe(section)
            if info_s["width"]:
                rsize = (info_s["width"], info_s["height"])
        else:
            rclip, rwords, rsrc, rsize = clip, words, video, src_size
        _timed(timings, f"render{i}_s", lambda: render(
            rsrc, rclip, title, rwords, outdir / fname, mode, style=style,
            layout=layout, src_size=rsize))
        make_cover(rsrc, rclip, title, outdir / cover, style, layout)
        write_srt(outdir / srt, words, clip, style["words_per_caption"],
                  uppercase=False)
        results.append({"index": i, "title": title, "file": fname,
                        "cover": cover, "srt": srt,
                        **{k: clip[k] for k in ("start", "end", "score", "reasons")}})
    (outdir / "POSTING.md").write_text(posting_md(results, platform, Path(str(src)).name))
    timings["total_s"] = round(time.time() - t_all, 1)
    print(f"Timings: {timings}")
    manifest = {"brand": BRAND, "source": str(src), "mode": mode, "platform": platform,
                "speed": "fast" if fast else "deep", "mix": mix,
                "caption_lang": caption_lang, "timings": timings,
                "style": style,
                "layout": {k: v for k, v in layout.items()
                           if k != "cam_crop_tuple"},
                "settings": settings, "clips": results}
    (outdir / "clips.json").write_text(json.dumps(manifest, indent=2))
    print(f"Done: {len(results)} clip(s) in {outdir}")
    return manifest


def main():
    ap = argparse.ArgumentParser(
        prog="krizenlabs-autoclip", description=BRAND + " v1.3 — style, "
        "format aur layout sab customize karo; apna look --save-template "
        "se save karo, --template se dobara use karo.")
    ap.add_argument("input", help="video URL (YouTube etc.) or local file path")
    ap.add_argument("-o", "--out", default="autoclip-output")
    ap.add_argument("-n", "--clips", type=int, default=None)
    ap.add_argument("--clip-len", type=float, default=None)
    ap.add_argument("--mode", choices=["vertical", "gaming", "landscape"],
                    default=None,
                    help="shortcut: vertical=9:16 blur-fill, gaming=split, "
                         "landscape=16:9 (default vertical)")
    ap.add_argument("--platform", choices=["shorts", "reels", "tiktok"],
                    default=None)
    ap.add_argument("--model", default=None,
                    help="whisper model: tiny/base/small/medium")
    ap.add_argument("--language", default=None, help="e.g. en, hi (default: auto)")
    g = ap.add_argument_group("speed / moment picking (v1.3)")
    g.add_argument("--fast", dest="speed", action="store_const", const="fast",
                   default=None,
                   help="audio-first: captions/audio se moments chuno, sirf "
                        "chosen sections download karo (lambe URL ke liye)")
    g.add_argument("--deep", dest="speed", action="store_const", const="deep",
                   help="poora video download karke process karo")
    g.add_argument("--mix", choices=["balanced", "action", "dialogue"],
                   default=None,
                   help="moment style: balanced, action (energy/loudness), "
                        "dialogue (baat-cheet/hook words)")
    g.add_argument("--min-len", type=float, default=None,
                   help="clip kam se kam itne seconds (sentence par snap)")
    g.add_argument("--max-len", type=float, default=None,
                   help="clip zyada se zyada itne seconds (sentence par snap)")
    g.add_argument("--cam-auto", action="store_true", default=None,
                   help="facecam box khud dhoondo (YuNet face detect; "
                        "na mile to manual --cam-crop)")
    g.add_argument("--caption-lang",
                   choices=["auto", "hinglish", "hindi", "english"],
                   default=None,
                   help="hinglish=Hindi Roman mein, hindi=Devanagari, "
                        "english=English captions")

    g = ap.add_argument_group("templates (apna look save/load karo)")
    g.add_argument("--template", default=None,
                   help="saved template ka naam (templates/NAME.json)")
    g.add_argument("--save-template", default=None,
                   help="current settings templates/NAME.json mein save karo "
                        "(phir clip bhi banta hai)")

    g = ap.add_argument_group("format")
    g.add_argument("--format", choices=list(FORMATS), default=None,
                   help="9:16=1080x1920, 16:9=1920x1080, 1:1=1080x1080, "
                        "4:5=1080x1350, 4:3=1440x1080")
    g.add_argument("--size", default=None,
                   help="custom size WxH, e.g. 1080x1350 (format ko override)")

    g = ap.add_argument_group("streamer layout / position / sizing")
    g.add_argument("--layout", choices=list(LAYOUTS), default=None,
                   help="blur-fill, split (gameplay upar + facecam neeche), "
                        "facecam-corner (chhota cam box), gameplay-full, "
                        "facecam-full")
    g.add_argument("--cam-pos", choices=list(CAM_POSITIONS), default=None,
                   help="facecam box ki position (facecam-corner layout)")
    g.add_argument("--cam-size", type=float, default=None,
                   help="facecam box width, output width ka %% (10-90, e.g. 40)")
    g.add_argument("--cam-crop", default=None,
                   help="source mein facecam kahan hai: x,y,w,h fractions "
                        "(default 0.68,0.62,0.32,0.38 = bottom-right corner)")
    g.add_argument("--cam-border-color", default=None, help="hex, e.g. #FF7A1A")
    g.add_argument("--cam-border-width", type=int, default=None,
                   help="facecam border px (0-20, 0=koi border nahi)")
    g.add_argument("--cam-rounded", choices=["on", "off"], default=None,
                   help="facecam box ke corners rounded")
    g.add_argument("--split-ratio", default=None,
                   help="split layout mein gameplay height %% — 60 ya 60/40")
    g.add_argument("--fit", choices=["fill", "fit"], default=None,
                   help="fill=crop karke bhardo, fit=poora video dikhao")
    g.add_argument("--zoom", type=float, default=None,
                   help="main video zoom %% (50-300, default 100)")
    g.add_argument("--pos-x", type=float, default=None,
                   help="reframe focal point X %% (0=left, 50=centre, 100=right)")
    g.add_argument("--pos-y", type=float, default=None,
                   help="reframe focal point Y %% (0=top, 50=centre, 100=bottom)")
    g.add_argument("--blur", type=float, default=None,
                   help="blur background intensity 0-50 (default 40)")

    g = ap.add_argument_group("style presets (styles.json mein colors edit karo)")
    g.add_argument("--style", default=None,
                   help="krizenlabs (default), neon-gaming, bold-yellow, "
                        "minimal-white, podcast-clean")
    g.add_argument("--style-file", default=None,
                   help="apni styles.json ka path (default: autoclip.py ke paas)")

    g = ap.add_argument_group("captions")
    g.add_argument("--caption-color", default=None, help="hex, e.g. #FFD400")
    g.add_argument("--caption-size", choices=["s", "m", "l", "xl"], default=None)
    g.add_argument("--caption-pos", choices=["bottom", "middle"], default=None)
    g.add_argument("--caption-y", type=float, default=None,
                   help="caption position, neeche se %% (0-100; 16=default "
                        "bottom, 30=thoda upar, 50=beech mein)")
    g.add_argument("--words-per-caption", type=int, choices=[1, 2, 3, 5],
                   default=None)
    g.add_argument("--caption-bg", choices=["on", "off"], default=None,
                   help="captions ke peeche pill/background")
    g.add_argument("--caption-bg-color", default=None, help="hex, e.g. #000000")
    g.add_argument("--caption-bg-opacity", type=float, default=None,
                   help="pill opacity %% (0-100)")
    g.add_argument("--caption-outline-width", type=int, default=None,
                   help="caption outline px (0-12)")
    g.add_argument("--caption-uppercase", choices=["on", "off"], default=None)
    g.add_argument("--caption-font", choices=list(CAPTION_FONTS), default=None,
                   help="installed fonts: " + ", ".join(CAPTION_FONTS))

    g = ap.add_argument_group("title & footer")
    g.add_argument("--title-pos", choices=["top", "bottom", "off"], default=None)
    g.add_argument("--title-size", choices=["s", "m", "l", "xl"], default=None)
    g.add_argument("--title-bar", choices=["on", "off"], default=None,
                   help="off = plain title text, peeche coloured bar nahi")
    g.add_argument("--footer", choices=["on", "off"], default=None)
    g.add_argument("--footer-pos", default=None,
                   help="bottom-left, bottom-right, bottom-center, "
                        "top-right, off")
    g.add_argument("--footer-size", choices=["s", "m", "l", "xl"], default=None)
    g.add_argument("--footer-text", default=None,
                   help='footer text, e.g. "@YourChannel"')
    g.add_argument("--heading-seconds", type=float, default=None,
                   help="title/heading kitne seconds dikhe phir fade ho "
                        "(2-60; default poori clip)")
    g.add_argument("--brand-color", default=None,
                   help="hex; footer + cover accent color set karta hai")
    a = ap.parse_args()
    onoff = lambda v: None if v is None else v == "on"
    explicit = {
        "mode": a.mode, "platform": a.platform, "clips": a.clips,
        "clip_len": a.clip_len, "model": a.model, "language": a.language,
        "format": a.format, "size": a.size, "layout": a.layout,
        "cam_pos": a.cam_pos, "cam_size": a.cam_size, "cam_crop": a.cam_crop,
        "cam_border_color": a.cam_border_color,
        "cam_border_width": a.cam_border_width,
        "cam_rounded": onoff(a.cam_rounded), "split_ratio": a.split_ratio,
        "fit": a.fit, "zoom": a.zoom, "pos_x": a.pos_x, "pos_y": a.pos_y,
        "blur": a.blur, "style": a.style,
        "caption_color": a.caption_color, "caption_size": a.caption_size,
        "caption_pos": a.caption_pos, "caption_y": a.caption_y,
        "words_per_caption": a.words_per_caption,
        "caption_bg": onoff(a.caption_bg),
        "caption_bg_color": a.caption_bg_color,
        "caption_bg_opacity": a.caption_bg_opacity,
        "caption_outline_width": a.caption_outline_width,
        "caption_uppercase": onoff(a.caption_uppercase),
        "caption_font": a.caption_font, "title_pos": a.title_pos,
        "title_size": a.title_size, "title_bar": onoff(a.title_bar),
        "footer": onoff(a.footer), "footer_pos": a.footer_pos,
        "footer_size": a.footer_size, "footer_text": a.footer_text,
        "brand_color": a.brand_color, "heading_seconds": a.heading_seconds,
        "speed": a.speed, "min_len": a.min_len, "max_len": a.max_len,
        "cam_auto": True if a.cam_auto else None,
        "caption_lang": a.caption_lang, "mix": a.mix,
    }
    try:
        style, layout, run_opts, flat = resolve_settings(
            explicit, template_name=a.template, style_file=a.style_file)
        if a.save_template:
            p = save_template(a.save_template, flat)
            print(f"Template saved: {p}  (dobara use: --template "
                  f"{a.save_template})")
        pipeline(a.input, a.out, run_opts["clips"], run_opts["clip_len"],
                 run_opts["mode"], run_opts["platform"], run_opts["model"],
                 run_opts["language"], style=style, layout=layout,
                 settings=flat, speed=run_opts["speed"],
                 min_len=run_opts["min_len"], max_len=run_opts["max_len"],
                 cam_auto=run_opts["cam_auto"],
                 caption_lang=run_opts["caption_lang"], mix=run_opts["mix"])
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr); sys.exit(1)

if __name__ == "__main__":
    main()
