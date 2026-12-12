# ENGINE.md — Kenken Studio v6

Pipeline per judul: storyboard -> voice-over -> satu gambar per adegan -> FFmpeg render -> artifact MP4.

## Model dan integrasi
- Naskah: `MODEL_SCRIPT` (repo variable), saat ini model Gemini API `gemini-3.8-flash`.
- Metadata: `MODEL_META` (repo variable), saat ini `gemini-3.8-flash-lite`.
- TTS: `MODEL_TTS=gemini-3.8-flash-tts`, voice Riko, gaya narasi horor. Key tetap hanya di GitHub Actions Secrets.
- Gambar: workflow memakai Gemini API Interactions API dengan model `gemini-nano-banana-2.1`, rasio 16:9, satu gambar per scene. `IMAGE_COUNT=1` dan `IMAGE_RATIO=16:9` menjadi repository variables; output disimpan per scene lalu dirakit ke MP4.
- **Google Flow bukan API yang digunakan oleh langkah di atas.** Nama model Nano Banana 2.1 dan pengaturan 16:9/1 output juga tersedia melalui Gemini API, tetapi tidak membuat workflow ini terhubung ke aplikasi UI Google Flow. Jangan menyatakan video dihasilkan melalui Flow kecuali integrasi resmi Flow tersedia dan diuji.
- Endcard dan overlay menggunakan input workflow.
- YouTube harus `tidak, artifact aja` kecuali Kenken secara terpisah meminta publikasi.

## Keamanan
- Jangan mencetak, membaca balik, atau menaruh API key/token di file, issue, log, commit, atau halaman publik.
- Gunakan GitHub Actions Secrets untuk kredensial.
- Jangan menjalankan kode pihak ketiga atau memasang skill tanpa izin.
- Jangan memakai endpoint privat Flow atau browser automation tidak resmi untuk memalsukan integrasi.
