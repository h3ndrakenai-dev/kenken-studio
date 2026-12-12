# Mesin Kenken Studio v6 — dari JUDUL jadi MP4

Singkat: halaman `studio/` cuma **panel**. Yang kerja beneran **GitHub Actions**
(runner Ubuntu: ffmpeg + python) yang manggil Gemini API, terus nyusun semuanya
pakai `engine/render.py` yang udah teruji. MP4 jadi, tinggal diunduh atau
langsung ke YouTube sebagai video privat/jadwalan.

```
JUDUL
  └─ naskah.py   -> storyboard.json  (babak -> scene: narasi, kartu teks, prompt gambar) + seo.json
  └─ suara.py    -> audio/Sxx.wav    + durations.json   (Gemini TTS / edge-tts)
  └─ visual.py   -> images/Sxx.jpg                      (Nano Banana per scene)
  └─ rakit.py    -> manifest.json + metadata.json       (durasi = panjang VO asli)
  └─ render.py   -> out/final.mp4 + subs/*.ass|srt + report.json   (ffmpeg, 1080p30 H.264+AAC faststart)
  └─ upload_youtube.py (opsional) -> video PRIVAT + link
```

## 1. Sekali aja (5 menit)

1. **Kunci Gemini** → [Settings ▸ Secrets and variables ▸ Actions](https://github.com/h3ndrakenai-dev/kenken-studio/settings/secrets/actions)
   → *New repository secret* → nama `GEMINI_API_KEY`, isi kunci dari
   https://aistudio.google.com/apikey
2. **Kredit** → klaim kredit bulanan lewat langganan Google AI Pro/Ultra kalau ada
   (kalau tidak, pakai kunci biasa; biaya lihat tabel di bawah).
3. (opsional) **YouTube** → `python3 engine/login_youtube.py CLIENT_ID` lalu isi
   secret `YOUTUBE_CLIENT_ID` + `YOUTUBE_REFRESH_TOKEN`.

## 2. Bikin video

Buka https://h3ndrakenai-dev.github.io/kenken-studio/studio/ → tulis judul →
**Rakit perintah** → salin → [Actions ▸ judul-ke-mp4 ▸ Run workflow](https://github.com/h3ndrakenai-dev/kenken-studio/actions/workflows/judul-ke-mp4.yml)
→ tempel → *Run workflow*. Selesai 25–90 menit. Panel **Status mesin** di halaman
studio ngasih tau etape mana yang lagi jalan.

Hasil: tab run → artifact **`mp4-<nomor run>`** berisi `final.mp4`, `report.json`,
`subs/story.srt`, `check_*.jpg`, `metadata.json`, `storyboard.json`.

## 3. Kalau gagal di tengah

Klik **Re-run jobs** di run yang sama. Naskah, VO, dan gambar yang sudah jadi
ke-simpan di cache + checkpoint artifact, jadi mesin lanjut dari etape terakhir,
bukan dari nol. Kalau mau maksa naskah baru: isi `regen_naskah = ya`.

## 4. Knob (semua opsional)

| nama | arti | default |
|---|---|---|
| `MODEL_SCRIPT` | model naskah | `gemini-4-hydrogen` |
| `MODEL_SCENE` | model scene | ikut `MODEL_SCRIPT` |
| `MODEL_META` | judul/tag/chapter | `gemini-3.8-flash-lite` |
| `MODEL_TTS` | suara | `gemini-3.8-flash-tts` |
| `MODEL_IMAGE` | gambar | `gemini-3.1-flash-image` |
| `VOICE` | nama suara | `Riko` (kalau ditolak → `Charon`) |
| `WORDS_PER_MIN` | hitung durasi | `150` |
| `SCENE_PAD` | napas antar scene | `0.35` s |
| `BACKSOUND_VOL` | volume drone | `18` % |
| `SLENDRO_CRF` / `SLENDRO_FINAL_CRF` | kualitas vs ukuran | `16` / `19` |

Variabel repository (Variables tab) dipakai untuk `MODEL_*`; secret hanya untuk
kunci. **Jangan pernah** taruh kunci di file HTML/JS — halaman ini publik.

## 5. Perkiraan biaya per video 22 menit (~34 scene)

| etape | pemakaian | kira-kira |
|---|---|---|
| naskah (outline + 5 babak + SEO) | ~15 rb kata keluar | $0,10–0,40 |
| VO 34 scene ≈ 21 mnt audio | token TTS | $1,5–4 |
| 34 gambar 16:9 | ± $0,02–0,04 / gambar | $0,7–1,4 |
| render | Actions gratis (publik) / 25 mnt × $0,008 | $0–0,20 |
| **total** | | **± $2–6 / video** |

Paling murah: `MODEL_TTS=gemini-3.8-flash-lite-tts`, `MODEL_IMAGE=gemini-3.1-flash-lite-image`,
`TTS_FALLBACK=edge` (edge-tts gratis, tapi bukan suara Riko).

## 6. Yang DIBUANG dari v5

Enam modul isi-tangan (Naskah / VO / Visual / Overlay / Render / Metadata) yang
hanya menghasilkan surat kerja buat Antigravity. Gantinya: satu kolom judul +
mesin. v5 tetap hidup di https://h3ndrakenai-dev.github.io/kenken-studio/ dan
di branch `backup/v5` — tidak ada yang dihapus.

## 7. Rencana berikutnya

1. Jalanin 1 episode uji (15 menit) → cek `report.json` + 3 potret `check_*.jpg`.
2. Tambah **review gate**: workflow pause setelah naskah, approve via issue comment.
3. Gambar cadangan dari video stok gratis (Pexels) kalau mau motion, bukan Ken Burns.
4. Normalisasi audio EBU R128 −14 LUFS (render.py sudah pakai alimiter; tinggal `loudnorm`).
5. Kanal kedua (mis. mitos Asia) tinggal ganti `CHANNEL` + `HANDLE` + `PALETTE`.
