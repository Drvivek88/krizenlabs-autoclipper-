#!/usr/bin/env python3
"""Whisper worker — run with the venv python that has faster-whisper."""
import json, sys
from faster_whisper import WhisperModel

wav, out, model = sys.argv[1], sys.argv[2], sys.argv[3]
language = sys.argv[4] if len(sys.argv) > 4 else None
m = WhisperModel(model, device="cpu", compute_type="int8")
segments, info = m.transcribe(wav, language=language, word_timestamps=True,
                              vad_filter=False, beam_size=1)
words, segs = [], []
for s in segments:
    segs.append({"start": s.start, "end": s.end, "text": s.text.strip()})
    for w in s.words or []:
        words.append({"word": w.word.strip(), "start": round(w.start, 3),
                      "end": round(w.end, 3)})
json.dump({"language": info.language, "words": words, "segments": segs},
          open(out, "w"))
print(f"transcribed {len(words)} words ({info.language})")
