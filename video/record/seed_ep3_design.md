# Ep. 3 — keadaan data dan urutan Phase B

Draft Phase A, 17 Desember 2026. Belum ada yang dijalankan. Skrip: `record/seed_ep3.py`, `record/ep3.mjs`.

## Keadaan yang dibutuhkan

| Titik | Lestari (BB 6) | Hendra (BB 7, ASIK 72) | Sumarni | Fajar |
|---|---|---|---|---|
| **A. Pagi setelah malam pertama** (akhir Ep. 2, `seed_video.py sukamaju-malam`) | Hanya SIMPUS, tanpa merge, sudah didaftarkan (`asik_synced_at`), `implausible_fields=[Berat Badan (Kg) 20–300]`, form Gizi ditahan | Cocok + Tergabung, baris BB merah "memakai nilai ASIK" (72), `implausible_fields` tetap ada | Cocok, TB konflik 150/158 | Hanya SIMPUS, didaftarkan |
| **B. Setelah Siti mengedit SIMPUS** (klip `ep3-simpus`) | SIMPUS BB 60 | SIMPUS BB 72 | — | — |
| **C. Pagi setelah malam kedua** (`seed_ep3.py sukamaju-koreksi`) | Cocok + Tergabung, tanpa tanda, sync baru (semua form) | Tergabung ulang, BB 72 = 72 "Sesuai", tanpa tanda, sync baru | tidak berubah | Cocok + Tergabung, tidak di-sync ulang |

Banner hilang di C hanya bila **Hendra juga dikoreksi**: nilai ASIK yang dipakai tidak menghapus
`implausible_fields`. Karena itu Siti juga mengedit Hendra (7 → 72). Kalau Hendra tidak dikoreksi, banner
tetap ada dengan "1 pasien", dan e3-49 / e3-53 harus ditulis ulang.

## Kenapa `sukamaju-koreksi` seperti ini (jalur kode yang ditiru)

1. **Tarik SIMPUS** = `store_visits` yang asli (dengan item dari `fetch_ckg_visits` lokal, diperiksa dulu
   BB Lestari = 60 dan Hendra = 72 sebelum ada yang ditulis). `content_hash` Lestari dan Hendra berubah.
   `_reset_corrected` hanya menyentuh baris **Cocok**, jadi Hendra kehilangan `merged_at` + `asik_synced_at`.
   Lestari tidak, karena barisnya masih Hanya SIMPUS.
2. **Baca ASIK** (fiktif, tanpa ASIK): Lestari dan Fajar didaftarkan semalam, jadi sekarang mereka ada di ASIK.
   Lestari tanpa form Gizi (`asik_blob(..., "tanpa_gizi")`, karena form itu ditahan), Fajar lengkap.
   `upsert_from_scrape` → `sync_match` menjadikan keduanya Cocok dengan `merged_at` NULL.
3. **Merge asli** (NORMAL, tanpa LLM) memproses Lestari, Fajar, dan Hendra.
   - Lestari: BB 60 kini wajar. `_released_hold` (lama: BB, baru: kosong) menghapus `asik_synced_at`.
   - Hendra: 72 = 72, `implausible_fields` kosong.
   - Fajar: `asik_synced_at` tetap terisi (tidak ada yang ditahan).
4. **Sync NORMAL** ditiru persis seperti `sync.run_cron_batch`: merged, ada data ASIK, `asik_synced_at`
   NULL, sehingga yang ter-sync tepat Lestari dan Hendra. Skrip berhenti kalau hasilnya lain.
   `PRUNE_UNCHANGED_FORMS=False`, jadi semua form dikirim (n/n).
5. **CREATE**: tidak ada kandidat. Skrip memeriksa jumlahnya 0.
6. Cache Analisis Konflik dihangatkan (`warm_conflict_summary`). Setelah itu tinggal baris TB Sumarni.

Pembatasan yang sama dengan `sukamaju-malam`: satu CronRun untuk tanggal kunjungan `d` di dalam satu
CronBackfill, tanpa ASIK, tanpa Celery. Waktu "malam kedua" tidak bisa di masa depan, jadi dimundurkan ke
`max(akhir sync malam pertama + 2 menit, sekarang − 25 menit)`.

