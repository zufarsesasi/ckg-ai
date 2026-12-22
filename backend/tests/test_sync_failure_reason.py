"""Staff-facing sync failure reasons: every known failure maps to a plain sentence,
and anything unknown falls back to a generic line — never the raw technical text."""

import pytest

from app.models.cron_run import CronStep
from app.models.sync_job import SyncStatus
from app.services import asik_login_breaker as breaker
from app.services import sync_failure_reason as sfr
from app.services.sync_failure_reason import cron_failure_reason, failure_reason
from app.tasks.simpus import NOT_CONFIGURED_MSG, NOT_LINKED_MSG

F = SyncStatus.FAILED


@pytest.mark.parametrize(
    ("msg", "expected_start"),
    [
        (breaker.paused_message(None), "Login ASIK dijeda"),
        (f"exit=1\n...\n{breaker.LOGIN_EXHAUSTED_MARKER}\n...", "Login ASIK gagal"),
        ("RuntimeError: Login failed after 20 CAPTCHA attempts.", "Login ASIK gagal"),
        ("asik credentials not set", "Kredensial ASIK belum diisi"),
        ("[SKIP:not_found] NIK 123 tidak ada", "Pasien belum terdaftar di ASIK"),
        ("NIK 3321 not found on ASIK", "Pasien belum terdaftar di ASIK"),
        ("[SKIP:year_mismatch] 2025 vs 2026", "Skrining pasien di ASIK berbeda tahun"),
        ("patient has no merged_data (sync requires ...)", "Data kunjungan belum selesai"),
        ("sync subprocess exceeded 900s wall clock — killed", "Pengisian ASIK terlalu lama"),
        ("already_served: patient already registered in ASIK (sudah menerima layanan)",
         "Pasien sudah tercatat menerima layanan"),
        ("dukcapil_invalid: Dukcapil validation failed (NIK / name / DOB mismatch)",
         "NIK, nama, atau tanggal lahir tidak cocok"),
        ("puskesmas has no ASIK default alamat configured — cannot register",
         "Alamat default pasien baru belum diisi"),
        ("cannot create via own NIK — under 6 at exam date (age 3) — ASIK requires wali data"
         " (wali flow not yet supported)", "Pasien perlu didaftarkan dengan data wali"),
        (("error: register exited 1: ASIK session ended (account logged in elsewhere?) —"
          " redirected to login on the registration page"), "Sesi ASIK terputus"),
    ],
)
def test_known_failures_map_to_plain_reason(msg, expected_start):
    assert failure_reason(F, msg, None).startswith(expected_start)


def test_unknown_failure_never_leaks_raw_text():
    raw = "Traceback /app/secret/path.py line 3 KeyError: 'x'"
    reason = failure_reason(F, raw, None)
    assert reason.startswith("Gangguan teknis")
    assert "/app" not in reason and "KeyError" not in reason
    assert failure_reason(F, None, None).startswith("Gangguan teknis")


def test_non_failures():
    assert failure_reason(SyncStatus.SUCCESS, None, 0) is None
    assert failure_reason(SyncStatus.SUCCESS, None, None) is None
    assert failure_reason(SyncStatus.SUCCESS, None, 2) == "2 form gagal diisi."
    assert failure_reason(SyncStatus.RUNNING, "anything", None) is None
    assert failure_reason(SyncStatus.PENDING, None, None) is None
    assert failure_reason(SyncStatus.CANCELLED, None, None) == "Dibatalkan oleh admin."


# --- list endpoint: staff never receive the raw technical message ---------------
import uuid  # noqa: E402
from datetime import UTC, datetime  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from app.api.deps import Principal  # noqa: E402
from app.api.pagination import PageParams  # noqa: E402
from app.api.routes import sync as sync_routes  # noqa: E402
from app.models.scrape_job import TriggererType  # noqa: E402


def _fake_job(puskesmas_id):
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=uuid.uuid4(), puskesmas_id=puskesmas_id, patient_id=uuid.uuid4(),
        status=SyncStatus.FAILED, triggered_by_id=uuid.uuid4(),
        triggered_by_type=TriggererType.CRON, celery_task_id=None,
        forms_total=3, forms_succeeded=0, forms_failed=0, forms_skipped=0,
        duration_seconds=1.0, cpu_avg_pct=None, cpu_peak_pct=None,
        mem_avg_mb=None, mem_peak_mb=None, resource_samples=None, notes=None,
        started_at=now, finished_at=now,
        error_message="exit=1\n/app/scrapers/asik/x.py\nASIK_LOGIN_EXHAUSTED",
        created_at=now, updated_at=now,
        puskesmas=SimpleNamespace(name="P"), patient=SimpleNamespace(nama="N", nik="1"),
    )


