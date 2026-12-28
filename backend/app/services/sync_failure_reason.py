"""Plain-language reason a sync job did not (fully) fill ASIK — for puskesmas staff.

`SyncJob.error_message` is technical (exit codes, log tails, decrypt errors). The
sync list shows staff this short Indonesian sentence instead: what happened and,
when they can act on it, what to do. One mapping, computed server-side, so every
screen says the same thing. Unknown messages fall back to a generic "gangguan
teknis" line — never the raw text.
"""

from __future__ import annotations

import re

from app.models.cron_run import CronStep
from app.models.sync_job import SyncStatus
from app.services import asik_login_breaker as breaker
from app.tasks.simpus import NOT_CONFIGURED_MSG as SIMPUS_NOT_CONFIGURED_MSG
from app.tasks.simpus import NOT_LINKED_MSG as SIMPUS_NOT_LINKED_MSG

_TECHNICAL = "Gangguan teknis saat mengisi ASIK. Admin CKG Bot dapat melihat detailnya."

# Markers in error_message, shared with the code that writes them.
CRED_NOT_SET_MARKER = "asik credentials not set"
ALREADY_SERVED_MARKER = "already_served:"

# Sentences also used for the "Hanya SIMPUS" reasons (app/services/create_skip_reason.py)
# and the petugas' last-run outcome (cron_failure_reason) — one wording everywhere.
LOGIN_PAUSED_REASON = "Login ASIK dijeda karena gagal berulang. Perbarui Kredensial ASIK."
LOGIN_FAILED_REASON = "Login ASIK gagal. Periksa Kredensial ASIK."
CRED_NOT_SET_REASON = "Kredensial ASIK belum diisi."
ALREADY_SERVED_REASON = "Pasien sudah tercatat menerima layanan di ASIK."
DUKCAPIL_REASON = (
    "NIK, nama, atau tanggal lahir tidak cocok dengan Dukcapil. Periksa identitas pasien di SIMPUS."
)
WALI_REASON = "Pasien perlu didaftarkan dengan data wali. Daftarkan manual di ASIK."
NO_ALAMAT_REASON = "Alamat default pasien baru belum diisi. Isi di menu Jadwal Otomatis."
# create_skip_reason.SIMPUS_DATA_KURANG_MARKER: a field ASIK's registration
# requires is empty in SIMPUS (decided 2026-12-28).
SIMPUS_DATA_KURANG_MARKER = "simpus_data_kurang:"
SIMPUS_DATA_KURANG_REASON = (
    "Data pasien di SIMPUS belum lengkap untuk pendaftaran ASIK. Lengkapi di SIMPUS."
)
# scrapers/asik_sync/register.py SESSION_ENDED_MSG (test-pinned). ASIK allows one
# session per account: a login elsewhere ends CKG Bot's.
SESSION_ENDED_MARKER = "ASIK session ended"
SESSION_ENDED_REASON = (
    "Sesi ASIK terputus karena akun ASIK puskesmas dipakai login di perangkat lain."
    " Akan dicoba lagi pada jadwal berikutnya."
)

# (substring in error_message, reason). First match wins; checked in order.
# Account problems: they stop a whole run, so the cron outcome reuses them.
_ACCOUNT_RULES: tuple[tuple[str, str], ...] = (
    ("Login ASIK dijeda", LOGIN_PAUSED_REASON),
    (breaker.LOGIN_EXHAUSTED_MARKER, LOGIN_FAILED_REASON),
    ("Login failed after", LOGIN_FAILED_REASON),
    (CRED_NOT_SET_MARKER, CRED_NOT_SET_REASON),
)
_RULES: tuple[tuple[str, str], ...] = _ACCOUNT_RULES + (
    ("[SKIP:not_found]", "Pasien belum terdaftar di ASIK."),
    ("not found on ASIK", "Pasien belum terdaftar di ASIK."),
    ("[SKIP:year_mismatch]", "Skrining pasien di ASIK berbeda tahun dengan kunjungan SIMPUS."),
    ("no merged_data", "Data kunjungan belum selesai diproses."),
    ("exceeded", "Pengisian ASIK terlalu lama dan dihentikan. Akan dicoba lagi."),
    # Register (CREATE) outcomes — app/tasks/create_patient.py _REGISTER_FAIL_REASON.
    (ALREADY_SERVED_MARKER, ALREADY_SERVED_REASON),
    ("dukcapil_invalid:", DUKCAPIL_REASON),
    ("wali flow not yet supported", WALI_REASON),
    ("no ASIK default alamat configured", NO_ALAMAT_REASON),
    (SIMPUS_DATA_KURANG_MARKER, SIMPUS_DATA_KURANG_REASON),
    (SESSION_ENDED_MARKER, SESSION_ENDED_REASON),
)


