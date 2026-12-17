# Captcha Solver

Model lokal untuk membaca captcha 4 digit di halaman login ASIK (gambar 150×50
berwarna dengan garis dan titik sebagai gangguan). Berjalan di CPU, tanpa API
luar.

**Belum terhubung ke scraper.** Login ASIK masih memakai
`scrapers/asik/captcha_solver.py`.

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
bisa dibuka dengan benar oleh versi lain.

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
- Scraper mengambil captcha sebagai **screenshot PNG**, sedangkan dataset ini
  berisi file gambar asli. Ukuran dan ketajamannya bisa berbeda, jadi uji dulu
  dengan screenshot dari scraper sebelum model dipakai.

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
