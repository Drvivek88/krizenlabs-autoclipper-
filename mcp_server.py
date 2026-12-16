#!/usr/bin/env python3
"""Minimal MCP-style stdio server: agents can call make_clips.

Speaks newline-delimited JSON-RPC (initialize / tools/list / tools/call).
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).parent
TOOL = {"name": "make_clips",
        "description": "KriZenLabs AutoClip by Dr. Vivek: turn a video URL/local file "
                       "into scored vertical clips with captions, covers, POSTING.md",
        "inputSchema": {"type": "object", "required": ["input", "out"],
                        "properties": {"input": {"type": "string"},
                                       "out": {"type": "string"},
                                       "clips": {"type": "integer", "default": 3},
                                       "mode": {"type": "string", "default": "vertical"},
                                       "format": {"type": "string", "default": "9:16",
                                                  "enum": ["9:16", "16:9", "1:1",
                                                           "4:5", "4:3"]},
                                       "layout": {"type": "string",
                                                  "enum": ["blur-fill", "split",
                                                           "facecam-corner",
                                                           "gameplay-full",
                                                           "facecam-full"]},
                                       "template": {"type": "string"},
                                       "style": {"type": "string", "default": "krizenlabs",
                                                 "enum": ["krizenlabs", "neon-gaming",
                                                          "bold-yellow", "minimal-white",
                                                          "podcast-clean"]}}}}

def handle(req):
    m = req.get("method")
    if m == "initialize":
        return {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                "serverInfo": {"name": "krizenlabs-autoclip", "version": "1.2.0"}}
    if m == "tools/list":
        return {"tools": [TOOL]}
    if m == "tools/call":
        a = req["params"].get("arguments", {})
        cmd = [sys.executable, str(ROOT / "autoclip.py"), a["input"],
               "-o", a["out"], "-n", str(a.get("clips", 3)),
               "--mode", a.get("mode", "vertical"),
               "--format", a.get("format", "9:16"),
               "--style", a.get("style", "krizenlabs")]
        if a.get("layout"):
            cmd += ["--layout", a["layout"]]
        if a.get("template"):
            cmd += ["--template", a["template"]]
        r = subprocess.run(cmd, capture_output=True, text=True)
        text = r.stdout[-2000:] if r.returncode == 0 else r.stderr[-2000:]
        return {"content": [{"type": "text", "text": text}],
                "isError": r.returncode != 0}
    return {"error": f"unknown method {m}"}

for line in sys.stdin:
    if line.strip():
        req = json.loads(line)
        print(json.dumps({"jsonrpc": "2.0", "id": req.get("id"),
                          "result": handle(req)}), flush=True)
