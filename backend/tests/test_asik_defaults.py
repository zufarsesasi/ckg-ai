"""Tests for the ASIK default-value policy (app/services/asik_defaults.py).

Since 2026-12-22 the sync may default only TWO required questions
(`ALLOWED_DEFAULT_LABELS`: disabilitas → Non disabilitas, pernah dinyatakan
tekanan darah tinggi → Tidak); the first test pins that. The rest guard the
derivation that values them (see ASIK_DEFAULT_FILLS.md): choice → lowest-risk
option, number → clinical in-range value, age → never faked.
"""

from app.services.asik_defaults import (
    _derived_default_values,
    _is_disease_option,
    build_default_values_map,
    normalize_label,
)


def _default_for(label: str):
    return _derived_default_values().get(normalize_label(label))


def test_sync_may_default_only_the_two_allowed_questions():
    # Decided 2026-12-22: a sync had sent kreatinin 0.9 / ureum 25 / e-LFG 95 /
    # lingkar perut 80 that nobody measured. Any other empty required question
    # must hold its form back, so the map the sync receives holds exactly these.
    assert build_default_values_map() == {
        "apakah anda penyandang disabilitas?": {"value": "Non disabilitas", "kind": "radio"},
        "apakah anda pernah dinyatakan tekanan darah tinggi?": {"value": "Tidak", "kind": "radio"},
    }


def test_choice_defaults_to_lowest_risk_option():
    # Hati risk questions (Ya/Tidak) → the negative answer.
    assert _default_for("Apakah Anda pernah menjalani cuci darah atau hemodialisis?") == {
        "value": "Tidak",
        "kind": "radio",
    }
    # PHQ-4 frequency → the zero-score option.
    d = _default_for(
        "Dalam 2 minggu terakhir, seberapa sering anda merasa murung, tertekan, atau putus asa?"
    )
    assert d == {"value": "Tidak sama sekali", "kind": "radio"}


def test_choice_defaults_normal_status_options():
    assert _default_for("Apakah Anda sedang hamil?")["value"] == "Tidak"
    assert _default_for("Apakah Anda penyandang disabilitas?")["value"] == "Non disabilitas"


def test_number_defaults_are_clinical_and_in_range():
    assert _default_for("Berat Badan (Kg)") == {"value": 60, "kind": "number"}
    assert _default_for("Kadar Hemoglobin")["value"] == 13
    assert _default_for("Tekanan Darah Sistolik")["value"] == 120
    assert _default_for("Tekanan darah diastolik")["value"] == 80
    # No impossible sentinels (Hb 50, systolic 50) that would fail ASIK validation.
    assert _default_for("Kadar Hemoglobin")["value"] != 50


def test_age_is_never_defaulted():
    # Usia is derived from the patient's DOB — never fabricated.
    assert _default_for("Usia") is None
    assert normalize_label("Usia") not in _derived_default_values()


def test_normalize_label_strips_number_prefix_and_asterisk():
    assert normalize_label("1. Berat Badan (Kg) *") == "berat badan (kg)"
    assert normalize_label("  Kadar   Hemoglobin  ") == "kadar hemoglobin"


def test_map_is_nonempty_and_values_present():
    m = _derived_default_values()
    assert len(m) > 200
    for norm, entry in m.items():
        assert entry.get("value") is not None
        assert entry.get("kind") in ("radio", "dropdown", "number", "text")


# --- Clinical-safety: ASIK's `nilai_poin` is NOT a universal risk score. A naive
# "lowest score" default fabricated positive diagnoses / worst-frailty scores on some
# forms. These guard the safe-keyword override that replaced it. ---

def test_lab_results_never_default_to_positif():
    # Newborn screening (SHK/G6PD/HAK) scores "Positif" *lower* than "Negatif" — a
    # naive lowest-score pick would default a congenital-disease screen to positive.
    for label in (
        "Skrining Hipotiroid Kongenital - Hasil pemeriksaan laboratorium (m[IU]/L)",
        "Skrining Defisiensi G6PD - hasil pemeriksaan laboratorium (U/dL)",
        "Skrining Hiperplasia Adrenal Kongenital (HAK)- hasil pemeriksaan laboratorium",
        "Hasil tes konfirmasi Defisiensi G6PD",
    ):
        assert _default_for(label) == {"value": "Negatif", "kind": "radio"}


def test_no_default_is_ever_a_disease_present_result():
    # The strongest invariant: not one entry in the map may be a positive/abnormal
    # finding (Positif / Reaktif / Abnormal / Kusta …). New drift trips this.
    for norm, entry in _derived_default_values().items():
        if entry["kind"] in ("radio", "dropdown"):
            assert not _is_disease_option(str(entry["value"])), (norm, entry)


def test_abnormal_findings_default_to_normal():
    for label in (
        "Hasil pemeriksaan pupil",             # was "Curiga Katarak"
        "Pemeriksaan Inspekulo",               # was "Curiga kanker"
        "Berapa Hasil Kramer pada Bayi Kuning ?",  # was "Bayi Kuning Kramer 1-3"
    ):
        assert _default_for(label)["value"] == "Normal"


def test_yes_no_risk_defaults_to_tidak_even_when_ya_scores_lower():
    # Regression guard: several risk questions score "Ya" LOWER than "Tidak"; the
    # default must still be "Tidak" (symptom absent), never a fabricated symptom.
    d = _default_for("Apakah Anda pernah menjalani tes untuk Hepatitis B dan mendapatkan hasil positif?")
    assert d["value"] == "Tidak"


def test_geriatric_performance_band_defaults_to_best_not_worst():
    # Gait/chair-stand time bands: safe default is the FASTEST (best) band.
    d = _default_for("tes kecepatan berjalan: Waktu untuk berjalan sejauh empat meter")
    assert d["value"] == "4,82 detik"


def test_disease_only_question_is_not_fabricated():
    # An EKG "abnormality detail" whose only option is abnormal must NOT be defaulted.
    assert _default_for("Detail Abnormalitas (EKG)") is None
