#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tambalan untuk engine/render.py (dipakai CI sebelum render).

Bug asli (turunan dari mesin lama, bukan salah salin):
    graph = ("%s,split=2[s1][s2];"
             "[s2][1:v]fps=%g,...

baris kedua memberi DUA label input ([s2] dan [1:v]) ke filter 'fps'
yang cuma punya satu input, sehingga ffmpeg menolak graph-nya:

    More input link labels specified for filter 'fps' than it has inputs: 2 > 1

Efeknya: render gagal di langkah "4/5 encode final" SETIAP KALI end-card
aktif (bounce / blur_focus / wipe). Dengan endcard=none jalur itu tidak
pernah dilewati, jadi bugnya tidak kelihatan.

Perbaikan: jangan pakai split sama sekali.
    [0:v] ... -> [b]   (body, sudah termasuk pembakaran subtitle)
    [1:v] ... -> [e]   (end-card)
    [b][e] concat=n=2:v=1:a=0 -> [v]

Skrip ini idempoten dan berisik: kalau pola lama tidak ketemu DAN pola baru
juga tidak ada, dia keluar dengan kode 3 supaya CI gagal, bukan diam-diam.
"""

import os
import py_compile
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "render.py")

OLD = '''        # pad [s] dipakai 2x -> wajib split dulu, ffmpeg menolak link ganda
        graph = ("%s,split=2[s1][s2];"
                 "[s2][1:v]fps=%g,format=yuv420p,setsar=1,settb=AVTB[e];"
                 "[s1][e]concat=n=2:v=1:a=0,fps=%g,format=yuv420p,"
                 "fade=t=out:st=%.3f:d=0.45,format=yuv420p[v]"
                 % (pre, fps, fps, max(0.2, total - 0.45)))'''

NEW = '''        # dua sumber video: body [b] dan end-card [e], dijahit concat
        graph = ("%s[b];"
                 "[1:v]fps=%g,format=yuv420p,setsar=1,settb=AVTB[e];"
                 "[b][e]concat=n=2:v=1:a=0,fps=%g,format=yuv420p,"
                 "fade=t=out:st=%.3f:d=0.45,format=yuv420p[v]"
                 % (pre, fps, fps, max(0.2, total - 0.45)))'''


def main():
    cek_saja = len(sys.argv) > 1 and sys.argv[1] in ("--check", "check")
    if not os.path.exists(TARGET):
        print("tambal: engine/render.py tidak ada di %s" % HERE)
        return 2
    src = open(TARGET, encoding="utf-8").read()

    if NEW in src:
        print("tambal: render.py sudah bersih (graph end-card benar) — tidak ada yang dilakukan")
        return 0

    if OLD not in src:
        print("tambal: GAGAL — pola lama tidak ketemu dan pola baru juga belum ada.")
        print("        final_encode() di render.py sudah berubah; periksa manual.")
        return 3

    if cek_saja:
        print("tambal: render.py masih membawa bug graph end-card (belum tertambal)")
        return 4

    baru = src.replace(OLD, NEW, 1)
    try:
        py_compile.compile(TARGET, doraise=True)  # syntax asal harus tetap sah
    except Exception as e:
        print("tambal: GAGAL — render.py saat ini sudah tidak bisa dikompilasi: %s" % e)
        return 5

    with open(TARGET, "w", encoding="utf-8") as fh:
        fh.write(baru)

    try:
        py_compile.compile(TARGET, doraise=True)
    except Exception as e:
        print("tambal: GAGAL — hasil tambalan merusak sintaks: %s" % e)
        return 6

    print("tambal: OK — final_encode() diperbaiki, py_compile lolos, %d byte ditulis" % len(baru.encode("utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
