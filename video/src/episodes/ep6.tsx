// Ep. 6 — Admin: Menjalankan dan Memantau Proses (rancangan §2, case 6.1–6.8). Admin internal, ±8–9 menit.
// STATUS: rencana adegan (fase A). Komponen dan `specs` ditulis di fase B, setelah klip direkam: file ini sengaja
// tidak mengimpor durasi.json / klip yang belum ada (tsconfig memeriksa seluruh src, jadi impor yang hilang akan
// mematahkan typecheck episode lain).
// Naskah: narasi/ep6.json (blok e6-00 .. e6-79, 81 blok dengan `fiktif`, maks 17 kata, rata-rata 10).
// Rekaman: record/ep6.mjs → ep6-masuk, ep6-jadwal, ep6-gabung, ep6-dashboard. Mode R: record/putar_job_ep6.py.
// Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir" (pola ep1). Keputusan §7 no. 5: episode admin = sedikit
// motion; kartu + narasi "fiktif" (otomatis lewat buildTimeline) dan label "Data fiktif" (Episode) tetap wajib.
// NIK: perekam menyamarkan 8 digit terakhir di halaman (overlay blur, bukan ubah DOM React), jadi meta tidak perlu
// `blur` untuk NIK. Kode: L = langsung, R = replay putar_job_ep6.py, M = motion.
//
// ───────────────────────── RENCANA ADEGAN ─────────────────────────
// #  blok            kode  jenis / klip                isi layar
// 1  e6-00           M     motion Intro (TitleCard)    "Episode 6 · Admin: Menjalankan dan Memantau Proses",
//                                                     sub "Jadwal Harian, backfill, Baca ASIK, sync, daftarkan",
//                                                     audience "Admin (tim CKG Bot)".
//    fiktif          M     (otomatis, buildTimeline)
// 2  e6-01, e6-02    M     motion Alur                 FlowDiagram/FLOW_STEPS (komponen bersama) disorot berurutan;
//                                                     e6-02: di bawah tiap langkah muncul chip nama halaman:
//                                                     Jadwal Harian (semua) · Baca ASIK · Penggabungan Data ·
//                                                     Progress Sync (isi + daftarkan). Satu adegan, dua segmen.
// 3  e6-03 .. e6-05  L     klip ep6-masuk              /login: radio "Admin" (bawaan sudah Admin, tetap diklik agar
//                                                     terlihat), #email, #password (typeSecret), "Masuk" → /dashboard.
//                                                     meta: role "CKG Bot · Admin", url "simpus.app/ckg-bot/login",
//                                                     phase → "/dashboard" dari mark "penuh-dashboard".
// 4  e6-06 .. e6-14  L     klip ep6-jadwal             6.1 riwayat: menu "Jadwal Harian" → tabel (Puskesmas, Target
//                                                     date, Status, Step, Started, Open) · sorot badge "Gagal" +
//                                                     "ASIK (FAILED)" · Open run Cibening gagal → "Jadwal harian ·
//                                                     Puskesmas Cibening", Ringkasan "Gagal di langkah Baca ASIK",
//                                                     "Galat:" (pesan "Login ASIK dijeda: …") · "Langkah": 4 baris
//                                                     (Tarik SIMPUS, Baca ASIK, Penggabungan, Isi dan daftarkan ke
//                                                     ASIK) · e6-14 sorot (TIDAK klik) "Jalankan ulang".
//                                                     callout: "Mengulang dari awal — login ke ASIK" pada Jalankan ulang.
// 5  e6-15 .. e6-23  L     klip ep6-jadwal             6.2: "Kembali" → "Date-range backfills" (tab Active/All) ·
//                                                     "Run for date range" → dialog: Puskesmas (AsyncCombobox,
//                                                     Cibening), Date from/Date to, Source "Both (SIMPUS + ASIK)",
//                                                     Merge mode "Normal (merge new patients)", sakelar "Also fill
//                                                     the ASIK exam…" + "Also create new patients in ASIK".
//                                                     e6-23: kursor ke "Start" + sorotan; TIDAK diklik (§5.1 no. 2).
//                                                     Klip memotong di sini; perekam menutup dialog (Cancel) di luar
//                                                     segmen, menjalankan `putar_job_ep6.py siapkan`, lalu reload.
// 6  e6-24 .. e6-26  R     klip ep6-jadwal             tab Active: baris Cibening, Range, Source "SIMPUS + ASIK",
//                                                     Progress "1/3", Cursor tanggal-2, badge "Berjalan" · "View
//                                                     runs" → dialog "Backfill: Puskesmas Cibening" (tanggal-1
//                                                     Berhasil, tanggal-2 Berjalan) · Open tanggal-2.
//                                                     callout: "Satu hari demi satu hari" pada Progress.
// 7  e6-27 .. e6-33  R     klip ep6-jadwal             6.1 berjalan + 6.3: detail run (Tarik SIMPUS "Selesai", Baca
//                                                     ASIK badge "Berjalan") · "Buka" → "Detail baca ASIK" + "Live
//                                                     log" (badge streaming). Perekam menjalankan `baca-asik` di latar.
//                                                     e6-30 sorot baris "CAPTCHA_LOCAL: svm conf=0.9x" (callout
//                                                     "Model lokal, tanpa LLM" — bukti layar untuk 6.8) · e6-31
//                                                     baris "Patient (API): …" · e6-32 kartu Scraped,
//                                                     Inserted/Updated · e6-33 kartu Duration, CPU avg / peak, RAM.
// 8  e6-34 .. e6-36  L     klip ep6-jadwal             menu "Baca ASIK": daftar, filter Puskesmas (AsyncCombobox) ·
//                                                     e6-36: lompat (goto, cut) ke detail Puskesmas Cibening, sorot
//                                                     (TIDAK klik) "Mulai scrape".
// 9  e6-37, e6-38    R     klip ep6-jadwal             kembali ke run (goto, cut) → "Muat ulang" → Penggabungan
//                                                     "Berhasil", baris "Isi dan daftarkan ke ASIK" "0/1 pasien ·
//                                                     1 berjalan".
// 10 e6-39 .. e6-45  R     klip ep6-jadwal             6.5: menu "Progress Sync" ("Progress Sync ASIK") · baris pasien A
//                                                     "Berjalan" · Open → "Sync ASIK" + Live log; perekam menjalankan
//                                                     `sync` di latar. e6-43 sorot "default-filled 4 required
//                                                     field(s)" · e6-44 kartu Submitted / Failed / Skipped ·
//                                                     e6-45 kartu "Form-by-form result".
// 11 e6-46 .. e6-49  L     klip ep6-jadwal             6.5 form ditahan: goto (cut) job seeder LENI SETIAWATI
//                                                     (Puskesmas Mekarsari, implausible "Berat Badan (Kg)") · kartu
//                                                     Skipped = 1 · baris "Gizi (BB - TB - Lingkar Perut) Perempuan
//                                                     → incomplete_data". Kotak Log riwayat seeder TIDAK disorot
//                                                     (formatnya bukan format runner asli, lihat laporan fase A).
// 12 e6-50 .. e6-57  R+L   klip ep6-jadwal             6.6: Progress Sync → "Muat ulang" → job daftarkan pasien B
//                                                     "Berjalan" (perekam menjalankan `daftarkan` di latar) · Open →
//                                                     log "[create] registering…", "Step 12: Daftarkan dengan NIK
//                                                     (COMMIT)", "[create] registered (ticket=…)" → isi pemeriksaan ·
//                                                     kembali, Status = "Gagal" · kolom Keterangan: pasien C "NIK, nama,
//                                                     atau tanggal lahir tidak cocok dengan Dukcapil…" (R) dan baris
//                                                     seeder "Pasien sudah tercatat menerima layanan di ASIK." (L).
// 13 e6-58, e6-59    M     motion Wali                 kartu peringatan (pola BelumTerhubung ep1): "Anak < 6 tahun ·
//                                                     butuh data wali" → "Dilewati otomatis, tanpa job" → "Daftarkan
//                                                     manual di ASIK". Teks layar memakai kalimat aplikasi untuk kasus
//                                                     satu pasien: "Pasien perlu didaftarkan dengan data wali.
//                                                     Daftarkan manual di ASIK." Portal ASIK tidak ditiru.
// 14 e6-60           L     klip ep6-jadwal             goto (cut) detail pasien Hanya SIMPUS bertanda CKG (Cibening
//                                                     tanggal-3), sorot (TIDAK klik) "Daftarkan ke ASIK".
// 15 e6-61           R     klip ep6-jadwal             goto (cut) run → perekam menjalankan `selesai` → "Muat ulang"
//                                                     → badge "Berhasil", "3/3 pasien · 1 gagal".
// 16 e6-62 .. e6-68  L     klip ep6-gabung             6.4 LANGSUNG (merge lokal, tanpa LLM): "Penggabungan Data" →
//                                                     "Mulai job merge": Puskesmas Mekarsari + Tanggal (tanggal dgn
//                                                     pasien Cocok terbanyak) → pratinjau "Semua N pasien yang cocok …
//                                                     sudah memiliki data gabungan" · sakelar "Paksa merge ulang" ·
//                                                     klik "Gabungkan" → "Detail penggabungan" + log ("start: …",
//                                                     "[run] …", "done: …") · e6-66 callout "MERGE_USE_LLM = false
//                                                     (bawaan)" · e6-67 goto detail pasien Cocok Mekarsari → klik
//                                                     "Gabungkan ulang" (BUKAN "Scrape ulang ASIK") → detail job,
//                                                     Meta "Force re-merge: yes".
// 17 e6-69 .. e6-73  L     klip ep6-dashboard          6.7: "Dashboard" → kartu "Nilai di luar batas wajar" (sorot
//                                                     baris + "Buka" / "Lihat semua (N)", tidak diklik) · "Rata-rata
//                                                     Sumber Daya" (Job Scrape, Job Merge) · klik "7d" lalu "30d".
// 18 e6-74 .. e6-76  M     motion Lanjutan             tiga kartu: (1) captcha → "Model lokal (SVM)", "ragu → minta
//                                                     captcha baru", (2) "LLM opsional": MERGE_USE_LLM=false,
//                                                     ASIK_CAPTCHA_SOLVER=local (bawaan), (3) Kalkulator.
// 19 e6-77, e6-78    L     klip ep6-dashboard          6.8: grup "Referensi" → "Kalkulator" ("Kalkulator Kapasitas")
//                                                     · ketik di "Puskesmas" dan "Pasien harian per puskesmas" ·
//                                                     sorot "Core dibutuhkan", "RAM puncak", "Rekomendasi tier server".
// 20 e6-79           M     motion Outro (Recap)        langkah: Jadwal Harian & backfill · Baca ASIK · Progress Sync
//                                                     (default, ditahan, daftarkan) · Penggabungan tanpa LLM ·
//                                                     Dashboard & Kalkulator; next "FAQ dan Troubleshooting".
//
// meta (fase B): semua klip role "CKG Bot · Admin", url "simpus.app/ckg-bot/<path>", phases per navigasi
// (/cron-runs, /cron-runs/<id>, /scrape-jobs/<id>, /scrape-jobs, /puskesmas/<id>, /sync-jobs, /sync-jobs/<id>,
// /patients/<id>, /merge-with-ai, /merge-with-ai/<id>, /dashboard, /calculator) dari klik berlabel di ep6.mjs.
export {};
