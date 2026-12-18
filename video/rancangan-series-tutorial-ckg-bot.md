# Rancangan Series Video Tutorial — CKG Bot

**Tujuan series:** petugas puskesmas cukup mencatat kunjungan CKG **satu kali di SIMPUS**, lalu tahu cara menyiapkan dan memantau CKG Bot sampai data terisi di ASIK. Admin dan Pemantau tahu cara menjalankan, memantau, dan memperbaiki prosesnya.
**Format:** motion graphic + rekaman layar otomatis (Playwright) + narasi **Pocket TTS** (`/home/zufar/apps/pocket-tts`), dirakit dengan Remotion. Pola produksi sama dengan `sidahub/video/episodes` (lihat §6).
**Total:** Video Pengantar ditambah 6 episode inti (Ep. 1–6), sekitar 45–50 menit, ditambah video FAQ/Troubleshooting. Video pengantar tidak disebut "Episode 0" (keputusan 2026-12-18).

---

## 1. Gambaran Alur dan Peran

```
SIMPUS (sekali catat)      CKG BOT (otomatis, terjadwal)                                      ASIK
─────────────────────      ──────────────────────────────────────────────────────            ────
Petugas mencatat           1. Tarik kunjungan CKG dari SIMPUS                                  Pemeriksaan
kunjungan CKG        ──►   2. Baca data pasien yang sudah ada di ASIK                    ──►   terisi /
                           3. Gabungkan (cocokkan NIK + tanggal, cek konflik & batas wajar)    pasien baru
                           4. Isi ASIK (sync)        5. Daftarkan pasien baru (create)          terdaftar
```

Status pasien sepanjang series: **Hanya SIMPUS → Cocok → Tergabung → Tersinkron ke ASIK**, plus cabang **Hanya ASIK**, **Konflik**, dan **Di luar batas wajar**.

| Peran | Masuk lewat | Wajib tonton |
|---|---|---|
| Petugas Puskesmas | Menu **CKG Bot** di SIMPUS (tanpa password terpisah) | Pengantar, Ep. 1, 2, 3, FAQ |
| Pemantau (Dinkes) | Halaman login, pilih **Pemantau** | Pengantar, Ep. 4, FAQ |
| Admin (tim CKG Bot) | Halaman login, pilih **Admin** | Semua episode |

---

## 2. Daftar Episode dan Cakupan Case

Setiap case di bawah adalah perilaku aplikasi yang nyata hari ini (CLAUDE.md §7.15, §9, §10). Kolom **Cara rekam** memakai kode di §5.2: **L** = layar langsung (lokal), **R** = progres job diputar ulang dari data demo, **M** = motion graphic saja.

### Video Pengantar — Pengenalan CKG Bot (±3 menit) · *semua peran*
| # | Case | Cara rekam |
|---|---|---|
| 0.0 | Kartu dan narasi pernyataan data fiktif (§3, sama untuk setiap episode). | M |
| 0.1 | Masalah lama: petugas mencatat dua kali (SIMPUS dan ASIK). Solusi: catat sekali di SIMPUS. | M |
| 0.2 | Alur 5 langkah pada §1, disorot satu per satu. | M |
| 0.3 | Tiga peran beserta menu yang dilihat masing-masing (tiga sidebar berdampingan). | L |
| 0.4 | Peta tonton per peran. | M |

### Ep. 1 — Masuk dari SIMPUS dan Menyiapkan Puskesmas (±8 menit) · *Petugas*
| # | Case | Cara rekam |
|---|---|---|
| 1.1 | Login SIMPUS sebagai petugas (role 3), lalu buka menu **CKG Bot**. Tab CKG Bot terbuka tanpa login lagi. Sesi berlaku 8 jam. | L |
| 1.2 | Kunjungan SSO pertama dari puskesmas yang sudah terdaftar membuat data puskesmas otomatis, dengan **jadwal masih mati**. | L |
| 1.3 | **Kredensial ASIK**: isi email dan kata sandi akun ASIK puskesmas, lalu simpan. Kredensial hanya bisa ditulis, tidak bisa dilihat lagi. Tampilkan juga jejak audit "diubah oleh/kapan". | L |
| 1.4 | Ganti kredensial, lalu hapus kredensial. | L |
| 1.5 | **Alamat default pasien baru** (kartu di halaman Jadwal Otomatis): tampilkan saran dari wilayah SIMPUS (provinsi, kabupaten, kecamatan; SIMPUS lokal tidak punya kelurahan Garut), pilih kelurahan, lalu simpan. Jelaskan bahwa alamat ini terisi otomatis bila keempat level cocok. | L |
| 1.6 | **Jadwal Otomatis**: nyalakan, pilih jam, aktifkan "Isi ASIK otomatis", lalu "Daftarkan pasien baru" (hanya bisa bersama sync). Tampilkan daftar prasyarat: kredensial ASIK, tidak sedang dijeda, alamat default. | L |
| 1.7 | Keluar: kembali ke SIMPUS, bukan ke halaman login. | L |

