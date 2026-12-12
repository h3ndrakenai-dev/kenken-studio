#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mini-Slendro — M1 RENDER ENGINE (cloud FFmpeg)
Manifest JSON (pola §F.4 BRIEF-SLENDRO-RESULT) -> MP4 1080p H.264 + AAC + faststart.

Yang dilakukan:
  1. baca + validasi manifest (tiap scene WAJIB punya "visual", durasi konsisten)
  2. visual tiap scene: lavfi (placeholder) / gambar (zoompan) / video
  3. subtitle: .srt dari field "sub", atau dibuat otomatis dari "text" -> .ass + burn
  4. end-card channel (@dunia_mk) dengan efek bounce | blur_focus | wipe | none
  5. audio: VO per scene di-pad ke durasi scene, concat, di-mix backsound (volume %)
  6. mux final + faststart, lalu verifikasi pakai ffprobe + decode test -> report.json

Pakai:  python3 render.py manifests/EP_TEST_01.json [--keep-work] [--dry-run]
Deps  : ffmpeg/ffprobe (5.1+, libass + libx264 + aac), font DejaVu.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

ARATE = 48000
# semua knob berat bisa diubah lewat env tanpa edit kode:
#   SLENDRO_WIDTH / SLENDRO_HEIGHT   (fallback 1280x720 kalau cloud lemot)
#   SLENDRO_PRESET  veryfast|ultrafast   (segmen)
#   SLENDRO_CRF     16..23
#   SLENDRO_FINAL_PRESET / SLENDRO_FINAL_CRF
#   SLENDRO_THREADS 1..3
THREADS = str(int(os.environ.get("SLENDRO_THREADS", "2")))
OVERLAY_PRESETS = {
    "clean":      dict(fs=0.046, mv=0.085, op=1.00, out=0.00, bord=0, shad=0, align=2, back=0),
    "cinematic":  dict(fs=0.042, mv=0.115, op=0.92, out=0.14, bord=0, shad=6, align=2, back=18),
    "modern_box": dict(fs=0.040, mv=0.100, op=1.00, out=0.00, bord=8, shad=0, align=2, back=140),
    "modern_bottom": dict(fs=0.040, mv=0.070, op=1.00, out=0.00, bord=6, shad=3, align=2, back=110),
}
ENDCARD_EFFECTS = ("bounce", "blur_focus", "wipe", "none")
PALETTES = {
    "horror": ("0x0b0b10", "0x1d0709", "0x33100f"),
    "blood":  ("0x120406", "0x3a0a0d", "0x140203"),
    "cold":   ("0x07101a", "0x132a3d", "0x0a1622"),
    "void":   ("0x000000", "0x0a0a0f", "0x000000"),
    "paper":  ("0x1a1712", "0x2c2419", "0x120f0a"),
}
# backsound tanpa aset eksternal (lavfi), dipakai kalau src diawali "generated:"
BACKSOUND_LAVFI = {
    "generated:horror_drone": ("anoisesrc=color=brown:amplitude=0.55:r=%d:seed=7"
                               ":duration={dur},lowpass=f=210,tremolo=f=0.13:d=0.55"),
    "generated:room_tone":    ("anoisesrc=color=pink:amplitude=0.40:r=%d:seed=3"
                               ":duration={dur},lowpass=f=900,highpass=f=60"),
    "generated:deep_drone":   ("sine=frequency=52:r=%d:duration={dur},"
                               "sine=frequency=78:r=%d:duration={dur},"
                               "amix=inputs=2:duration=longest,volume=0.5"),
}
FONT = "DejaVu Sans"


# ------------------------------------------------------------------ util
def die(msg, code=2):
    sys.stderr.write("ERROR: %s\n" % msg)
    sys.exit(code)


def sh(cmd, quiet=True):
    """Jalankan ffmpeg. Argumen yang diawali '-' otomatis diprefixi.
    threads dibatasi biar aman di cloud 3 vCPU / 6 GB."""
    if cmd and str(cmd[0]).startswith("-"):
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-threads", THREADS] + list(cmd)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        tail = (p.stderr or "").strip().splitlines()
        hint = tail[-1] if tail else ""
        die("gagal: %s\n%s" % (" ".join(cmd[:9]), "\n".join(tail[-18:]) or hint))
    return p.stdout or ""


def ffprobe_json(path):
    return json.loads(sh(["ffprobe", "-v", "error", "-print_format", "json",
                          "-show_format", "-show_streams", path]) or "{}")


def adur(path):
    try:
        return float(ffprobe_json(path)["format"]["duration"])
    except Exception:
        return 0.0


