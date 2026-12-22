# Data SIMPUS yang diisikan CKG Bot ke ASIK

_Per 2026-12-21. Dibaca dari kode yang berjalan (`backend/app/services/simpus_to_asik.py`, tabel `SIMPUS_BREADCRUMBS`); nama menu dicocokkan dengan SIDAK-FE. Tingkat pengisian tiap menu di SIMPUS produksi belum diukur._

CKG Bot menarik data dari **7 tempat** di SIMPUS dan mengisikannya ke **42 form ASIK (108 isian)**.

## Syarat umum

- Hanya kunjungan yang **dicentang "Kunjungan CKG"** dan sudah **terlayani** yang ditarik.
- Sebuah form ASIK hanya diisi bila **umur dan jenis kelamin** pasien sesuai sasaran form itu.
- **Data klinis:** bila SIMPUS dan ASIK berbeda, **SIMPUS yang dipakai**. ASIK hanya mengisi yang kosong.
- **Identitas:** kebalikannya, **data ASIK yang dipakai** bila sudah ada. SIMPUS hanya mengisi yang kosong.
- **Nilai di luar batas wajar** (misalnya BB dewasa 6 kg) **tidak dikirim**, dan form itu ditahan sampai data SIMPUS diperbaiki.

## 1. Pendaftaran / Data Pasien

| Data SIMPUS | Form ASIK |
|---|---|
| NIK, nama, tanggal lahir, tempat lahir, jenis kelamin, alamat (dusun, RT/RW) | Identitas pasien |
| Status perkawinan | Demografi Dewasa Laki-laki / Demografi Dewasa Perempuan / Demografi Lansia |

## 2. Data Kunjungan → tab "Data Anamnesis" (juga lewat menu Anamnesis)

| Data SIMPUS | Form ASIK |
|---|---|
| Berat badan, tinggi badan | Gizi (BB - TB - Lingkar Perut) Laki-laki / Perempuan; Skrining Pertumbuhan Balita 1–5 tahun dan 5–6 tahun; Gizi Anak Sekolah; Berat Lahir (berat badan saat ini) |
| Lingkar perut | Gizi (BB - TB - Lingkar Perut) Laki-laki / Perempuan |
| Sistole, diastole | Tekanan Darah Dewasa Lansia; Tekanan Darah Anak dan Remaja |

## 3. Data Kunjungan → tab "Catatan Medis"

| Data SIMPUS | Form ASIK |
|---|---|
| Penyandang cacat (hanya bila jenisnya dipilih) | Demografi: "Apakah Anda penyandang disabilitas?" |

## 4. Data Kunjungan → tab "Diagnosis" (ICD-10)

Dipakai sebagai **cadangan** bila hasil lab atau skrining kosong.

| ICD-10 | Form ASIK |
|---|---|
| A15–A19 (TBC) | Faktor Risiko TB; Faktor Risiko dan Skrining X-Ray TB Anak; Skrining Kanker Paru; Penapisan Risiko Kanker Paru |
| J40–J47 (PPOK) | Skrining Kanker Paru; Penapisan Risiko Kanker Paru |
| B20–B24 (HIV) | Pemeriksaan HIV |
| A50–A53 (sifilis) | Pemeriksaan Sifilis; Penapisan Sifilis Anak |
| B16, B18.0, B18.1 (hepatitis B) | Pemeriksaan Hepatitis |
| B17.1, B18.2 (hepatitis C) | Pemeriksaan Hepatitis |

## 5. Laboratorium (menu Laboratorium / tab "Pemeriksaan Laboratorium")

| Parameter lab | Form ASIK |
|---|---|
| Gula Darah Sewaktu, Gula Darah Puasa, Gula Darah 2 JPP | Pemeriksaan Gula Darah Dewasa Lansia; Gula Darah Anak; Gula Darah Remaja |
| Hemoglobin, MCV, MCH, Eritrosit | Skrining Lanjutan Talasemia Balita (Hemoglobin juga ke Pemeriksaan Calon Pengantin Perempuan) |
| Kolesterol Total, HDL, LDL, Trigliserida | POCT Lipid Panel |
| Kreatinin, Ureum | Skrining Fungsi Ginjal Laki-laki / Perempuan. **eGFR dihitung** dari kreatinin (mg/dL), umur, dan jenis kelamin (CKD-EPI 2021) |
| SGOT, Trombosit | Pemeriksaan Fibrosis/Sirosis Hati |
| HIV, Sipilis, HBsAg, Anti HCV | Pemeriksaan HIV; Pemeriksaan Sifilis (dewasa dan anak); Pemeriksaan Hepatitis |

