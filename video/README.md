# Workspace Video Tutorial CKG Bot

Satu workspace untuk semua episode (Video Pengantar, Ep. 1–6, dan FAQ; id komposisi pengantar tetap `ep0`). Rancangan series: `rancangan-series-tutorial-ckg-bot.md`.
Video dirakit dengan Remotion dari motion graphic, rekaman layar Playwright, dan narasi Pocket TTS.

| Episode | Hasil |
|---|---|
| Video Pengantar: Pengenalan CKG Bot | `out/ckgbot-pengantar.mp4` |
| Ep. 1 Masuk dari SIMPUS dan Menyiapkan Puskesmas | `out/ckgbot-ep01-masuk-dan-persiapan.mp4` (rekam ulang: `reset_ep1.py --hapus` dulu; snapshot akhir `snapshot-db/ep1-akhir.dump`) |

## Prasyarat

- Node 24: `export PATH=$HOME/.nvm/versions/node/v24.15.0/bin:$PATH`.
- `node_modules` adalah symlink ke `~/Documents/sidahub/video/node_modules`. Tidak perlu `npm install`.
- `ffmpeg`, Google Chrome (untuk merekam), dan Pocket TTS di `/home/zufar/apps/pocket-tts`.
- Untuk merekam (mode L dan R): ckg-ai lokal (frontend :3000 `/admin`, backend :8000), SIMPUS lokal, data seeder video,
  dan **Celery worker/beat mati** (rancangan §5.1). Jangan pernah membuka ASIK asli dari skenario rekam.

## Letak media (disk root nyaris penuh)

Semua media ada di drive SESASI, bukan di disk root:

- `public/` → `/media/zufar/SESASI/project/sidak/ckg-bot/video/public` (`rekaman/`, `narasi/<ep>/`)
- `out/` → `/media/zufar/SESASI/project/sidak/ckg-bot/video/out`
- File sementara (frame rekaman, bundel Remotion, potongan narasi, sesi login per peran):
  `/media/zufar/SESASI/project/sidak/ckg-bot/video/tmp`
- Bobot model Pocket TTS: `/media/zufar/SESASI/project/sidak/ckg-bot/video/hf` (dipakai lewat `HF_HOME`)

## Langkah per episode (contoh Video Pengantar, id `ep0`)

1. `npm run record:epN` (tambahkan script `"record:epN": "node record/epN.mjs"` saat episode itu dibuat): merekam klip
   ke `public/rekaman/` (Video Pengantar tidak punya rekaman). Skenario ditulis di
   `record/epN.mjs` memakai `recordClip()` dari `record/lib.mjs`. Sesi login per peran bisa dipakai ulang lewat
   `state: statePath("petugas")` dan disimpan dengan `saveState`. Daftarkan klip baru di `src/lib/clips.ts`.
2. `npm run narasi -- ep0`: membuat narasi dari `narasi/ep0.json`.
   - Mengulang satu blok: `python3 record/buat_narasi.py ep0 e0-05`.
   - Blok narasi pendek seperti sidahub: satu aksi per blok, maks. 25 kata (rata-rata ±12). Blok yang lebih panjang ditolak.
   - Pelafalan istilah di `narasi/lafal.json` (CKG → "Ce Ka Ge", sync → "sing"). Subtitle tetap memakai naskah asli.
3. `npm run studio`: pratinjau.
4. `npm run render -- ep0`: render 1080p30, lalu normalisasi audio (`loudnorm=I=-16:TP=-1.5:LRA=11`, AAC 48 kHz 192k).
   Episode baru perlu slug di `record/render.mjs` dan `<Composition id="epN">` di `src/Root.tsx`.

## Pernyataan data fiktif (wajib, rancangan §3)

- Setiap `narasi/epN.json` wajib punya blok `{"id": "fiktif", "text": "Semua data dalam video ini fiktif dan hanya untuk contoh."}`.
  Render menolak episode tanpa blok ini, dan `buildTimeline` juga gagal di studio.
- Kartu pembuka (`FictionNotice`) disisipkan otomatis setelah kartu judul. Jangan tulis `fiktif` di `specs`.
- Label "Data fiktif" (`FictionBadge`) tampil otomatis di setiap segmen rekaman, dan di adegan motion yang diberi `screen: true`.

## Struktur kode

- `src/episodes/epN.tsx`: daftar segmen (satu blok narasi per segmen) dan adegan khusus episode.
- `src/components/`: `Episode`, `TitleCard`, `FictionNotice`, `FictionBadge`, `RoleBadge`, `BrowserFrame`, `ClipScene`,
  `FlowDiagram`, `Recap`, `Subtitle`.
- `src/lib/`: `timeline.ts` (susunan segmen), `clips.ts` (daftar rekaman), `camera.ts` (zoom dan kursor dari log klik).
- `src/theme.ts`: token warna dari `frontend-internal/app/globals.css` (CLAUDE.md §7.16).
