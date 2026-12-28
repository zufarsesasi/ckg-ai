"""Why a "Hanya SIMPUS" (epus_only) patient is not — or not yet — registered in ASIK.

Computed ON READ (no column, no migration) for the patient list / detail, from
the SAME gates the CREATE step applies (`app/tasks/create_patient.py::create_batch`):
that batch imports the SQL expressions and the own-NIK / age gate from here, so
the screen can't claim "akan didaftarkan" for a patient the batch would skip.

`create_block` returns (code, alasan) — first match wins, in this order:
patient-level gates (what only fixing the data or a manual ASIK entry can
change), then the puskesmas' schedule / account prerequisites, then the cron
lookback window. `menunggu_jadwal` = nothing blocks it: the next scheduled run
registers it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, exists, func, literal, select
from sqlalchemy.orm import aliased

from app.models.cron_config import CronSyncMode
from app.models.patient import MatchStatus, Patient
from app.models.sync_job import SyncJob
from app.services import sync_failure_reason as sfr
from app.services.simpus_to_asik import _STATUS_KAWIN, _clean_text, _map_identitas

# ─────────────────────────── codes ───────────────────────────────────────────

TERDAFTAR_MENUNGGU_BACA = "terdaftar_menunggu_baca"
BELUM_TANDAI_CKG = "belum_tandai_ckg"
TAHUN_LALU = "tahun_lalu"
TANGGAL_LAHIR_KOSONG = "tanggal_lahir_kosong"
PERLU_WALI_BALITA = "perlu_wali_balita"
PERLU_WALI_NIK = "perlu_wali_nik"
ADA_DI_ASIK_TANGGAL_LAIN = "ada_di_asik_tanggal_lain"
SUDAH_MENERIMA_LAYANAN = "sudah_menerima_layanan"
DITOLAK_DUKCAPIL = "ditolak_dukcapil"
DATA_SIMPUS_KURANG = "data_simpus_kurang"
JADWAL_MATI = "jadwal_mati"
ISI_ASIK_MATI = "isi_asik_mati"
DAFTAR_BARU_MATI = "daftar_baru_mati"
KREDENSIAL_KOSONG = "kredensial_kosong"
LOGIN_DIJEDA = "login_dijeda"
ALAMAT_KOSONG = "alamat_kosong"
DI_LUAR_JANGKAUAN = "di_luar_jangkauan"
MENUNGGU_JADWAL = "menunggu_jadwal"
# A create attempt failed. List: only when the visit has also left the lookback
# window (so it is not retried); the detail page then names the failure from
# the latest SyncJob — also inside the window.
GAGAL_DAFTAR = "gagal_daftar"

WALI_CODES = frozenset({TANGGAL_LAHIR_KOSONG, PERLU_WALI_BALITA, PERLU_WALI_NIK})

_NYALAKAN = " Nyalakan di Jadwal Otomatis."

_ALASAN: dict[str, str] = {
    BELUM_TANDAI_CKG: "Kunjungan belum ditandai Cek Kesehatan Gratis. Centang di SIMPUS.",
    TAHUN_LALU: (
        "Kunjungan tahun lalu tidak bisa didaftarkan otomatis (kalender ASIK sudah"
        " tertutup). Daftarkan manual di ASIK bila perlu."
    ),
    TANGGAL_LAHIR_KOSONG: "Tanggal lahir pasien kosong. Lengkapi di SIMPUS.",
    PERLU_WALI_BALITA: (
        "Pasien di bawah 6 tahun perlu didaftarkan dengan data wali. Daftarkan manual di ASIK."
    ),
    PERLU_WALI_NIK: (
        "NIK yang tercatat bukan milik pasien (kemungkinan NIK orang tua). Perbaiki NIK"
        " di SIMPUS, atau daftarkan manual di ASIK dengan data wali."
    ),
    # Shared with the sync list's failure reasons (same objects — test-pinned).
    SUDAH_MENERIMA_LAYANAN: sfr.ALREADY_SERVED_REASON,
    DITOLAK_DUKCAPIL: sfr.DUKCAPIL_REASON,
    KREDENSIAL_KOSONG: sfr.CRED_NOT_SET_REASON,
    LOGIN_DIJEDA: sfr.LOGIN_PAUSED_REASON,
    ALAMAT_KOSONG: sfr.NO_ALAMAT_REASON,
    JADWAL_MATI: "Jadwal otomatis mati." + _NYALAKAN,
    ISI_ASIK_MATI: "Pengisian ASIK otomatis mati." + _NYALAKAN,
    DAFTAR_BARU_MATI: "Pilihan Daftarkan pasien baru mati." + _NYALAKAN,
    MENUNGGU_JADWAL: "Akan didaftarkan pada jadwal berikutnya.",
}


def _tgl(d: date | datetime) -> str:
    if isinstance(d, datetime):
        d = d.astimezone(_JKT).date() if d.tzinfo else d.date()
    return d.strftime("%d/%m/%Y")


def alasan_terdaftar(synced_at: datetime) -> str:
    return (
        f"Sudah didaftarkan ke ASIK pada {_tgl(synced_at)}. Status berubah menjadi Cocok"
        " setelah CKG Bot membaca ASIK lagi pada jadwal berikutnya."
    )


def alasan_tanggal_lain(asik_date: date) -> str:
    return (
        f"Pasien sudah tercatat CKG di ASIK pada {_tgl(asik_date)}. Kunjungan SIMPUS ini"
        " tanggalnya berbeda, jadi tidak dicocokkan dan tidak dikirim. Samakan tanggal"
        " kunjungan di SIMPUS, atau isi manual di ASIK."
    )


def alasan_sudah_dilayani(detail: dict | None) -> str:
    """ALREADY_SERVED_REASON plus where / when ASIK says it happened (the
    register-pre precheck's `asik_create_block_detail`), when known."""
    detail = detail if isinstance(detail, dict) else {}
    parts = []
    if detail.get("layanan"):
        parts.append(str(detail["layanan"]))
    if detail.get("tempat"):
        parts.append(f"di {detail['tempat']}")
    try:
        parts.append(f"pada {_tgl(date.fromisoformat(str(detail.get('tanggal'))[:10]))}")
    except ValueError:
        pass
    if not parts:
        return sfr.ALREADY_SERVED_REASON
    return (
        f"{sfr.ALREADY_SERVED_REASON[:-1]}: {' '.join(parts)}. CKG hanya sekali setahun,"
        " jadi tidak didaftarkan lagi."
    )


def alasan_data_kurang(detail: dict | None) -> str:
    kurang = (detail or {}).get("kurang") if isinstance(detail, dict) else None
    fields = ", ".join(str(k) for k in kurang) if isinstance(kurang, list) and kurang else ""
    what = f"{fields} pasien" if fields else "Data pasien"
    return (
        f"{what[0].upper()}{what[1:]} di SIMPUS kosong, padahal wajib saat pendaftaran ASIK."
        " Lengkapi di SIMPUS; pasien didaftarkan pada jadwal berikutnya."
    )


def alasan_luar_jangkauan(days: int) -> str:
    return (
        f"Kunjungan lebih lama dari {days} hari terakhir, jadi tidak diproses jadwal harian."
        " Minta admin CKG Bot menjalankan ulang (backfill)."
    )


def alasan_gagal_lama(days: int) -> str:
    return (
        f"Pendaftaran otomatis sebelumnya tidak berhasil, dan kunjungan sudah lebih lama"
        f" dari {days} hari terakhir sehingga tidak dicoba lagi otomatis. Buka detail"
        " pasien untuk alasannya."
    )


# ─────────────────────────── own-NIK / age gate ──────────────────────────────


def derive_from_nik(nik: str) -> tuple[date, str]:
    """Derive (birth_date, gender) from an Indonesian NIK.

    Digits 7-12 (1-indexed) encode DDMMYY. A day > 40 means female — subtract 40
    to recover the real day. The 2-digit year is disambiguated to a full year by
    plausibility: prefer the most-recent century that yields an age in [0, 120]
    as of today (so `85` → 1985, `05` → 2005). Registration's Dukcapil gate
    validates DOB against the NIK's own DDMMYY, so this — NOT `patient.birth_date`
    — is what must be filled (FINDINGS §3).

    Raises ValueError for a NIK too short to carry a date or one whose DDMMYY is
    not a plausible real birth date.
    """
    digits = "".join(ch for ch in (nik or "") if ch.isdigit())
    if len(digits) < 12:
        raise ValueError(f"NIK too short to derive DOB/gender: {nik!r}")
    dd = int(digits[6:8])
    mm = int(digits[8:10])
    yy = int(digits[10:12])
    female = dd > 40
    day = dd - 40 if female else dd
    gender = "Perempuan" if female else "Laki-laki"
    today = date.today()
    # Most-recent century first — the first valid one is the most recent past.
    for century in (2000, 1900):
        try:
            candidate = date(century + yy, mm, day)
        except ValueError:
            continue
        age = today.year - candidate.year - (
            (today.month, today.day) < (candidate.month, candidate.day)
        )
        if 0 <= age <= 120:
            return candidate, gender
    raise ValueError(f"NIK encodes an implausible birth date: {nik!r}")


def is_own_nik(nik: str, birth_date: date | None) -> bool:
    """True when the NIK's embedded DDMMYY == birth_date — i.e. the NIK belongs to
    THIS patient (their own KIA/KTP NIK), not a guardian's. Every Indonesian NIK
    (KIA included) encodes the holder's own DOB, so a minor recorded under a
    parent's NIK, or a bayi carrying the parent's NIK, fails this check."""
    if birth_date is None:
        return False
    try:
        nik_dob, _gender = derive_from_nik(nik)
    except ValueError:
        return False
    return nik_dob == birth_date


def needs_wali(nik: str, birth_date: date | None, exam_date: date) -> bool:
    """The detail's "Perlu data wali" (a missing birth date is not a wali case)."""
    return wali_block(nik, birth_date, exam_date) in (PERLU_WALI_BALITA, PERLU_WALI_NIK)


def wali_block(nik: str, birth_date: date | None, exam_date: date) -> str | None:
    """Code when this patient can't be auto-created via their OWN NIK (needs the
    not-yet-built wali flow), else None. Both gates verified against live ASIK
    on 2026-08-31 (Puskesmas Poso dry-run probes):

    - Under 6 at the exam date → ASIK makes the wali section mandatory, even with
      the child's own NIK.
    - A minor (<18) whose NIK's DOB ≠ their birth date is recorded under someone
      else's NIK (a guardian's); "Daftarkan dengan NIK" would lock onto that
      person's Dukcapil identity — the fatal mis-assign.

    Adults are never own-NIK-gated (a mismatch is a birth_date glitch;
    registration derives DOB from the NIK anyway)."""
    if birth_date is None:
        return TANGGAL_LAHIR_KOSONG
    age = exam_date.year - birth_date.year - (
        (exam_date.month, exam_date.day) < (birth_date.month, birth_date.day)
    )
    if age < 6:
        return PERLU_WALI_BALITA
    if age < 18 and not is_own_nik(nik, birth_date):
        return PERLU_WALI_NIK
    return None


# ─────────────────────────── SIMPUS data gate ─────────────────────────────────

# Block value in patients.asik_create_block. Set and cleared by the SIMPUS pull
# (app/tasks/simpus.py::_mark_simpus_data_gaps) from the visit itself — the
# list reads it before any CREATE run, and a fixed visit is released by the
# next pull. Not a register outcome: no ASIK call is made for it.
SIMPUS_DATA_KURANG_BLOCK = "simpus_data_kurang"


def simpus_data_kurang(visit: dict[str, Any] | None) -> list[str]:
    """Fields ASIK's registration (step 2) requires that this SIMPUS visit
    lacks, as petugas labels. Never default-filled (decided 2026-12-28): with
    no address "Daftarkan" stays disabled (69 DEMAK I patients retried nightly,
    2026-12-23..27); an empty status used to be sent as "Belum Menikah"."""
    visit = visit or {}
    pasien = visit.get("pasien") or {}
    kurang = []
    if not _map_identitas(visit).get("Alamat Domisili"):
        kurang.append("alamat")
    if not _STATUS_KAWIN.get((_clean_text(pasien.get("status")) or "").lower()):
        kurang.append("status perkawinan")
    return kurang


# ─────────────────────────── shared SQL ──────────────────────────────────────


def _same_year_asik_conds():
    # CKG is one screening per person per year: a same-NIK row of this
    # puskesmas carrying ASIK data in the same year means ASIK already has the
    # person (register would only answer already_served), even when the matcher
    # never paired it with THIS visit. The soft-delete auto-filter does not
    # reach correlated subqueries — deleted_at is filtered explicitly.
    asik_row = aliased(Patient)
    return asik_row, (
        asik_row.puskesmas_id == Patient.puskesmas_id,
        asik_row.nik == Patient.nik,
        asik_row.id != Patient.id,
        asik_row.scraped_asik_data.isnot(None),
        func.extract("year", asik_row.filter_date) == func.extract("year", Patient.filter_date),
        asik_row.deleted_at.is_(None),
    )


def has_same_year_asik() -> ColumnElement[bool]:
    """EXISTS form (create_batch's WHERE)."""
    _row, conds = _same_year_asik_conds()
    return exists().where(*conds)


def same_year_asik_date() -> ColumnElement[date | None]:
    """The ASIK date of that same-year row (the list's reason text), NULL if none."""
    row, conds = _same_year_asik_conds()
    return (
        select(func.min(row.filter_date)).where(*conds).correlate(Patient).scalar_subquery()
    )


def _exists(conds, probe: bool) -> ColumnElement[bool]:
    if not probe:
        return exists().where(*conds)
    # Per-row index probe (ix_sync_jobs_patient_id) for a page of rows: the LIMIT
    # keeps Postgres from turning EXISTS into a hashed subplan that reads the
    # whole sync_jobs table on every list request.
    return select(literal(True)).where(*conds).limit(1).scalar_subquery().isnot(None)


def any_sync_job_exists(probe: bool = False) -> ColumnElement[bool]:
    """Any create / sync attempt ever (an out-of-window visit with a failed attempt
    needs that failure fixed, not a backfill)."""
    return _exists((SyncJob.patient_id == Patient.id, SyncJob.deleted_at.is_(None)), probe)


# Register outcomes that retrying with the same SIMPUS data cannot change.
# create_one_patient stores the outcome in patients.asik_create_block; the
# CREATE step skips the row while it is set, and a SIMPUS pull that sees the
# visit's content changed clears it (app/tasks/simpus.py) — one more try.
CREATE_BLOCK_OUTCOMES: dict[str, str] = {
    "already_served": SUDAH_MENERIMA_LAYANAN,
    "dukcapil_invalid": DITOLAK_DUKCAPIL,
}
# Every asik_create_block value → its list code (the register outcomes above,
# plus the SIMPUS data gate the pull sets).
_BLOCK_CODES: dict[str, str] = {
    **CREATE_BLOCK_OUTCOMES,
    SIMPUS_DATA_KURANG_BLOCK: DATA_SIMPUS_KURANG,
}


# ─────────────────────────── classifier ──────────────────────────────────────

_JKT = ZoneInfo("Asia/Jakarta")


def today_wib() -> date:
    """The cron's calendar (dispatch_due resolves dates in Asia/Jakarta)."""
    return datetime.now(_JKT).date()


@dataclass(frozen=True)
class Schedule:
    """The puskesmas side of the CREATE gates. Defaults = no cron config."""

    ada: bool = False  # a live cron config exists
    enabled: bool = False
    sync_mode: CronSyncMode | None = None
    create_new: bool = False
    lookback_days: int = 3
    target_offset_days: int = 0
    has_cred: bool = False
    paused: bool = False
    has_alamat: bool = False


def create_block(row, today: date, sched: Schedule) -> tuple[str, str] | None:
    """(code, alasan) for an epus_only patient; None for any other status, or
    for a row with no SIMPUS visit (legacy ePuskesmas-only data: the CREATE step
    has nothing to register from and skips it).

    ``row`` needs: match_status, asik_synced_at, has_simpus_data, epus_tandai_ckg,
    filter_date, nik, birth_date, same_year_asik_date, asik_create_block,
    asik_create_block_detail, has_sync_job."""
    if row.match_status != MatchStatus.EPUS_ONLY:
        return None
    if row.asik_synced_at is not None:
        return TERDAFTAR_MENUNGGU_BACA, alasan_terdaftar(row.asik_synced_at)
    if not row.has_simpus_data:
        return None
    code = _patient_gate(row, today)
    if code is None:
        code = _schedule_gate(sched)
    if code is None and row.filter_date < window_start(today, sched):
        lookback = max(1, sched.lookback_days or 1)
        if row.has_sync_job:
            return GAGAL_DAFTAR, alasan_gagal_lama(lookback)
        return DI_LUAR_JANGKAUAN, alasan_luar_jangkauan(lookback)
    if code is None:
        code = MENUNGGU_JADWAL
    if code == ADA_DI_ASIK_TANGGAL_LAIN:
        return code, alasan_tanggal_lain(row.same_year_asik_date)
    if code == SUDAH_MENERIMA_LAYANAN:
        return code, alasan_sudah_dilayani(row.asik_create_block_detail)
    if code == DATA_SIMPUS_KURANG:
        return code, alasan_data_kurang(row.asik_create_block_detail)
    return code, _ALASAN[code]


def _patient_gate(row, today: date) -> str | None:
    if row.epus_tandai_ckg is not True:
        return BELUM_TANDAI_CKG
    if row.filter_date.year < today.year:
        return TAHUN_LALU
    wali = wali_block(row.nik, row.birth_date, row.filter_date)
    if wali is not None:
        return wali
    if row.same_year_asik_date is not None:
        return ADA_DI_ASIK_TANGGAL_LAIN
    return _BLOCK_CODES.get(row.asik_create_block or "")


def _schedule_gate(s: Schedule) -> str | None:
    if not (s.ada and s.enabled):
        return JADWAL_MATI
    if s.sync_mode is None or s.sync_mode is CronSyncMode.OFF:
        return ISI_ASIK_MATI
    if not s.create_new:
        return DAFTAR_BARU_MATI
    if not s.has_cred:
        return KREDENSIAL_KOSONG
    if s.paused:
        return LOGIN_DIJEDA
    if not s.has_alamat:
        return ALAMAT_KOSONG
    return None


def window_start(today: date, s: Schedule) -> date:
    """First date of the scheduled run's lookback window — mirrors
    app/tasks/cron.py::dispatch_due ([target - (lookback-1) .. target])."""
    target = today + timedelta(days=s.target_offset_days or 0)
    return target - timedelta(days=max(1, s.lookback_days or 1) - 1)
