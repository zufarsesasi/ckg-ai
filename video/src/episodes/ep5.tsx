// Ep. 5 — Admin: Mendaftarkan dan Mengelola Puskesmas (rancangan §2, case 5.1–5.5). Admin internal, ±6–7 menit.
// Rekaman: record/ep5.mjs (ep5-admin, ep5-lanjutkan). Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir".
// Keputusan §7 no. 5: episode admin, motion seminimal mungkin. Kartu + narasi "fiktif" dan label "Data fiktif"
// tetap dipasang oleh komponen Episode / buildTimeline seperti episode lain.
//
// RENCANA ADEGAN (L = klip, M = motion). Komponen belum ditulis: ditulis di Fase B setelah narasi dan rekaman ada.
//
//  id      | jenis | isi layar
//  --------+-------+------------------------------------------------------------------------------------------
//  e5-00   | M     | TitleCard: "Episode 5" · ["Admin: Mendaftarkan", "dan Mengelola Puskesmas"] ·
//          |       | sub "Tautan SIMPUS, kredensial, jadwal, dan login ASIK yang dijeda." · audience "Admin"
//  fiktif  | M     | (otomatis)
//  e5-01   | M     | daftarIzinScene(0): dua kotak "SIMPUS" → "CKG Bot"; label di SIMPUS "Daftar izin puskesmas".
//  e5-02   | M     | daftarIzinScene(1): daftar fiktif di kotak SIMPUS (Puskesmas Sukamaju, Mekarsari, Cibening)
//          |       | + catatan "Diatur tim teknis". JANGAN tampilkan nama file/ID asli; cukup "daftar izin".
//  e5-03   | M     | daftarIzinScene(2): kartu toast netral bergaya SIMPUS-generik (tanpa logo/kop Demak):
//          |       | "Puskesmas Anda belum terdaftar di CKG Bot" (string persis dari SIDAK-BE ckgbot.php).
//  e5-04   | M     | daftarIzinScene(3): baris baru "Puskesmas Sukamaju" muncul di CKG Bot + badge "Jadwal: Nonaktif".
//  e5-05   | L     | ep5-admin: halaman login, klik pilihan "Admin".
//  e5-06   | L     | ketik email (tim.ckgbot@contoh.example) + kata sandi (typeSecret), klik "Masuk" → /dashboard.
//  e5-07   | L     | sidebar "Puskesmas" → daftar 4 puskesmas.
//  e5-08   | L     | sorot baris "Puskesmas Sindangsari".
//  e5-09   | L     | detail Sindangsari: sorot "Belum terhubung ke SIMPUS". Callout: "Belum tertaut".
//  e5-10   | M     | duaBarisScene(0): petugas Sindangsari masuk dari SIMPUS → CKG Bot tidak menemukan ID-nya →
//          |       | muncul baris kedua "Puskesmas Sindangsari" yang kosong (0 pasien, tanpa kredensial) di samping
//          |       | baris lama yang berisi riwayat. Tanda silang merah halus pada baris kedua (token --destructive).
//  e5-11   | M     | duaBarisScene(1): urutan benar: "1. Isi ID Puskesmas SIMPUS" → "2. Petugas masuk" → satu baris.
//  e5-12   | L     | Kembali → ikon pensil di baris Sindangsari → dialog "Edit Puskesmas".
//  e5-13   | L     | ketik 990101 di "ID Puskesmas SIMPUS" (sengaja nomor Mekarsari).
//  e5-14   | L     | sorot "Alamat Default (ASIK buat pasien)" (kosong untuk Sindangsari).
//  e5-15   | L     | klik "Simpan" → toast "ID SIMPUS ini sudah dipakai puskesmas lain". Callout: "Nomor ganda ditolak".
//  e5-16   | L     | kosongkan, ketik 990103, "Simpan" → toast "Puskesmas diperbarui".
//  e5-17   | L     | buka detail lagi: "ID SIMPUS: 990103". Callout: "Sudah tertaut".
//  e5-18   | L     | Kembali → detail Mekarsari.
//  e5-19   | L     | kartu ASIK: badge "Terisi", "Terakhir diubah … oleh Dewi Kartika, A.Md.Keb.". Callout: "Jejak audit".
//  e5-20   | L     | klik "Kredensial" → dialog "Kredensial ASIK".
//  e5-21   | L     | sorot "Tampilkan" (TIDAK diklik). Callout: "Hanya admin bisa melihat kata sandi".
//  e5-22   | L     | Escape → sorot kartu "Jadwal Cron".
//  e5-23   | L     | sorot "Jalankan sekarang" (TIDAK diklik). Callout: "Dibahas di Episode 6".
//  e5-24   | L     | klik "Edit" → dialog "Edit jadwal cron".
//  e5-25   | L     | sorot "Jam (0–23)" lalu "Tanggal target" (offset jadwal: Kemarin (D-1) / Hari ini (D)).
//  e5-26   | L     | sorot "Jendela lookback (hari)" (Mekarsari: 1; narasi tidak menyebut angka bawaan).
//  e5-27   | L     | sorot keterangan lookback. Callout: "Koreksi SIMPUS di luar jendela: perlu backfill".
//  e5-28   | L     | sorot "Mode merge".  (Keterangan di bawahnya masih menyebut LLM: lihat laporan Fase A.)
//  e5-29   | L     | sorot dua kotak centang ASIK.
//  e5-30   | L     | tahan dialog. Callout: "Khusus admin: tanggal target, lookback, mode merge".
//  e5-31   | L     | klik "Batal" (tidak disimpan).
//  e5-32   | L     | Kembali → detail Cibening.
//  e5-33   | L     | sorot banner "Login ASIK dijeda sejak …".
//  e5-34   | L     | sorot alasan "Login ASIK gagal berulang — periksa kredensial".
//  e5-35   | L     | tahan (callout: "Proses ASIK berhenti, ASIK tidak dibuka").
//  e5-36   | L     | sorot tombol "Kredensial".
//  e5-37   | L     | dialog Kredensial: ketik email + kata sandi baru (typeSecret), "Simpan" → "Kredensial ASIK disimpan".
//  e5-38   | L     | banner hilang; sorot audit baru "oleh tim.ckgbot@contoh.example". Callout: "Jeda ikut dibersihkan".
//  e5-39   | L     | ep5-lanjutkan: Cibening dijeda lagi (keadaan awal sama). Sorot banner.
//  e5-40   | L     | klik "Lanjutkan login ASIK" → toast "Login ASIK dilanjutkan", banner hilang.
//  e5-41   | L     | tahan. Callout: "2 kali gagal lagi → dijeda lagi".
//  e5-42   | L     | Kembali → sorot ikon tempat sampah baris Sindangsari (TIDAK diklik).
//  e5-43   | M     | aksesScene(0): baris puskesmas memudar dari daftar; panah ke SIMPUS dengan tanda larangan.
//  e5-44   | M     | aksesScene(1): "Tidak bisa dibatalkan dari layar ini" + "Hubungi tim teknis".
//  e5-45   | M     | aksesScene(2): replika kartu /sso CKG Bot: judul "Gagal masuk dari SIMPUS", teks
//          |       | "Akses CKG Bot untuk puskesmas ini telah dicabut.", tombol "Kembali ke SIMPUS" (persis app/sso/page.tsx).
//  e5-46   | M     | ringkasan 3 kolom: "Belum terdaftar" → ditolak di SIMPUS · "Dicabut" → ditolak di CKG Bot ·
//          |       | "Belum tertaut" → puskesmas kedua.
//  e5-47   | M     | Recap: ["Daftar izin diatur di SIMPUS oleh tim teknis", "Tautkan ID Puskesmas SIMPUS sebelum
//          |       | petugas masuk", "Kredensial, jadwal, dan alamat default per puskesmas", "Login dijeda: ganti
//          |       | kredensial atau Lanjutkan login ASIK", "Hapus puskesmas = cabut akses"] · next "Menjalankan dan
//          |       | Memantau Proses" · "Episode 6".
//
// meta (ClipMeta):
//   "ep5-admin":     role "CKG Bot · Admin", url "simpus.app/ckg-bot/login"; phases: dari mark "penuh-dashboard" →
//                    /dashboard, click "menu Puskesmas" → /puskesmas, click "buka Sindangsari"/"buka Mekarsari"/
//                    "buka Cibening" → /puskesmas/… , click "Kembali" → /puskesmas.
//   "ep5-lanjutkan": role "CKG Bot · Admin", url "simpus.app/ckg-bot/puskesmas/…"; click "Kembali" → /puskesmas.
//   Tidak ada logo instansi asli dan tidak ada NIK di klip ini: tidak perlu blur.
//
// specs (urutan): e5-00 Intro · e5-01..04 daftarIzinScene · e5-05..09 clip ep5-admin · e5-10..11 duaBarisScene ·
//   e5-12..38 clip ep5-admin · e5-39..42 clip ep5-lanjutkan · e5-43..45 aksesScene · e5-46 ringkasan · e5-47 Outro.
export {};
