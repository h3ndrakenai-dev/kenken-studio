#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""upload_youtube.py — final.mp4 + metadata.json -> YouTube (mulai sebagai PRIVAT).

Pakai stdlib saja. Butuh 2 secrets: YOUTUBE_CLIENT_ID, YOUTUBE_REFRESH_TOKEN
(bikin lewat engine/login_youtube.py). Quota: 1 upload = 1600 unit (bawaan
10.000/hari = ±6 video/hari). Upload dari app yang belum diverifikasi Google
akan terkunci PRIVAT — itu memang diinginkan: tinggal buka Studio > Jadwalkan.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

JOB = os.environ.get("JOB", "jobs/current")
PRIVACY = os.environ.get("YT_PRIVACY", "private")
VIDEO = os.path.join(JOB, "out", "final.mp4")
META = os.path.join(JOB, "metadata.json")


def req(url, data=None, headers=None, method=None, raw=None):
    h = dict(headers or {})
    body = raw if raw is not None else (json.dumps(data).encode() if data else None)
    r = urllib.request.Request(url, data=body, headers=h, method=method or
                                                                      ("POST" if body else "GET"))
    try:
        with urllib.request.urlopen(r, timeout=1800) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read().decode("utf-8", "replace")


def access_token():
    cid = os.environ.get("YOUTUBE_CLIENT_ID")
    rt = os.environ.get("YOUTUBE_REFRESH_TOKEN")
    if not cid or not rt:
        raise SystemExit("YOUTUBE_CLIENT_ID / YOUTUBE_REFRESH_TOKEN belum diisi "
                         "-> lewati upload, MP4 tetap ada di artifact")
    s, _, t = req("https://oauth2.googleapis.com/token", {
        "client_id": cid, "client_secret": os.environ.get("YOUTUBE_CLIENT_SECRET") or "",
        "refresh_token": rt, "grant_type": "refresh_token"})
    d = json.loads(t or "{}")
    if "access_token" not in d:
        raise SystemExit("refresh token ditolak: %s" % t[:250])
    return d["access_token"]


def main():
    if not os.path.isfile(VIDEO):
        raise SystemExit("tidak ada %s" % VIDEO)
    m = json.load(open(META, encoding="utf-8")) if os.path.isfile(META) else {}
    mb = os.path.getsize(VIDEO) / 1048576.0
    print("upload %s (%.1f MB) sebagai %s" % (VIDEO, mb, PRIVACY))
    tok = access_token()
    body = {"snippet": {
        "title": (m.get("title") or "video")[:98],
        "description": (m.get("description") or "")[:4900],
        "tags": [str(x)[:28] for x in (m.get("tags") or [])][:25],
        "categoryId": str(m.get("categoryId") or "27"),
        "defaultLanguage": "id"},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids":
                   bool(m.get("madeForKids", False)), "embeddable": True},
        "contentDetails": {"projectionType": "rectangular"}}
    q = urllib.parse.urlencode({"uploadType": "resumable", "part": "snippet,status,contentDetails"})
    s, h, t = req("https://www.googleapis.com/upload/youtube/v3/videos?" + q, body,
                  {"Authorization": "Bearer " + tok, "Content-Type": "application/json; charset=UTF-8",
                   "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(os.path.getsize(VIDEO))})
    loc = h.get("Location") or h.get("location")
    if s not in (200, 201) or not loc:
        raise SystemExit("gagal mulai resumable: HTTP %s %s" % (s, t[:300]))
    with open(VIDEO, "rb") as fh:
        s2, _, t2 = req(loc, raw=fh.read(), method="PUT", headers={
            "Authorization": "Bearer " + tok, "Content-Type": "video/mp4",
            "Content-Length": str(os.path.getsize(VIDEO))})
    d = json.loads(t2 or "{}")
    vid = d.get("id") or (d.get("error") or {}).get("message", "")
    if s2 not in (200, 201):
        raise SystemExit("upload ditolak: HTTP %s %s" % (s2, t2[:400]))
    link = "https://youtu.be/%s" % vid
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    msg = ("\n## ▶️ Terupload ke YouTube (%s)\n\n[%s](%s)\n\n"
           "Judul: %s\n" % (PRIVACY, vid, link, body["snippet"]["title"]))
    print(msg)
    if summ:
        open(summ, "a").write(msg)
    json.dump({"videoId": vid, "url": link, "privacy": PRIVACY, "size_mb": round(mb, 1)},
              open(os.path.join(JOB, "youtube.json"), "w"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    import urllib.error  # noqa: F401
    main()
