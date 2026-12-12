# Kenken Studio (PWA)

Dashboard produksi **DUNIA_MK** dalam satu halaman: 6 modul alur kerja, daftar akun AI (alias saja),
papan pipeline 5 tahap, Studio (Character Bible + daftar adegan + manifest render + FFmpeg), checklist,
dan metadata upload. **Tidak ada kredensial di file ini.** Jalan offline di hp / tablet / desktop.

Ganti nama dari **meja-akun** → **Kenken Studio**. Versi tampilan: **v5 (modul grid ala dashboard generator)**.

---

## 1. Isi folder

| File | Fungsi |
|---|---|
| `index.html` | seluruh aplikasi (HTML + CSS + JS inline, tidak butuh build) |
| `manifest.webmanifest` | nama "Kenken Studio", ikon, `start_url ./`, `display standalone`, `lang id` |
| `sw.js` | service worker cache-first, versi `kenken-studio-v5` |
| `icon.svg`, `icon-192.png`, `icon-512.png` | ikon (tema gelap + merah darah) |
| `README.md` | file ini |

Semua path **relatif** (`./`), jadi aman dipasang di subpath GitHub Pages:
`https://<user>.github.io/kenken-studio/`.

---

## 2. Pasang ke GitHub Pages

1. Buat repo `kenken-studio` (public atau private, yang penting Pages aktif).
2. Isi branch `main` dengan **semua file di atas** (nama file jangan diubah).
3. **Settings → Pages → Source: Deploy from a branch → `main` / `/ (root)` → Save.**
4. Tunggu 1–2 menit, buka `https://<user>.github.io/kenken-studio/`.
5. Kalau sebelumnya sudah ada, cukup timpa file (`index.html`, `sw.js`, `manifest.webmanifest`, dst.).

Alternatif lewat terminal (kalau kamu pakai `gh`):

```bash
cd D:\web\kenken-studio
git add index.html sw.js manifest.webmanifest README.md icon.svg icon-192.png icon-512.png
git commit -m "Kenken Studio v5: modul grid + manifest render"
git push origin main
gh api repos/h3ndrakenai-dev/kenken-studio/pages -X PUT -f source[branch]=main -f "source[path]=/"
```

## 3. Pasang di HP / tablet (Add to Home Screen)

**Chrome Android**
1. Buka URL situs di Chrome (bukan WebView aplikasi lain).
2. Menu `⋮` → **Add to Home screen** → **Add**.
3. Ikon **Kenken** muncul di launcher; buka dari situ = tampil fullscreen (`standalone`).
4. Butuh offline penuh: setelah dibuka sekali dari home screen, semua aset sudah ter-cache.

**iPhone / iPad (Safari)**: Share → **Add to Home Screen**. (iOS perlu HTTPS; cache SW terbatas tapi tetap jalan.)
**Desktop (Chrome/Edge)**: ikon install di kanan address bar, atau `⋮` → **Install app**.

## 4. Update versi

1. Edit file.
2. Naikkan versi di **`sw.js`** baris `var VERSI = "kenken-studio-v6";` **dan** di `index.html` baris `var SWVER = "kenken-studio-v6";` (pakai angka yang sama).
3. Commit + push. Buka situs → service worker mendeteksi versi baru, cache lama dibersihkan, muat ulang otomatis.
4. Kalau masih nempel versi lama: tutup tab → buka lagi, atau **DevTools → Application → Service workers → Unregister**, atau dari hp: **Chrome → Setelan → Privasi → Hapus data situs** untuk domain itu (catatan: ini ikut menghapus isian localStorage-mu).

## 5. Cara pakai (6 modul)

Paling atas di tab **Pipeline** ada **6 MODUL PRODUKSI** = peta kerja. Urutan yang benar:

1. **Naskah / Cerita** — brief naskah (skill `long-story-and-prompt-generator-nalarka`) → Antigravity.
2. **Script & Voice Over** — brief TTS (AI Studio, `gemini-3.0-flash-tts`, persona **Riko**) → 14 file audio bernomor.
3. **Visual / Aset** — isi **Character Bible** dulu (BRIEFING 0), baru prompt adegan → Flow. Klip ±10 detik.
4. **Overlay & Judul** — 4 preset (no_template / modern_bottom / breaking_news / motivational) + efek end-card.
5. **Render & Rakit** — contoh `manifest.json` **valid** (segmen 20 s, field `visual` wajib ditulis walau kosong,
   backsound 25%) ada di kartu **BAHAN SALIN**; blok FFmpeg Windows/Linux-nya **otomatis** ikut prefix proyek + daftar adeganmu.
6. **Metadata Viral & Upload** — blok judul/deskripsi/tag → YouTube Studio.

Tombol di kartu modul:
- **Panel** = pindahkan panel kanan ke layanan itu (iframe kalau boleh, kartu + tombol besar kalau ditolak).
- **Buka ↗** = tab baru memakai login Chrome-mu.
- **Salin …** = text prompt / manifest / metadata ke clipboard.

