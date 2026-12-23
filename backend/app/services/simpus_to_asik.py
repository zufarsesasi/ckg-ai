"""Deterministic SIMPUS (SIDAK) → ASIK CKG form converter.

Input: one decrypted ``simpus_visits.data`` item — the SIDAK-BE
``ckgpull/kunjungan`` payload for ONE CKG visit (keys ``kunjungan``,
``pasien``, ``pemeriksaan``, ``diagnosa``, ``laborat``, ``laborat_detail``,
``catatan_medis``, ``gigi``, ``skrining`` {table: row}, ``posyandu`` …).

Output: same shape and the SAME form names / field labels / option strings as
``epus_to_asik`` (so merge, sync and the paket grouping need no SIMPUS
special-case). Form gating (age / gender / disease) mirrors ``epus_to_asik``.

Rules specific to SIMPUS (see the skill's references/simpus-mapping.md):
- Vitals & anthropometry come ONLY from ``pemeriksaan`` (the doctor's exam on
  /kunjungan/{id}); copies in skrining_obesitas / layak_hamil are ignored.
- Lab results live in ``laborat_detail`` (nama_parameter → nilai); the legacy
  fixed ``laborat`` columns are only a fallback. Boolean params store
  "Positif"/"Negatif" → ASIK "Reaktif"/"Non Reaktif".
- Skrining is one row per patient per year (by design); the payload already
  carries the visit-year row.
- Skrining codes and their polarity were read from the SIDAK-FE forms and the
  SIDAK-BE Save*Skrining rules (2026-12-14). ``lansia.penurunan_*`` = 1 means the
  impairment IS present, so "dapat …?" questions are the inverse.

Deliberately NOT mapped (value would not be trustworthy — see RESEARCH_STATUS):
- skrining_stroke HDL/LDL/kolesterol/trigliserid: required hand-typed fields
  (placeholder values seen), not lab results.
- skrining_kanker_payudara.pemeriksaan_payudara: required, has no "Normal"
  option, so a stored finding does not prove a finding.
- skrining_dm.nilai_gula_darah: glucose type (GDS/GDP) unrecorded.
- eGFR: SIMPUS has none; computing it would not trace to a source value.

No LLM. No network. Pure dict-in dict-out.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.services.epus_to_asik import (
    _DM_ICDX_PREFIXES,
    _HEP_B_ICDX_PREFIXES,
    _HEP_C_ICDX_PREFIXES,
    _HIV_ICDX_PREFIXES,
    _HT_ICDX_PREFIXES,
    _INDO_MONTHS,
    _JIWA_Q,
    _KOG_Q1,
    _KOG_Q2,
    _KOG_Q3,
    _LUNG_CHRONIC_ICDX_PREFIXES,
    _PHQ_FREQ,
    _PUMA_PPOK,
    _SKILAS_DEPRESI,
    _SKILAS_KOGNITIF,
    _SKILAS_MALNUTRISI,
    _SYPH_ICDX_PREFIXES,
    _TB_ICDX_PREFIXES,
    _clean_text,
    _gender_norm,
    _num,
)

ASIK_Result = dict[str, dict[str, Any]]

# ─── labels shared with epus_to_asik (byte-identical) ─────────────────────

_Q_HT = "Apakah Anda pernah dinyatakan tekanan darah tinggi?"
_Q_HT_BULAN = (
    "Sudah Berapa Bulan Anda Didiagnosis Hipertensi Oleh Dokter? "
    "Isi Total Bulan Sejak didiagnosis dokter hingga saat ini, "
    "misal didiagnosis 1 tahun yang lalu = 12, dst"
)
_Q_DM = "Apakah Anda pernah dinyatakan diabetes atau kencing manis oleh Dokter?"
_Q_DM_BULAN = (
    "Sudah Berapa Bulan Anda Didiagnosis Diabetes Melitus Oleh Dokter? "
    "Isi Total Bulan Sejak didiagnosis dokter hingga saat ini, "
    "misal didiagnosis 1 tahun yang lalu = 12, dst"
)
_Q_DM_ANAK = "Apakah Anak Anda pernah dinyatakan diabetes atau kencing manis oleh Dokter?"
_Q_BATUK = "Apakah Anda pernah atau sedang mengalami batuk yang tidak sembuh-sembuh?"
_Q_BATUK_ANAK = "Apakah anak Anda pernah atau sedang mengalami batuk yang tidak sembuh-sembuh?"
_Q_KONTAK_TB = "Apakah anda ada kontak dengan pasien Tuberkulosis (TBC)?"
_Q_PENGLIHATAN = "Apa hasil skrining tajam penglihatan?"
_Q_PENDENGARAN = "Hasil pemeriksaan tajam pendengaran"
_Q_INFEKSI = "Apa Hasil Pemeriksaan Telinga Luar (infeksi telinga)?"
_Q_PUPIL = "Hasil pemeriksaan pupil"
_Q_MOBILISASI = (
    "Tes Berdiri di kursi: Berdiri dari kursi lima kali tanpa bantuan tangan. "
    "Apakah orang tersebut dapat berdiri dari kursi utuh sebanyak lima kali dalam 14 detik ?"
)
_Q_KP_PARU = "Pernah didiagnosis penyakit paru kronik?"
_Q_PKP_GEJALA = (
    "Apakah Anda sedang mengalami salah satu atau lebih gejala berikut dan telah diobati "
    "tetapi tidak sembuh-sembuh : batuk dalam jangka waktu yang lama / batuk berdarah/ "
    "sesak napas/ nyeri dada/ leher bengkak/ terdapat benjolan pada leher?"
)
_Q_PKP_TBC_PPOK = "Apakah Anda pernah memiliki riwayat penyakit TBC atau PPOK?"

_FORM_TD = "Tekanan Darah Dewasa Lansia"
_FORM_GULA = "Pemeriksaan Gula Darah Dewasa Lansia"
_FORM_PPOK = "Pemeriksaan PPOK (Skrining PUMA)"
_FORM_LIPID = "POCT Lipid Panel (Khusus usia >=40 thn dan penyandang HT dan/atau DM)"
_FORM_KERUSAKAN_GINJAL = "Skrining Kerusakan Ginjal (hanya untuk =>40 tahun dengan risiko HT DM)"
_FORM_JANTUNG = "Hasil Pemeriksaan - Skrining Jantung"
_FORM_CO = "Pemeriksaan Kadar CO (Hanya Diisi Apabila Merokok atau Terpapar Asap Rokok)"
_FORM_TETANUS = "Riwayat Imunisasi Tetanus(Status T) - Hanya untuk Catin"

_ALWAYS_SHELLS = (
    "Pemeriksaan Penyakit Frambusia (untuk daerah endemis atau berisiko frambusia)",
    "Pemeriksaan Penyakit Kusta",
    "Pemeriksaan Penyakit Skabies",
)
_LANSIA_SHELLS = (
    "SKILAS Mobilisasi - Lansia",
    "SKILAS Penurunan Kognitif - Lansia",
    "SKILAS Pemeriksaan Gejala Depresi - Lansia",
    "SKILAS Malnutrisi",
    "Pemeriksaan Gangguan Fungsional/Barthel Index - Lansia",
    "Mobilisasi - Pemeriksaan Lanjutan (SPPB)",
    "Skrining Malnutrisi - Pemeriksaan Lanjutan (MNA-SF)",
    "Penurunan Kognitif - Tindak Lanjut (AD-8 INA)",
    "Penurunan Kognitif - Tindak Lanjut (Mini Cog-Clock Draw)",
    "Pemeriksaan Gejala Depresi - Pemeriksaan Lanjutan",
)


# ─── source readers ───────────────────────────────────────────────────────


def _latest(rows: Any) -> dict:
    """Row with the highest id of a per-visit table. A visit can carry several
    ``pemeriksaan`` rows (1,420 visits locally, values differ — later rows are
    re-entries minutes later), so the newest one is the one in force."""
    if not isinstance(rows, list):
        return {}
    dicts = [r for r in rows if isinstance(r, dict)]
    if not dicts:
        return {}
    return max(dicts, key=lambda r: _num(r.get("id")) or 0)


def _skr(raw: dict, table: str) -> dict:
    s = raw.get("skrining") or {}
    row = s.get(table) if isinstance(s, dict) else None
    return row if isinstance(row, dict) else {}


def _code(row: dict, col: str) -> str | None:
    v = row.get(col)
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _bool10(row: dict, col: str) -> str | None:
    """SIMPUS 1/0 radio → 'Ya'/'Tidak'."""
    c = _code(row, col)
    return {"1": "Ya", "0": "Tidak"}.get(c) if c else None


def _norm_param(name: Any) -> str:
    return " ".join(str(name or "").split()).lower()


def _lab(raw: dict) -> dict[str, str]:
    """laborat_detail: normalised nama_parameter → first non-empty nilai."""
    out: dict[str, str] = {}
    for r in raw.get("laborat_detail") or []:
        if not isinstance(r, dict):
            continue
        key = _norm_param(r.get("nama_parameter"))
        val = _clean_text(r.get("nilai"))
        if key and val and key not in out:
            out[key] = val
    return out


# Exact (normalised) parameter names from the PROD master_parameter_laborat
# (98 rows, read 2026-12-14 — duplicates exist: "Kreatinin"/"Creatinin",
# "Ureum (BUN)"/"Ureum", "SGOT (AST)"/"SGOT", "Kolesterol HDL"/"HDL", and
# "<x> - BPJS" copies). First alias wins; then the legacy fixed column on
# transaksi_kunjungan_laborat as fallback.
_LAB_PARAMS: dict[str, tuple[tuple[str, ...], str | None]] = {
    "hb": (("hemoglobin", "hemoglobin - bpjs"), "hemoglobin"),
    "eritrosit": (("eritrosit", "eritrosit - bpjs"), "eritrosit"),
    "trombosit": (("trombosit", "trombosit - bpjs"), "trombosit"),
    "mcv": (("mcv",), "mcv"),
    "mch": (("mch",), "mch"),
    "gds": (("gula darah sewaktu", "gula darah sewaktu - bpjs"), "gula_darah_sewaktu"),
    "gdp": (("gula darah puasa", "gula darah puasa - bpjs"), "gula_darah_puasa"),
    "gd2pp": (("gula darah 2 jpp", "gula darah 2 jpp - bpjs"), "gula_darah_2_jpp"),
    "kolesterol": (("kolesterol total",), "kolesterol"),
    "hdl": (("kolesterol hdl", "hdl"), None),
    "ldl": (("kolesterol ldl", "ldl"), None),
    "trigliserida": (("trigliserida",), "trigliserid"),
    "sgot": (("sgot (ast)", "sgot"), "sgot"),
    "ureum": (("ureum (bun)", "ureum"), "ureum"),
    "kreatinin": (("kreatinin", "creatinin"), "kreatinin"),
    "hiv": (("hiv",), "hiv"),
    "hbsag": (("hbsag",), "hbsag"),
    "anti_hcv": (("anti hcv",), None),
    "sifilis": (("sipilis", "sifilis"), "sipilis"),
}


def _lab_raw(raw: dict, lab: dict[str, str], key: str) -> str | None:
    aliases, col = _LAB_PARAMS[key]
    for a in aliases:
        if lab.get(a):
            return lab[a]
    if col:
        return _clean_text(_latest(raw.get("laborat")).get(col))
    return None


def _lab_num(raw: dict, lab: dict[str, str], key: str) -> int | float | None:
    return _num(_lab_raw(raw, lab, key))


def _reaktif(v: str | None) -> str | None:
    """Lab result → ASIK enum. Prod values (2026-12-14): select params HIV /
    HBsAg / Sipilis store "Reactive" / "Non Reactive" (also "Reactive (HIV)",
    "Non Reactive (Sipilis)" …); boolean params and older rows store
    "Positif" / "Negatif". "0" and anything else is ambiguous → None."""
    s = (v or "").strip().lower()
    if not s:
        return None
    if s.startswith(("neg", "non")) or s in ("-", "(-)"):
        return "Non Reaktif"
    if s.startswith(("pos", "reaktif", "reactive")) or s in ("+", "(+)"):
        return "Reaktif"
    return None


def _creatinine_mg_dl(raw: dict) -> float | None:
    """Kreatinin from ``laborat_detail`` ONLY when its unit is mg/dL (row
    ``satuan_digunakan``, else master ``satuan_master``). The legacy fixed
    column has no unit, so it is never used for a derived value."""
    for r in raw.get("laborat_detail") or []:
        if not isinstance(r, dict) or _norm_param(r.get("nama_parameter")) not in (
                "kreatinin", "creatinin"):
            continue
        unit = _clean_text(r.get("satuan_digunakan")) or _clean_text(r.get("satuan_master")) or ""
        val = _num(r.get("nilai"))
        if unit.replace(" ", "").lower() == "mg/dl" and isinstance(val, (int, float)) and val > 0:
            return float(val)
        return None
    return None


def _egfr_ckd_epi_2021(scr: float | None, years: int, gender: str) -> int | None:
    """CKD-EPI 2021 (race-free) creatinine equation, mL/min/1.73m², rounded to
    a whole number. DERIVED (user decision 2026-12-14): SIMPUS has no eGFR.
    ASIK's field is a manual number ("diambil dari kalkulator online eLFG"); the
    equation version ASIK expects is not documented — 2021 is the current KDIGO
    recommendation."""
    if scr is None or years < 18:
        return None
    female = gender == "Perempuan"
    kappa, alpha = (0.7, -0.241) if female else (0.9, -0.302)
    ratio = scr / kappa
    egfr = 142 * min(ratio, 1) ** alpha * max(ratio, 1) ** -1.200 * 0.9938 ** years
    if female:
        egfr *= 1.012
    return round(egfr)


def _icd_codes(raw: dict) -> list[str]:
    out = []
    for r in raw.get("diagnosa") or []:
        k = _clean_text((r or {}).get("kode_diagnosa"))
        if k:
            out.append(k.upper())
    return out


def _has_icd(codes: list[str], prefixes: tuple[str, ...]) -> bool:
    return any(c.startswith(p) for c in codes for p in prefixes)


def _gender(v: Any) -> str | None:
    return _gender_norm(str(v)) if v not in (None, "") else None


def _years(raw: dict) -> int | None:
    """Age in whole years at the visit, from pasien.tanggal_lahir and the visit
    date. ``kunjungan.umur`` is only a fallback: it is 0/0/0 (umur/bulan/hari)
    on ~3% of visits where SIMPUS never computed it, which would turn an adult
    into an infant."""
    lahir = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", str((raw.get("pasien") or {}).get("tanggal_lahir") or ""))
    k = raw.get("kunjungan") or {}
    visit = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", str(raw.get("tanggal") or k.get("created_at") or ""))
    if lahir and visit:
        by, bm, bd = (int(x) for x in lahir.groups())
        vy, vm, vd = (int(x) for x in visit.groups())
        if by >= 1900 and (vy, vm, vd) >= (by, bm, bd):
            return vy - by - ((vm, vd) < (bm, bd))
    umur, bulan, hari = (_num(k.get(c)) for c in ("umur", "umur_bulan", "umur_hari"))
    if isinstance(umur, int) and (umur or bulan or hari):
        return umur
    return None


def _ymd_to_indo(v: Any) -> str | None:
    m = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", str(v or ""))
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12) or y < 1900:
        return None
    return f"{d} {_INDO_MONTHS[mo]} {y}"


# ─── identity ─────────────────────────────────────────────────────────────


def _map_identitas(raw: dict) -> dict[str, Any]:
    p = raw.get("pasien") or {}
    out: dict[str, Any] = {}
    for key, col in (("NIK", "nik"), ("Nama", "nama_lengkap"), ("Tempat Lahir", "tempat_lahir")):
        v = _clean_text(p.get(col))
        if v:
            out[key] = v
    tgl = _ymd_to_indo(p.get("tanggal_lahir"))
    if tgl:
        out["Tanggal Lahir"] = tgl
    g = _gender(p.get("jenis_kelamin"))
    if g:
        out["Jenis Kelamin"] = g
    parts = [_clean_text(p.get("alamat"))]
    dusun = _clean_text(p.get("dusun"))
    if dusun:
        parts.append(f"Dsn. {dusun}")
    rt, rw = _clean_text(p.get("rt")), _clean_text(p.get("rw"))
    if rt or rw:
        parts.append(f"RT {rt or '-'}/RW {rw or '-'}")
    alamat = ", ".join(x for x in parts if x)
    if alamat:
        out["Alamat Domisili"] = alamat
    return out


# ─── adult mappers ────────────────────────────────────────────────────────


def _vitals(raw: dict) -> dict[str, Any]:
    pem = _latest(raw.get("pemeriksaan"))
    return {
        "bb": _num(pem.get("berat")),
        "tb": _num(pem.get("tinggi")),
        "lp": _num(pem.get("lingkar_perut")),
        "sistole": _num(pem.get("systole")),
        "diastole": _num(pem.get("diastole")),
    }


def _nonzero(v: Any) -> Any:
    """Treat a numeric 0 (SIMPUS default for an unfilled decimal) as absent."""
    return None if v in (0, 0.0) else v


def _map_tekanan_darah(raw: dict, vit: dict) -> dict[str, Any]:
    ht = _skr(raw, "hipertensi")
    out: dict[str, Any] = {
        "Tekanan Darah Sistolik": _nonzero(vit["sistole"]),
        "Tekanan darah diastolik": _nonzero(vit["diastole"]),
        "Tekanan Darah Sistolik Ke-2": None,
        "Tekanan darah diastolik ke-2": None,
    }
    riwayat = _bool10(ht, "riwayat_darah_tinggi")
    if riwayat:
        out[_Q_HT] = riwayat
        if riwayat == "Ya":
            out[_Q_HT_BULAN] = None
    return out


def _map_gula_dewasa(raw: dict, lab: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "Gula Darah Sewaktu (GDS) (mg/dl)": _lab_num(raw, lab, "gds"),
        "Gula Darah Sewaktu Kedua (GDS 2). Lakukan jika hasil GDS 1 Prediabetes (≥140-199mg/dl) atau Hiperglikemia (≥200mg/dl) dan BELUM PERNAH didiagnosis Diabetes": None,
        "Gula Darah Puasa (GDP) (mg/dl)": _lab_num(raw, lab, "gdp"),
        "Gula Darah 2 Jam PP (mg/dl)": _lab_num(raw, lab, "gd2pp"),
    }
    riwayat = _bool10(_skr(raw, "dm"), "riwayat_dm")
    if riwayat:
        out[_Q_DM] = riwayat
        if riwayat == "Ya":
            out[_Q_DM_BULAN] = None
    return out


_PUMA_BUNGKUS = {"1": "<20 bungkus per tahun", "2": "20-30 bungkus per tahun",
                 "3": ">30 bungkus per tahun"}
_PUMA_COL = {"pernah_merokok": "merokok", "napas_pendek": "napas_pendek", "dahak": "berdahak",
             "batuk": "batuk", "pemeriksaan_fungsi_paru": "pernah_tes_spirometri"}


def _map_ppok(raw: dict) -> dict[str, Any]:
    """skrining_puma: merokok 0=Tidak Merokok, 1/2/3 = merokok <20 / 20-30 / >30
    bungkus per tahun (same buckets as ASIK); other items 1/0."""
    puma = _skr(raw, "puma")
    out: dict[str, Any] = {}
    for epus_key, label, is_merokok in _PUMA_PPOK:
        c = _code(puma, _PUMA_COL[epus_key])
        if c is None:
            continue
        if is_merokok:
            if c == "0":
                out[label] = "Tidak"
            elif c in _PUMA_BUNGKUS:
                out[label] = "Iya"
                out["Jika Perokok Aktif, berapa bungkus per tahun?"] = _PUMA_BUNGKUS[c]
        else:
            yt = {"1": "Ya", "0": "Tidak"}.get(c)
            if yt:
                out[label] = yt
    return out


_STATUS_KAWIN = {"menikah": "Menikah", "belum_menikah": "Belum Menikah",
                 # SIMPUS has no cerai hidup/mati split; same collapse as EPUS
                 # (Janda/Duda → Cerai Mati, _status_perkawinan).
                 "janda": "Cerai Mati", "duda": "Cerai Mati"}


def _map_demografi(raw: dict, gender: str, years: int) -> tuple[str, dict[str, Any]]:
    out: dict[str, Any] = {}
    kawin = _STATUS_KAWIN.get((_clean_text((raw.get("pasien") or {}).get("status")) or "").lower())
    if kawin:
        out["Status Perkawinan"] = kawin
    # catatan_medis.penyandang_cacat: 0 = Tidak Cacat, 1..6 = jenis disabilitas.
    # 0 is also the column DEFAULT (unfilled), so it is not read as "Non disabilitas".
    cacat = _code(_latest(raw.get("catatan_medis")), "penyandang_cacat")
    if cacat in {"1", "2", "3", "4", "5", "6"}:
        out["Apakah Anda penyandang disabilitas?"] = "Penyandang disabilitas"
    if years >= 60:
        return "Demografi Lansia", out
    if gender != "Perempuan":
        return "Demografi Dewasa Laki-Laki", out
    out["Apakah Anda sedang hamil?"] = "Ya" if _sedang_hamil(raw) else "Tidak"
    return "Demografi Dewasa Perempuan", out


# ICD-10 of a pregnancy still in progress: Z33 pregnant state, Z34/Z35
# supervision of (high-risk) pregnancy, Z36 antenatal screening, O09 high-risk
# supervision, O10–O48 conditions of pregnancy / maternal care for the fetus.
# Not O00–O08 (pregnancy ended), O60–O92 (labour, delivery, puerperium) or
# O94–O9A (may be puerperium).
_ICD_HAMIL = ("Z33", "Z34", "Z35", "Z36", "O09",
              *(f"O{n:02d}" for n in range(10, 49)))
# A posyandu ibu-hamil visit still counts while usia_kehamilan (weeks) plus the
# weeks since that visit is under this.
_MAX_WEEKS_HAMIL = 42


def _sedang_hamil(raw: dict) -> bool:
    """"Apakah Anda sedang hamil?" (decided by Zufar 2026-12-23): Ya when
    pemeriksaan.is_hamil = 1, else a pregnancy ICD on this visit, else a
    posyandu ibu-hamil visit whose pregnancy is still running on the visit
    date; otherwise Tidak (the fallback is "not pregnant")."""
    if _code(_latest(raw.get("pemeriksaan")), "is_hamil") == "1":
        return True
    if _has_icd(_icd_codes(raw), _ICD_HAMIL):
        return True
    visit = _iso_date(raw.get("tanggal") or (raw.get("kunjungan") or {}).get("created_at"))
    if visit is None:
        return False
    for kp in raw.get("posyandu") or []:
        seen = _iso_date((kp or {}).get("tanggal"))
        if seen is None or seen > visit:
            continue
        for r in (kp or {}).get("ibu_hamil") or []:
            weeks = _num((r or {}).get("usia_kehamilan"))
            if isinstance(weeks, (int, float)) and weeks > 0 and (
                weeks + (visit - seen).days / 7 < _MAX_WEEKS_HAMIL
            ):
                return True
    return False


def _iso_date(v: Any) -> date | None:
    m = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", str(v or ""))
    if not m:
        return None
    try:
        return date(*(int(x) for x in m.groups()))
    except ValueError:
        return None


def _map_telinga_mata(raw: dict, *, include_pupil: bool) -> dict[str, Any]:
    peng = _skr(raw, "indera_penglihatan")
    deng = _skr(raw, "indera_pendengaran")
    out: dict[str, Any] = {}
    # tajam penglihatan: 2 = Visus 6/6, 1 = <6/12-3/60, 0 = <3/60.
    visus = _code(peng, "hasil_pemeriksaan_tajam_penglihatan")
    if visus == "2":
        out[_Q_PENGLIHATAN] = "Normal (visus 6/6 - 6/12)"
    elif visus in ("0", "1"):
        out[_Q_PENGLIHATAN] = "Curiga gangguan penglihatan (visus <6/12)"
    # tes berbisik: 1 = >80% kata diulang (normal), 0 = <80%.
    bisik = _code(deng, "hasil_tes_berbisik_modifikasi")
    if bisik == "1":
        out[_Q_PENDENGARAN] = "Normal"
    elif bisik == "0":
        out[_Q_PENDENGARAN] = "Curiga gangguan pendengaran"
    # telinga luar: Normal/Cairan/Koreng/Nanah. Like EPUS, only the normal case
    # is emitted on the adult form (the abnormal option text is unverified).
    if (_clean_text(deng.get("hasil_pemeriksaan_telinga_luar")) or "").lower() == "normal":
        out[_Q_INFEKSI] = "Tidak ada infeksi telinga"
    # lensa_keruh is a checkbox: unchecked ≠ examined-normal, so only the
    # positive finding is emitted.
    if include_pupil and _code(peng, "lensa_keruh") == "1":
        out[_Q_PUPIL] = "Curiga Katarak"
    return out


def _cough(raw: dict, codes: list[str]) -> str | None:
    """TB ICD → >2 minggu; skrining_tbc.batuk_2mgg_dahak_darah 1 → >2 minggu.
    0 only says 'no cough >2 weeks' (a shorter cough is still possible), so it
    is left blank rather than guessed as 'Tidak batuk'."""
    if _has_icd(codes, _TB_ICDX_PREFIXES):
        return "Ya, lebih dari 2 minggu"
    if _code(_skr(raw, "tbc"), "batuk_2mgg_dahak_darah") == "1":
        return "Ya, lebih dari 2 minggu"
    return None


def _kontak_tb_anak(raw: dict) -> str | None:
    """Child form (ASIK "Skrining Nakes Anak 1-9 tahun") options: Riwayat kontak
    serumah / Riwayat kontak erat / Tidak ada / Tidak diketahui — no "Ya".
    SIMPUS kontak_erat_tbc asks 'kontak erat/tinggal serumah' as one question →
    'Riwayat kontak erat'. (epus_to_asik writes "Ya" here, not an option.)"""
    tbc = _skr(raw, "tbc")
    erat = _code(tbc, "kontak_erat_tbc")
    ruang = _code(tbc, "satu_ruangan_tbc")
    if erat == "1":
        return "Riwayat kontak erat"
    if erat == "0" and ruang == "0":
        return "Tidak ada"
    return None


def _map_kanker_paru(raw: dict, codes: list[str]) -> dict[str, Any]:
    # Smoking questions are NOT answered: skrining_puma.merokok is a pack-year
    # history (fits only the PPOK form), not "merokok setahun terakhir".
    out: dict[str, Any] = {}
    if _has_icd(codes, _TB_ICDX_PREFIXES) or _code(_skr(raw, "tbc"), "riwayat_pengobatan_tbc") == "1":
        out[_Q_KP_PARU] = "Pernah didiagnosis tuberkulosis (TBC)"
    elif _has_icd(codes, _LUNG_CHRONIC_ICDX_PREFIXES):
        out[_Q_KP_PARU] = "Pernah didiagnosis penyakit kronis lain (PPOK, ILD, dll)"
    return out


def _map_penapisan_kanker_paru(raw: dict, codes: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    tbc = _skr(raw, "tbc")
    # The question needs "treated but not cured": a symptom alone does not prove
    # that, so "Ya" only from a TB diagnosis (as EPUS). No symptom at all ⇒ "Tidak".
    gejala = [_code(tbc, c) for c in
              ("batuk_2mgg_dahak_darah", "sesak_napas", "nyeri_dada", "benjolan_leher_ketiak")]
    if _has_icd(codes, _TB_ICDX_PREFIXES):
        out[_Q_PKP_GEJALA] = "Ya"
    elif all(g == "0" for g in gejala):
        out[_Q_PKP_GEJALA] = "Tidak"
    # riwayat_pengobatan_tbc=0 says nothing about PPOK → never "Tidak".
    if (_code(tbc, "riwayat_pengobatan_tbc") == "1" or _has_icd(codes, _TB_ICDX_PREFIXES)
            or _has_icd(codes, _LUNG_CHRONIC_ICDX_PREFIXES)):
        out[_Q_PKP_TBC_PPOK] = "Ya"
    return out


def _map_skilas(raw: dict) -> dict[str, dict[str, Any]]:
    """skrining_lansia: every column 1 = the problem IS present."""
    s = _skr(raw, "lansia")
    out: dict[str, dict[str, Any]] = {}
    dep = {}
    for col, label in (
        ("gejala_depresi_sedih",
         "Apakah dalam 2 minggu terakhir Anda merasa sedih, tertekan, atau putus asa?"),
        ("gejala_depresi_kurang_minat",
         "Apakah dalam 2 minggu terakhir Anda sedikit minat atau kesenangan dalam melakukan sesuatu?"),
    ):
        v = _bool10(s, col)
        if v:
            dep[label] = v
    if dep:
        out[_SKILAS_DEPRESI] = dep
    mal = {}
    for col, label in (
        ("penurunan_bb",
         "Apakah berat badan Anda berkurang >3 kg dalam 3 bulan terakhir atau pakaian menjadi lebih longgar?"),
        ("penurunan_nafsu_makan",
         "Apakah Anda hilang nafsu makan Atau mengalami kesulitan makan (misal batuk atau tersedak saat makan, menggunakan selang makan/sonde)?"),
        ("lila_kecil", "Apakah ukuran lingkar lengan atas (LiLA) <21 cm?"),
    ):
        v = _bool10(s, col)
        if v:
            mal[label] = v
    if mal:
        out[_SKILAS_MALNUTRISI] = mal
    # penurunan_mobilisasi 1 = TIDAK dapat berdiri 5x → inverse of the ASIK question.
    mob = {"1": "Tidak", "0": "Ya"}.get(_code(s, "penurunan_mobilisasi") or "")
    if mob:
        out["SKILAS Mobilisasi - Lansia"] = {_Q_MOBILISASI: mob}
    kog: dict[str, Any] = {}
    ingat = {"1": "Tidak", "0": "Ya"}.get(_code(s, "penurunan_kognitif_ingatan") or "")
    if ingat:
        kog[_KOG_Q1] = ingat
        kog[_KOG_Q3] = ingat
    orient = _code(s, "penurunan_kognitif_orientasi_waktu_tempat")
    if orient == "0":
        kog[_KOG_Q2] = "Benar semua"
    elif orient == "1":
        kog[_KOG_Q2] = "Salah satu/Dua"
    if kog:
        out[_SKILAS_KOGNITIF] = kog
    return out


def _map_kesehatan_jiwa(raw: dict) -> dict[str, Any]:
    """skrining_jiwa_phq_gad_ii q1..q4 (0-3) — same items/order as _JIWA_Q."""
    phq = _skr(raw, "jiwa_phq_gad_ii")
    out: dict[str, Any] = {}
    for col, (_norm, label) in zip(("q1", "q2", "q3", "q4"), _JIWA_Q, strict=True):
        lbl = _PHQ_FREQ.get(_code(phq, col) or "")
        if lbl:
            out[label] = lbl
    return out


def _ekg(raw: dict) -> str | None:
    s = (_clean_text(_skr(raw, "jantung").get("hasil_ekg")) or "").lower()
    if not s or "tidak diperiksa" in s:
        return None
    if "abnormal" in s or "tidak normal" in s or "kelainan" in s:
        return "Abnormal"
    if s.startswith("normal"):
        return "Normal"
    return None


# ─── pediatric ────────────────────────────────────────────────────────────


def _posyandu_rows(raw: dict, table: str) -> list[dict]:
    rows: list[dict] = []
    for kp in raw.get("posyandu") or []:
        for r in (kp or {}).get(table) or []:
            if isinstance(r, dict):
                rows.append(r)
    return rows


def _pediatric_forms(raw: dict, lab: dict[str, str], vit: dict, codes: list[str],
                     years: int) -> ASIK_Result:
    out: ASIK_Result = {}
    bb, tb = _nonzero(vit["bb"]), _nonzero(vit["tb"])
    if years < 1:
        bl: dict[str, Any] = {}
        lahir = next((_num(r.get("bb_lahir")) for r in _posyandu_rows(raw, "anak")
                      if _num(r.get("bb_lahir"))), None)
        if lahir is not None:
            bl["Berat Lahir"] = lahir
        if bb is not None:
            bl["Berat Badan Saat Ini (usia >24 jam)"] = bb
        out["Berat Lahir"] = bl
        out["Pemeriksaan PJB"] = {}
    if 1 <= years <= 4:
        g: dict[str, Any] = {}
        if bb is not None:
            g["Berat Badan Balita"] = bb
        if tb is not None:
            g["Pengukuran Tinggi Badan (cm)"] = tb
        out["Skrining Pertumbuhan - Balita dan Anak Prasekolah 1-5 Tahun"] = g
    elif 5 <= years <= 6:
        g = {"Pengukuran Tinggi Badan (cm)": tb} if tb is not None else {}
        out["Skrining Pertumbuhan - Balita dan Anak Prasekolah 5-6 Tahun"] = g
    elif 7 <= years <= 17:
        g = {}
        if bb is not None:
            g["Berat Badan"] = bb
        if tb is not None:
            g["Tinggi Badan"] = tb
        out["Gizi Anak Sekolah"] = g
    if 7 <= years <= 17:
        td: dict[str, Any] = {}
        if _nonzero(vit["sistole"]) is not None:
            td["Tekanan Darah Sistol"] = vit["sistole"]
        if _nonzero(vit["diastole"]) is not None:
            td["Tekanan Darah Diastol"] = vit["diastole"]
        out["Tekanan Darah Anak dan Remaja"] = td
    if 2 <= years <= 17:
        gd: dict[str, Any] = {}
        riw = _bool10(_skr(raw, "dm"), "riwayat_dm")
        if riw:
            gd[_Q_DM_ANAK] = riw
        gds = _lab_num(raw, lab, "gds")
        if gds is not None:
            gd["Gula Darah Sewaktu (GDS)"] = gds
        out["Pemeriksaan Gula Darah Remaja" if years >= 15 else "Pemeriksaan Gula Darah Anak"] = gd
    if 1 <= years <= 17:
        # Odontogram Cavities codes (1/2) are unconfirmed and an unmarked chart
        # may mean "not examined" → shell only.
        out["Pemeriksaan Gigi - Anak"] = {}
    if 1 <= years <= 9:
        tbc = _skr(raw, "tbc")
        t: dict[str, Any] = {}
        cough = _cough(raw, codes)
        if cough:
            t[_Q_BATUK_ANAK] = cough
        v = _bool10(tbc, "penurunan_bb_2bln")
        if v:
            t["Apakah berat badan anak Anda turun tanpa penyebab jelas/ "
              "BB tidak naik dalam 2 bulan sebelumnya/ nafsu makan turun?"] = v
        v = _bool10(tbc, "demam_2mgg")
        if v:
            t["Apakah anak anda mengalami demam hilang timbul tanpa sebab "
              "yang jelas lebih dari 2 minggu?"] = v
        out["Faktor Risiko dan Skrining X-Ray TB (Anak 1-9 tahun)"] = t
        k = _kontak_tb_anak(raw)
        out["Pemeriksaan Tuberkulosis Anak"] = {_Q_KONTAK_TB: k} if k else {}
    if 1 <= years <= 6:
        hb = _lab_num(raw, lab, "hb")
        if hb is not None:
            tal: dict[str, Any] = {"Hasil Pemeriksaan Hemoglobin (Hb) dalam g/dL": hb}
            for key, label in (("mcv", "Hasil Pemeriksaan MCV"), ("mch", "Hasil Pemeriksaan MCH"),
                               ("eritrosit", "Hasil Pemeriksaan Eritrosit / RBC Count")):
                v = _lab_num(raw, lab, key)
                if v is not None:
                    tal[label] = v
            out["Skrining Lanjutan Talasemia - Balita dan Anak Prasekolah"] = tal
        tm: dict[str, Any] = {}
        peng = _skr(raw, "indera_penglihatan")
        deng = _skr(raw, "indera_pendengaran")
        bisik = _code(deng, "hasil_tes_berbisik_modifikasi")
        if bisik in ("0", "1"):
            tm["Hasil Tes Daya Dengar"] = "Sesuai Umur" if bisik == "1" else "Ada kemungkinan penyimpangan"
        visus = _code(peng, "hasil_pemeriksaan_tajam_penglihatan")
        if visus == "2":
            tm["Hasil pemeriksaan Tes Daya Lihat"] = "Daya lihat anak baik (visus >6/12 atau >6/60)"
        elif visus in ("0", "1"):
            tm["Hasil pemeriksaan Tes Daya Lihat"] = "Daya lihat anak kurang (visus <6/12 atau <6/60)"
        # Checkboxes: only a ticked finding is evidence (unticked ≠ "Normal").
        mata = [_code(peng, c) for c in ("bisul_kelopak_mata_hordeolum",
                                         "pendarahan_konjungtivitis", "lensa_keruh")]
        if "1" in mata:
            tm[("Apakah ditemukan selaput mata merah atau kornea keruh atau kelopak mata ada "
                "benjolan atau susah berkedip atau posisi bola mata juling atau pupil putih?")] = \
                "Curiga kelainan mata"
        luar = (_clean_text(deng.get("hasil_pemeriksaan_telinga_luar")) or "").lower()
        if luar == "normal":
            tm["Apakah ditemukan infeksi telinga?"] = "Tidak ada infeksi telinga"
        elif luar in ("cairan", "nanah"):
            tm["Apakah ditemukan infeksi telinga?"] = "Ada infeksi telinga"
        if tm:
            out["Skrining Telinga dan Mata - Balita dan Anak Prasekolah"] = tm
    for shell in _ALWAYS_SHELLS:
        out[shell] = {}
    sif = _reaktif(_lab_raw(raw, lab, "sifilis"))
    if _has_icd(codes, _SYPH_ICDX_PREFIXES):
        sif = "Reaktif"
    if sif:
        out["Penapisan dan Pemeriksaan Sifilis Anak"] = {"Hasil Pemeriksaan Rapid Test Sifilis": sif}
    return out


# ─── public entry point ───────────────────────────────────────────────────


def simpus_to_asik(raw: dict) -> ASIK_Result:
    """Convert one SIMPUS ckgpull visit item to the ASIK form-shaped dict."""
    out: ASIK_Result = {}
    identitas = _map_identitas(raw)
    if identitas:
        out["identitas_pasien"] = identitas

    gender = _gender((raw.get("pasien") or {}).get("jenis_kelamin"))
    years = _years(raw)
    if gender is None or years is None:
        return out

    lab = _lab(raw)
    vit = _vitals(raw)
    codes = _icd_codes(raw)

    if years < 18:
        out.update(_pediatric_forms(raw, lab, vit, codes, years))
        return out

    ht_clinical = _code(_skr(raw, "hipertensi"), "riwayat_darah_tinggi") == "1" or _has_icd(
        codes, _HT_ICDX_PREFIXES)
    dm_clinical = _code(_skr(raw, "dm"), "riwayat_dm") == "1" or _has_icd(codes, _DM_ICDX_PREFIXES)

    out[_FORM_TD] = _map_tekanan_darah(raw, vit)
    out[_FORM_GULA] = _map_gula_dewasa(raw, lab)
    out["Gizi (BB - TB - Lingkar Perut) " + ("Perempuan" if gender == "Perempuan" else "Laki-laki")] = {
        "Berat Badan (Kg)": _nonzero(vit["bb"]),
        "Pengukuran Tinggi Badan (cm)": _nonzero(vit["tb"]),
        "Pengukuran Lingkar Perut": _nonzero(vit["lp"]),
    }
    if years >= 40:
        out[_FORM_PPOK] = _map_ppok(raw)

    demo_form, demo = _map_demografi(raw, gender, years)
    out[demo_form] = demo

    telmat = ("Skrining Telinga dan Mata (=>40 tahun)" if years >= 40
              else "Skrining Telinga dan Mata (18-39 tahun)")
    out[telmat] = _map_telinga_mata(raw, include_pupil=years >= 40)

    cough = _cough(raw, codes)
    if cough:
        out["Faktor Risiko TB - Dewasa & Lansia"] = {_Q_BATUK: cough}
        out["Faktor Risiko dan Skrining X-Ray TB (Dewasa & Lansia)"] = {_Q_BATUK: cough}
    # Adult form: same "Ya" as epus_to_asik (its option list is not in the mapping).
    kontak = "Ya" if _code(_skr(raw, "tbc"), "kontak_erat_tbc") == "1" else None
    out["Pemeriksaan Tuberkulosis (Dewasa & Lansia)"] = {_Q_KONTAK_TB: kontak} if kontak else {}

    hiv = "Reaktif" if _has_icd(codes, _HIV_ICDX_PREFIXES) else _reaktif(_lab_raw(raw, lab, "hiv"))
    out["Pemeriksaan HIV"] = {"Hasil Pemeriksaan Rapid Test HIV": hiv} if hiv else {}
    sif = "Reaktif" if _has_icd(codes, _SYPH_ICDX_PREFIXES) else _reaktif(_lab_raw(raw, lab, "sifilis"))
    out["Pemeriksaan Sifilis"] = {"Hasil Pemeriksaan Rapid Test Sifilis": sif} if sif else {}
    hep: dict[str, Any] = {}
    # Live ASIK options carry the test name: "HBsAg Reaktif"/"HBsAg Non Reaktif",
    # "Anti HCV Reaktif"/"Anti HCV Non Reaktif" (epus_to_asik writes a bare
    # "Reaktif", which is not an option).
    hepb = "Reaktif" if _has_icd(codes, _HEP_B_ICDX_PREFIXES) else _reaktif(_lab_raw(raw, lab, "hbsag"))
    if hepb:
        hep["Hasil Rapid Test Hepatitis B"] = f"HBsAg {hepb}"
    hepc = "Reaktif" if _has_icd(codes, _HEP_C_ICDX_PREFIXES) else _reaktif(
        _lab_raw(raw, lab, "anti_hcv"))
    if hepc:
        hep["Hasil Rapid Test Hepatitis C"] = f"Anti HCV {hepc}"
    out["Pemeriksaan Hepatitis"] = hep

    out["Perilaku Merokok"] = {}
    out[_FORM_CO] = {}
    # skrining_hipertensi.olahraga_rutin (>=3x/minggu) carries no intensity, so
    # it cannot answer the sedang/berat questions.
    out["Tingkat Aktivitas Fisik (sedang dan berat)"] = {}

    for shell in (*_ALWAYS_SHELLS, "Hati"):
        out[shell] = {}
    out["Kesehatan Jiwa"] = _map_kesehatan_jiwa(raw)

    out["Skrining Karies dan Gigi Hilang"] = {}
    out["Skrining Penyakit Periodontal"] = {}

    if years >= 40:
        lipid: dict[str, Any] = {}
        for key, label in (("kolesterol", "Kolesterol Total"), ("hdl", "HDL"), ("ldl", "LDL"),
                           ("trigliserida", "Trigliserida")):
            v = _lab_num(raw, lab, key)
            if v is not None:
                lipid[label] = v
        out[_FORM_LIPID] = lipid
        out["Skrining Fungsi Ginjal " + ("Perempuan" if gender == "Perempuan" else "Laki-Laki")
            + " (hanya untuk =>40 tahun dengan risiko HT DM)"] = {
            "Hasil Pemeriksaan Kreatinin": _lab_num(raw, lab, "kreatinin"),
            "Hasil Pemeriksaan Ureum": _lab_num(raw, lab, "ureum"),
            "Nilai Hasil pemeriksaan (e-LFG (CKD-EPI))": _egfr_ckd_epi_2021(
                _creatinine_mg_dl(raw), years, gender),
            "Usia": years,
        }
        out[_FORM_KERUSAKAN_GINJAL] = {}
        fib: dict[str, Any] = {}
        sgot = _lab_num(raw, lab, "sgot")
        if sgot is not None:
            fib["Nilai SGOT"] = sgot
        trombo = _lab_num(raw, lab, "trombosit")
        if trombo is not None:
            fib["Pemeriksaan Trombosit"] = trombo
        out["Pemeriksaan Fibrosis/Sirosis Hati"] = fib

    ekg = _ekg(raw)
    if years >= 45:
        out["Skrining Kanker Paru (Usia =>45 thn)"] = _map_kanker_paru(raw, codes)
        out["Penapisan Risiko Kanker Paru"] = _map_penapisan_kanker_paru(raw, codes)
        out["Faktor Risiko Kanker Usus"] = {}
        out["Pemeriksaan Lanjutan Kanker Usus"] = {}
        out[_FORM_JANTUNG] = {"Hasil Pemeriksaan EKG": ekg} if ekg else {}
    elif ht_clinical or dm_clinical:
        out[_FORM_JANTUNG] = {"Hasil Pemeriksaan EKG": ekg} if ekg else {}

    if years >= 60:
        for shell in _LANSIA_SHELLS:
            out[shell] = {}
        for fn, fields in _map_skilas(raw).items():
            out[fn] = fields

    if gender == "Perempuan":
        if years >= 30:
            out["Hasil Pemeriksaan HPV-DNA"] = {}
            out["Kanker Leher Rahim"] = {}
        # ASIK serves this form to women 18–59 only (asik_form_mapping demos).
        if years < 60:
            catin: dict[str, Any] = {}
            hb = _lab_num(raw, lab, "hb")
            if hb is not None:
                catin["Kadar Hemoglobin"] = hb
            out["Pemeriksaan Calon Pengantin Perempuan"] = catin
        out[_FORM_TETANUS] = {}

    return out


# ─── breadcrumbs (form → field → SIMPUS source path) ──────────────────────

_P = "pemeriksaan"
_LAB = "laborat_detail[nama_parameter={}] (fallback laborat.{})"

SIMPUS_BREADCRUMBS: dict[str, dict[str, str | None]] = {
    "identitas_pasien": {
        "NIK": "pasien.nik",
        "Nama": "pasien.nama_lengkap",
        "Tanggal Lahir": "pasien.tanggal_lahir",
        "Tempat Lahir": "pasien.tempat_lahir",
        "Jenis Kelamin": "pasien.jenis_kelamin",
        "Alamat Domisili": "pasien.alamat + dusun + rt/rw",
    },
    "Kesehatan Jiwa": {label: f"skrining.jiwa_phq_gad_ii.q{i}"
                       for i, (_n, label) in enumerate(_JIWA_Q, start=1)},
    _SKILAS_DEPRESI: {
        "Apakah dalam 2 minggu terakhir Anda merasa sedih, tertekan, atau putus asa?":
            "skrining.lansia.gejala_depresi_sedih",
        "Apakah dalam 2 minggu terakhir Anda sedikit minat atau kesenangan dalam melakukan sesuatu?":
            "skrining.lansia.gejala_depresi_kurang_minat",
    },
    _SKILAS_MALNUTRISI: {
        "Apakah berat badan Anda berkurang >3 kg dalam 3 bulan terakhir atau pakaian menjadi lebih longgar?":
            "skrining.lansia.penurunan_bb",
        "Apakah Anda hilang nafsu makan Atau mengalami kesulitan makan (misal batuk atau tersedak saat makan, menggunakan selang makan/sonde)?":
            "skrining.lansia.penurunan_nafsu_makan",
        "Apakah ukuran lingkar lengan atas (LiLA) <21 cm?": "skrining.lansia.lila_kecil",
    },
    "SKILAS Mobilisasi - Lansia": {_Q_MOBILISASI: "skrining.lansia.penurunan_mobilisasi (inverted)"},
    _SKILAS_KOGNITIF: {
        _KOG_Q1: "skrining.lansia.penurunan_kognitif_ingatan (inverted)",
        _KOG_Q2: "skrining.lansia.penurunan_kognitif_orientasi_waktu_tempat",
        _KOG_Q3: "skrining.lansia.penurunan_kognitif_ingatan (inverted)",
    },
    "Skrining Pertumbuhan - Balita dan Anak Prasekolah 1-5 Tahun": {
        "Berat Badan Balita": f"{_P}.berat",
        "Pengukuran Tinggi Badan (cm)": f"{_P}.tinggi",
    },
    "Skrining Pertumbuhan - Balita dan Anak Prasekolah 5-6 Tahun": {
        "Pengukuran Tinggi Badan (cm)": f"{_P}.tinggi",
    },
    "Gizi Anak Sekolah": {"Berat Badan": f"{_P}.berat", "Tinggi Badan": f"{_P}.tinggi"},
    "Tekanan Darah Anak dan Remaja": {
        "Tekanan Darah Sistol": f"{_P}.systole", "Tekanan Darah Diastol": f"{_P}.diastole",
    },
    "Pemeriksaan Gula Darah Anak": {
        _Q_DM_ANAK: "skrining.dm.riwayat_dm",
        "Gula Darah Sewaktu (GDS)": _LAB.format("Gula Darah Sewaktu", "gula_darah_sewaktu"),
    },
    "Pemeriksaan Gula Darah Remaja": {
        _Q_DM_ANAK: "skrining.dm.riwayat_dm",
        "Gula Darah Sewaktu (GDS)": _LAB.format("Gula Darah Sewaktu", "gula_darah_sewaktu"),
    },
    "Faktor Risiko dan Skrining X-Ray TB (Anak 1-9 tahun)": {
        _Q_BATUK_ANAK: "skrining.tbc.batuk_2mgg_dahak_darah / diagnosa A15-A19",
        "Apakah berat badan anak Anda turun tanpa penyebab jelas/ BB tidak naik dalam 2 bulan sebelumnya/ nafsu makan turun?":
            "skrining.tbc.penurunan_bb_2bln",
        "Apakah anak anda mengalami demam hilang timbul tanpa sebab yang jelas lebih dari 2 minggu?":
            "skrining.tbc.demam_2mgg",
    },
    "Pemeriksaan Tuberkulosis Anak": {_Q_KONTAK_TB: "skrining.tbc.kontak_erat_tbc / satu_ruangan_tbc"},
    "Berat Lahir": {
        "Berat Lahir": "posyandu[].anak[].bb_lahir",
        "Berat Badan Saat Ini (usia >24 jam)": f"{_P}.berat",
    },
    "Skrining Lanjutan Talasemia - Balita dan Anak Prasekolah": {
        "Hasil Pemeriksaan Hemoglobin (Hb) dalam g/dL": _LAB.format("Hemoglobin", "hemoglobin"),
        "Hasil Pemeriksaan MCV": _LAB.format("MCV", "mcv"),
        "Hasil Pemeriksaan MCH": _LAB.format("MCH", "mch"),
        "Hasil Pemeriksaan Eritrosit / RBC Count": _LAB.format("Eritrosit", "eritrosit"),
    },
    "Skrining Telinga dan Mata - Balita dan Anak Prasekolah": {
        "Hasil Tes Daya Dengar": "skrining.indera_pendengaran.hasil_tes_berbisik_modifikasi",
        "Hasil pemeriksaan Tes Daya Lihat": "skrining.indera_penglihatan.hasil_pemeriksaan_tajam_penglihatan",
        "Apakah ditemukan selaput mata merah atau kornea keruh atau kelopak mata ada benjolan atau susah berkedip atau posisi bola mata juling atau pupil putih?":
            "skrining.indera_penglihatan.bisul_kelopak_mata_hordeolum / pendarahan_konjungtivitis / lensa_keruh",
        "Apakah ditemukan infeksi telinga?": "skrining.indera_pendengaran.hasil_pemeriksaan_telinga_luar",
    },
    "Penapisan dan Pemeriksaan Sifilis Anak": {
        "Hasil Pemeriksaan Rapid Test Sifilis": _LAB.format("Sipilis", "sipilis") + " / diagnosa A50-A53",
    },
    _FORM_TD: {
        _Q_HT: "skrining.hipertensi.riwayat_darah_tinggi",
        "Tekanan Darah Sistolik": f"{_P}.systole",
        "Tekanan darah diastolik": f"{_P}.diastole",
        "Tekanan Darah Sistolik Ke-2": None,
        "Tekanan darah diastolik ke-2": None,
        _Q_HT_BULAN: None,
    },
    _FORM_GULA: {
        _Q_DM: "skrining.dm.riwayat_dm",
        "Gula Darah Sewaktu (GDS) (mg/dl)": _LAB.format("Gula Darah Sewaktu", "gula_darah_sewaktu"),
        "Gula Darah Sewaktu Kedua (GDS 2). Lakukan jika hasil GDS 1 Prediabetes (≥140-199mg/dl) atau Hiperglikemia (≥200mg/dl) dan BELUM PERNAH didiagnosis Diabetes": None,
        "Gula Darah Puasa (GDP) (mg/dl)": _LAB.format("Gula Darah Puasa", "gula_darah_puasa"),
        "Gula Darah 2 Jam PP (mg/dl)": _LAB.format("Gula Darah 2 JPP", "gula_darah_2_jpp"),
        _Q_DM_BULAN: None,
    },
    **{f"Gizi (BB - TB - Lingkar Perut) {g}": {
        "Berat Badan (Kg)": f"{_P}.berat",
        "Pengukuran Tinggi Badan (cm)": f"{_P}.tinggi",
        "Pengukuran Lingkar Perut": f"{_P}.lingkar_perut",
    } for g in ("Laki-laki", "Perempuan")},
    _FORM_PPOK: {
        **{label: f"skrining.puma.{_PUMA_COL[k]}" for k, label, _m in _PUMA_PPOK},
        "Jika Perokok Aktif, berapa bungkus per tahun?": "skrining.puma.merokok (1/2/3)",
    },
    **{f: {"Status Perkawinan": "pasien.status",
           "Apakah Anda penyandang disabilitas?": "catatan_medis.penyandang_cacat (1-6 only)"}
       for f in ("Demografi Dewasa Laki-Laki", "Demografi Lansia")},
    "Demografi Dewasa Perempuan": {
        "Status Perkawinan": "pasien.status",
        "Apakah Anda sedang hamil?": "pemeriksaan.is_hamil = 1 → diagnosa Z33–Z36/O09/O10–O48 → posyandu[].ibu_hamil[].usia_kehamilan (masih < 42 mgg) → else Tidak",
        "Apakah Anda penyandang disabilitas?": "catatan_medis.penyandang_cacat (1-6 only)",
    },
    **{f: {
        _Q_PENGLIHATAN: "skrining.indera_penglihatan.hasil_pemeriksaan_tajam_penglihatan",
        _Q_PENDENGARAN: "skrining.indera_pendengaran.hasil_tes_berbisik_modifikasi",
        _Q_INFEKSI: "skrining.indera_pendengaran.hasil_pemeriksaan_telinga_luar (Normal only)",
        **({_Q_PUPIL: "skrining.indera_penglihatan.lensa_keruh (1 only)"} if "40" in f and "=>" in f else {}),
    } for f in ("Skrining Telinga dan Mata (=>40 tahun)", "Skrining Telinga dan Mata (18-39 tahun)")},
    "Faktor Risiko TB - Dewasa & Lansia": {_Q_BATUK: "skrining.tbc.batuk_2mgg_dahak_darah / diagnosa A15-A19"},
    "Faktor Risiko dan Skrining X-Ray TB (Dewasa & Lansia)": {
        _Q_BATUK: "skrining.tbc.batuk_2mgg_dahak_darah / diagnosa A15-A19"},
    "Pemeriksaan Tuberkulosis (Dewasa & Lansia)": {
        _Q_KONTAK_TB: "skrining.tbc.kontak_erat_tbc (1 → Ya)"},
    _FORM_JANTUNG: {"Hasil Pemeriksaan EKG": "skrining.jantung.hasil_ekg"},
    "Pemeriksaan HIV": {"Hasil Pemeriksaan Rapid Test HIV": _LAB.format("HIV", "hiv") + " / diagnosa B20-B24"},
    "Pemeriksaan Sifilis": {
        "Hasil Pemeriksaan Rapid Test Sifilis": _LAB.format("Sipilis", "sipilis") + " / diagnosa A50-A53"},
    "Pemeriksaan Hepatitis": {
        "Hasil Rapid Test Hepatitis B": _LAB.format("HBsAg", "hbsag") + " / diagnosa B16,B18.0,B18.1",
        "Hasil Rapid Test Hepatitis C": "laborat_detail[nama_parameter=Anti HCV] / diagnosa B17.1 / B18.2",
    },
    _FORM_LIPID: {
        "Kolesterol Total": _LAB.format("Kolesterol Total", "kolesterol"),
        "HDL": "laborat_detail[nama_parameter=Kolesterol HDL | HDL]",
        "LDL": "laborat_detail[nama_parameter=Kolesterol LDL | LDL]",
        "Trigliserida": _LAB.format("Trigliserida", "trigliserid"),
    },
    **{f"Skrining Fungsi Ginjal {g} (hanya untuk =>40 tahun dengan risiko HT DM)": {
        "Hasil Pemeriksaan Kreatinin": _LAB.format("Kreatinin", "kreatinin"),
        "Hasil Pemeriksaan Ureum": _LAB.format("Ureum (BUN)", "ureum"),
        "Nilai Hasil pemeriksaan (e-LFG (CKD-EPI))":
            "COMPUTED: CKD-EPI 2021 from laborat_detail Kreatinin (mg/dL) + umur + jenis kelamin",
        "Usia": "pasien.tanggal_lahir @ tanggal kunjungan (fallback kunjungan.umur)",
    } for g in ("Laki-Laki", "Perempuan")},
    "Pemeriksaan Fibrosis/Sirosis Hati": {
        "Nilai SGOT": _LAB.format("SGOT (AST)", "sgot"),
        "Pemeriksaan Trombosit": _LAB.format("Trombosit", "trombosit"),
    },
    "Pemeriksaan Calon Pengantin Perempuan": {"Kadar Hemoglobin": _LAB.format("Hemoglobin", "hemoglobin")},
    "Skrining Kanker Paru (Usia =>45 thn)": {
        _Q_KP_PARU: "skrining.tbc.riwayat_pengobatan_tbc / diagnosa A15-A19, J40-J47",
    },
    "Penapisan Risiko Kanker Paru": {
        _Q_PKP_GEJALA: "diagnosa A15-A19 → Ya; skrining.tbc batuk_2mgg/sesak_napas/nyeri_dada/benjolan all 0 → Tidak",
        _Q_PKP_TBC_PPOK: "skrining.tbc.riwayat_pengobatan_tbc / diagnosa A15-A19, J40-J47",
    },
}