### Ep. 2 — Satu Kali Catat di SIMPUS, Terisi di ASIK (±9 menit) · *Petugas*
| # | Case | Cara rekam |
|---|---|---|
| 2.1 | Perawat **Siti Rahmawati** (SIMPUS role 21, "All Role pelayanan") mencatat kunjungan CKG di SIMPUS: **Pendaftaran** (Nomor RM, Poli Umum, centang "Cek Kesehatan Gratis") → **Data Antrian** → Proses → **Anamnesis** (tensi, TB, BB) → **Kunjungan** (lingkar perut, diagnosis Z00.0, Kirim). Satu pasien direkam penuh, sisanya dipercepat. Lestari tercatat BB **6**; SIMPUS menerimanya tanpa peringatan. | L |
| 2.2 | Malam harinya jadwal berjalan: tarik SIMPUS → baca ASIK → gabung → isi → daftarkan. | M + R |
| 2.3 | **Pasien CKG**: daftar dan filter tanggal, status (Cocok / Hanya ASIK / Hanya SIMPUS), penggabungan, dan umur. Filter tetap tersimpan setelah membuka detail lalu kembali. | L |
| 2.4 | **Detail pasien Cocok**: identitas diambil dari ASIK, isian klinis dari SIMPUS. Baca warna baris (Sesuai, Terisi salah satu, Konflik) dan buka satu baris untuk membandingkan ASIK dengan SIMPUS. | L |
| 2.5 | **Pasien baru (Hanya SIMPUS + ditandai CKG)**: didaftarkan ke ASIK memakai alamat default. | L + R |
| 2.6 | **Hanya ASIK**: pasien yang terdaftar di ASIK tetapi belum dicatat di SIMPUS pada tanggal itu. Apa artinya dan apa yang perlu dilakukan. | L |
| 2.7 | **Progress Sync**: daftar job sync milik puskesmas sendiri beserta statusnya. | L (data demo) |

### Ep. 3 — Konflik dan Nilai di Luar Batas Wajar (±6 menit) · *Petugas*
| # | Case | Cara rekam |
|---|---|---|
| 3.1 | **Analisis Konflik**: daftar field yang nilainya berbeda antara ASIK dan SIMPUS. Aturannya: isian klinis mengikuti SIMPUS, identitas mengikuti ASIK. | L |
| 3.2 | **Banner "Nilai di luar batas wajar"** di Pasien CKG, lalu **Lihat pasien** untuk memfilter semua tanggal. | L |
| 3.3 | Detail: berat badan **6 kg** pada pasien dewasa (salah ketik dari 60). Baris ditandai merah: "tidak dikirim ke ASIK". | L |
| 3.4 | Varian: ASIK punya nilai wajar sehingga nilai ASIK yang dipakai ("memakai nilai ASIK"). | L |
| 3.5 | Siti memperbaiki di SIMPUS: kunjungan Lestari → **Edit** di kartu Data Anamnesis → BB 60 → simpan. Jelaskan apa yang terjadi berikutnya, sesuai keputusan §7 no. 3. | L + M |

### Ep. 4 — Memantau Seluruh Puskesmas (±4 menit) · *Pemantau dan Admin*
| # | Case | Cara rekam |
|---|---|---|
| 4.1 | Login dengan peran **Pemantau**: hanya bisa membaca, tanpa tombol aksi. | L |
| 4.2 | Filter Pasien CKG per puskesmas, membandingkan antarpuskesmas, dan membuka detail. | L |
| 4.3 | Analisis Konflik dan Progress Sync lintas puskesmas. | L |
| 4.4 | Halaman yang tidak bisa dibuka Pemantau langsung diarahkan kembali. | L |