## 6. Panel layanan kanan

- Panel mencoba menampilkan halaman layanan di dalam frame; **maks 5 detik** untuk menunggu respons.
- Google (Flow, AI Studio, Antigravity, YouTube Studio) **menolak** ditampilkan di frame (keamanan mereka).
  Maka panel menampilkan kartu + tombol **Buka <Layanan> ↗**. Ini bukan bug; tidak ada situs yang mau login-mu
  ditampung halaman orang lain.
- **Ubah URL** = ganti alamat panel per layanan (tersimpan di hp, bisa dikembalikan ke bawaan).
- Tombol **×** ada dua: di baris sticky atas panel dan melayang di pojok kanan bawah. Keduanya
  berhenti-menampilkan frame (bukan cuma menyembunyikan), jadi tidak ada halaman yang tetap hidup di latar.

## 7. Aman & tanpa kebocoran (yang sudah dicek)

- **Tidak ada** password, token, API key, kode pemulihan, email, atau nama akun asli di file ini.
- Semua akun ditulis **alias** ("Flow A", "AI Studio 1", "Antigravity", dst.). Kredit = **isikan manual**, bukan data realtime.
- Tidak ada `fetch` / `XMLHttpRequest` / `sendBeacon` / form submit: **nol permintaan keluar** yang membawa datamu.
  Satu-satunya yang keluar = tombol "Buka ↗" yang kamu klik sendiri di browser.
- Foto Character Bible: **hanya preview lokal** (FileReader/objectURL). Yang tersimpan di aplikasi **nama file saja**,
  plus catatan folder. Foto tidak pernah diunggah, tidak ikut ke localStorage (biar tidak penuh dan tidak bocor).
- localStorage memang **tidak terenkripsi**: siapa pun yang pegang hp-mu bisa membuka DevTools dan melihat isinya.
  Karena itu jangan pernah menaruh kredensial di sini. Ada pemberitahuan tetap di kartu Keamanan + modal **Catatan keamanan**.
- `Hapus semua data` menghapus kunci `kenken-studio-v1` dari browser (data proyek/checklist/kredit), file asli di hp tidak tersentuh.

## 8. Jujur soal "render"

Halaman ini statis (GitHub Pages). **Tidak bisa** membuat MP4, memanggil API Flow, atau menyimpan sesi login.
Yang dihasilkan: **brief, prompt, `manifest.json`, dan perintah FFmpeg** untuk dikerjakan mesin render sungguhan
(Antigravity + FFmpeg di PC, atau cloud render yang sedang dipasang terpisah). Tombol "generate" palsu tidak ada.

## 9. Pengujian yang sudah dijalankan

**Mesin aplikasi (JS) tidak diubah dari v4**, jadi hasil uji v4 tetap berlaku:
- `node --check` pada seluruh JS → bersih.
- Puppeteer di lebar **1440 / 900 / 600**: 0 error konsol, tidak ada overflow horizontal, kartu layanan
  lolos uji "titik tengah kartu benar-benar menerima klik".
- Regresi tombol **×** (4 modal + panel iframe + tombol melayang) hijau.
- Scan regex kredensial & permintaan jaringan keluar → 0.

**Lapisan tampilan v5 (kartu modul, KPI hero, kartu BAHAN SALIN) dicek statis**, karena sandbox browser
sedang tidak tersedia saat lapisan ini dipasang:
- Tag seimbang (`<section>` 17/17, `<pre>` 10/10); ID baru unik (`mod-*`, `briefNaskah`, `briefVo`,
  `blockAss`, `briefSeo`, `manifestJson`) dan tidak bentrok dengan ID v4.
- Semua tombol kartu modul memakai handler yang **sudah ada dan sudah diuji** (`data-pick`, `data-tab`,
  `data-copytext`) — tidak ada logika baru, tidak ada tombol mati.
- Grid pakai `minmax(min(100%,272px),1fr)` + satu kolom di bawah 600px; blok kode dipaksa
  `white-space:pre-wrap; overflow:auto` supaya tidak bisa mendorong overflow horizontal.
- `manifest.webmanifest` dan contoh `manifest.json` diperiksa baris per baris: JSON valid, tanpa trailing comma.
- CSS v5 hanya *menambah* aturan (struktur v4 tidak dihapus); kalaupun ada properti yang tidak dikenal
  browser, dampaknya cuma tampilan, bukan error.

**Catatan jujur:** screenshot headless untuk lapisan v5 diulang begitu sandbox browser hidup lagi.
Sementara itu, cek cepat: buka `index.html` lokal, lebarkan/sempitkan jendela, klik 6 tombol modul.

## 10. Alur 5 tahap (ringkas)

1. Naskah (Antigravity skill) → 2. Voice over (AI Studio TTS) → 3. Gambar/klip (Flow) →
4. Rakit (FFmpeg di PC) → 5. Upload & metadata (YouTube Studio).
Detail tiap tahap ada di tab **Pipeline 5 Tahap**; klik kartu tahap untuk membuka instruksi + tombol salin.
