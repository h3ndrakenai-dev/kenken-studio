#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""visual.py — storyboard.json -> images/Sxx.jpg (gambar sinematik per scene).

Image generation uses Gemini Interactions API with Nano Banana 2.1.
Default output: one 16:9 JPEG per scene, matching the Flow configuration requested
for the studio's image generation (model, aspect ratio and output count).
"""
import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_gemini as g

MODEL_IMAGE = os.environ.get("MODEL_IMAGE", "gemini-nano-banana-2.1")
JOB = os.environ.get("JOB", "jobs/current")
RATIO = os.environ.get("IMAGE_RATIO", "16:9")
IMAGE_SIZE = os.environ.get("IMAGE_SIZE", "1K")
OUTPUT_COUNT = int(os.environ.get("IMAGE_COUNT", "1"))
STYLE = os.environ.get(
    "IMAGE_STYLE",
    "cinematic horror documentary still, Indonesian setting, low key lighting, "
    "heavy fog, muted teal and deep red palette, film grain, 35mm lens, shallow "
    "depth of field, no text, no watermark, no recognizable real faces, no gore")


def generate_image(prompt):
    """Call the official Gemini Interactions API and return its image bytes."""
    if OUTPUT_COUNT != 1:
        raise ValueError("IMAGE_COUNT harus 1 untuk satu gambar per scene")
    payload = {
        "model": MODEL_IMAGE,
        "input": prompt,
        "response_format": {
            "type": "image",
            "mime_type": "image/jpeg",
            "aspect_ratio": RATIO,
            "image_size": IMAGE_SIZE,
        },
    }
    response = g.post_json("/interactions", payload)
    output = response.get("output_image") or {}
    data = output.get("data")
    if data:
        return base64.b64decode(data)
    # Preserve compatibility with Interactions responses exposing image blocks
    # in their model_output steps.
    for step in response.get("steps", []):
        if step.get("type") != "model_output":
            continue
        for item in step.get("content", []):
            if item.get("type") == "image" and item.get("data"):
                return base64.b64decode(item["data"])
    raise RuntimeError("API tidak mengembalikan output_image")


def main():
    sb = json.load(open(os.path.join(JOB, "storyboard.json"), encoding="utf-8"))
    d = os.path.join(JOB, "images")
    os.makedirs(d, exist_ok=True)
    scenes = sb["scenes"]
    made = skip = fail = 0
    print("visual %d scene | model=%s | ratio=%s | outputs/scene=%d"
          % (len(scenes), MODEL_IMAGE, RATIO, OUTPUT_COUNT))
    for n, s in enumerate(scenes, 1):
        sid = s.get("id_scene") or "S%02d" % n
        out = os.path.join(d, sid + ".jpg")
        if os.path.isfile(out) and os.path.getsize(out) > 5000:
            s["_img"] = os.path.relpath(out, JOB)
            skip += 1
            continue
        base = s.get("prompt_visual") or "empty abandoned place at night, fog, empty room"
        prompt = "%s. %s. Compose as a cinematic 16:9 landscape image." % (base, STYLE)
        try:
            blob = generate_image(prompt)
            with open(out, "wb") as f:
                f.write(blob)
            s["_img"] = os.path.relpath(out, JOB)
            made += 1
            print("  %s OK %6.1fKB" % (sid, os.path.getsize(out) / 1024.0))
        except Exception as e:
            s["_img_error"] = str(e)[:150]
            fail += 1
            print("  %s gagal: %s" % (sid, str(e)[:120]))
        with open(os.path.join(JOB, "storyboard.json"), "w", encoding="utf-8") as f:
            json.dump(sb, f, ensure_ascii=False, indent=2)
    ok = sum(1 for s in scenes
             if s.get("_img") and os.path.isfile(os.path.join(JOB, s["_img"])))
    print("VISUAL: %d baru | %d sudah ada | %d gagal | %d terpakai"
          % (made, skip, fail, ok))


if __name__ == "__main__":
    main()
