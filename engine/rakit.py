#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rakit.py — storyboard.json + durations.json + images/ -> manifest.json (buat render.py).

Ini jembatan yang bikin Kenken Studio otomatis: hasil AI disusun jadi manifest yang
dimengerti mesin render, lengkap dengan:
  - durasi scene = durasi VO asli (jadi subtitle pas, bukan tebak-tebakan)
  - kartu teks jadi "visual.label" (label di layar)
  - subtitle dibakar dari naskah (preset overlay lewat env OVERLAY)
  - end-card channel, backsound drone generated, watermark
  - metadata.json (judul/deskripsi/tag/chapter) buat upload YouTube
"""
import json
import os

JOB = os.environ.get("JOB", "jobs/current")
OVERLAY = os.environ.get("OVERLAY", "cinematic")
ENDCARD = os.environ.get("ENDCARD", "bounce")
WIDTH = int(os.environ.get("WIDTH", "1920"))
HEIGHT = int(os.environ.get("HEIGHT", "1080"))
FPS = float(os.environ.get("FPS", "30"))
BS_VOL = float(os.environ.get("BACKSOUND_VOL", "18"))        # persen
WATERMARK = os.environ.get("WATERMARK", "DUNIA_MK")
PAD = float(os.environ.get("SCENE_PAD", "0.35"))             # napas sesudah VO


def pick_img(sid):
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        p = os.path.join(JOB, "images", sid + ext)
        if os.path.isfile(p) and os.path.getsize(p) > 5000:
            return p
    return None


def pick_wav(sid):
    for ext in (".wav", ".mp3", ".m4a"):
        p = os.path.join(JOB, "audio", sid + ext)
        if os.path.isfile(p) and os.path.getsize(p) > 2000:
            return p
    return None


def main():
    sb = json.load(open(os.path.join(JOB, "storyboard.json"), encoding="utf-8"))
    df = os.path.join(JOB, "durations.json")
    dur = json.load(open(df, encoding="utf-8")) if os.path.isfile(df) else {}
    scenes, t = [], 0.0
    for n, s in enumerate(sb["scenes"], 1):
        sid = s.get("id_scene") or "S%02d" % n
        img, wav = pick_img(sid), pick_wav(sid)
        d = float(dur.get(sid) or 0.0)
        if d <= 0:
            d = max(3.0, len(s["narasi"].split()) / 2.5)
        if img:
            vis = {"src": os.path.relpath(img, JOB), "type": "image",
                   "zoom": 1.12, "grain": 7}
        else:
            vis = {"type": "gradient", "palette": "horror", "speed": 0.05}
        if s.get("kartu_teks"):
            vis["label"] = s["kartu_teks"]
        sc = {"i": n, "text": s["narasi"], "visual": vis,
              "vo": os.path.relpath(wav, JOB) if wav else None,
              "dur": round(d + (PAD if wav else 0.0), 3)}
        sc["start"], sc["end"] = round(t, 3), round(t + sc["dur"], 3)
        t = sc["end"]
        scenes.append(sc)
    man = {
        "base_dir": JOB,
        "project": sb.get("project", "KENKEN"),
        "watermark": WATERMARK,
        "overlay_template": OVERLAY,
        "output": {"width": WIDTH, "height": HEIGHT, "fps": FPS, "aspect": "16:9"},
        "scenes": scenes,
        "backsound": {"src": "generated:horror_drone", "volume": BS_VOL},
        "endscreen": {"channel": sb.get("channel", "DUNIA_MK"),
                      "handle": sb.get("handle", "@dunia_mk"),
                      "effect": ENDCARD, "dur": 3.4},
        "seo": sb.get("seo", {}),
    }
    with open(os.path.join(JOB, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=2)
    seo = sb.get("seo", {})
    with open(os.path.join(JOB, "metadata.json"), "w", encoding="utf-8") as fh:
        json.dump({"title": seo.get("title_judul_youtube") or sb.get("episodetitle", ""),
                   "description": (seo.get("deskripsi", "") + "\n\n" +
                                   "\n".join(seo.get("chapters", []))).strip(),
                   "tags": seo.get("tags", []), "category": seo.get("kategori", "Film"),
                   "madeForKids": bool(seo.get("made_for_kids", False)),
                   "thumbnail_prompt": seo.get("thumbnail_prompt", ""),
                   "duration_s": int(round(t)), "file": "final.mp4"},
                  fh, ensure_ascii=False, indent=2)
    nvo = sum(1 for s in scenes if s["vo"])
    nimg = sum(1 for s in scenes if s["visual"]["type"] == "image")
    print("manifest : %s" % os.path.join(JOB, "manifest.json"))
    print("scene    : %d | VO %d | gambar %d | gradient %d"
          % (len(scenes), nvo, nimg, len(scenes) - nimg))
    print("durasi   : %dm%02ds (%.1f menit) | endcard %s | overlay %s"
          % (int(t) // 60, int(t) % 60, t / 60, ENDCARD, OVERLAY))
    print("judul    : %r" % (seo.get("title_judul_youtube") or "")[:70])


if __name__ == "__main__":
    main()