### Ep. 5 — Admin: Mendaftarkan dan Mengelola Puskesmas (±7 menit) · *Admin*
| # | Case | Cara rekam |
|---|---|---|
| 5.1 | Puskesmas yang ikut serta ditentukan di SIMPUS (allowlist `ckg_pull_users.php`). Ini dikerjakan tim teknis dan cukup dijelaskan. | M |
| 5.2 | **Puskesmas lama harus ditautkan dulu**: isi "ID Puskesmas SIMPUS" sebelum SSO pertama. Kalau tidak, akan terbentuk baris kedua yang kosong. | L |
| 5.3 | Detail puskesmas: kredensial ASIK (sisi admin), alamat default, dan konfigurasi cron (mode merge, lookback, offset). | L |
| 5.4 | **Login ASIK dijeda**: dua kali gagal login membuat proses berhenti. Tunjukkan banner dan **Lanjutkan login** tanpa kredensial baru, atau ganti kredensial (cara ini juga membersihkan jeda). | L (status disiapkan seeder) |
| 5.5 | Kunjungan SSO dari puskesmas yang dicabut atau belum terhubung ditolak dengan pesan yang sesuai. | L |

### Ep. 6 — Admin: Menjalankan dan Memantau Proses (±9 menit) · *Admin*
| # | Case | Cara rekam |
|---|---|---|
| 6.1 | **Jadwal Harian**: satu run harian per langkah (SIMPUS → ASIK → merge → sync → create) beserta status tiap langkah, lalu buka detail. | L + R |
| 6.2 | **Backfill**: jalankan ulang rentang tanggal tertentu. | L + R |
| 6.3 | **Baca ASIK**: mulai, progres langsung, dan log. | R |
| 6.4 | **Penggabungan**: per tanggal atau per NIK, dengan *force remerge*. Tunjukkan bahwa penggabungan kini tanpa LLM secara default (`MERGE_USE_LLM`). | L |
| 6.5 | **Progress Sync**: detail job, pengisian default untuk pertanyaan wajib (`asik_default_fills`), dan form yang dilewati. | R |
| 6.6 | **Daftarkan ke ASIK** (create): satu pasien atau sekaligus, beserta hasil per pasien (terdaftar, perlu wali, gagal). | R |
| 6.7 | **Dashboard**: kartu "Nilai di luar batas wajar" dan statistik sumber daya. | L |
| 6.8 | Lanjutan, singkat: captcha diselesaikan model lokal, LLM opsional, Kalkulator kapasitas. | L |

### Pelengkap — FAQ dan Troubleshooting (±5 menit) · *semua peran*
Topik:
- Menu CKG Bot tidak muncul di SIMPUS (bukan petugas, atau puskesmas belum diizinkan).
- Muncul "Puskesmas belum terhubung ke CKG Bot".
- Kata sandi ASIK salah, sehingga login berhenti seketika dan dijeda.
- Jadwal menyala tetapi tidak berjalan (cek prasyarat).
- Pasien berstatus Hanya SIMPUS dan tidak terdaftar karena tidak ditandai CKG atau alamat default kosong.
- Nilai di luar batas wajar.
- Data sudah dikoreksi di SIMPUS tetapi belum berubah di ASIK.
- Sesi habis setelah 8 jam.

---

## 3. Studi Kasus: Pekan CKG di Puskesmas Sukamaju, Desember 2026

Semua episode mengikuti satu cerita bersambung. **Semua nama, NIK, dan akun fiktif**, dibuat oleh seeder video. Tidak ada data pasien atau akun asli. Data lokal saat ini hanya berisi 1 pasien, jadi seeder wajib dibuat.

**Pernyataan data fiktif wajib muncul di setiap video** (Video Pengantar, Ep. 1–6, dan FAQ), dalam tiga bentuk:
1. **Kartu pembuka**: tepat setelah kartu judul, tampil ±3 detik di tengah layar:
   *"Seluruh nama, NIK, puskesmas, akun, dan data pemeriksaan dalam video ini fiktif. Kemiripan dengan orang atau instansi sebenarnya hanyalah kebetulan."*
2. **Narasi**: dibacakan bersamaan dengan kartu pembuka, berupa blok tetap `fiktif` di setiap `narasi/epN.json`:
   *"Semua data dalam video ini fiktif dan hanya untuk contoh."*
