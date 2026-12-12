#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lib_gemini.py — HTTP ke Gemini API (stdlib saja, tidak perlu pip install).

Semua call: retry s/d 6x, backoff eksponensial, hormati Retry-After saat 429,
dan tidak pernah mencetak isi kunci API.
"""
import base64
import json
import os
import random
import struct
import sys
import time

BASE = os.environ.get("GEMINI_BASE", "https://generativelanguage.googleapis.com")
VER = os.environ.get("GEMINI_VERSION", "v1beta")
TRIES = int(os.environ.get("GEMINI_TRIES", "6"))


class GeminiError(RuntimeError):
    pass


def api_key():
    k = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not k:
        raise GeminiError("GEMINI_API_KEY kosong — isi di Settings > Secrets and "
                          "variables > Actions > New repository secret")
    return k


def _post(url, payload, key):
    body = json.dumps(payload).encode("utf-8")
    hd = {"Content-Type": "application/json", "x-goog-api-key": key}
    try:
        import requests
        r = requests.post(url, data=body, headers=hd, timeout=300)
        return r.status_code, r.headers, r.text
    except ImportError:
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        try:
            with urlopen(Request(url, data=body, headers=hd, method="POST"), timeout=300) as r:
                return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
        except HTTPError as e:
            return e.code, dict(e.headers or {}), e.read().decode("utf-8", "replace")


def post_json(path, payload, tries=None):
    """POST ke <BASE>/<VER><path> -> dict. Retry otomatis untuk 429/5xx."""
    url = "%s/%s%s" % (BASE, VER, path)
    key = api_key()
    n = tries or TRIES
    last = "gagal tanpa keterangan"
    for i in range(1, n + 1):
        code, headers, text = _post(url, payload, key)
        if code == 200:
            try:
                return json.loads(text)
            except ValueError:
                raise GeminiError("respons bukan JSON: %s" % text[:300])
        last = "HTTP %s: %s" % (code, text[:300].replace(key, "***"))
        if code in (429, 500, 502, 503, 504) and i < n:
            try:
                wait = float(headers.get("Retry-After") or 0)
            except (TypeError, ValueError):
                wait = 0.0
            nap = max(wait, min(90.0, 4.0 * (2 ** (i - 1)))) + random.uniform(0, 2)
            sys.stderr.write("  [retry %d] HTTP %s -> tunggu %.0fs\n" % (i, code, nap))
            time.sleep(nap)
            continue
        raise GeminiError(last)
    raise GeminiError(last)


def generate(model, prompt, temperature=0.85, max_tokens=8192, system=None,
             json_mode=False, modalities=None):
    """generateContent untuk teks / JSON / gambar."""
    cfg = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if modalities:
        cfg["responseModalities"] = modalities
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    p = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": cfg}
    if system:
        p["systemInstruction"] = {"parts": [{"text": system}]}
    return post_json("/models/%s:generateContent" % model, p)


def wav_from_pcm(raw, rate=24000, ch=1, bits=16):
    """Bungkus PCM mentah jadi WAV (44 byte header RIFF)."""
    bf = rate * ch * bits // 8
    return (b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, ch, rate, bf, ch * bits // 8, bits) +
            b"data" + struct.pack("<I", len(raw)) + raw)


def _audio_from_interactions(resp):
    blocks = []
    for st in resp.get("steps", []):
        for c in (st.get("content") or []):
            if c.get("type") == "audio" and c.get("data"):
                blocks.append(c)
    if not blocks:
        return None
    b = blocks[-1]
    return base64.b64decode(b["data"]), b.get("mime_type") or "audio/wav"


def _audio_from_candidates(resp):
    for c in resp.get("candidates", []):
        for part in (c.get("content") or {}).get("parts", []):
            ib = part.get("inlineData") or part.get("inline_data")
            if ib and ib.get("data"):
                return base64.b64decode(ib["data"]), ib.get("mimeType") or "audio/L16;rate=24000"
    return None


def talk(model, text, voice, style=None, fallback_voice="Charon"):
    """Teks -> (bytes_wav, mime). Coba endpoint interactions (docs Dec 2026),
    kalau tidak diterima model, fallback ke generateContent + speechConfig."""
    content = {"type": "text", "text": text}
    if style:
        content["annotations"] = [{"type": "speech_metadata", "style": style}]
    new = {"model": model,
           "input": [{"type": "user_input", "content": [content]}],
           "response_format": {"type": "audio"},
           "generation_config": {"speech_config": [{"voice": voice}]}}
    old = {"contents": [{"parts": [{"text": text}]}],
           "generationConfig": {"responseModalities": ["AUDIO"],
                                "speechConfig": {"voiceConfig":
                                                 {"prebuiltVoiceConfig":
                                                  {"voiceName": fallback_voice or voice}}}}}
    for path, payload, pick in (("/interactions", new, _audio_from_interactions),
                                ("/models/%s:generateContent" % model, old,
                                 _audio_from_candidates)):
        try:
            got = pick(post_json(path, payload, tries=2))
        except GeminiError:
            continue
        if got:
            raw, mime = got
            if "L16" in mime or "l16" in mime or "pcm" in mime.lower() or not raw[:4] == b"RIFF":
                raw = wav_from_pcm(raw)
            return raw, "audio/wav"
    raise GeminiError("TTS gagal di kedua endpoint (voice=%r)" % voice)


def grab_text(resp):
    for c in resp.get("candidates", []):
        for part in (c.get("content") or {}).get("parts", []):
            if part.get("text"):
                return part["text"]
    raise GeminiError("tidak ada teks di respons: %s" % json.dumps(resp)[:300])


def grab_image(resp):
    for c in resp.get("candidates", []):
        for part in (c.get("content") or {}).get("parts", []):
            ib = part.get("inlineData") or part.get("inline_data")
            if ib and ib.get("data"):
                return base64.b64decode(ib["data"]), (ib.get("mimeType") or
                                                      "image/png").lower()
    raise GeminiError("tidak ada gambar di respons")


def grab_json(resp):
    """Teks -> dict. Bereskan pagar ```json dan sampah di depan/belakang."""
    t = grab_text(resp).strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        t = t[i:j + 1]
    try:
        return json.loads(t)
    except ValueError as e:
        raise GeminiError("model tidak mengembalikan JSON sah (%s): %s" % (e, t[:400]))