def srt_ts(t):
    t = max(0.0, float(t))
    ms = int(round((t - int(t)) * 1000))
    s = int(t)
    return "%02d:%02d:%02d,%03d" % (s // 3600, s % 3600 // 60, s % 60, ms % 1000 if ms < 1000 else 999)


def ass_ts(t):
    t = max(0.0, float(t))
    cs = int(round((t - int(t)) * 100))
    s = int(t)
    if cs >= 100:
        cs, s = 99, s + 1
    return "%d:%02d:%02d.%02d" % (s // 3600, s % 3600 // 60, s % 60, cs)


def clock(t):
    s = int(round(float(t)))
    return "%02d:%02d" % (s // 60, s % 60)


# ------------------------------------------------------------------ manifest
def load_manifest(path):
    raw = open(path, encoding="utf-8").read()
    try:
        return json.loads(raw)
    except ValueError as e:
        m = re.search(r"line (\d+) column (\d+)", str(e))
        if m:
            ln = int(m.group(1))
            ctx = "\n".join("%4d| %s" % (i + 1, l)
                            for i, l in enumerate(raw.splitlines()[max(0, ln - 3):ln + 1]))
            die("manifest JSON rusak di baris %s (kolom %s):\n%s" % (ln, m.group(2), ctx))
        die("manifest JSON rusak: %s" % e)


def check_strings(obj, where="root"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            check_strings(v, "%s.%s" % (where, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            check_strings(v, "%s[%d]" % (where, i))
    elif isinstance(obj, str) and ("\n" in obj or "\r" in obj):
        die("newline di dalam string manifest pada %s — Slendro menolak JSON begini" % where)


def resolve(p, root):
    if not p:
        return None
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(root, p))


# ------------------------------------------------------------------ validasi
def validate(m, root):
    check_strings(m)
    if not m.get("scenes"):
        die("manifest tidak punya scene")
    out = m.setdefault("output", {})
    W = int(os.environ.get("SLENDRO_WIDTH", out.get("width", 1920)))
    H = int(os.environ.get("SLENDRO_HEIGHT", out.get("height", 1080)))
    out["width"], out["height"] = W - W % 2, H - H % 2
    out["fps"] = float(out.get("fps", 30))
    out["aspect"] = out.get("aspect") or "16:9"
    if out["fps"] not in (24, 25, 30):
        sys.stderr.write("catatan: fps %g bukan 24/25/30, tetap dipakai.\n" % out["fps"])

    if m.get("overlay_template") not in OVERLAY_PRESETS:
        m["overlay_template"] = "modern_bottom"
    es = m.setdefault("endscreen", {})
    es["channel"] = es.get("channel") or (m.get("seo") or {}).get("channel") or "DUNIA_MK"
    es["handle"] = es.get("handle") or "@dunia_mk"
    es["effect"] = es.get("effect") if es.get("effect") in ENDCARD_EFFECTS else "bounce"
    es["dur"] = float(es.get("dur", 3.2))

    bs = m.get("backsound")
    if bs:
        v = float(bs.get("volume", 25))
        bs["volume"] = v / 100.0 if v > 1 else v          # UI pakai persen (25) -> 0.25
        src = bs.get("src") or ""
        if src in BACKSOUND_LAVFI:
            bs["src"], bs["_path"] = src, None
        else:
            bs["_path"] = resolve(src, root)
            if not bs["_path"] or not os.path.isfile(bs["_path"]):
                sys.stderr.write("backsound %r tidak ketemu, dilewati.\n" % src)
                m["backsound"] = None

    t = 0.0
    for i, s in enumerate(m["scenes"], 1):
        s["i"] = int(s.get("i", i))
        if "visual" not in s:
            die("scene #%d tidak punya field \"visual\" (pakai {\"type\":\"none\"} kalau kosong)"
                % s["i"])
        vis = s["visual"] or {"type": "none"}
        vis["_kind"] = ("none" if vis.get("type") in (None, "none", "") else
                        "synth" if str(vis.get("src", "")).startswith("lavfi:") or
                        vis.get("type") == "gradient" else
                        "video" if vis.get("type") == "video" else "image")
        if vis["_kind"] == "synth" and not vis.get("src"):
            vis["type"] = "gradient"
        if vis["_kind"] in ("image", "video"):
            vis["_path"] = resolve(vis.get("src"), root)
            if not vis["_path"] or not os.path.isfile(vis["_path"]):
                sys.stderr.write("visual scene #%d (%s) tidak ketemu -> jadi placeholder.\n"
                                 % (s["i"], vis.get("src")))
                vis["_kind"], vis["type"] = "synth", "gradient"
        s["vo"] = resolve(s.get("vo"), root)
        if s["vo"] and not os.path.isfile(s["vo"]):
            die("scene #%d: file VO tidak ketemu: %s" % (s["i"], s["vo"]))
        vd = adur(s["vo"]) if s["vo"] else 0.0
        s["dur"] = float(s["dur"]) if s.get("dur") else round(vd, 3)
        if not s["dur"] or s["dur"] <= 0:
            die("scene #%d: durasi 0 dan tidak ada VO untuk dihitung" % s["i"])
        if s["vo"] and vd and abs(vd - s["dur"]) > 0.35:
            sys.stderr.write("catatan: scene #%d dur %.2fs vs VO %.2fs (akan di-pad/truncate)\n"
                             % (s["i"], s["dur"], vd))
        s["sub"] = resolve(s.get("sub"), root)
        s.setdefault("text", "")
        s["start"], s["end"] = round(t, 3), round(t + s["dur"], 3)
        t = s["end"]
    m["_total"] = round(t, 3)
    m["_tag"] = re.sub(r"[^A-Za-z0-9_.-]", "_", str(m.get("project") or "render"))[:48]
    return m


# ------------------------------------------------------------------ subtitle
def split_chunks(text, max_chars=42, max_words=7):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    sents = [s.strip() for s in re.findall(r"[^.!?]*[.!?]+|[^.!?]+$", text) if s.strip()]
    out = []
    for sn in sents:
        if len(sn) <= max_chars:
            out.append(sn)
            continue
        w, cur = sn.split(), ""
        for x in w:
            cand = (cur + " " + x).strip()
            if len(cand) > max_chars or len(cur.split()) >= max_words:
                if cur:
                    out.append(cur)
                cur = x
            else:
                cur = cand
        if cur:
            out.append(cur)
    return out


def build_cues(scenes, lead=0.10, tail=0.18):
    """(start,end,teks) global. Prioritas: srt per scene > whisper json > estimasi kata."""
    cues = []
    for s in scenes:
        n = 0.0
        if s.get("sub") and os.path.isfile(s["sub"]):
            loc = parse_srt(s["sub"])
            n = adur(s["sub"]) or loc[-1][1] if loc else 0
            off = s["start"]
            for a, b, t in loc:
                cues.append((off + a, off + min(b, s["dur"]), t))
            continue
        if s.get("whisper") and os.path.isfile(s["whisper"]):
            words = [w for seg in json.load(open(s["whisper"], encoding="utf-8"))["segments"]
                     for w in seg.get("words", [])]
            cues += whisper_cues(words, s["start"], s["dur"])
            continue
        ch = split_chunks(s["text"])
        if not ch:
            continue
        span = max(0.8, s["dur"] - lead - tail)
        tot = sum(max(1, len(c)) for c in ch)
        t0 = s["start"] + lead
        for c in ch:
            d = span * max(1, len(c)) / float(tot)
            cues.append((t0, t0 + d, c))
            t0 += d
    out = []
    for a, b, t in sorted(cues, key=lambda x: x[0]):
        if out and a < out[-1][1]:
            a = out[-1][1] + 0.03
        b = max(b, a + 0.7)
        out.append((a, b, t))
    return out


def whisper_cues(words, off, dur, gap=0.45, maxc=42, maxw=7, lead=0.05):
    groups, cur = [], []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > gap or sum(len(x["w"]) + 1 for x in cur) > maxc
                    or len(cur) >= maxw):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    cs = []
    for g in groups:
        txt = ""
        for w in g:
            t = w["w"].strip()
            if not t:
                continue
            if txt and txt[-1] not in " ,-.?!'" and t[0] not in ",.-?!'":
                txt += " "
            txt += t
        txt = re.sub(r"\s+([,.?!])", r"\1", txt).replace(" .", ".").strip()
        if not txt:
            continue
        cs.append((off + max(0.0, g[0]["s"] - lead), off + min(g[-1]["e"] + 0.06, dur), txt))
    return cs


def parse_srt(path):
    txt = open(path, encoding="utf-8-sig").read().strip()
    out = []
    for blk in re.split(r"\n\s*\n", txt):
        ln = [l for l in blk.splitlines() if l.strip()]
        if len(ln) < 2:
            continue
        mm = [l for l in ln if "-->" in l]
        if not mm:
            continue
        i = ln.index(mm[0])
        a, b = mm[0].split("-->")

        def p(x):
            g = re.findall(r"(\d+):(\d+):(\d+)[,.](\d+)", x.strip())
            if not g:
                g = re.findall(r"(\d+):(\d+):(\d+)", x.strip())
                h, mi, s = map(int, g[0])
                return h * 3600 + mi * 60 + s
            h, mi, s, ms = map(int, g[0])
            return h * 3600 + mi * 60 + s + ms / 1000.0
        out.append((p(a), p(b), " ".join(x.strip() for x in ln[i + 1:])))
    return out


def write_ass(cues, preset, path, W, H, title):
    p = OVERLAY_PRESETS[preset]
    fs = int(W * p["fs"])          # unit ASS = piksel PlayResX (1920 -> ~76 px)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    hdr = ("[Script Info]\nTitle: %s\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\n"
           "WrapStyle: 0\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
           "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
           "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
           "Style: Default,%s,%d,&H00FFFFFF,&H000000FF,&H00101010,&H%08X,-1,0,0,0,100,100,0.6,0,"
           "%d,%d,%d,%d,60,60,%d,1\n\n[Events]\n"
           "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
           % (title[:60], W, H, FONT, fs, int(p["back"] * 255) << 24 | 0x000000,
              3 if p["bord"] else 1, max(1, int(fs * 0.035)) + p["bord"], p["shad"],
              p["align"], int(H * p["mv"])))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(hdr)
        for a, b, t in cues:
            tt = t.replace("\n", " ").replace("{", "(").replace("}", ")")
            fh.write("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (ass_ts(a), ass_ts(b), tt))
    return len(cues)


def write_srt(cues, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for i, (a, b, t) in enumerate(cues, 1):
            fh.write("%d\n%s --> %s\n%s\n\n" % (i, srt_ts(a), srt_ts(b), t))


# ------------------------------------------------------------------ drawtext
def dt(text, size, color="white", x=None, y=None, alpha=None, shadow=None, box=None,
       font=FONT):
    """Satu filter drawtext; ekspresi (yang punya koma) dipetik single-quote."""
    def q(v):
        return "'%s'" % v if any(c in v for c in "(),") else v
    o = ["font='%s'" % font, "fontsize=%d" % int(size), "fontcolor=%s" % color]
    if shadow:
        o += ["shadowcolor=%s" % shadow, "shadowx=5", "shadowy=8"]
    if box:
        o += ["box=1", "boxcolor=%s" % box, "boxborderw=18"]
    if alpha:
        o += ["alpha=%s" % q(alpha)]
    if x:
        o += ["x=%s" % q(x)]
    if y:
        o += ["y=%s" % q(y)]
    o += ["text='%s'" % str(text).replace("'", "")]
    return "drawtext=" + ":".join(o)


def scene_source(scene, m, fps, dur):
    """(argumen input ffmpeg, rantai filter video, label kartu) untuk 1 scene."""
    W, H = m["output"]["width"], m["output"]["height"]
    vis = scene["visual"]
    if vis["_kind"] == "synth":
        c0, c1, c2 = PALETTES.get(vis.get("palette", "horror"), PALETTES["horror"])
        speed = float(vis.get("speed", 0.04))
        src = ("gradients=s=%dx%d:c0=%s:c1=%s:c2=%s:n=3:type=%s:d=%.3f:duration=%.3f"
               ":speed=%g:r=%g" % (W, H, c0, c1, c2, vis.get("shape", "radial"),
                                   dur, dur, speed, fps))
        chain = ("noise=alls=%d:allf=t+u,vignette=angle=PI/4.2,"
                 "eq=contrast=1.05:brightness=-0.02:saturation=0.92" % int(vis.get("grain", 6)))
        return ["-f", "lavfi", "-i", src], chain, vis.get("label")
    if vis["_kind"] == "video":
        inp = ["-ss", "%g" % float(vis.get("in", 0)), "-i", vis["_path"]]
        chain = ("trim=duration=%.3f,setpts=PTS-STARTPTS,scale=%d:%d:"
                 "force_original_aspect_ratio=increase,crop=%d:%d" % (dur, W, H, W, H))
        return inp, chain, None
    inp = ["-loop", "1", "-framerate", "%g" % fps, "-t", "%.3f" % dur, "-i", vis["_path"]]
    n = max(1, int(round(dur * fps)))
    zoom = float(vis.get("zoom", 1.08))
    zexpr = "min(1+%.6f*on,%.4f)" % ((max(1.0, zoom) - 1.0) / n, zoom)
    chain = ("scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
             "zoompan=z='%s':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=%dx%d:fps=%g"
             % (2 * W, 2 * H, 2 * W, 2 * H, zexpr, W, H, fps))
    return inp, chain, None


# ------------------------------------------------------------------ render bagian video
ENC_V = ["-c:v", "libx264", "-preset", os.environ.get("SLENDRO_PRESET", "veryfast"),
         "-crf", os.environ.get("SLENDRO_CRF", "16"), "-pix_fmt", "yuv420p",
         "-threads", THREADS]
TIMESCALE = ["-video_track_timescale", "30000"]


def render_scene(scene, m, work, fps):
    W, H = m["output"]["width"], m["output"]["height"]
    out = os.path.join(work, "seg_%02d.mp4" % scene["i"])
    inp, chain, label = scene_source(scene, m, fps, scene["dur"])
    parts = [chain, "fps=%g" % fps, "format=yuv420p", "setsar=1", "settb=AVTB"]
    if label:
        lines = [l.strip() for l in str(label).split("|") if l.strip()]
        lh = int(H * 0.075)
        for k, ln in enumerate(lines):
            parts.append(dt(ln, int(W * (0.040 if k == 0 else 0.028)),
                            "white" if k == 0 else "0xC8C8C8",
                            x="(w-text_w)/2", y="h*0.5-%d+%d" % (len(lines) * lh // 2, k * lh),
                            box="black@0.38"))
    if m.get("watermark"):
        parts.append(dt(m["watermark"], int(W * 0.016), "white@0.42",
                        x="w-text_w-46", y="42", box="black@0.25"))
    sh(inp + ["-t", "%.3f" % scene["dur"], "-vf", ",".join(p for p in parts if p), "-an"] +
       ENC_V + ["-r", "%g" % fps] + TIMESCALE + [out])
    return out


def render_endcard(m, work, fps):
    """End-card branding: nama channel + handle, 1 dari 4 efek ala Slendro."""
    es = m["endscreen"]
    if es["effect"] == "none":
        return None
    W, H = m["output"]["width"], m["output"]["height"]
    dur, fx = float(es["dur"]), es["effect"]
    out = os.path.join(work, "endcard.mp4")
    c0, _, c2 = PALETTES["void"]
    bg = ("gradients=s=%dx%d:c0=%s:c1=0x1c0a12:c2=%s:n=3:type=radial:d=%.3f:duration=%.3f"
          ":speed=0.06:r=%g" % (W, H, c0, c2, dur, dur, fps))
    fb, fs = int(W * 0.060), int(W * 0.024)
    base = "fps=%g,format=yuv420p,setsar=1,settb=AVTB" % fps
    fo = ["fade=t=in:st=0:d=0.30", "fade=t=out:st=%.3f:d=0.35" % max(0.05, dur - 0.35)]
    ch, hd = es["channel"], es["handle"]
    yline = "h*0.40"

    if fx == "bounce":
        # teks jatuh dari atas lalu memantul meredam: y = dasar - A*|cos(w t)|*e^-k t
        y = "h*0.40-h*0.30*abs(cos(5.1*t))*exp(-1.7*t)"
        parts = [base, dt(ch, fb, "white", x="(w-text_w)/2", y=y, shadow="black@0.85"),
                 dt(hd, fs, "0xF2C36B", x="(w-text_w)/2", y="%s+text_h*1.6" % yline,
                    alpha="min(1,max(0,(t-0.9)/0.45))")]
        sh(["-f", "lavfi", "-i", bg, "-t", "%.3f" % dur, "-vf", ",".join(parts), "-an"] +
           ENC_V + ["-r", "%g" % fps] + TIMESCALE + [out])
    elif fx == "blur_focus":
        # gblur.sigma statis -> focus ramp 3 tahap (tajam pelan-pelan) + fade
        parts = [base,
                 "gblur=sigma=18:enable='lt(t,0.55)'",
                 "gblur=sigma=7:enable='between(t,0.55,1.10)'",
                 "gblur=sigma=2:enable='between(t,1.10,1.50)'",
                 dt(ch, fb, "white", x="(w-text_w)/2", y="(h-text_h)/2"),
                 dt(hd, fs, "0xF2C36B", x="(w-text_w)/2", y="%s+text_h*1.6" % yline,
                    alpha="min(1,max(0,(t-1.1)/0.5))")] + fo
        sh(["-f", "lavfi", "-i", bg, "-t", "%.3f" % dur, "-vf", ",".join(parts), "-an"] +
           ENC_V + ["-r", "%g" % fps] + TIMESCALE + [out])
    else:  # wipe: xfade wipeleft dari kartu kosong ke kartu brand
        card = "%s,%s,%s" % (base, dt(ch, fb, "white", x="(w-text_w)/2", y="(h-text_h)/2"),
                             dt(hd, fs, "0xF2C36B", x="(w-text_w)/2", y="%s+text_h*1.6" % yline))
        fc = ("[0:v]%s[aa];[1:v]%s[bb];[aa][bb]"
              "xfade=transition=wipeleft:duration=0.7:offset=0.15,%s[v]"
              % (base, card, ",".join(fo)))
        sh(["-f", "lavfi", "-i", bg, "-f", "lavfi", "-i", bg, "-filter_complex", fc,
            "-map", "[v]", "-t", "%.3f" % dur, "-an"] +
           ENC_V + ["-r", "%g" % fps] + TIMESCALE + [out])
    return out


def render_body(m, work, fps):
    segs = [render_scene(s, m, work, fps) for s in m["scenes"]]
    lst = os.path.join(work, "list_body.txt")
    with open(lst, "w") as fh:
        for p in segs:
            fh.write("file '%s'\n" % os.path.abspath(p))
    body = os.path.join(work, "body.mp4")
    sh(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-f", "concat", "-safe", "0",
        "-i", lst, "-c", "copy", body])
    return body


# ------------------------------------------------------------------ audio
def render_audio(m, work, total):
    """VO tiap scene (uratep, jeda diisi hening) + backsound pada volume manifest."""
    inputs, fc, labels, nidx = [], [], [], 0
    for s in m["scenes"]:
        if not s["vo"]:
            continue
        d = adur(s["vo"])
        gap = max(0.0, s["dur"] - d)
        inputs += ["-i", s["vo"]]
        fc.append("[%d:a]aresample=%d,aformat=sample_fmts=fltp:channel_layouts=mono,"
                  "apad=pad_dur=%.3f,atrim=0:%.3f,asetpts=PTS-STARTPTS[v%d]"
                  % (nidx, ARATE, gap + 0.001, s["dur"], s["i"]))
        labels.append("[v%d]" % s["i"])
        nidx += 1
    if labels:
        fc.append("".join(labels) + "concat=n=%d:v=0:a=1[voice]" % len(labels))
    else:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=%d:cl=mono:duration=%.3f" % (ARATE, total)]
        fc.append("[%d:a]atrim=0:%.3f,asetpts=PTS-STARTPTS[voice]" % (nidx, total))
        nidx += 1
    bs = m.get("backsound")
    if bs and (bs.get("_path") or bs.get("src") in BACKSOUND_LAVFI):
        vol = float(bs.get("volume", 0.25))
        if bs.get("_path"):
            inputs += ["-stream_loop", "-1", "-i", bs["_path"]]
            fc.append("[%d:a]aresample=%d,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                      "atrim=0:%.3f,volume=%.4f[bg]" % (nidx, ARATE, total, vol))
        else:
            src = BACKSOUND_LAVFI[bs["src"]]
            spec = (src % ((ARATE,) * src.count("%d"))) if "%d" in src else src
            inputs += ["-f", "lavfi", "-i", spec.replace("{dur}", "%.3f" % (total + 0.5))]
            fc.append("[%d:a]aformat=sample_fmts=fltp:channel_layouts=stereo,"
                      "atrim=0:%.3f,volume=%.4f[bg]" % (nidx, total, vol))
        fc.append("[voice][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                  "alimiter=limit=0.95,aresample=%d[aout]" % ARATE)
    else:
        fc.append("[voice]alimiter=limit=0.95,aresample=%d[aout]" % ARATE)
    out = os.path.join(work, "audio.m4a")
    sh(["ffmpeg", "-hide_banner", "-nostdin", "-y"] + inputs +
       ["-filter_complex", ";".join(fc), "-map", "[aout]", "-ac", "2", "-ar", str(ARATE),
        "-c:a", "aac", "-b:a", "192k", out])
    return out


def final_encode(m, body, ec, ass, audio, out, fps, total):
    """1 pass: burn subtitle + tempel end-card + mux audio -> MP4 faststart."""
    fp = os.environ.get("SLENDRO_FINAL_PRESET", "medium")
    fcrf = os.environ.get("SLENDRO_FINAL_CRF", "19")
    inputs = ["-i", body]
    pre = "[0:v]"
    if ass:
        pre += "subtitles=filename='%s'," % ass.replace("\\", "/")
    pre += "fps=%g,format=yuv420p,setsar=1,settb=AVTB" % fps
    amap = "1:a"
    if ec:
        inputs += ["-i", ec]
        # pad [s] dipakai 2x -> wajib split dulu, ffmpeg menolak link ganda
        graph = ("%s,split=2[s1][s2];"
                 "[s2][1:v]fps=%g,format=yuv420p,setsar=1,settb=AVTB[e];"
                 "[s1][e]concat=n=2:v=1:a=0,fps=%g,format=yuv420p,"
                 "fade=t=out:st=%.3f:d=0.45,format=yuv420p[v]"
                 % (pre, fps, fps, max(0.2, total - 0.45)))
        amap = "2:a"
    else:
        graph = "%s[v]" % pre
    sh(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-threads", THREADS] + inputs +
       ["-i", audio] +
       ["-filter_complex", graph, "-map", "[v]", "-map", amap,
        "-c:v", "libx264", "-preset", fp, "-crf", fcrf, "-profile:v", "high",
        "-level", "4.1", "-pix_fmt", "yuv420p", "-r", "%g" % fps, "-g", str(int(fps * 2)),
        "-c:a", "copy", "-movflags", "+faststart", "-shortest", out])
    return out


# ------------------------------------------------------------------ verifikasi
def verify(mp4, m, outdir, expected):
    d = ffprobe_json(mp4)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    if not v or not a:
        die("verifikasi: %s tidak punya stream %s" % (mp4, "video" if not v else "audio"))
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den or 1) else 0.0
    dur = float(d["format"]["duration"])
    size = os.path.getsize(mp4)
    p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", mp4, "-f", "null", "-"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    derr = (p.stderr or "").strip()
    stamps = [0.5, round(m["_total"] * 0.5, 2), round(m["_total"] * 0.9, 2)]
    if m["endscreen"]["effect"] != "none":
        stamps.append(round(m["_total"] + m["endscreen"]["dur"] * 0.45, 2))
    thumbs = []
    for t in [s for s in stamps if 0 < s < dur - 0.05]:
        jp = os.path.join(outdir, "check_%05.1fs.jpg" % t)
        sh(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-y", "-ss", "%.3f" % t,
            "-i", mp4, "-frames:v", "1", "-q:v", "3", jp])
        if os.path.isfile(jp) and os.path.getsize(jp) > 0:
            thumbs.append(os.path.basename(jp))
    rep = {
        "file": os.path.basename(mp4),
        "status": "OK" if p.returncode == 0 and not derr else "DECODE_ERROR",
        "duration_s": round(dur, 3), "target_s": round(expected, 3),
        "delta_s": round(dur - expected, 3),
        "resolution": "%dx%d" % (v["width"], v["height"]), "aspect": m["output"]["aspect"],
        "fps": round(fps, 3), "vcodec": v.get("codec_name"), "vprofile": v.get("profile"),
        "pix_fmt": v.get("pix_fmt"), "gop": int(fps * 2),
        "acodec": a.get("codec_name"), "achannels": a.get("channels"),
        "arate_hz": a.get("sample_rate"), "abitrate_kbps": a.get("bit_rate"),
        "size_bytes": size, "size_mb": round(size / 1048576.0, 2),
        "bitrate_kbps": round(float(d["format"].get("bit_rate", 0)) / 1000, 1),
        "decode_test": "OK" if p.returncode == 0 and not derr else derr[:500],
        "frames": v.get("nb_frames"), "thumbnails": thumbs,
        "pipeline": {"project": m.get("project"), "scenes": len(m["scenes"]),
                     "overlay": m["overlay_template"],
                     "endcard_effect": m["endscreen"]["effect"],
                     "backsound": (m.get("backsound") or {}).get("src"),
                     "backsound_volume": (m.get("backsound") or {}).get("volume"),
                     "subtitles_burned": m.get("_sub_count", 0),
                     "engine": "cloud ffmpeg"},
    }
    json.dump(rep, open(os.path.join(outdir, "report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    return rep


# ------------------------------------------------------------------ utama
def main():
    ap = argparse.ArgumentParser(description="mini-Slendro M1 render engine (ffmpeg)")
    ap.add_argument("manifest")
    ap.add_argument("--out", default=None)
    ap.add_argument("--preset", choices=list(OVERLAY_PRESETS), default=None)
    ap.add_argument("--endcard", choices=list(ENDCARD_EFFECTS), default=None)
    ap.add_argument("--no-sub", action="store_true")
    ap.add_argument("--keep-work", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    root = os.path.dirname(os.path.abspath(a.manifest))
    _m = load_manifest(a.manifest)
    if _m.get("base_dir"):                      # manifest di subfolder, aset di induknya
        root = os.path.normpath(os.path.join(root, _m["base_dir"]))
    m = validate(_m, root)
    if a.preset:
        m["overlay_template"] = a.preset
    if a.endcard:
        m["endscreen"]["effect"] = a.endcard
    fps = m["output"]["fps"]
    outdir = a.out or os.path.join(root, "out", m["_tag"])
    work = os.path.join(outdir, "work")
    os.makedirs(work, exist_ok=True)
    ec_dur = m["endscreen"]["dur"] if m["endscreen"]["effect"] != "none" else 0.0
    total = round(m["_total"] + ec_dur, 3)

    print("=" * 74)
    print("mini-Slendro M1 - %s" % m.get("project"))
    print("%dx%d @ %g fps | %d scene | body %.2fs + endcard %.2fs = %.2fs"
          % (m["output"]["width"], m["output"]["height"], fps, len(m["scenes"]),
             m["_total"], ec_dur, total))
    for s in m["scenes"]:
        print("  #%02d %7s->%7s %6.2fs visual=%-7s vo=%s"
              % (s["i"], clock(s["start"]), clock(s["end"]), s["dur"],
                 s["visual"].get("type"), os.path.basename(s["vo"]) if s["vo"] else "-"))
    print("=" * 74)

    cues = [] if a.no_sub else build_cues(m["scenes"])
    ass = None
    if cues:
        ass = os.path.join(outdir, "subs", "story.ass")
        m["_sub_count"] = write_ass(cues, m["overlay_template"], ass, m["output"]["width"],
                                    m["output"]["height"], m.get("project", "render"))
        write_srt(cues, os.path.join(outdir, "subs", "story.srt"))
        print("[sub] %d cue | preset=%s | %s" % (m["_sub_count"], m["overlay_template"], ass))
    if a.dry_run:
        for s in m["scenes"]:
            inp, chain, label = scene_source(s, m, fps, s["dur"])
            print("scene #%02d inputs=%s\n           chain=%s\n           card=%s"
                  % (s["i"], inp, chain[:200], label))
        bs = m.get("backsound") or {}
        print("backsound:", bs.get("src"), "volume:", bs.get("volume"))
        print("endcard:", m["endscreen"])
        return

    t0 = time.time()
    print("[1/5] segmen video ...")
    body = render_body(m, work, fps)
    print("[2/5] end-card (%s) ..." % m["endscreen"]["effect"])
    ec = render_endcard(m, work, fps)
    print("[3/5] audio (VO + backsound) ...")
    aud = render_audio(m, work, total)
    print("[4/5] encode final (burn subtitle + mux, faststart) ...")
    final = final_encode(m, body, ec, ass, aud, os.path.join(outdir, "final.mp4"), fps, total)
    print("[5/5] verifikasi ...")
    rep = verify(final, m, outdir, total)
    rep["render_seconds"] = round(time.time() - t0, 1)
    json.dump(rep, open(os.path.join(outdir, "report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("-" * 74)
    print("FILE       : %s" % final)
    print("SPESIFIKASI: %s | %g fps | %s+%s | %s | %.2f MB | %s kbps"
          % (rep["resolution"], rep["fps"], rep["vcodec"], rep["acodec"], rep["pix_fmt"],
             rep["size_mb"], rep["bitrate_kbps"]))
    print("DURASI     : %.3fs (target %.3fs, selisih %+.3fs)"
          % (rep["duration_s"], rep["target_s"], rep["delta_s"]))
    print("AUDIO      : %s %sch @ %sHz | backsound %s @ %s%%"
          % (rep["acodec"], rep["achannels"], rep["arate_hz"],
             rep["pipeline"]["backsound"],
             round((rep["pipeline"]["backsound_volume"] or 0) * 100)))
    print("SUBTITLE   : %d cue dibakar | end-card %s"
          % (rep["pipeline"]["subtitles_burned"], rep["pipeline"]["endcard_effect"]))
    print("PUTAR      : %s" % rep["decode_test"])
    print("THUMB      : %s" % ", ".join(rep["thumbnails"]))
    print("WAKTU      : %.1fs render" % rep["render_seconds"])
    print("=" * 74)
    ok = rep["decode_test"] == "OK" and abs(rep["delta_s"]) <= 0.30
    if not a.keep_work:
        shutil.rmtree(work, ignore_errors=True)
    print("STATUS: %s" % ("BERHASIL" if ok else "ADA MASALAH - cek report.json"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
