#!/usr/bin/env python3
"""KriZenLabs AutoClip by Dr. Vivek — local web UI (stdlib only, v1.2).

Grouped customization: Format / Streamer Layout / Style / Captions /
Title & Footer / Templates. Every control maps to an autoclip.py flag;
named templates save/load through templates/NAME.json.
"""
import json, re, subprocess, sys, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
import autoclip as A  # style/layout/template validation + resolution

JOBS_DIR = ROOT / "jobs"; JOBS_DIR.mkdir(exist_ok=True)
jobs = {}

PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>KriZenLabs AutoClip by Dr. Vivek</title><style>
body{font-family:system-ui;background:#0a192f;color:#e6edf3;margin:0;padding:24px}
h1{color:#fff}h1 span{color:#ff7a1a}.card{background:#112240;border-radius:14px;
padding:20px;max-width:820px;margin:16px auto}input,select{width:100%;padding:11px;
margin:6px 0 14px;border-radius:8px;border:1px solid #233554;background:#0a192f;color:#fff;
box-sizing:border-box}
button{background:#ff7a1a;color:#fff;border:0;padding:12px 26px;border-radius:8px;
font-weight:700;cursor:pointer}button.alt{background:#233554}
video{width:220px;border-radius:10px;margin:6px}
.row{display:flex;gap:12px}.row>div{flex:1}small{color:#8892b0}
input[type=color]{height:44px;padding:4px}input[type=checkbox]{width:auto}
input[type=range]{padding:0}h3{color:#ff7a1a;margin:22px 0 4px;
border-top:1px solid #233554;padding-top:16px}.val{color:#ff7a1a;font-weight:700}
</style></head><body>
<div class=card><h1>KriZenLabs <span>AutoClip</span> by Dr. Vivek</h1>
<p><small>Link ya local video do — best moments ready-to-post clips banenge,
captions + cover + posting copy ke saath. Format, layout, streamer cam,
captions — sab customize karo, apna look template mein save karo.
100% local, no subscription.</small></p>
<label>Video link or local file path</label>
<input id=src placeholder="https://youtube.com/watch?v=... or /path/video.mp4">
<div class=row><div><label>Mode (shortcut)</label><select id=mode>
<option value=vertical>Vertical 9:16</option>
<option value=gaming>Gaming split-screen</option>
<option value=landscape>Landscape 16:9</option></select></div>
<div><label>Platform</label><select id=platform><option>shorts</option>
<option>reels</option><option>tiktok</option></select></div>
<div><label>Clips</label><select id=n><option>1</option><option selected>3</option>
<option>5</option></select></div></div>

<h3>Speed &amp; Moments</h3>
<div class=row><div><label>Speed mode</label><select id=speed>
<option value=auto>Auto (10min+ URL = Fast)</option>
<option value=fast>Fast (audio-first, sirf sections download)</option>
<option value=deep>Deep (poora video download)</option></select></div>
<div><label>Moment mix</label><select id=mix>
<option value=balanced>Balanced</option>
<option value=action>Action (energy/loudness)</option>
<option value=dialogue>Dialogue (baat-cheet)</option></select></div>
<div><label>Caption language</label><select id=caption_lang>
<option value=auto>Auto</option><option value=hinglish>Hinglish (Roman Hindi)</option>
<option value=hindi>Hindi (Devanagari)</option>
<option value=english>English</option></select></div></div>
<div class=row><div><label>Clip min length (seconds)</label>
<input type=number id=min_len min=5 max=180 placeholder="e.g. 20"></div>
<div><label>Clip max length (seconds)</label>
<input type=number id=max_len min=5 max=300 placeholder="e.g. 45"></div>
<div><label>Facecam auto-detect</label>
<label><small><input type=checkbox id=cam_auto> Streamer cam khud dhoondo
(na mile to manual crop)</small></label></div></div>

<h3>1 · Format — kis size mein banana hai</h3>
<div class=row><div><label>Format</label><select id=format>
<option value="">Mode jaisa</option><option value="9:16">9:16 vertical (1080×1920)</option>
<option value="16:9">16:9 landscape (1920×1080)</option>
<option value="1:1">1:1 square (1080×1080)</option>
<option value="4:5">4:5 portrait (1080×1350)</option>
<option value="4:3">4:3 (1440×1080)</option></select></div>
<div><label>Custom size (optional, format ko override karega)</label>
<input id=size placeholder="1080x1350"></div></div>

<h3>2 · Streamer Layout — position / sizing</h3>
<div class=row><div><label>Layout</label><select id=layout>
<option value="">Mode jaisa</option>
<option value=blur-fill>Blur-fill (video beech mein, blur background)</option>
<option value=split>Split (gameplay upar + facecam neeche)</option>
<option value=facecam-corner>Facecam corner (chhota cam box)</option>
<option value=gameplay-full>Gameplay full screen</option>
<option value=facecam-full>Facecam full screen</option></select></div>
<div><label>Facecam position</label><select id=cam_pos>
<option value=bottom-right>Bottom-right</option><option value=bottom-left>Bottom-left</option>
<option value=top-right>Top-right</option><option value=top-left>Top-left</option>
<option value=top-center>Top-center</option><option value=bottom-center>Bottom-center</option>
</select></div></div>
<div class=row><div><label>Facecam size <span class=val id=cam_size_val></span>% width</label>
<input type=range id=cam_size min=10 max=90 value=35></div>
<div><label>Split ratio — gameplay height <span class=val id=split_ratio_val></span>%</label>
<input type=range id=split_ratio min=10 max=90 value=60></div></div>
<div class=row><div><label>Facecam source crop (x,y,w,h)</label>
<input id=cam_crop value="0.68,0.62,0.32,0.38"></div>
<div><label>Cam border color</label><input type=color id=cam_border_color value="#ff7a1a"></div>
<div><label>Cam border <span class=val id=cam_border_width_val></span>px</label>
<input type=range id=cam_border_width min=0 max=20 value=4></div>
<div><label>Cam rounded corners</label><select id=cam_rounded>
<option value=off>Off</option><option value=on>On</option></select></div></div>
<div class=row><div><label>Main video fit</label><select id=fit>
<option value="">Layout jaisa</option><option value=fill>Fill (crop karke bharo)</option>
<option value=fit>Fit (poora video dikhao)</option></select></div>
<div><label>Zoom <span class=val id=zoom_val></span>%</label>
<input type=range id=zoom min=50 max=300 value=100></div>
<div><label>Blur background <span class=val id=blur_val></span></label>
<input type=range id=blur min=0 max=50 value=40></div></div>
<div class=row><div><label>Reframe X <span class=val id=pos_x_val></span>% (0=left 100=right)</label>
<input type=range id=pos_x min=0 max=100 value=50></div>
<div><label>Reframe Y <span class=val id=pos_y_val></span>% (0=top 100=bottom)</label>
<input type=range id=pos_y min=0 max=100 value=50></div></div>

<h3>3 · Style preset</h3>
<div class=row><div><label>Style preset</label><select id=style_preset>
<option value=krizenlabs>KriZenLabs (navy/orange)</option>
<option value=neon-gaming>Neon Gaming</option>
<option value=bold-yellow>Bold Yellow</option>
<option value=minimal-white>Minimal White</option>
<option value=podcast-clean>Podcast Clean</option></select></div>
<div><label>Brand color</label><input type=color id=brand_color value="#ff7a1a">
<label><small><input type=checkbox id=use_brand_color> Apna brand color use karo</small></label></div></div>

<h3>4 · Captions</h3>
<div class=row><div><label>Caption color</label><input type=color id=caption_color value="#ffffff">
<label><small><input type=checkbox id=use_caption_color> Apna color use karo
(untick = preset ka)</small></label></div>
<div><label>Caption size</label><select id=caption_size>
<option value="">Preset jaisa</option><option value=s>Chhota (S)</option>
<option value=m>Medium (M)</option><option value=l>Bada (L)</option>
<option value=xl>Bahut bada (XL)</option></select></div>
<div><label>Font</label><select id=caption_font>
<option>DejaVu Sans</option><option>DejaVu Serif</option><option>DejaVu Sans Mono</option>
<option>Liberation Sans</option><option>Liberation Serif</option>
<option>Noto Sans</option><option>Noto Sans Devanagari</option></select></div></div>
<div class=row><div><label>Caption position</label><select id=caption_pos>
<option value="">Preset jaisa</option><option value=bottom>Neeche (bottom)</option>
<option value=middle>Beech mein (middle)</option></select></div>
<div><label>Words per caption</label><select id=words_per_caption>
<option value="">Preset jaisa</option><option>1</option><option>2</option>
<option>3</option><option>5</option></select></div>
<div><label>Uppercase captions</label><select id=caption_uppercase>
<option value=on>On (AAISE)</option><option value=off>Off (jaise bola)</option></select></div></div>
<div class=row><div><label>Caption height — neeche se <span class=val id=caption_y_val></span>%</label>
<input type=range id=caption_y min=0 max=100 value=16>
<label><small><input type=checkbox id=use_caption_y> Ye height use karo
(position select ko override karega)</small></label></div>
<div><label>Outline width <span class=val id=caption_outline_width_val></span>px</label>
<input type=range id=caption_outline_width min=0 max=12 value=4>
<label><small><input type=checkbox id=use_caption_outline> Apni outline use karo</small></label></div></div>
<div class=row><div><label>Caption background pill</label><select id=caption_bg>
<option value=off>Off</option><option value=on>On</option></select></div>
<div><label>Pill color</label><input type=color id=caption_bg_color value="#000000"></div>
<div><label>Pill opacity <span class=val id=caption_bg_opacity_val></span>%</label>
<input type=range id=caption_bg_opacity min=0 max=100 value=60></div></div>

<h3>5 · Title &amp; Footer</h3>
<div class=row><div><label>Title position</label><select id=title_pos>
<option value=top>Upar (top)</option><option value=bottom>Neeche (bottom)</option>
<option value=off>Off (title nahi)</option></select></div>
<div><label>Title size</label><select id=title_size>
<option value=s>Chhota</option><option value=m selected>Medium</option>
<option value=l>Bada</option><option value=xl>Bahut bada</option></select></div>
<div><label>Title bar</label><select id=title_bar>
<option value="">Preset jaisa</option><option value=on>On (coloured bar)</option>
<option value=off>Off (sirf text)</option></select></div></div>
<div class=row><div><label>Footer</label><select id=footer_toggle>
<option value="">Preset jaisa</option><option value=on>On</option>
<option value=off>Off</option></select></div>
<div><label>Footer position</label><select id=footer_pos>
<option value=bottom-center>Bottom-center</option>
<option value=bottom-left>Bottom-left</option>
<option value=bottom-right>Bottom-right</option>
<option value=top-right>Top-right</option><option value=off>Off</option></select></div>
<div><label>Footer size</label><select id=footer_size>
<option value=s>Chhota</option><option value=m selected>Medium</option>
<option value=l>Bada</option><option value=xl>Bahut bada</option></select></div></div>
<div class=row><div><label>Heading kitne seconds dikhe (2-60, khaali = poori clip)</label>
<input type=number id=heading_seconds min=2 max=60 placeholder="e.g. 5"></div></div>
<label>Footer text</label><input id=footer_text
value="KriZenLabs AutoClip by Dr. Vivek" placeholder="@YourChannel">

<h3>6 · Templates — apna look save / load karo</h3>
<div class=row><div><label>Template naam</label>
<input id=template_name placeholder="my-gaming-look"></div>
<div><label>&nbsp;</label><button class=alt onclick=saveTemplate()>Template save karo</button></div>
<div><label>Saved template</label><select id=template_list></select></div>
<div><label>&nbsp;</label><button class=alt onclick=loadTemplate()>Template load karo</button></div></div>
<p id=template_status><small></small></p>

<button onclick=start()>Make clips</button><p id=status></p><div id=out></div></div>
<script>
const $=id=>document.getElementById(id);
document.querySelectorAll('input[type=range]').forEach(r=>{
 const show=()=>{const s=$(r.id+'_val');if(s)s.textContent=r.value};
 r.addEventListener('input',show);show()});
function collect(){return {mode:$('mode').value,platform:$('platform').value,
clips:+$('n').value,format:$('format').value,size:$('size').value.trim(),
layout:$('layout').value,cam_pos:$('cam_pos').value,cam_size:+$('cam_size').value,
split_ratio:+$('split_ratio').value,cam_crop:$('cam_crop').value.trim(),
cam_border_color:$('cam_border_color').value,
cam_border_width:+$('cam_border_width').value,cam_rounded:$('cam_rounded').value,
fit:$('fit').value,zoom:+$('zoom').value,blur:+$('blur').value,
pos_x:+$('pos_x').value,pos_y:+$('pos_y').value,
style:$('style_preset').value,
brand_color:$('use_brand_color').checked?$('brand_color').value:'',
caption_color:$('use_caption_color').checked?$('caption_color').value:'',
caption_size:$('caption_size').value,caption_font:$('caption_font').value,
caption_pos:$('caption_pos').value,words_per_caption:$('words_per_caption').value,
caption_uppercase:$('caption_uppercase').value,
caption_y:$('use_caption_y').checked?+$('caption_y').value:'',
caption_outline_width:$('use_caption_outline').checked?+$('caption_outline_width').value:'',
caption_bg:$('caption_bg').value,caption_bg_color:$('caption_bg_color').value,
caption_bg_opacity:+$('caption_bg_opacity').value,
title_pos:$('title_pos').value,title_size:$('title_size').value,
title_bar:$('title_bar').value,footer:$('footer_toggle').value,
footer_pos:$('footer_pos').value,footer_size:$('footer_size').value,
speed:$('speed').value,mix:$('mix').value,caption_lang:$('caption_lang').value,
min_len:$('min_len').value,max_len:$('max_len').value,
cam_auto:$('cam_auto').checked?'on':'',
heading_seconds:$('heading_seconds').value,
footer_text:$('footer_text').value}}
function setVal(id,v){const e=$(id);if(!e||v===undefined||v===null)return;
 if(typeof v==='boolean')v=v?'on':'off';e.value=v;
 e.dispatchEvent(new Event('input'))}
function applySettings(s){setVal('mode',s.mode);setVal('platform',s.platform);
 setVal('n',s.clips);setVal('format',s.format);setVal('size',s.size||'');
 setVal('layout',s.layout);setVal('cam_pos',s.cam_pos);setVal('cam_size',s.cam_size);
 setVal('split_ratio',s.split_ratio);setVal('cam_crop',s.cam_crop);
 setVal('cam_border_color',s.cam_border_color);
 setVal('cam_border_width',s.cam_border_width);setVal('cam_rounded',s.cam_rounded);
 setVal('fit',s.fit);setVal('zoom',s.zoom);setVal('blur',s.blur);
 setVal('pos_x',s.pos_x);setVal('pos_y',s.pos_y);setVal('style_preset',s.style);
 if(s.brand_color){setVal('brand_color',s.brand_color);$('use_brand_color').checked=true}
 if(s.caption_color){setVal('caption_color',s.caption_color);$('use_caption_color').checked=true}
 setVal('caption_size',s.caption_size);setVal('caption_font',s.caption_font);
 setVal('caption_pos',s.caption_pos);setVal('words_per_caption',s.words_per_caption);
 setVal('caption_uppercase',s.caption_uppercase);
 if(s.caption_y!==null&&s.caption_y!==undefined){setVal('caption_y',s.caption_y);
  $('use_caption_y').checked=true}
 if(s.caption_outline_width!==null&&s.caption_outline_width!==undefined){
  setVal('caption_outline_width',s.caption_outline_width);
  $('use_caption_outline').checked=true}
 setVal('caption_bg',s.caption_bg);setVal('caption_bg_color',s.caption_bg_color);
 setVal('caption_bg_opacity',s.caption_bg_opacity);
 setVal('title_pos',s.title_pos);setVal('title_size',s.title_size);
 setVal('title_bar',s.title_bar);setVal('footer_toggle',s.footer);
 setVal('footer_pos',s.footer_pos);setVal('footer_size',s.footer_size);
 setVal('footer_text',s.footer_text);setVal('speed',s.speed);
 setVal('mix',s.mix);setVal('caption_lang',s.caption_lang);
 setVal('min_len',s.min_len);setVal('max_len',s.max_len);
 $('cam_auto').checked=!!s.cam_auto;setVal('heading_seconds',s.heading_seconds)}
async function refreshTemplates(){const j=await (await fetch('/api/templates')).json();
 $('template_list').innerHTML=j.templates.map(t=>`<option>${t}</option>`).join('')
 ||'<option value="">(koi template nahi)</option>'}
async function saveTemplate(){const name=$('template_name').value.trim();
 const r=await fetch('/api/templates',{method:'POST',
 headers:{'Content-Type':'application/json'},
 body:JSON.stringify({name:name,settings:collect()})});const j=await r.json();
 $('template_status').textContent=j.error?('Error: '+j.error)
 :('Template save ho gaya: '+j.name);refreshTemplates()}
async function loadTemplate(){const name=$('template_list').value;if(!name)return;
 const j=await (await fetch('/api/templates/'+name)).json();
 if(j.error){$('template_status').textContent='Error: '+j.error;return}
 applySettings(j.settings);$('template_name').value=name;
 $('template_status').textContent='Template load ho gaya: '+name}
refreshTemplates();
async function start(){const s=$('status');s.textContent='Starting…';
 const cfg=collect();cfg.input=$('src').value;
 const r=await fetch('/api/jobs',{method:'POST',
 headers:{'Content-Type':'application/json'},body:JSON.stringify(cfg)});
 const j=await r.json();if(j.error){s.textContent='Error: '+j.error;return}poll(j.id)}
async function poll(id){const s=$('status');
 const j=await (await fetch('/api/jobs/'+id)).json();
 s.textContent='Status: '+j.status+(j.error?' — '+j.error:'');
 if(j.status==='running')return setTimeout(()=>poll(id),3000);
 if(j.status==='done'){$('out').innerHTML=j.clips.map(c=>
 `<div><video controls src="/files/${id}/${c.file}"></video>
 <p><b>${c.title}</b><br><small>Score ${c.score}/100 · ${c.reasons.join(', ')}</small><br>
 <a style=color:#ff7a1a href="/files/${id}/${c.file}" download>Download clip</a> ·
 <a style=color:#ff7a1a href="/files/${id}/${c.cover}" download>Cover</a></p></div>`).join('')
 +`<p><a style=color:#ff7a1a href="/files/${id}/POSTING.md">POSTING.md (titles + hashtags)</a></p>`}}
</script></body></html>"""

# UI field -> autoclip.py flag. Values are validated by autoclip.resolve_settings
# before a job starts, so bad input fails fast with a clear error.
FLAG_MAP = {
    "format": "--format", "size": "--size", "layout": "--layout",
    "cam_pos": "--cam-pos", "cam_size": "--cam-size", "cam_crop": "--cam-crop",
    "cam_border_color": "--cam-border-color",
    "cam_border_width": "--cam-border-width", "cam_rounded": "--cam-rounded",
    "split_ratio": "--split-ratio", "fit": "--fit", "zoom": "--zoom",
    "pos_x": "--pos-x", "pos_y": "--pos-y", "blur": "--blur",
    "style": "--style", "brand_color": "--brand-color",
    "caption_color": "--caption-color", "caption_size": "--caption-size",
    "caption_font": "--caption-font", "caption_pos": "--caption-pos",
    "words_per_caption": "--words-per-caption",
    "caption_uppercase": "--caption-uppercase", "caption_y": "--caption-y",
    "caption_outline_width": "--caption-outline-width",
    "caption_bg": "--caption-bg", "caption_bg_color": "--caption-bg-color",
    "caption_bg_opacity": "--caption-bg-opacity",
    "title_pos": "--title-pos", "title_size": "--title-size",
    "title_bar": "--title-bar", "footer": "--footer",
    "footer_pos": "--footer-pos", "footer_size": "--footer-size",
    "footer_text": "--footer-text",
    "heading_seconds": "--heading-seconds",
    "mix": "--mix", "caption_lang": "--caption-lang",
    "min_len": "--min-len", "max_len": "--max-len",
}
BOOL_KEYS = {"cam_rounded", "caption_bg", "caption_uppercase", "title_bar",
             "footer"}

def explicit_settings(cfg):
    """UI JSON -> explicit settings dict for autoclip.resolve_settings."""
    out = {}
    for k in list(FLAG_MAP) + ["mode", "platform", "clips", "speed",
                               "cam_auto"]:
        v = cfg.get(k)
        if v is None or v == "":
            continue
        if k in BOOL_KEYS and isinstance(v, str):
            v = v == "on"
        if k == "cam_auto":
            v = v in (True, "on", "true")
        out[k] = v
    if "footer_text" in out:
        out["footer_text"] = str(out["footer_text"])[:80]
    return out

def settings_args(cfg):
    args = []
    if cfg.get("speed") == "fast":
        args.append("--fast")
    elif cfg.get("speed") == "deep":
        args.append("--deep")
    if cfg.get("cam_auto") in (True, "on", "true"):
        args.append("--cam-auto")
    for k, flag in FLAG_MAP.items():
        v = cfg.get(k)
        if v is None or v == "":
            continue
        if isinstance(v, bool):
            v = "on" if v else "off"
        args += [flag, str(v)]
    return args

def run_job(jid, cfg):
    out = JOBS_DIR / jid
    try:
        A.resolve_settings(explicit_settings(cfg))  # validate first
        subprocess.run([sys.executable, str(ROOT / "autoclip.py"), cfg["input"],
                        "-o", str(out), "-n", str(cfg.get("clips", 3)),
                        "--mode", cfg.get("mode", "vertical"),
                        "--platform", cfg.get("platform", "shorts")]
                       + settings_args(cfg),
                       check=True, capture_output=True, text=True)
        jobs[jid] = {"status": "done",
                     "clips": json.loads((out / "clips.json").read_text())["clips"]}
    except subprocess.CalledProcessError as e:
        jobs[jid] = {"status": "failed",
                     "error": (e.stderr or e.stdout or str(e))[-500:]}
    except Exception as e:
        jobs[jid] = {"status": "failed", "error": str(e)[-500:]}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_body(self, body, ctype="application/json", code=200):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", len(b)); self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.path == "/":
            return self.send_body(PAGE, "text/html")
        if self.path == "/api/templates":
            names = sorted(p.stem for p in A.templates_dir().glob("*.json"))
            return self.send_body(json.dumps({"templates": names}))
        if self.path.startswith("/api/templates/"):
            name = unquote(self.path[len("/api/templates/"):])
            try:
                return self.send_body(json.dumps(
                    {"name": name, "settings": A.load_template(name)}))
            except Exception as e:
                return self.send_body(json.dumps({"error": str(e)}), code=404)
        if self.path.startswith("/api/jobs/"):
            jid = self.path.split("/")[-1]
            return self.send_body(json.dumps(jobs.get(jid, {"status": "unknown"})))
        if self.path.startswith("/files/"):
            rel = unquote(self.path[len("/files/"):])
            p = (JOBS_DIR / rel).resolve()
            if JOBS_DIR.resolve() in p.parents and p.is_file():
                ct = {".mp4": "video/mp4", ".jpg": "image/jpeg"}.get(p.suffix, "text/plain")
                return self.send_body(p.read_bytes(), ct)
            return self.send_body("not found", "text/plain", 404)
        self.send_body("not found", "text/plain", 404)
    def do_POST(self):
        try:
            cfg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        except Exception:
            return self.send_body(json.dumps({"error": "bad JSON"}), code=400)
        if self.path == "/api/templates":
            try:
                _, _, _, flat = A.resolve_settings(
                    explicit_settings(cfg.get("settings") or {}))
                A.save_template(cfg.get("name") or "", flat)
                return self.send_body(json.dumps({"name": cfg["name"]}))
            except Exception as e:
                return self.send_body(json.dumps({"error": str(e)}), code=400)
        if self.path != "/api/jobs":
            return self.send_body("not found", "text/plain", 404)
        if not cfg.get("input"):
            return self.send_body(json.dumps({"error": "input required"}), code=400)
        try:
            A.resolve_settings(explicit_settings(cfg))
        except Exception as e:
            return self.send_body(json.dumps({"error": str(e)}), code=400)
        jid = uuid.uuid4().hex[:10]
        jobs[jid] = {"status": "running"}
        threading.Thread(target=run_job, args=(jid, cfg), daemon=True).start()
        self.send_body(json.dumps({"id": jid}))

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"KriZenLabs AutoClip by Dr. Vivek UI: http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