3. **Label kecil yang menetap**: tulisan "Data fiktif" di pojok kiri bawah selama rekaman layar tampil, agar potongan video yang dibagikan terpisah tetap membawa keterangannya.

Ketiganya dibuat sebagai komponen bersama (`FictionNotice`, `FictionBadge`), dipasang lewat komponen `Episode`. Dengan begitu tidak ada episode yang bisa terlewat. Skrip render menolak episode yang naskahnya tidak memuat blok `fiktif`.

**Cerita:** Desember 2026, Puskesmas Sukamaju mengadakan pekan Cek Kesehatan Gratis. Sebelumnya, Bidan Rina mencatat setiap pemeriksaan dua kali, di SIMPUS lalu di ASIK. Puskesmas mulai memakai CKG Bot. Rina menyiapkan kredensial, alamat, dan jadwal (Ep. 1), lalu mencatat lima warga di SIMPUS (Ep. 2). Esok paginya, empat pasien sudah terisi atau terdaftar di ASIK. Satu pasien tertahan karena berat badannya tercatat 6 kg (Ep. 3). Dinas Kesehatan memantau seluruh puskesmas (Ep. 4), dan tim CKG Bot menangani puskesmas yang login ASIK-nya dijeda (Ep. 5–6).

### 3.1 Puskesmas (fiktif)
| Puskesmas | Peran dalam cerita |
|---|---|
| **Puskesmas Sukamaju** | Tokoh utama, baru bergabung |
| Puskesmas Mekarsari | Data latar sebulan, kondisi berjalan normal |
| Puskesmas Cibening | Login ASIK **dijeda** (Ep. 5.4) |
| Puskesmas Sindangsari | Puskesmas lama yang perlu ditautkan ke ID SIMPUS (Ep. 5.2) |

### 3.2 Tokoh
Akun dibuat oleh seeder. Password dan kredensial uji disimpan di file seed lokal, tidak ditulis di naskah. Email login admin dan pemantau memakai domain `contoh.example`, karena validasi email aplikasi menolak `.invalid`; email lain (kredensial ASIK, puskesmas) memakai `contoh.invalid`.
| Tokoh | Peran | Keterangan |
|---|---|---|
| Rina Marlina, A.Md.Keb. | Admin puskesmas (SIMPUS role 3), pengguna CKG Bot | Puskesmas Sukamaju. Menu CKG Bot di SIMPUS hanya untuk role 3. |
| Siti Rahmawati, A.Md.Kep. | Perawat (SIMPUS role 21, "All Role pelayanan") | Mencatat kunjungan CKG di SIMPUS (Ep. 2, Ep. 3.5) |
| dr. Hana Pratiwi | Dokter Poli Umum | Hanya muncul sebagai jadwal praktek / pemeriksa |
| dr. Agus Setiawan | Pemantau | Dinas Kesehatan Kabupaten |
| Tim CKG Bot | Admin internal | — |

### 3.3 Kredensial ASIK di video
Kredensial yang diketik di Ep. 1 **fiktif**, mis. `pkm.sukamaju@contoh.invalid`, dan hanya disimpan di database lokal. Kredensial ini tidak pernah dipakai login ke ASIK (§5.1).

### 3.4 Enam pasien studi kasus (lima dicatat di SIMPUS, satu hanya di ASIK)
| Pasien (fiktif) | Kondisi | Case yang ditunjukkan |
|---|---|---|
| Bapak Darmawan, 52 th | Sudah terdaftar di ASIK, nilai sama | **Cocok**, semua baris Sesuai, tersinkron |
| Ibu Sumarni, 67 th (lansia) | Di ASIK tinggi badan 150, di SIMPUS 158 | **Konflik**: nilai akhir mengikuti SIMPUS (Ep. 3.1) |
| Sdr. Fajar, 24 th | Belum ada di ASIK, ditandai CKG | **Hanya SIMPUS → didaftarkan ke ASIK** (Ep. 2.5) |
| Ibu Lestari, 41 th | Berat badan tercatat **6** (seharusnya 60), tidak ada di ASIK | **Di luar batas wajar, tidak dikirim** (Ep. 3.3) |
| Bapak Hendra, 58 th | ASIK berat 72, SIMPUS **7** | **Di luar batas → memakai nilai ASIK** (Ep. 3.4) |
| Ibu Wati, 35 th | Terdaftar di ASIK, belum dicatat di SIMPUS hari itu | **Hanya ASIK** (Ep. 2.6) |

