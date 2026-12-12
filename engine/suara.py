#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""suara.py — storyboard.json -> audio/Sxx.wav + durations.json.

Model TTS (env MODEL_TTS): gemini-3.8-flash-tts / gemini-3.8-flash-lite-tts.
Voice (env VOICE): default "Riko" (suara hasil clone/desain di AI Studio). Kalau
API menolak, engine coba prebuilt (env TTS_FALLBACK_VOICE: Charon/Kore/Fenrir/Orus),
lalu edge-tts gratis kalau diaktifkan (TTS_FALLBACK=edge).

  VOICE=Riko python3 engine/suara.py
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_gemini as g

MODEL_TTS = os.environ.get("MODEL_TTS", "gemini-3.8-flash-tts")
VOICE = os.environ.get("VOICE", "Riko")
FALLBACK_VOICE = os.environ.get("TTS_FALLBACK_VOICE", "Charon")
STYLE = os.environ.get("TTS_STYLE", "naratif horor, tenang, yakin, agak berat, pelan")
JOB = os.environ.get("JOB", "jobs/current")
FALLBACK = os.environ.get("TTS_FALLBACK", "edge")
EDGE_VOICE = os.environ.get("EDGE_VOICE", "id-ID-ArdiNeural")


def dur(path):
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return round(float(p.stdout.strip() or 0), 3)
    except Exception:
        return 0.0


def edge_tts(text, out):
    """VO gratis cadangan (Microsoft Edge) — tidak makan kredit Gemini."""
    if not shutil.which("edge-tts"):
        return False
    try:
        p = subprocess.run(["edge-tts", "--voice", EDGE_VOICE, "--text", text,
                            "--write-media", out], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, timeout=240)
        return p.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 1000
    except Exception:
        return False


def main():
    sb = json.load(open(os.path.join(JOB, "storyboard.json"), encoding="utf-8"))
    adir = os.path.join(JOB, "audio")
    os.makedirs(adir, exist_ok=True)
    dfile = os.path.join(JOB, "durations.json")
    done = json.load(open(dfile, encoding="utf-8")) if os.path.isfile(dfile) else {}
    scenes = sb["scenes"]
    print("VO %d scene | voice=%r | model=%s" % (len(scenes), VOICE, MODEL_TTS))
    for n, s in enumerate(scenes, 1):
        sid = s.get("id_scene") or "S%02d" % n
        out = os.path.join(adir, "%s.wav" % sid)
        if os.path.isfile(out) and os.path.getsize(out) > 2000 and sid in done:
            continue
        text = s["narasi"]
        try:
            blob, _ = g.talk(MODEL_TTS, text, VOICE, STYLE, FALLBACK_VOICE)
            open(out, "wb").write(blob)
        except Exception as e:
            note = str(e)[:120]
            if FALLBACK == "edge" and edge_tts(text, out):
                note += " -> edge-tts"
            else:
                print("  %s GAGAL: %s" % (sid, note))
                s["_vo_error"] = note
                json.dump(sb, open(os.path.join(JOB, "storyboard.json"), "w",
                                   encoding="utf-8"), ensure_ascii=False, indent=2)
                continue
        d = dur(out) or (len(text.split()) / 2.5)
        done[sid] = round(d, 3)
        print("  %s %5.1fs %s" % (sid, d, os.path.basename(out)))
        json.dump(done, open(dfile, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(done, open(dfile, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("VO SELESAI: %d/%d scene | total %.1f menit"
          % (len(done), len(scenes), sum(done.values()) / 60))
    if not done:
        sys.exit("semua VO gagal — cek GEMINI_API_KEY, MODEL_TTS, atau nama VOICE")


if __name__ == "__main__":
    main()
