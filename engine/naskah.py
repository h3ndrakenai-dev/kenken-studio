#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""naskah.py — JUDUL -> storyboard.json (scene + narasi + prompt visual + SEO).

Pakai:
  JUDUL="Kampung yang Hilang dari Peta" MENIT=22 EPISODE=EP01 python3 engine/naskah.py

Alur (pola dicuri dari AI-Content-Studio: bertahap, checkpoint, hemat model):
  1) outline : judul -> 4-6 babak + target kata
  2) naskah  : tiap babak -> scene {narasi, kartu_teks, prompt_visual}
  3) QA      : scene kependekan digabung, kepanjangan dipecah (guardrail)
  4) metadata: judul YouTube, deskripsi, tag, chapter, prompt thumbnail
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_gemini as g

MODEL_SCRIPT = os.environ.get("MODEL_SCRIPT", "gemini-4-hydrogen")
MODEL_SCENE = os.environ.get("MODEL_SCENE", MODEL_SCRIPT)
MODEL_META = os.environ.get("MODEL_META", "gemini-3.8-flash-lite")
MENIT = float(os.environ.get("MENIT", "22"))
WPM = float(os.environ.get("WORDS_PER_MIN", "150"))
NADA = os.environ.get("NADA", "horor dokumenter, mencekam, serius, tidak lebay")
CHANNEL = os.environ.get("CHANNEL", "DUNIA_MK")
HANDLE = os.environ.get("HANDLE", "@dunia_mk")
JOB = os.environ.get("JOB", "jobs/current")
MAXS = int(os.environ.get("MAX_SCENE_SEC", "16"))
MINS = float(os.environ.get("MIN_SCENE_SEC", "4.5"))

SYSTEM = ("Kamu penulis naskah video horor Indonesia untuk channel %s. Gaya: %s. "
          "Narator satu orang (Riko). Bahasa Indonesia baku-lugas, kalimat pendek "
          "biar enak dibaca TTS. Dilarang menyebut merek dagang, dilarang unsur "
          "seksual, dilarang hasutan kekerasan nyata. Hormati: hook 3 detik pertama, "
          "open loop, jeda mencekam, CTA singkat di akhir."
          % (CHANNEL, NADA))


def save(name, obj):
    os.makedirs(JOB, exist_ok=True)
    p = os.path.join(JOB, name)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    print("  ditulis %s" % p)
    return p