NIK dibuat dengan format valid tetapi fiktif, dengan tanggal lahir sesuai umur karena aplikasi memeriksa tanggal lahir dari NIK. Pakai kode wilayah yang jelas tidak mengacu pada orang sungguhan, dan samarkan NIK di layar (blur 8 digit terakhir) sebagai pengaman kedua.

### 3.5 Data latar
Agar daftar, Analisis Konflik, Jadwal Harian, dan dashboard tidak kosong, seeder mengisi data sebulan untuk 3 puskesmas lain:
- pasien dengan semua status;
- cron run sukses dan gagal;
- job scrape/sync/create yang sudah selesai, lengkap dengan log;
- 2–3 pasien di luar batas wajar;
- satu puskesmas dengan login dijeda.

**Urutan rekam:** Ep. 1 → 2 → 3 → 5 → 6 → 4, lalu Video Pengantar dan FAQ. Kondisi akhir satu episode menjadi kondisi awal episode berikutnya. Simpan snapshot database (`pg_dump` lokal) setiap selesai satu episode, seperti `sidahub/video/snapshot-db`.

---

## 4. Naskah dan Narasi

- **Naskah per episode:** `video/narasi/epN.json`, berisi satu blok `{id, text}` per aksi di layar (format sama dengan sidahub `narasi/ep1.json`). Teks ini juga menjadi subtitle.
- **Blok pendek, seperti sidahub** (rata-rata ±12 kata, sidahub ep1 maks. 28): satu blok = satu aksi, paling banyak dua kalimat pendek. `buat_narasi.py` menolak blok di atas **25 kata**. Adegan yang perlu menjelaskan beberapa hal dipecah menjadi beberapa blok dengan adegan yang bersambung, bukan satu blok panjang.
- **TTS:** `video/record/buat_narasi.py` memanggil `/home/zufar/apps/pocket-tts/narasi.sh` dengan suara `suara-citra-14s.wav`.
  - Teks dibacakan per frasa (maks. 10 kata, jeda koma 0,2 dtk dan titik 0,38 dtk), lalu digabung.
  - Hening di awal dan akhir dipotong.
  - Untuk mengulang satu blok: `python3 record/buat_narasi.py ep2 e2-07`.
- **Kamus lafal** `video/narasi/lafal.json`, hanya untuk TTS (subtitle tetap memakai ejaan asli). Usulan awal:
  | Tulisan | Dibaca |
  |---|---|
  | CKG | Ce Ka Ge |
  | SIMPUS | Simpus |
  | ASIK | Asik |
  | NIK | Nik |
  | SSO | Es Es O |
  | Dinkes | Dinkes |
  | Hb | Ha Be |
  | GDS | Ge De Es |
  | sync | sing |
  | backfill | bekfil |
  | dashboard | desbor |
  Uji setiap istilah sekali sebelum merekam satu episode penuh.
- **Gaya bahasa:** kalimat pendek, kata kerja aksi ("Klik", "Pilih", "Buka"), satu instruksi per kalimat, tanpa singkatan yang tidak dibacakan dengan jelas.

---

## 5. Rekaman Layar

### 5.1 Aturan keamanan (wajib, tidak bisa ditawar)
1. **Tidak ada satu pun permintaan ke ASIK asli selama produksi.** Kemkes hanya memberi akun produksi, sehingga setiap login dari rekaman bisa memicu lockout ASIK.
2. **Celery beat mati selama produksi; worker boleh hidup.** Worker diperlukan untuk tarik SIMPUS lokal, penggabungan, dan alamat otomatis, yang semuanya tidak menyentuh ASIK. Tanpa beat, tidak ada jadwal yang berjalan sendiri, dan semua `cron_configs` di DB video tetap `enabled=false`. Ep. 1.6 menyalakan jadwal di layar, lalu skrip rekam langsung mematikannya lagi. Tombol aksi yang mengirim tugas ASIK (Baca ASIK, backfill, sync, daftarkan, jalankan sekarang) **tidak pernah diklik** di rekaman; adegannya memakai mode R. Sebelum dan sesudah setiap klip, antrean `celery` di Redis diperiksa kosong. Daftar wilayah ASIK (pemilih alamat) dibaca dari cache Redis (TTL 7 hari), jadi tidak ada permintaan ke ASIK selama cache masih ada.
3. Progres job yang aslinya menyentuh ASIK (scrape, sync, create, langkah cron) direkam dengan **mode R**: skrip `record/putar_job.py` membuat baris job di database lokal, lalu mengirim log contoh ke kanal Redis job tersebut. Halaman progres pun bergerak seperti aslinya tanpa membuka browser ASIK. Skrip ini hidup di `video/`, bukan di kode aplikasi.
4. Portal ASIK **tidak direkam dan tidak ditiru**. Tahap "terisi di ASIK" ditampilkan sebagai ilustrasi motion graphic bergaya netral.
5. Semua data fiktif (§3). Akun dan kredensial uji hanya ada di file seed lokal.

