// Ep. 2 — Satu Kali Catat di SIMPUS, Terisi di ASIK (rancangan §2, case 2.1–2.7). Petugas.
// STATUS: rencana adegan (fase A). Komponen dan `specs` ditulis di fase B, setelah klip CKG Bot direkam.
// Naskah: narasi/ep2.json (blok e2-00 .. e2-65). Rekaman:
//   record/ep2_simpus.mjs  → ep2-simpus (Siti, Darmawan penuh), ep2-simpus-cepat (Sumarni, Fajar, Lestari, Hendra)
//   record/ep2_ckgbot.mjs  → ep2-ckgbot (fase B: Rina masuk lewat menu CKG Bot di SIMPUS, popup seperti ep1)
// Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir" (pola ep1). Logo Demak di klip SIMPUS sudah disamarkan
// di halaman oleh perekam (CSS), jadi meta SIMPUS tidak perlu `blur`; klip ep2-ckgbot butuh blur untuk logo di
// halaman SIMPUS awal (region "logo-header", sama seperti ep1-simpus).
//
// ───────────────────────── RENCANA ADEGAN ─────────────────────────
// #  blok            jenis                         isi layar
// 1  e2-00           motion Intro (TitleCard)      "Episode 2 · Satu Kali Catat di SIMPUS, Terisi di ASIK", audiens Petugas
//    fiktif          (otomatis, buildTimeline)
// 2  e2-01, e2-01b   motion Siti                   kartu tokoh "Siti Rahmawati, A.Md.Kep. · Perawat · Puskesmas Sukamaju"
//                                                  (RoleBadge "SIMPUS · Perawat"), lalu lima kartu pasien muncul satu per
//                                                  satu (Darmawan, Sumarni, Fajar, Lestari, Hendra) dengan ikon SIMPUS.
// 3  e2-02 .. e2-15  klip ep2-simpus               2.1 Darmawan direkam penuh, satu blok = satu aksi:
//                                                  02 login · 03 Pendaftaran + Nomor RM · 04 data pasien, Poli Umum,
//                                                  jadwal dr. Hana · 05 centang Cek Kesehatan Gratis (callout "Wajib
//                                                  untuk CKG Bot") · 06 Simpan → OK · 07 Data Antrian → Proses Antrian ·
//                                                  08 Skrining ILP → Ke Anamnesis · 09 petugas, kesadaran, keluhan ·
//                                                  10 tanda vital (sistol, diastol, TB, BB) · 11 Simpan → Ke Kunjungan ·
//                                                  12 lingkar perut · 13 diagnosis Z00.0 · 14 BMHP, asuhan, jenis
//                                                  perawatan, status pulang → Kirim · 15 gulir ke atas, sorot tanda
//                                                  "Kunjungan CKG". meta: role "SIMPUS · Perawat", url "simpus.app",
//                                                  phases per halaman (/pendaftaran, /antrian, /skrining_ilp, /anamnesis,
//                                                  /kunjungan) dari mark "penuh-*-darmawan".
// 4  e2-16 .. e2-19  motion Montase (screen:true)  2.1 dipercepat: komponen lokal episode (bukan ClipScene, tanpa ubah
//                                                  komponen bersama) memutar potongan ep2-simpus-cepat dengan
//                                                  OffthreadVideo playbackRate ±4× di BrowserFrame, di-crop ke area
//                                                  formulir (header berlogo tidak ikut). Urutan: 16 grid 4 pasien
//                                                  ("sumarni".."hendra-selesai") · 17 Sumarni "sumarni-tinggi" (label
//                                                  "TB 158") lalu Fajar · 18 Lestari "lestari-berat" dan Hendra
//                                                  "hendra-berat" diputar 1× dengan sorotan merah pada angka 6 dan 7 ·
//                                                  19 kartu "SIMPUS menerima tanpa peringatan" + "Episode 3".
//                                                  Alternatif bila montase lokal tidak cukup: opsi `speed` di
//                                                  timeline.ts/ClipScene (perubahan komponen bersama, minta izin).
// 5  e2-20 .. e2-26  motion Malam                  2.2 (M; mode R tidak dipakai, lihat bawah): langit malam + jam
//                                                  tanpa angka jam (jangan sebut pukul: riwayat seeder bisa bergeser),
//                                                  FlowDiagram/FLOW_STEPS disorot per kata kerja (menarik, membaca,
//                                                  digabungkan, diisi, didaftarkan) seperti MalamIni di ep1, dengan
//                                                  penghitung per langkah dari data seeder: 5 kunjungan SIMPUS · 4 baris
//                                                  ASIK (Darmawan, Sumarni, Hendra, Wati) · 6 pasien digabung/dicocokkan ·
//                                                  3 diisi · 2 didaftarkan. Portal ASIK TIDAK ditiru (§5.1 no. 4): "terisi
//                                                  di ASIK" = ilustrasi netral (kartu formulir dengan centang).
//                                                  e2-26: badge "Otomatis, tanpa membuka komputer".
// 6  e2-27           motion Pagi                   matahari pagi + kartu Rina (RoleBadge "CKG Bot · Petugas"):
//                                                  "Rina membuka CKG Bot dari menu di SIMPUS". (Alur SSO sudah diajarkan
//                                                  di Ep. 1, jadi tidak direkam ulang secara penuh; klip ep2-ckgbot
//                                                  dimulai dari tab CKG Bot yang baru terbuka.)
// 7  e2-28 .. e2-36  klip ep2-ckgbot               2.3 Pasien CKG: 28 halaman terbuka · 29 filter Tanggal diisi tanggal
//                                                  kunjungan · 30 enam baris · 31/31b/31c/31d sorot badge Cocok (hijau),
//                                                  Hanya SIMPUS (abu), Hanya ASIK (kuning) · 32 badge "Tergabung" ·
//                                                  33 badge "Di luar batas wajar" + banner kuning (hanya disebut, Ep. 3) ·
//                                                  34 Status = Cocok · 35 sorot Penggabungan + Umur · 36 Buka Darmawan.
//                                                  Callout: "Filter tetap tersimpan" di e2-46.
//                                                  NIK disamarkan 8 digit terakhir (§3.4): region per sel NIK yang
//                                                  dicatat perekam ("nik-<n>"), atau CSS di halaman seperti ep2_simpus.
// 8  e2-37 .. e2-45  klip ep2-ckgbot               2.4 detail Darmawan (Cocok): 37 kartu kepala "ASIK + SIMPUS" ·
//                                                  38 StatPill Sesuai / Terisi Salah Satu / Berbeda · 39 bagian Identitas
//                                                  (di atas, ASIK-wins) · 40 gulir ke Tekanan Darah / Gizi (SIMPUS-wins) ·
//                                                  41 baris bergaris hijau · 42 baris bergaris kuning · 43 "Berbeda 0" ·
//                                                  44 klik baris Berat Badan · 45 sorot kolom ASIK | SIMPUS.
// 9  e2-46           klip ep2-ckgbot               Kembali → daftar masih Tanggal + Status Cocok (filter tersimpan,
//                                                  §7.12 zustand) — callout "Filter tetap tersimpan".
// 10 e2-47 .. e2-52  klip ep2-ckgbot + motion       2.5 Status = Hanya SIMPUS → Fajar, Lestari · 49–50 motion kecil
//                                                  "Daftarkan ke ASIK" + kartu alamat default (Jawa Barat / Garut /
//                                                  Tarogong Kidul / Jayaraga dari Ep. 1) karena alamat yang dipakai TIDAK
//                                                  tampil di layar petugas · 51 Buka Fajar, tab "SIMPUS → ASIK" ·
//                                                  52 sorot badge status (masih Hanya SIMPUS).
// 11 e2-53 .. e2-57  klip ep2-ckgbot + motion       2.6 Status = Hanya ASIK → Wati (detail: tab ASIK saja) · 56–57 motion
//                                                  dua cabang: "Sudah diperiksa → nyalakan tanda Kunjungan CKG di SIMPUS"
//                                                  / "Belum datang → tidak perlu tindakan".
// 12 e2-58 .. e2-64  klip ep2-ckgbot               2.7 Jobs → Progress Sync ASIK (petugas: tanpa kolom Puskesmas, tanpa
//                                                  tombol Open): 5 baris, sorot Status "Berhasil", Pemicu "Otomatis",
//                                                  "Form terisi" (Lestari n-1/n), kolom Keterangan.
// 13 e2-65           motion Outro (Recap)          rangkuman + next "Konflik dan Nilai di Luar Batas Wajar", Episode 3.
//
// Mode R (§5.1 no. 3) tidak dipakai di Ep. 2: petugas tidak bisa membuka Jadwal Harian (canOpen) maupun detail sync
// (/sync-jobs/{id} internal-only, list tanpa tombol Open), dan daftar Progress Sync tidak streaming (hanya "Muat
// ulang"). Malam hari = motion graphic; paginya = riwayat yang sudah selesai dari seed_video.py sukamaju-malam.
// record/putar_job.py baru dibutuhkan untuk Ep. 6 (admin).
export {};