def outline(judul):
    total = int(MENIT * WPM)
    q = ("Buat kerangka video panjang %.0f menit (~%d kata narasi) dari JUDUL ini:\n%s\n\n"
         "Balas HANYA JSON bentuk:\n"
         "{\"logline\":\"satu kalimat\",\"hooks\":\"3 kalimat hook\",\n"
         " \"babak\":[{\"judul\":\"...\",\"ringkas\":\"apa yang terjadi\",\n"
         "\"words\":%d,\"teaser\":\"kalimat penutup yang bikin penasaran\"}]}\n\n"
         "Syarat: 4-6 babak, total kata semua babak = %d (+/- 10%%). Babak pertama "
         "harus memakai hook terkuat. Babak terakhir ada refleksi + CTA."
         % (MENIT, total, judul, total // 5, total))
    d = g.grab_json(g.generate(MODEL_SCRIPT, q, 0.9, 4096, SYSTEM, True))
    if not d.get("babak"):
        raise g.GeminiError("outline tidak punya babak")
    return d


def scenes_for(o, bab, idx, n_bab, judul):
    prev = ("Kalimat terakhir babak sebelumnya: %r"
            % o["babak"][idx - 1].get("teaser", "")) if idx else \
        "Ini babak pertama: buka dengan hook yang nyambung ke judul."
    nxt = ("Babak berikutnya: %s" % o["babak"][idx + 1]["judul"]) if idx + 1 < n_bab \
        else "Ini babak penutup: akhiri refleksi + ajakan subscribe 1 kalimat."
    q = ("JUDUL VIDEO: %s\nBABAK %d/%d: %s\nISI: %s\nPANJANG NARASI BABAK INI: %d kata\n\n"
         "%s\n%s\n\n"
         "Tulis naskah babak ini dan PECAH jadi scene. Balas HANYA JSON:\n"
         "{\"scenes\":[{\"narasi\":\"teks yang dibacakan\",\n"
         "\"kartu_teks\":\"maks 4 kata, label di layar\",\n"
         "\"prompt_visual\":\"deskripsi gambar sinematik 16:9, bahasa Inggris\",\n"
         "\"mood\":\"gelap|kabut|dalam|merah|kosong\"}]}\n\n"
         "Aturan: 1 scene = 1-2 kalimat pendek (8-28 kata). Jangan ada newline di dalam "
         "string JSON. Jangan pakai nomor scene. prompt_visual harus konkret: lokasi, "
         "objek, cahaya, jam, lensa. TANPA teks tertulis di dalam gambar, TANPA wajah "
         "orang nyata yang bisa dikenali."
         % (judul, idx + 1, n_bab, bab["judul"], bab.get("ringkas", ""),
            int(bab.get("words", 600)), prev, nxt))
    out = (g.grab_json(g.generate(MODEL_SCENE, q, 0.85, 8192, SYSTEM, True)).get("scenes")
           or [])
    for s in out:
        s["bagian"] = bab["judul"]
        for k in ("narasi", "kartu_teks", "prompt_visual"):
            s[k] = re.sub(r"\s+", " ", str(s.get(k, ""))).strip()
        s["kartu_teks"] = s["kartu_teks"][:40]
    return out


def qa(scenes):
    """Guardrail ritme (pola DirectorGuardrails): jangan ada scene 1 detik."""
    fixed, warn = [], []
    for i, s in enumerate(scenes, 1):
        if not s.get("narasi"):
            warn.append("#%d narasi kosong -> dibuang" % i)
            continue
        d = len(s["narasi"].split()) / WPM * 60.0
        if d < MINS and fixed:
            fixed[-1]["narasi"] = (fixed[-1]["narasi"].rstrip(".") + ". " +
                                   s["narasi"]).strip()
            warn.append("#%d digabung ke sebelumnya" % i)
            continue
        if d > MAXS:
            parts = [p.strip() for p in re.split(r"(?<=[.!?]) ", s["narasi"]) if p.strip()]
            if len(parts) > 1:
                mid = max(1, len(parts) // 2)
                a, b = " ".join(parts[:mid]), " ".join(parts[mid:])
                s1 = dict(s)
                s1["narasi"] = a
                s2 = dict(s)
                s2["narasi"] = b
                s2["kartu_teks"] = ""
                fixed += [s1, s2]
                warn.append("#%d dipecah jadi 2" % i)
                continue
        fixed.append(s)
    return fixed, warn


def metadata(judul, o, scenes):
    total = sum(len(s["narasi"].split()) for s in scenes) / WPM * 60.0
    bab, t = [], 0.0
    for s in scenes:
        d = len(s["narasi"].split()) / WPM * 60.0
        if not bab or s["bagian"] != bab[-1]["judul"]:
            bab.append({"judul": s["bagian"], "t": round(t, 1)})
        t += d
    q = ("Video: %r (%.0f menit). Logline: %s\nBabak: %s\n\n"
         "Balas HANYA JSON:\n{\"title_judul_youtube\":\"maks 95 karakter, bikin penasaran, "
         "tidak bohong\",\"deskripsi\":\"3 paragraf + disclaimer + ajakan subscribe\","
         "\"tags\":[15 tag],\"thumbnail_prompt\":\"prompt gambar 16:9 tanpa teks\","
         "\"kategori\":\"Film\",\"made_for_kids\":false}"
         % (judul, total, o.get("logline", ""), "; ".join(b["judul"] for b in bab)))
    d = g.grab_json(g.generate(MODEL_META, q, 0.7, 2048, SYSTEM, True))
    d["durasi_detik"] = int(round(total))
    d["bab"] = bab
    d["chapters"] = ["%d:%02d %s" % (int(b["t"]) // 60, int(b["t"]) % 60, b["judul"][:38])
                     for b in bab if b["t"] < total - 30]
    return d


def main():
    judul = (os.environ.get("JUDUL") or (sys.argv[1] if len(sys.argv) > 1 else "")).strip()
    if not judul:
        sys.exit("JUDUL kosong — set env JUDUL atau kirim sebagai argumen")
    ep = os.environ.get("EPISODE", "EP")
    print("naskah: %r | target %.0f menit | model %s" % (judul, MENIT, MODEL_SCRIPT))
    ck = os.path.join(JOB, "storyboard.json")
    if os.path.isfile(ck) and os.environ.get("REGEN") != "1":
        print("  storyboard.json sudah ada -> dipakai (REGEN=1 untuk bikin baru)")
        return
    o = outline(judul)
    print("  %d babak | %s" % (len(o["babak"]), str(o.get("logline", ""))[:90]))
    scenes = []
    for i, bab in enumerate(o["babak"]):
        got, warn = qa(scenes_for(o, bab, i, len(o["babak"]), judul))
        print("  babak %d %r -> %d scene%s" % (i + 1, bab["judul"][:26], len(got),
                                               ((" | " + "; ".join(warn[:3])) if warn else "")))
        scenes += got
    for i, s in enumerate(scenes, 1):
        s["id_scene"] = "S%02d" % i
    words = sum(len(s["narasi"].split()) for s in scenes)
    sb = {"project": "%s_%s" % (ep, re.sub(r"[^A-Za-z0-9]+", "_", judul)[:40]),
          "episodetitle": judul, "episodenum": ep,
          "channel": CHANNEL, "handle": HANDLE,
          "logline": o.get("logline", ""), "estimenarasi": words,
          "targetdurasi_menit": round(words / WPM, 1),
          "babak": [{"judul": b["judul"], "words": b.get("words")} for b in o["babak"]],
          "scenes": scenes, "seo": metadata(judul, o, scenes), "model": MODEL_SCRIPT}
    save("storyboard.json", sb)
    save("seo.json", sb["seo"])
    print("SELESAI naskah: %d scene | %d kata | ~%.1f menit"
          % (len(scenes), words, words / WPM))


if __name__ == "__main__":
    main()