# Written into SyncJob.notes by app/tasks/sync.py: "<marker> <n> form: <layanan>, …"
# — forms held back (incomplete_data) because a required field is an
# out-of-bounds SIMPUS value that may not be default-filled (hold_fields).
HELD_MARKER = "[HELD:out_of_range]"
_HELD_RE = re.compile(re.escape(HELD_MARKER) + r" (\d+)")
# Per-form note line written by the sync task: "  <kind>: <layanan> → <status> (…)".
_INCOMPLETE_RE = re.compile(r"→ incomplete_data\b")


def _held_reasons(notes: str | None) -> list[str]:
    """Sentences for a successful job that left forms unsent for missing data."""
    if not notes:
        return []
    m = _HELD_RE.search(notes)
    held = int(m.group(1)) if m else 0
    other = max(len(_INCOMPLETE_RE.findall(notes)) - held, 0)
    out: list[str] = []
    if held:
        out.append(f"{held} form ditahan: nilai SIMPUS di luar batas wajar. Perbaiki di SIMPUS.")
    if other:
        out.append(f"{other} form belum dikirim: data wajib belum lengkap di SIMPUS.")
    return out


def failure_reason(
    status: SyncStatus,
    error_message: str | None,
    forms_failed: int | None,
    notes: str | None = None,
) -> str | None:
    if status == SyncStatus.CANCELLED:
        return "Dibatalkan oleh admin."
    if status == SyncStatus.FAILED:
        msg = error_message or ""
        for needle, reason in _RULES:
            if needle in msg:
                return reason
        return _TECHNICAL
    if status == SyncStatus.SUCCESS:
        parts = [f"{forms_failed} form gagal diisi."] if forms_failed else []
        parts += _held_reasons(notes)
        return " ".join(parts) or None
    return None


# ─────────────── scheduled run outcome (petugas: /me/puskesmas/jadwal) ───────────

SIMPUS_NOT_READY_REASON = (
    "CKG Bot belum terhubung ke SIMPUS untuk puskesmas ini. Hubungi admin CKG Bot."
)
CRON_CANCELLED_REASON = "Dihentikan (jadwal dimatikan atau dihentikan admin)."
_CRON_STEP_FALLBACK: dict[CronStep, str] = {
    CronStep.SIMPUS: (
        "Data kunjungan SIMPUS gagal diambil. Dicoba lagi pada jadwal berikutnya;"
        " bila berulang, hubungi admin CKG Bot."
    ),
    CronStep.ASIK: (
        "Data ASIK gagal dibaca (gangguan ASIK atau jaringan). Dicoba lagi pada jadwal"
        " berikutnya."
    ),
    CronStep.MERGE: "Penggabungan data gagal. Admin CKG Bot dapat melihat detailnya.",
    CronStep.SYNC: "Pengisian ASIK terhenti. Dicoba lagi pada jadwal berikutnya.",
    CronStep.CREATE: "Pendaftaran ASIK terhenti. Dicoba lagi pada jadwal berikutnya.",
}
# No failed run to blame (e.g. the broker was unreachable), or a legacy step.
_CRON_TECHNICAL = (
    "Proses otomatis terhenti karena gangguan teknis. Dicoba lagi pada jadwal berikutnya;"
    " bila berulang, hubungi admin CKG Bot."
)


def cron_failure_reason(failed_step: CronStep | None, error_message: str | None) -> str:
    """Plain sentence for a FAILED scheduled run. Account problems and a missing
    SIMPUS link get their own (actionable) sentence; anything else the step's
    fallback. Never the raw error_message."""
    msg = error_message or ""
    for needle, reason in _ACCOUNT_RULES:
        if needle in msg:
            return reason
    if SIMPUS_NOT_CONFIGURED_MSG in msg or SIMPUS_NOT_LINKED_MSG in msg:
        return SIMPUS_NOT_READY_REASON
    return _CRON_STEP_FALLBACK.get(failed_step, _CRON_TECHNICAL)