@pytest.mark.parametrize(("typ", "hidden"), [("user", True), ("admin", False)])
def test_list_hides_raw_error_from_staff_only(monkeypatch, typ, hidden):
    pid = uuid.uuid4()
    job = _fake_job(pid)
    monkeypatch.setattr(sync_routes, "paginate", lambda db, stmt, params: ([job], 1, 1))
    page = sync_routes.list_jobs(
        params=PageParams(page=1, size=20), puskesmas_id=None, patient_id=None,
        job_status=None, db=None,
        principal=Principal(typ=typ, id=uuid.uuid4(), puskesmas_id=pid if typ == "user" else None),
    )
    item = page.items[0]
    assert item.failure_reason == "Login ASIK gagal. Periksa Kredensial ASIK."
    assert (item.error_message is None) is hidden


# --- successful job with forms held back (incomplete_data) ----------------------
S = SyncStatus.SUCCESS
_FORM_LINES = (
    "Patient found in tab: x\n"
    "  pemeriksaan: Gizi → incomplete_data (filled=2, skipped=1)\n"
    "  pemeriksaan: Tekanan Darah → submitted (filled=3, skipped=0)\n"
)


def test_success_with_held_form_says_why_and_what_to_do():
    from app.services.sync_failure_reason import HELD_MARKER

    notes = f"Patient found in tab: x\n{HELD_MARKER} 1 form: Gizi\n" + _FORM_LINES
    assert failure_reason(S, None, 0, notes) == (
        "1 form ditahan: nilai SIMPUS di luar batas wajar. Perbaiki di SIMPUS."
    )
    assert failure_reason(S, None, 1, notes) == (
        "1 form gagal diisi. "
        "1 form ditahan: nilai SIMPUS di luar batas wajar. Perbaiki di SIMPUS."
    )


def test_success_with_incomplete_form_without_marker_is_generic():
    # Rows written before the marker existed, or a required field with no
    # safe default that is NOT a held value: no SIMPUS-bounds claim.
    assert failure_reason(S, None, 0, _FORM_LINES) == (
        "1 form belum dikirim: data wajib belum lengkap di SIMPUS."
    )
    assert failure_reason(S, None, 0, "Patient found in tab: x\n  a: b → submitted (…)") is None


def test_held_forms_matches_held_label_in_runner_error():
    from app.tasks.sync import _held_forms

    forms = [
        {"layanan": "Gizi", "status": "incomplete_data",
         "error": "required fields with no safe default: Berat Badan (Kg)"},
        {"layanan": "Lab", "status": "incomplete_data",
         "error": "required fields with no safe default: Kolesterol Total"},
        {"layanan": "TD", "status": "submitted"},
    ]
    assert _held_forms(forms, ["Berat Badan (Kg)"]) == ["Gizi"]
    assert _held_forms(forms, None) == []


def test_sync_task_writes_the_held_marker_into_notes():
    # Dropping this would silently turn every held reason back into "—" (§12.3).
    import inspect

    from app.tasks import sync

    src = inspect.getsource(sync._execute_sync)
    assert "_held_forms(forms, hold_fields)" in src
    assert "HELD_MARKER" in src
    assert "notes=notes," in src


def test_list_passes_notes_to_the_reason(monkeypatch):
    from app.services.sync_failure_reason import HELD_MARKER

    pid = uuid.uuid4()
    job = _fake_job(pid)
    job.status, job.error_message, job.forms_failed = SyncStatus.SUCCESS, None, 0
    job.notes = f"{HELD_MARKER} 1 form: Gizi\n" + _FORM_LINES
    monkeypatch.setattr(sync_routes, "paginate", lambda db, stmt, params: ([job], 1, 1))
    page = sync_routes.list_jobs(
        params=PageParams(page=1, size=20), puskesmas_id=None, patient_id=None,
        job_status=None, db=None,
        principal=Principal(typ="user", id=uuid.uuid4(), puskesmas_id=pid),
    )
    assert page.items[0].failure_reason.startswith("1 form ditahan")


def test_default_alamat_rule_matches_the_create_task_message():
    # The rule is a substring of the task's message; rewording either side
    # silently falls back to "Gangguan teknis" (§12.3).
    import inspect

    from app.tasks import create_patient

    assert "no ASIK default alamat configured" in inspect.getsource(create_patient)