## 6. Skrining ILP (menu Skrining ILP)

Skrining ILP disimpan **satu kali per pasien per tahun**, jadi isian dari kunjungan lain di tahun yang sama ikut terpakai.

| Sub-skrining | Form ASIK |
|---|---|
| Kesehatan Jiwa – PHQ-2 dan GAD-2 | Kesehatan Jiwa (4 pertanyaan) |
| Geriatri | SKILAS Gejala Depresi, SKILAS Malnutrisi, SKILAS Mobilisasi, SKILAS Penurunan Kognitif |
| Diabetes Mellitus (riwayat DM) | Pemeriksaan Gula Darah Dewasa Lansia / Anak / Remaja |
| Hipertensi (riwayat darah tinggi) | Tekanan Darah Dewasa Lansia |
| TBC | Faktor Risiko TB Dewasa & Lansia; Faktor Risiko dan Skrining X-Ray TB (anak dan dewasa); Pemeriksaan Tuberkulosis (kontak TBC); Skrining Kanker Paru; Penapisan Risiko Kanker Paru |
| Puma (PPOK) | Pemeriksaan PPOK (Skrining PUMA), 6 pertanyaan |
| Indera Pendengaran | Skrining Telinga dan Mata (18–39 tahun, ≥40 tahun, balita): tajam pendengaran, infeksi telinga |
| Indera Penglihatan | Skrining Telinga dan Mata: tajam penglihatan, pupil, kelainan mata balita |
| Jantung | Hasil Pemeriksaan EKG |

## 7. Kunjungan Posyandu → Anak

| Data SIMPUS | Form ASIK |
|---|---|
| BB lahir | Berat Lahir |

## Yang tidak ditarik

- **Tab di Data Kunjungan: "Skrining Lansia Sederhana (SKILAS)", "Pemeriksaan Usia Lansia", dan "Aktivitas Kehidupan Sehari-hari (AKS)".** Data lansia diambil dari **Skrining ILP → Geriatri**, bukan dari tab-tab ini.
- **Skrining ILP lain:** Stroke, Kanker Payudara, Obesitas, Layak Hamil, HIV/AIDS, Hepatitis, Anemia & Thallasemia, Kecacingan, Kekerasan terhadap Perempuan dan Anak, Kesehatan Jiwa SRQ / SDQ / EPDS / Mindhear.
  - Sebagian **sengaja** tidak dipakai karena jawabannya tidak setara dengan pertanyaan ASIK. Contohnya lipid di Skrining Stroke (wajib diketik, bisa berisi nilai asal) dan Kanker Payudara (tidak ada opsi "Normal").
  - BB dan TB hanya diambil dari tab Data Anamnesis; salinan di Skrining Obesitas atau Layak Hamil diabaikan.
- **Odontogram (gigi), imunisasi, dan resep.**
- **Pertanyaan ASIK tanpa sumber di SIMPUS**, misalnya tekanan darah ke-2, GDS ke-2, dan lama didiagnosis hipertensi atau diabetes, dibiarkan kosong. Bila ASIK mewajibkannya, robot mengisi **nilai default** dan mencatatnya (lihat `ASIK_DEFAULT_FILLS.md`).

## Ringkasan untuk petugas

Supaya data masuk ASIK, isi di SIMPUS:

1. Centang **Kunjungan CKG** pada kunjungan itu.
2. **Data Anamnesis**: BB, TB, tensi, lingkar perut.
3. **Laboratorium**: hasil pemeriksaan lab.
4. **Skrining ILP**: PHQ-2/GAD-2, Geriatri, DM, Hipertensi, TBC, PUMA, Indera Pendengaran, Indera Penglihatan, Jantung.
5. **Diagnosis** ICD-10 dan **Catatan Medis** seperti biasa.
