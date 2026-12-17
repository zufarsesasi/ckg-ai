# Captcha Solver

Model lokal untuk membaca captcha 4 digit di halaman login ASIK (gambar 150×50
berwarna dengan garis dan titik sebagai gangguan). Berjalan di CPU, tanpa API
luar.

Dipakai scraper saat login ASIK lewat `scrapers/asik/captcha_local.py`
(mode `local`, default backend): jawaban dikirim hanya kalau skor keyakinan
≥ 0,7, selain itu minta captcha baru. Kalau file model tidak ada atau dibuat
dengan scikit-learn versi lain, scraper memakai ddddocr (dua model harus
sepakat).

Di server, file `.pkl` disalin ke `captcha-solver/models/model_1000.pkl` dan
di-mount read-only ke `celery_worker` (lihat skill `ckg-deploy`). Nama file
lain → atur `ASIK_CAPTCHA_MODEL_PATH` di `backend/.env`.

## Isi folder

| Path | Isi |
|---|---|
| `datasets/images.zip` | 1.000 gambar berlabel (954 JPG, 46 PNG) |
| `models/train.py` | Uji akurasi (5-fold) dan melatih model |
| `models/predict.py` | Membaca captcha dengan model yang sudah dilatih |
| `models/seg2.py` | Pemotongan digit dan pengolahan gambar, dipakai kedua skrip di atas |
| `models/requirements.txt` | Versi library |
| `models/*.pkl` | Hasil training (±127 MB). **Tidak ikut ke git**, karena melebihi batas 100 MB GitHub |

Setelah clone, model harus dilatih dulu.

## Instalasi

Semua perintah di README ini dijalankan dari folder `captcha-solver/`.

```bash
python3 -m venv .venv
.venv/bin/pip install -r models/requirements.txt
```

Jangan ganti versi scikit-learn tanpa melatih ulang: file `.pkl` belum tentu
bisa dibuka dengan benar oleh versi lain. Versi yang sama dipin persis di
`backend/pyproject.toml` (image worker); scraper menolak model dari versi lain.
Catatan: `SVC(probability=True)` sudah deprecated sejak scikit-learn 1.9 dan
dihapus di 1.11, jadi saat naik versi, `train.py` perlu diubah juga.

## Melatih model

```bash
unzip -q datasets/images.zip -d datasets/images
.venv/bin/python models/train.py datasets/images models/model_1000.pkl
```

- `-d datasets/images` wajib, karena isi zip tidak punya folder sendiri.
- Memakai 4 proses: sekitar 30 menit di laptop 12 core. Kalau RAM kurang,
  kecilkan angka di `Pool(4)` pada `train.py`.
- File output yang sudah ada akan ditimpa.

## Membaca captcha

```bash
.venv/bin/python models/predict.py models/model_1000.pkl gambar.jpg
# gambar.jpg 0668 1.0
```

Outputnya nama file, jawaban, dan skor keyakinan (0–1, diambil dari digit yang
paling meragukan).

File `.pkl` bisa menjalankan kode saat dibuka. Pakai hanya model yang dilatih
sendiri atau dari sumber tepercaya.

## Akurasi

Uji silang 5-fold pada 1.000 gambar (17 Desember 2026):

| Ukuran | Hasil |
|---|---|
| Per captcha (4 digit benar semua) | 93,9% |
| Per digit | 98,5% |

Jawaban dengan skor rendah lebih sering salah, jadi lebih baik minta captcha baru:

| Batas skor | Captcha yang dijawab | Jawaban benar |
|---|---|---|
| ≥ 0,5 | 96,6% | 96,2% |
| ≥ 0,7 | 92,6% | 97,6% |
| ≥ 0,8 | 90,2% | 98,4% |

Yang perlu diketahui:

- Menambah data dari 787 ke 1.000 gambar hampir tidak menaikkan akurasi. Untuk
  naik lebih jauh, ganti metodenya (misalnya CNN kecil).
- Scraper memberi model **gambar asli** dari `src` data URL elemen captcha,
  bukan screenshot: JPEG 150×50, sama dengan isi dataset. Uji di halaman
  login ASIK (17 Desember 2026, akun palsu, jadi dialog "kata sandi salah"
  berarti captcha benar): semua captcha yang dibaca dari halaman yang baru
  dimuat atau dari refresh otomatis halaman lolos (4 dari 4). Belum diuji
  dengan akun asli sampai berhasil masuk.
- Pengolahan gambar disalin ke `scrapers/asik/captcha_local.py`. Kalau
  `seg2.py` diubah, ubah salinannya juga: tes
  `scrapers/asik/tests/test_captcha_local.py` gagal kalau keduanya berbeda.

## Menambah dataset

1. Ekstrak zip ke `datasets/images/` (lihat di atas).
2. Tambahkan gambar dengan nama sesuai isinya: `1234.jpg`. Kalau nama sudah ada,
   pakai akhiran: `1234_v2.jpg`, `1234_v3.jpg`. File dengan pola nama lain
   diabaikan saat training.
3. Simpan format aslinya. Jangan konversi JPG ke PNG atau sebaliknya.
4. Buat ulang zip, lalu commit. Gambar hasil ekstrak tidak ikut ke git, jadi yang
   tidak masuk zip akan tertinggal.

   ```bash
   (cd datasets/images && zip -qr ../images.zip .)
   ```

**Validasi label tanpa melihat tebakan model.** Baca gambarnya dulu, baru
bandingkan dengan label. Kalau tebakan model terlihat lebih dulu, label yang
salah mudah dianggap benar, dan itu sudah pernah terjadi di dataset ini. Yang
paling sering tertukar: 3/8, 5/8, 2/9, dan 4/6.

## Cara kerja

1. Hilangkan titik dan garis tipis (median blur, threshold, morphological open).
2. Potong gambar menjadi 4 digit berdasarkan kolom yang berisi tinta.
3. Ubah tiap digit menjadi fitur HOG + piksel 28×28.
4. Klasifikasi tiap digit dengan SVM. Saat training, tiap digit ditambah 6 variasi
   (putar, geser, perbesar).