# --- scheduled-run outcome for petugas (GET /me/puskesmas/jadwal) ----------------


@pytest.mark.parametrize(
    ("step", "msg", "expected"),
    [
        (CronStep.ASIK, breaker.paused_message("x"), sfr.LOGIN_PAUSED_REASON),
        (CronStep.SYNC, f"exit=1\n{breaker.LOGIN_EXHAUSTED_MARKER}", sfr.LOGIN_FAILED_REASON),
        (CronStep.ASIK, "Login failed after 20 CAPTCHA attempts.", sfr.LOGIN_FAILED_REASON),
        (CronStep.CREATE, f"{sfr.CRED_NOT_SET_MARKER} for this puskesmas",
         sfr.CRED_NOT_SET_REASON),
        (CronStep.SIMPUS, NOT_CONFIGURED_MSG, sfr.SIMPUS_NOT_READY_REASON),
        (CronStep.SIMPUS, f"{NOT_LINKED_MSG}: 1234", sfr.SIMPUS_NOT_READY_REASON),
        (CronStep.SIMPUS, "max retries exhausted", sfr._CRON_STEP_FALLBACK[CronStep.SIMPUS]),
        (CronStep.ASIK, "max retries exhausted", sfr._CRON_STEP_FALLBACK[CronStep.ASIK]),
        (CronStep.MERGE, "merge step failed", sfr._CRON_STEP_FALLBACK[CronStep.MERGE]),
        (CronStep.SYNC, "boom", sfr._CRON_STEP_FALLBACK[CronStep.SYNC]),
        (CronStep.CREATE, "boom", sfr._CRON_STEP_FALLBACK[CronStep.CREATE]),
        (CronStep.EPUS, "boom", sfr._CRON_TECHNICAL),  # legacy step
        (None, "broker unreachable: x", sfr._CRON_TECHNICAL),
        (None, None, sfr._CRON_TECHNICAL),
    ],
)
def test_cron_failure_reason(step, msg, expected):
    # `is`: one sentence object, shared with the sync list's mapping.
    assert cron_failure_reason(step, msg) is expected


def test_cron_failure_reason_never_leaks_raw_text():
    raw = "Traceback /app/secret/path.py line 3 KeyError: 'x'"
    for step in (*CronStep, None):
        reason = cron_failure_reason(step, raw)
        assert "/app" not in reason and "KeyError" not in reason


def test_account_rules_are_the_sync_rules():
    # The cron outcome's account sentences are the sync list's, not copies.
    assert sfr._RULES[: len(sfr._ACCOUNT_RULES)] == sfr._ACCOUNT_RULES
    assert failure_reason(F, sfr.CRED_NOT_SET_MARKER, None) is sfr.CRED_NOT_SET_REASON


def test_session_ended_marker_is_the_text_register_writes():
    # The register scraper's message must keep carrying the marker, or the
    # petugas sees the generic "Gangguan teknis" line again.
    import re
    from pathlib import Path

    src = (Path(__file__).resolve().parents[2] / "scrapers/asik_sync/register.py").read_text()
    msg = re.search(r'^SESSION_ENDED_MSG = "([^"]+)"', src, re.MULTILINE).group(1)
    assert msg.startswith(sfr.SESSION_ENDED_MARKER)


def test_streamed_register_failure_keeps_the_register_error(monkeypatch, tmp_path):
    # The cron CREATE path streams register.py; a failed run used to store only
    # "register exited 1", so no failure could ever be told apart.
    import io
    import json
    import subprocess

    from app.tasks import create_patient as cp

    class _Proc:
        def __init__(self, cmd, **_k):
            out = cmd[cmd.index("--output") + 1]
            with open(out, "w") as f:
                json.dump({"outcome": "error",
                           "error": "ASIK session ended (account logged in elsewhere?) — x"}, f)
            self.stdout = io.StringIO("")
            self.returncode = 1

        def poll(self):
            return 1

    class _Redis:
        def get(self, _k):
            return None

        def __getattr__(self, _n):
            return lambda *_a, **_k: None

    monkeypatch.setattr(subprocess, "Popen", _Proc)
    out = cp._run_register(cfg={"headless": True}, session_dir=tmp_path, timeout=30,
                           redis_client=_Redis(), log_key="l", stream_chan="c",
                           cancel_key_str="k")
    assert out["outcome"] == "error"
    assert failure_reason(F, f"error: {out['error']}", None) == sfr.SESSION_ENDED_REASON
