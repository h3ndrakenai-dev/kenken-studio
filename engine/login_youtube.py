#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""login_youtube.py — ambil refresh token YouTube sekali saja (di HP/laptop).

Kenapa device flow: tidak perlu server, tidak perlu redirect URI, tidak perlu
install google-api-python-client.

1. Buka console.cloud.google.com > bikin project > ENABLE "YouTube Data API v3"
2. OAuth consent screen: External > isi nama app > add scope https://www.googleapis.com/auth/youtube.upload
3. Credentials > Create > "TV and Limited Input" -> salin client id
4. Jalankan:  python3 engine/login_youtube.py CLIENT_ID
5. Tempel hasil ke repo secret: YOUTUBE_CLIENT_ID + YOUTUBE_REFRESH_TOKEN
"""
import json
import sys
import time
import urllib.parse
import urllib.request

SCOPES = "https://www.googleapis.com/auth/youtube.upload " \
         "https://www.googleapis.com/auth/youtube"


def post(url, data):
    body = urllib.parse.urlencode(data).encode()
    r = urllib.request.Request(url, data=body, headers={"Content-Type":
                                                        "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode() or "{}")


def main():
    if len(sys.argv) < 2:
        sys.exit("pakai: python3 engine/login_youtube.py CLIENT_ID [CLIENT_SECRET]")
    cid = sys.argv[1].strip()
    sec = (sys.argv[2].strip() if len(sys.argv) > 2 else "")
    d = {"client_id": cid, "scope": SCOPES}
    if sec:
        d["client_secret"] = sec
    j = post("https://oauth2.googleapis.com/device/code", d)
    if "user_code" not in j:
        sys.exit("gagal minta device code: %s" % json.dumps(j)[:400])
    print("\n  Buka  : %s" % j.get("verification_url") or j.get("verification_uri"))
    print("  Ketik : %s   (kadaluarsa %ds)\n" % (j["user_code"], j.get("expires_in", 900)))
    sys.stdout.flush()
    t0, gap = time.time(), int(j.get("interval", 5))
    while time.time() - t0 < j.get("expires_in", 900):
        time.sleep(gap)
        p = dict(d)
        p["device_code"] = j["device_code"]
        p["grant_type"] = "urn:ietf:params:oauth:grant-type:device_code"
        r = post("https://oauth2.googleapis.com/token", p)
        if "refresh_token" in r:
            out = {"client_id": cid, "client_secret": sec,
                   "refresh_token": r["refresh_token"],
                   "scope": SCOPES, "catat": "isi 2 secret di GitHub: "
                                             "YOUTUBE_CLIENT_ID, YOUTUBE_REFRESH_TOKEN"}
            fn = "youtube-token.json"
            json.dump(out, open(fn, "w"), indent=2)
            print("\n  ✅ SELESAI. Token disimpan ke %s — JANGAN di-commit ke repo." % fn)
            print("  Salin refresh_token ke secret YOUTUBE_REFRESH_TOKEN, lalu hapus file ini.")
            return
        if r.get("error") == "authorization_pending":
            print("  ... menunggu kamu selesai login di browser", flush=True)
            continue
        if r.get("error") == "slow_down":
            gap += 5
            continue
        sys.exit("gagal: %s" % json.dumps(r)[:300])
    sys.exit("keburu kadaluarsa — jalankan ulang")


if __name__ == "__main__":
    import urllib.error  # noqa: F401
    main()