### 5.2 Kode cara rekam
- **L — Langsung:** Playwright mengklik aplikasi lokal (`ckg-ai` frontend + backend, SIMPUS lokal untuk Ep. 1–3).
- **R — Replay:** halaman progres job dari data demo (§5.1 no. 3).
- **M — Motion graphic:** murni komponen Remotion (diagram alur, kartu judul, rangkuman).

### 5.3 Prasyarat lingkungan
- ckg-ai lokal: backend :8000, frontend dev, Postgres/Redis Docker, dan migrasi `head`. Backend dan worker dijalankan dengan **database terpisah `ckg_video`** (`DATABASE_URL` di baris perintah, `.env` tidak diubah) dan `SIMPUS_API_URL=http://127.0.0.1:8001` (langsung ke SIDAK-BE, melewati sertifikat `sidak.test` yang kedaluwarsa). Data dev tidak pernah tampil di video.
- Media (rekaman, narasi, render, file kerja) disimpan di drive SESASI: `video/public` dan `video/out` adalah symlink ke `/media/zufar/SESASI/project/sidak/ckg-bot/video/`. `video/node_modules` memakai milik `sidahub/video` lewat symlink.
- **SIMPUS lokal** (SIDAK-FE/BE) dengan menu CKG Bot, pasangan kunci SSO lokal, dan `ckg_pull_users.php` lokal yang memuat ID Puskesmas Sukamaju. Rekaman membuka `https://sidak.test` dengan `ignoreHTTPSErrors` karena sertifikatnya kedaluwarsa. Data fiktif SIMPUS (Puskesmas Sukamaju, petugas Rina, lima pasien) ditulis ke SIMPUS lokal oleh `record/seed_simpus.py` dan bisa dihapus dengan `record/hapus_simpus.py` (disetujui 17 Desember 2026).
- Seeder video (§3) dan snapshot per episode.
- Node 20+, `ffmpeg`, Chrome, dan Pocket TTS.

### 5.4 Standar rekaman
- Desktop **1440×810**, ditampilkan dalam bingkai browser di kanvas **1920×1080, 30 fps**. Petugas puskesmas memakai PC, jadi tidak ada rekaman HP.
- Perekam (`record/lib.mjs`) mencatat posisi klik dan ketik. Kamera di Remotion zoom ke titik klik dan kursor digambar ulang dengan halus (`src/lib/camera.ts`).
- Mode terang, zoom browser 100%, tanpa notifikasi.
- Label peran di pojok layar setiap kali akun berganti (SIMPUS · Petugas → CKG Bot · Petugas → Admin).
- Label "Data fiktif" di pojok kiri bawah selama rekaman layar tampil (§3).
- Header SIMPUS memuat logo Kabupaten Demak yang asli (juga footer login "©2022 Dinas Kesehatan Kabupaten Demak"): selalu di-blur atau di-crop di rekaman SIMPUS.
- Di SIMPUS, beberapa aksi membuat SIDAK-BE memanggil layanan luar (SatuSehat, BPJS PCare). Perekam memblokir `/api/(satusehat|pcare|fktp|icare|antrol|databpjs|flow/call_antrian_bpjs)`. Pasien dicari lewat **Nomor RM**, tidak pernah lewat NIK 16 digit atau tombol "Get IHS". Tombol **Batal Antrian** tidak pernah diklik.

---

## 6. Struktur Teknis

Satu workspace untuk semua episode, **bukan** satu salinan per episode seperti sidahub. Komponen bersama cukup ditulis sekali (mengikuti semangat CLAUDE.md §11).