## Urutan Phase B (setelah Ep. 1 dan Ep. 2 selesai dan pemiliknya menyerahkan keadaan)

1. `python3 record/buat_narasi.py ep3` (perlu `durasi.json` sebelum merekam). Uji angka yang dieja.
2. Daftarkan `"record:ep3"` di `package.json`, slug di `render.mjs`, `<Composition id="ep3">` di `Root.tsx`,
   dan klip `ep3-masuk`, `ep3-pagi`, `ep3-simpus`, `ep3-sesudah` di `src/lib/clips.ts` (file bersama, lihat laporan).
3. `seed_ep3.py cek`: harus keadaan A (Lestari / Hendra ditandai, jadwal aktif 0).
4. `seed_ep3.py warm`: cache Analisis Konflik (ditulis ke Redis saja).
5. **Probe** SIMPUS sebagai Siti tanpa merekam: menu Poli > Data Kunjungan, Periode, tombol Edit Data Anamnesis,
   dialog Simpan (TODO di `ep3.mjs`). Hanya baca, jangan simpan.
6. `node record/ep3.mjs pagi` (SSO Rina, keadaan A).
7. `node record/ep3.mjs simpus`: **menulis SIMPUS lokal** (BB Lestari 60, Hendra 72). Koordinasikan dengan
   pemilik SIMPUS (agen Ep. 2).
8. `seed_ep3.py sukamaju-koreksi` → keadaan C. Ini menarik SIMPUS lokal (:8001).
9. `node record/ep3.mjs sesudah`.
10. `seed_ep3.py cek`, lalu snapshot `snapshot-db/ep3-akhir.dump`.

## Rekam ulang

- Hanya klip `pagi`: `seed_ep3.py hapus` (memulihkan kolom pasien dari marker `.dibuat-ep3.json` dan
  menghapus job malam kedua), lalu `warm`. Catatan: `simpus_visits` tetap berisi versi terkoreksi, jadi baris
  Hanya SIMPUS → ASIK Lestari di tab pratinjau akan menampilkan 60, bukan 6. Untuk klip pagi yang benar,
  BB di SIMPUS harus kembali ke 6/7 dulu (tulis SIMPUS), lalu `sukamaju-malam` dijalankan ulang (milik Ep. 2).
- `sukamaju-malam` yang dijalankan ulang **setelah** koreksi: jalankan `seed_ep3.py hapus` dulu. Wipe milik
  `sukamaju-malam` tidak mengenal job malam kedua.

## Tanggal di layar

`Pasien CKG` memakai tanggal hari ini sebagai filter bawaan. Kalau Ep. 2 dan Ep. 3 direkam pada hari yang
sama dengan tanggal kunjungan, daftar langsung terisi, tetapi jam job (Mulai) memperlihatkan siang hari, bukan
pukul 21.00. Karena itu kamera tidak di-zoom ke kolom Mulai. Kalau kunjungan bertanggal kemarin, daftar
menampilkan tanggal hari ini, jadi pakai banner "Lihat pasien" (semua tanggal) atau ganti filter tanggal.

## Catatan Phase B (direkam 2026-12-18)

- Tarik SIMPUS memakai `SIMPUS_API_URL` dari `backend/.env` (`https://sidak.test/api`). Sertifikat daun Valet
  untuk sidak.test kedaluwarsa 2026-07-15 (CA-nya masih berlaku), jadi `seed_ep3.py` mematikan verifikasi TLS
  hanya untuk host itu. `:8001` tidak lagi melayani SIDAK-BE.
- Malam kedua = d+1 pada jam jadwal (2026-12-18 21:0x WIB), saat direkam masih di masa depan. `merged_at` dan
  `computed_at` cache Analisis Konflik disamakan dengan malam/pagi itu.
- Rekam ulang klip `simpus` butuh BB 6/7 lagi di SIMPUS. Itu tulis SIMPUS (data Ep. 2), jadi tanya pemiliknya dulu.
  Setelah itu jalankan lagi `sukamaju-koreksi`: `hapus` tidak memulihkan `simpus_visits.content_hash`.
