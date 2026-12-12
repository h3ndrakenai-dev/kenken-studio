#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""visual.py — storyboard.json -> images/Sxx.jpg (gambar sinematik per scene).

Model gambar (env MODEL_IMAGE):
  gemini-3.1-flash-image     = Nano Banana 2   -> murah/cepat, PAKAI INI untuk 20-35 scene
  gemini-3-pro-image         = Nano Banana Pro -> kualitas tertinggi (boros kredit)
Kalau gambar gagal, scene tetap jalan: rakit.py isi visual gradient (lavfi) biar
video tetap utuh — render tidak boleh batal cuma karena 1 gambar.

  python3 engine/visual.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_gemini as g

MODEL_IMAGE = os.environ.get("MODEL_IMAGE", "gemini-3.1-flash-image")
JOB = os.environ.get("JOB", "jobs/current")
RATIO = os.environ.get("IMAGE_RATIO", "16:9")
STYLE = os.environ.get(
    "IMAGE_STYLE",
    "cinematic horror documentary still, Indonesian setting, low key lighting, "
    "heavy fog, muted teal and deep red palette, film grain, 35mm lens, shallow "
    "depth of field, no text, no watermark, no recognizable real faces, no gore")


def main():
    sb = json.load(open(os.path.join(JOB, "storyboard.json"), encoding="utf-8"))
    d = os.path.join(JOB, "images")
    os.makedirs(d, exist_ok=True)
    scenes = sb["scenes"]
    made = skip = fail = 0
    print("visual %d scene | model=%s" % (len(scenes), MODEL_IMAGE))
    for n, s in enumerate(scenes, 1):
        sid = s.get("id_scene") or "S%02d" % n
        out = os.path.join(d, sid + ".jpg")
        if os.path.isfile(out) and os.path.getsize(out) > 5000:
            s["_img"] = os.path.relpath(out, JOB)
            skip += 1
            continue
        base = s.get("prompt_visual") or "empty abandoned place at night, fog, empty room"
        prompt = "%s. %s. Aspect ratio %s." % (base, STYLE, RATIO)
        try:
            blob, mime = g.grab_image(g.generate(MODEL_IMAGE, prompt, 0.9, 4096,
                                                 modalities=["IMAGE"]))
            open(out, "wb").write(blob)
            s["_img"] = os.path.relpath(out, JOB)
            made += 1
            print("  %s OK %6.1fKB" % (sid, os.path.getsize(out) / 1024.0))
        except Exception as e:
            s["_img_error"] = str(e)[:150]
            fail += 1
            print("  %s gagal: %s" % (sid, str(e)[:120]))
        json.dump(sb, open(os.path.join(JOB, "storyboard.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    ok = sum(1 for s in scenes
             if s.get("_img") and os.path.isfile(os.path.join(JOB, s["_img"])))
    print("VISUAL: %d baru | %d sudah ada | %d gagal | %d terpakai" % (made, skip, fail, ok))


if __name__ == "__main__":
    main()
