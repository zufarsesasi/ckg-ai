"""simpus_to_asik: code polarity, source precedence, gating, zero hallucination.

Payload shape = SIDAK-BE ``ckgpull/kunjungan`` item (synthetic values).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from app.services.epus_to_asik import EPUS_BREADCRUMBS
from app.services.simpus_to_asik import SIMPUS_BREADCRUMBS, simpus_to_asik

_SKILAS_MOB = "SKILAS Mobilisasi - Lansia"
_SKILAS_KOG = "SKILAS Penurunan Kognitif - Lansia"
# Numbers computed from source values (not copied): age, eGFR.
_DERIVED = {"Usia", "Nilai Hasil pemeriksaan (e-LFG (CKD-EPI))"}


def _base(umur: int = 46, jk: str = "P") -> dict:
    return {
        "id_kunjungan": 1,
        "kunjungan": {"umur": umur},
        "pasien": {
            "nik": "3300000000000001",
            "nama_lengkap": "Pasien Uji",
            "tempat_lahir": "Demak",
            "tanggal_lahir": "1980-12-05",
            "jenis_kelamin": jk,
            "status": "menikah",
            "alamat": "Jl. Uji 1",
        },
        "pemeriksaan": [
            {"berat": "68.00", "tinggi": "155.00", "lingkar_perut": "86.00",
             "systole": "120.00", "diastole": "80.00"}
        ],
        "diagnosa": [{"kode_diagnosa": "Z00.0"}],
        "laborat": [{"gula_darah_puasa": "999", "kolesterol": None}],
        "laborat_detail": [
            {"nama_parameter": "Gula Darah Puasa", "nilai": "105"},
            {"nama_parameter": "Trombosit", "nilai": "250000"},
            {"nama_parameter": "HIV", "nilai": "Negatif"},
            {"nama_parameter": "Sipilis", "nilai": "Positif"},
        ],
        "catatan_medis": [{"penyandang_cacat": 0}],
        "gigi": [],
        "skrining": {
            "hipertensi": {"riwayat_darah_tinggi": 1, "olahraga_rutin": 0},
            "dm": {"riwayat_dm": 0, "nilai_gula_darah": "262.00"},
            "puma": {"merokok": 2, "napas_pendek": 0, "batuk": 1, "berdahak": 0,
                     "pernah_tes_spirometri": 0},
            "indera_penglihatan": {"hasil_pemeriksaan_tajam_penglihatan": 2, "lensa_keruh": 1},
            "indera_pendengaran": {"hasil_tes_berbisik_modifikasi": 0,
                                   "hasil_pemeriksaan_telinga_luar": "Nanah"},
            "tbc": {"batuk_2mgg_dahak_darah": 0, "kontak_erat_tbc": 1, "sesak_napas": 0,
                    "nyeri_dada": 0, "benjolan_leher_ketiak": 0, "riwayat_pengobatan_tbc": 0},
            "jiwa_phq_gad_ii": {"q1": 0, "q2": 1, "q3": 2, "q4": 3},
            "jantung": {"hasil_ekg": "Tidak diperiksa"},
            "stroke": {"kolestrol_total": 64, "hdl": 556, "ldl": 543, "trigliserid": 569},
            "kanker_payudara": {"pemeriksaan_payudara": 0, "faktor_resiko": 3},
            "lansia": {"penurunan_mobilisasi": 1, "penurunan_kognitif_ingatan": 0,
                       "penurunan_kognitif_orientasi_waktu_tempat": 1,
                       "gejala_depresi_sedih": 1, "lila_kecil": 0},
        },
        "posyandu": [],
    }


def _live_labels() -> dict[str, set[str]]:
    path = Path(__file__).resolve().parents[1] / "app/data/asik_form_mapping.json"
    live: dict[str, set[str]] = {}
    for f in json.loads(path.read_text())["forms"]:
        for n in (f.get("audit_form_title"), f.get("layanan_name")):
            if n:
                live.setdefault(n, set()).update(
                    q.get("live_name") or q.get("label") or "" for q in f["questions"])
    return live


def _flat_numbers(o) -> set[float]:
    out: set[float] = set()
    if isinstance(o, dict):
        for v in o.values():
            out |= _flat_numbers(v)
    elif isinstance(o, list):
        for v in o:
            out |= _flat_numbers(v)
    else:
        try:
            out.add(float(o))
        except (TypeError, ValueError):
            pass
    return out


def test_identitas_and_gating_returns_identity_only_without_age():
    raw = _base()
    raw["kunjungan"] = {}
    out = simpus_to_asik(raw)
    assert list(out) == ["identitas_pasien"]
    assert out["identitas_pasien"]["Tanggal Lahir"] == "5 Desember 1980"
    assert out["identitas_pasien"]["Jenis Kelamin"] == "Perempuan"


def test_lab_detail_wins_over_fixed_column_and_boolean_maps_to_reaktif():
    out = simpus_to_asik(_base())
    assert out["Pemeriksaan Gula Darah Dewasa Lansia"]["Gula Darah Puasa (GDP) (mg/dl)"] == 105
    assert out["Pemeriksaan HIV"] == {"Hasil Pemeriksaan Rapid Test HIV": "Non Reaktif"}
    assert out["Pemeriksaan Sifilis"] == {"Hasil Pemeriksaan Rapid Test Sifilis": "Reaktif"}


def test_untrusted_sources_are_not_mapped():
    out = simpus_to_asik(_base())
    # skrining_dm.nilai_gula_darah (type unknown) never becomes GDS
    assert out["Pemeriksaan Gula Darah Dewasa Lansia"]["Gula Darah Sewaktu (GDS) (mg/dl)"] is None
    # hand-typed stroke lipids never reach the lipid panel
    assert out["POCT Lipid Panel (Khusus usia >=40 thn dan penyandang HT dan/atau DM)"] == {}
    # payudara form has no "Normal" option in SIMPUS → not emitted
    assert "Skrining Kanker Payudara" not in out
    # EKG "Tidak diperiksa" is not a result
    assert out["Hasil Pemeriksaan - Skrining Jantung"] == {}
    # PUMA pack-years only answer the PPOK form; olahraga_rutin has no intensity
    assert out["Perilaku Merokok"] == {}
    assert out["Faktor Risiko Kanker Usus"] == {}
    assert out["Tingkat Aktivitas Fisik (sedang dan berat)"] == {}
    # penyandang_cacat 0 is the column default → not "Non disabilitas"
    assert "Apakah Anda penyandang disabilitas?" not in out["Demografi Dewasa Perempuan"]
    # riwayat_pengobatan_tbc 0 does not rule out PPOK
    assert "Apakah Anda pernah memiliki riwayat penyakit TBC atau PPOK?" not in (
        out["Penapisan Risiko Kanker Paru"])


def test_code_polarity_adult():
    out = simpus_to_asik(_base())
    tm = out["Skrining Telinga dan Mata (=>40 tahun)"]
    assert tm["Apa hasil skrining tajam penglihatan?"] == "Normal (visus 6/6 - 6/12)"   # 2 = 6/6
    assert tm["Hasil pemeriksaan tajam pendengaran"] == "Curiga gangguan pendengaran"  # 0 = <80%
    assert tm["Hasil pemeriksaan pupil"] == "Curiga Katarak"                            # lensa_keruh 1
    assert "Apa Hasil Pemeriksaan Telinga Luar (infeksi telinga)?" not in tm            # Nanah
    ppok = out["Pemeriksaan PPOK (Skrining PUMA)"]
    assert ppok["Apakah anda sedang/mempunyai riwayat merokok?"] == "Iya"
    assert ppok["Jika Perokok Aktif, berapa bungkus per tahun?"] == "20-30 bungkus per tahun"
    assert ppok["Apakah Anda biasanya batuk saat sedang tidak menderita selesma/flu?"] == "Ya"
    assert out["Pemeriksaan Tuberkulosis (Dewasa & Lansia)"] == {
        "Apakah anda ada kontak dengan pasien Tuberkulosis (TBC)?": "Ya"}
    # batuk_2mgg 0 does not prove "Tidak batuk" → no cough answer at all
    assert "Faktor Risiko TB - Dewasa & Lansia" not in out
    jiwa = list(out["Kesehatan Jiwa"].values())
    assert jiwa == ["Tidak sama sekali", "Kurang dari 1 minggu",
                    "Lebih dari 1 minggu", "Hampir setiap hari"]


def test_lansia_inverted_questions():
    out = simpus_to_asik(_base(umur=65))
    # penurunan_mobilisasi 1 = impairment → "dapat berdiri 5x?" = Tidak
    assert list(out[_SKILAS_MOB].values()) == ["Tidak"]
    kog = out[_SKILAS_KOG]
    assert kog["Apakah dapat mengingat tiga kata: bunga, pintu, nasi (contoh)?"] == "Ya"
    assert "Salah satu/Dua" in kog.values()
    assert out["Demografi Lansia"]["Status Perkawinan"] == "Menikah"


def test_penapisan_gejala_needs_tb_diagnosis_for_ya():
    raw = _base(umur=50)
    raw["skrining"]["tbc"]["sesak_napas"] = 1
    q = next(k for k in EPUS_BREADCRUMBS["Penapisan Risiko Kanker Paru"] if "telah diobati" in k)
    assert q not in simpus_to_asik(raw)["Penapisan Risiko Kanker Paru"]
    raw["diagnosa"].append({"kode_diagnosa": "A15.0"})
    assert simpus_to_asik(raw)["Penapisan Risiko Kanker Paru"][q] == "Ya"


def test_unticked_checkbox_is_not_normal():
    raw = _base(umur=50)
    raw["skrining"]["indera_penglihatan"]["lensa_keruh"] = 0
    assert "Hasil pemeriksaan pupil" not in simpus_to_asik(raw)[
        "Skrining Telinga dan Mata (=>40 tahun)"]


def test_disabilitas_only_from_nonzero_code():
    raw = _base()
    raw["catatan_medis"] = [{"penyandang_cacat": 2}]
    assert simpus_to_asik(raw)["Demografi Dewasa Perempuan"][
        "Apakah Anda penyandang disabilitas?"] == "Penyandang disabilitas"


def _hamil(raw) -> str | None:
    return simpus_to_asik(raw)["Demografi Dewasa Perempuan"].get("Apakah Anda sedang hamil?")


@pytest.mark.parametrize(("is_hamil", "expected"), [
    (1, "Ya"), ("1", "Ya"), (0, "Tidak"), (None, "Tidak"),
])
def test_sedang_hamil_from_pemeriksaan_is_hamil(is_hamil, expected):
    raw = _base()
    raw["pemeriksaan"][0]["is_hamil"] = is_hamil
    assert _hamil(raw) == expected


def test_sedang_hamil_falls_back_to_tidak_without_any_source():
    # No is_hamil column (older SIDAK-BE), no pregnancy ICD, no posyandu: Tidak.
    assert _hamil(_base()) == "Tidak"


@pytest.mark.parametrize(("kode", "expected"), [
    ("Z34.0", "Ya"), ("Z33", "Ya"), ("Z36.9", "Ya"), ("O09.5", "Ya"), ("O24.4", "Ya"),
    ("O48", "Ya"),
    ("O80", "Tidak"), ("O86.4", "Tidak"), ("O03.9", "Tidak"), ("Z39.2", "Tidak"),
    ("O99.0", "Tidak"),
])
def test_sedang_hamil_from_diagnosa_when_is_hamil_is_not_1(kode, expected):
    raw = _base()
    raw["pemeriksaan"][0]["is_hamil"] = 0
    raw["diagnosa"] = [{"kode_diagnosa": "Z00.0"}, {"kode_diagnosa": kode}]
    assert _hamil(raw) == expected


@pytest.mark.parametrize(("seen", "weeks", "expected"), [
    ("2026-12-01", 20, "Ya"),    # 20 + 3 weeks
    ("2026-04-01", 3, "Ya"),     # 3 + ~37.9 weeks, still under 42
    ("2026-02-01", 12, "Tidak"),  # 12 + ~45 weeks: delivered by now
    ("2026-12-30", 20, "Tidak"),  # a posyandu visit AFTER this visit
    ("2026-12-01", 0, "Tidak"),
])
def test_sedang_hamil_from_a_posyandu_pregnancy_still_running(seen, weeks, expected):
    raw = _base()
    raw["tanggal"] = "2026-12-22"
    raw["posyandu"] = [{"tanggal": seen, "ibu_hamil": [{"usia_kehamilan": weeks}]}]
    assert _hamil(raw) == expected


def test_sedang_hamil_only_for_a_woman_under_60():
    raw = _base(jk="L")
    raw["pemeriksaan"][0]["is_hamil"] = 1
    assert "Apakah Anda sedang hamil?" not in simpus_to_asik(raw)["Demografi Dewasa Laki-Laki"]
    raw = _base(umur=65)
    raw["pemeriksaan"][0]["is_hamil"] = 1
    assert "Apakah Anda sedang hamil?" not in simpus_to_asik(raw)["Demografi Lansia"]
    # The newest pemeriksaan row is the one in force.
    raw = _base()
    raw["pemeriksaan"] = [{"id": 47, "is_hamil": 0}, {"id": 46, "is_hamil": 1}]
    assert _hamil(raw) == "Tidak"


def test_age_from_birthdate_not_uncomputed_umur():
    raw = _base()
    raw["tanggal"] = "2026-12-14"
    raw["kunjungan"] = {"umur": 0, "umur_bulan": 0, "umur_hari": 0}
    out = simpus_to_asik(raw)
    assert "Tekanan Darah Dewasa Lansia" in out  # 46 y, not an infant
    assert out["Skrining Fungsi Ginjal Perempuan (hanya untuk =>40 tahun dengan risiko HT DM)"][
        "Usia"] == 46
    raw["pasien"]["tanggal_lahir"] = None
    assert list(simpus_to_asik(raw)) == ["identitas_pasien"]  # 0/0/0 = unknown


def test_latest_pemeriksaan_row_wins():
    raw = _base()
    raw["pemeriksaan"] = [{"id": 47, "berat": "70.00"}, {"id": 46, "berat": "9.00"}]
    assert simpus_to_asik(raw)["Gizi (BB - TB - Lingkar Perut) Perempuan"][
        "Berat Badan (Kg)"] == 70.0


def test_zero_vitals_are_absent():
    raw = _base()
    raw["pemeriksaan"][0].update({"berat": "0.00", "systole": "0"})
    out = simpus_to_asik(raw)
    assert out["Gizi (BB - TB - Lingkar Perut) Perempuan"]["Berat Badan (Kg)"] is None
    assert out["Tekanan Darah Dewasa Lansia"]["Tekanan Darah Sistolik"] is None


def test_pediatric_battery():
    raw = _base(umur=3, jk="L")
    raw["gigi"] = [{"odontogram": json.dumps({"46": {"Cavities": {"center": 2}}})}]
    out = simpus_to_asik(raw)
    assert "Tekanan Darah Dewasa Lansia" not in out
    assert out["Skrining Pertumbuhan - Balita dan Anak Prasekolah 1-5 Tahun"] == {
        "Berat Badan Balita": 68.0, "Pengukuran Tinggi Badan (cm)": 155.0}
    assert out["Pemeriksaan Gigi - Anak"] == {}  # odontogram codes unconfirmed
    assert out["Pemeriksaan Tuberkulosis Anak"] == {
        "Apakah anda ada kontak dengan pasien Tuberkulosis (TBC)?": "Riwayat kontak erat"}
    tm = out["Skrining Telinga dan Mata - Balita dan Anak Prasekolah"]
    assert tm["Hasil Tes Daya Dengar"] == "Ada kemungkinan penyimpangan"
    assert tm["Apakah ditemukan infeksi telinga?"] == "Ada infeksi telinga"


@pytest.mark.parametrize("umur", [0, 3, 6, 8, 16, 25, 42, 50, 65])
@pytest.mark.parametrize("jk", ["L", "P"])
def test_labels_known_and_numbers_trace_to_source(umur, jk):
    raw = _base(umur=umur, jk=jk)
    out = simpus_to_asik(raw)
    live = _live_labels()
    src_numbers = _flat_numbers(raw)
    for form, fields in out.items():
        if form == "identitas_pasien":
            continue
        assert form in EPUS_BREADCRUMBS or form in live or form == "Pemeriksaan PJB", form
        for label, value in fields.items():
            assert label in EPUS_BREADCRUMBS.get(form, {}) or label in live.get(form, set()), (
                form, label)
            assert label in SIMPUS_BREADCRUMBS.get(form, {}), ("no breadcrumb", form, label)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                assert float(value) in src_numbers or label in _DERIVED, (form, label, value)


def test_breadcrumb_labels_are_epus_labels():
    for form, fields in SIMPUS_BREADCRUMBS.items():
        if form == "identitas_pasien":
            continue
        assert form in EPUS_BREADCRUMBS, form
        for label in fields:
            assert label in EPUS_BREADCRUMBS[form], (form, label)


def test_pure():
    raw = _base()
    before = copy.deepcopy(raw)
    assert simpus_to_asik(raw) == simpus_to_asik(raw)
    assert raw == before


def test_egfr_ckd_epi_2021_only_with_mg_dl_creatinine():
    form = "Skrining Fungsi Ginjal Perempuan (hanya untuk =>40 tahun dengan risiko HT DM)"
    label = "Nilai Hasil pemeriksaan (e-LFG (CKD-EPI))"
    raw = _base(umur=40)
    raw["pasien"]["tanggal_lahir"] = None  # use umur 40
    raw["kunjungan"] = {"umur": 40}
    raw["laborat_detail"].append(
        {"nama_parameter": "Kreatinin", "nilai": "0.7", "satuan_digunakan": "mg/dL"})
    out = simpus_to_asik(raw)[form]
    assert out["Hasil Pemeriksaan Kreatinin"] == 0.7
    assert out[label] == 112  # 142 × 0.9938^40 × 1.012
    raw["laborat_detail"][-1]["satuan_digunakan"] = "µmol/L"
    assert simpus_to_asik(raw)[form][label] is None
    raw["laborat_detail"][-1]["satuan_digunakan"] = None
    raw["laborat_detail"][-1]["satuan_master"] = "mg/dL"
    assert simpus_to_asik(raw)[form][label] == 112


def test_hepatitis_uses_asik_option_text():
    raw = _base()
    raw["laborat_detail"].append({"nama_parameter": "HBsAg", "nilai": "Negatif"})
    raw["diagnosa"].append({"kode_diagnosa": "B18.2"})
    hep = simpus_to_asik(raw)["Pemeriksaan Hepatitis"]
    assert hep == {"Hasil Rapid Test Hepatitis B": "HBsAg Non Reaktif",
                   "Hasil Rapid Test Hepatitis C": "Anti HCV Reaktif"}


# Every distinct HIV / HBsAg / Sipilis `nilai` seen in PROD (query 2026-12-14).
@pytest.mark.parametrize(("nilai", "expected"), [
    ("Non Reactive", "Non Reaktif"), ("Non Reactive (HIV)", "Non Reaktif"),
    ("Non Reactive (HBsAg)", "Non Reaktif"), ("Non Reactive (Sipilis)", "Non Reaktif"),
    ("Negatif", "Non Reaktif"),
    ("Reactive", "Reaktif"), ("Reactive (HIV)", "Reaktif"), ("Reactive (HBsAg)", "Reaktif"),
    ("Reactive (Sipilis)", "Reaktif"), ("Positif", "Reaktif"),
    ("0", None), (None, None),
])
def test_prod_lab_result_values(nilai, expected):
    raw = _base()
    raw["laborat_detail"] = [{"nama_parameter": "HIV", "nilai": nilai}]
    raw["laborat"] = []
    got = simpus_to_asik(raw)["Pemeriksaan HIV"].get("Hasil Pemeriksaan Rapid Test HIV")
    assert got == expected


def test_prod_parameter_aliases():
    raw = _base(umur=50)
    raw["laborat"] = []
    raw["laborat_detail"] = [
        {"nama_parameter": "Creatinin", "nilai": "1.0", "satuan_digunakan": "mg/dl"},
        {"nama_parameter": "Ureum", "nilai": "30"},
        {"nama_parameter": "SGOT", "nilai": "25"},
        {"nama_parameter": "Kolesterol HDL", "nilai": "45"},
        {"nama_parameter": "LDL", "nilai": "130"},
        {"nama_parameter": "Gula Darah Sewaktu - BPJS", "nilai": "180"},
        {"nama_parameter": "Anti HCV", "nilai": "Negatif"},
    ]
    out = simpus_to_asik(raw)
    ginjal = out["Skrining Fungsi Ginjal Perempuan (hanya untuk =>40 tahun dengan risiko HT DM)"]
    assert ginjal["Hasil Pemeriksaan Kreatinin"] == 1.0
    assert ginjal["Hasil Pemeriksaan Ureum"] == 30
    assert ginjal["Nilai Hasil pemeriksaan (e-LFG (CKD-EPI))"] == 69
    assert out["Pemeriksaan Fibrosis/Sirosis Hati"]["Nilai SGOT"] == 25
    assert out["POCT Lipid Panel (Khusus usia >=40 thn dan penyandang HT dan/atau DM)"] == {
        "HDL": 45, "LDL": 130}
    assert out["Pemeriksaan Gula Darah Dewasa Lansia"]["Gula Darah Sewaktu (GDS) (mg/dl)"] == 180
    assert out["Pemeriksaan Hepatitis"]["Hasil Rapid Test Hepatitis C"] == "Anti HCV Non Reaktif"


def test_primary_parameter_wins_over_bpjs_copy():
    raw = _base()
    raw["laborat_detail"] = [
        {"nama_parameter": "Gula Darah Sewaktu - BPJS", "nilai": "180"},
        {"nama_parameter": "Gula Darah Sewaktu", "nilai": "150"},
    ]
    assert simpus_to_asik(raw)["Pemeriksaan Gula Darah Dewasa Lansia"][
        "Gula Darah Sewaktu (GDS) (mg/dl)"] == 150


def test_calon_pengantin_form_only_for_women_under_60():
    # ASIK serves "Pemeriksaan Calon Pengantin Perempuan" to women 18–59.
    raw = _base()
    raw["tanggal"] = "2026-12-14"
    assert "Pemeriksaan Calon Pengantin Perempuan" in simpus_to_asik(raw)  # 46 y
    raw["pasien"]["tanggal_lahir"] = "1949-03-01"  # 77 y
    assert "Pemeriksaan Calon Pengantin Perempuan" not in simpus_to_asik(raw)
