"""Plain-language reason a sync job did not (fully) fill ASIK — for puskesmas staff.

`SyncJob.error_message` is technical (exit codes, log tails, decrypt errors). The
sync list shows staff this short Indonesian sentence instead: what happened and,
when they can act on it, what to do. One mapping, computed server-side, so every
screen says the same thing. Unknown messages fall back to a generic "gangguan
teknis" line — never the raw text.
"""

from __future__ import annotations

import re

from app.models.sync_job import SyncStatus
from app.services import asik_login_breaker as breaker

_TECHNICAL = "Gangguan teknis saat mengisi ASIK. Admin CKG Bot dapat melihat detailnya."

# (substring in error_message, reason). First match wins; checked in order.
_RULES: tuple[tuple[str, str], ...] = (
    ("Login ASIK dijeda", "Login ASIK dijeda karena gagal berulang. Perbarui Kredensial ASIK."),
    (breaker.LOGIN_EXHAUSTED_MARKER, "Login ASIK gagal. Periksa Kredensial ASIK."),
    ("Login failed after", "Login ASIK gagal. Periksa Kredensial ASIK."),
    ("asik credentials not set", "Kredensial ASIK belum diisi."),
    ("[SKIP:not_found]", "Pasien belum terdaftar di ASIK."),
    ("not found on ASIK", "Pasien belum terdaftar di ASIK."),
    ("[SKIP:year_mismatch]", "Skrining pasien di ASIK berbeda tahun dengan kunjungan SIMPUS."),
    ("no merged_data", "Data kunjungan belum selesai diproses."),
    ("exceeded", "Pengisian ASIK terlalu lama dan dihentikan. Akan dicoba lagi."),
    # Register (CREATE) outcomes — app/tasks/create_patient.py _REGISTER_FAIL_REASON.
    ("already_served:", "Pasien sudah tercatat menerima layanan di ASIK."),
    ("dukcapil_invalid:", "NIK, nama, atau tanggal lahir tidak cocok dengan Dukcapil. Periksa identitas pasien di SIMPUS."),
    ("wali flow not yet supported", "Pasien perlu didaftarkan dengan data wali. Daftarkan manual di ASIK."),
    ("no ASIK default alamat configured",
     "Alamat default pasien baru belum diisi. Isi di menu Jadwal Otomatis."),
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