```
video/
├── rancangan-series-tutorial-ckg-bot.md   ← dokumen ini
├── package.json                            remotion, @remotion/cli, playwright-core, lucide-react
├── narasi/  ep0.json … ep6.json, faq.json, lafal.json
├── record/
│   ├── lib.mjs           perekam klip + log klik (diadaptasi dari sidahub eps-1)
│   ├── ep1.mjs …         skenario klik per episode
│   ├── seed_video.py     seeder data fiktif §3 (memakai model backend, DB lokal saja)
│   ├── putar_job.py      replay progres job (mode R)
│   └── buat_narasi.py    Pocket TTS per frasa
├── src/
│   ├── components/       Backdrop, TitleCard, ClipScene, Subtitle, Recap, FlowDiagram, RoleBadge,
│   │                     FictionNotice (kartu pembuka), FictionBadge (label "Data fiktif")
│   ├── lib/              camera.ts, clips.ts, timeline.ts
│   ├── episodes/ep0.tsx … ep6.tsx, faq.tsx
│   └── theme.ts          token warna CKG Bot (biru --primary, abu kanvas), sesuai §7.16
├── .gitignore                    hanya symlink dan rahasia seeder
│
│   Symlink, tidak masuk git (isi di /media/zufar/SESASI/project/sidak/ckg-bot/video/):
├── public/ (rekaman/, narasi/)
├── out/            hasil render
├── tmp/            file kerja sementara, screenshot cek, storageState login
├── snapshot-db/    pg_dump DB video per episode
└── node_modules/   → sidahub/video/node_modules
```

Yang masuk git hanya kode dan naskah. File `record/.akun-*.json` (password akun uji) dan `record/.dibuat-*.json` (daftar ID yang dibuat seeder) ada di folder kode tapi di-gitignore.

Perintah per episode, sama seperti sidahub:
- `npm run record:epN`
- `npm run narasi -- epN`
- `npm run studio`
- `npm run render:epN`

Render dilanjutkan normalisasi audio `loudnorm=I=-16:TP=-1.5:LRA=11`. Nama file hasil: `ckgbot-ep01-masuk-dan-persiapan.mp4`, dan seterusnya.

**Deliverable per episode:**
- `narasi/epN.json`
- `record/epN.mjs`
- `src/episodes/epN.tsx`
- video hasil render

---

## 7. Keputusan (17 Desember 2026)

1. **Lokasi workspace:** `ckg-ai/video/` di repo ini, dengan media (`public/`, `out/`) di-gitignore.
2. **Label menu diganti sebelum merekam** (sudah dikerjakan): "Merge With AI" → "Penggabungan Data", "Scrape Jobs" → "Baca ASIK", "Cron Runs" → "Jadwal Harian", "Conflict Analysis" → "Analisis Konflik".
3. **Koreksi SIMPUS memicu merge ulang dan sync ulang otomatis** (sudah dikerjakan): berlaku untuk kunjungan dalam jendela lookback jadwal (default 3 hari). Narasi Ep. 3.5: *"Perbaiki datanya di SIMPUS. Pada jadwal berikutnya, CKG Bot menggabungkan ulang dan mengirimkannya ke ASIK."* Koreksi untuk kunjungan yang lebih lama dijelaskan di FAQ (perlu backfill oleh admin).
4. **Field wajib yang dikosongkan ditahan, tidak diisi default:** nilai SIMPUS di luar batas tidak pernah diganti nilai default. Kalau field itu wajib, form-nya (mis. seluruh form Gizi: BB, TB, lingkar perut) tidak dikirim sampai SIMPUS diperbaiki. Narasi Ep. 3.3: *"Form ini belum dikirim ke ASIK. Perbaiki beratnya di SIMPUS, dan form akan terkirim pada jadwal berikutnya."* Kalimat terakhir baru benar setelah keputusan no. 3 dibangun.
5. **Episode admin (Ep. 5–6) hanya untuk tim internal:** versi singkat, tanpa motion graphic penuh. Kartu dan label data fiktif tetap wajib.
6. **Suara:** `suara-citra-14s.wav`, sama dengan sidahub.
7. **Perbaikan sambil jalan:** selama produksi video, apa pun di aplikasi yang ternyata perlu diperbaiki (bug, label, teks usang, alur rusak) langsung diperbaiki saat itu juga, dengan pengecekan CLAUDE.md §12, lalu produksi dilanjutkan. Setiap perbaikan tetap dilaporkan.
