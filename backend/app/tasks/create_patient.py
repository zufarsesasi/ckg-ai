"""Backend orchestration for the ASIK "create new patient" feature.

For now this ships ONLY the dry-run PROBE path. It measures how many
`epus_only + tandai_ckg` patients are genuinely NOT yet in ASIK (the registration
guard "Individu sudah menerima layanan" is the only reliable detector — see
documents/create-patient-asik/FINDINGS.md §2/§3b), and it captures the step-2
"Isi data pendukung" DOM for the first candidate that reaches it (the Alamat
picker we have never seen). The live-creation write path is wired later.

The heavy lifting runs in a Playwright subprocess (`scrapers/asik_sync/register.py`,
added later); this module builds its config, runs it, and tallies outcomes. It
reuses the ASIK subprocess machinery from `app.tasks.sync` / `app.tasks.scrape`
(session dir, env, captcha solver).
"""

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import redis
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from app.celery_app import celery_app
from app.config import settings
from app.core import worker_drain
from app.core.security import decrypt_json
from app.crud import puskesmas as puskesmas_crud
from app.crud import simpus_visit as simpus_visit_crud
from app.crud import sync_job as sync_job_crud
from app.database import SessionLocal
from app.models.cron_run import CronRun
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.scrape_job import TriggererType
from app.models.sync_job import SyncJob, SyncStatus
from app.services import asik_login_breaker as breaker
from app.services import create_skip_reason as skip
from app.services import sync_failure_reason as sfr
from app.services.create_skip_reason import derive_from_nik as _derive_from_nik
from app.services.plausibility import clear_out_of_range
from app.services.simpus_to_asik import (
    _STATUS_KAWIN,
    _clean_text,
    _code,
    _latest,
    _map_identitas,
    simpus_to_asik,
)
from app.services.sync_failure_reason import CRED_NOT_SET_MARKER
from app.tasks.merge import _age_years
from app.tasks.scrape import (
    LOG_RING_MAX,
    LOG_TTL_SECONDS,
    SCRAPERS_ROOT,
    _asik_session_dir,
    _build_captcha_solver,
    _build_subprocess_env,
    _drain_to_redis,
)
from app.tasks.sync import _cancel_key as _sync_cancel_key
from app.tasks.sync import _execute_sync, _log_key, _stream_chan

log = logging.getLogger(__name__)

# The four outcome buckets a dry-run probe tallies. Anything the scraper emits
# that is not one of {would_create, already_served, dukcapil_invalid} lands in
# `error` (and is logged with its raw outcome), so a probe run always sums to
# `probed` even if the scraper grows a new terminal state.
_DEFAULT_WHATSAPP = "800000000"

# ASIK step-2 "Isi data pendukung" defaults (field structure captured live —
# documents/create-patient-asik/FINDINGS.md §Step2). ePus carries none of these
# except a free-text address, so we default and log to asik_default_fills.
_DEFAULT_DISABILITAS = "Tidak memiliki disabilitas"  # else "Memiliki disablilitas" (ASIK's typo)
_DEFAULT_PEKERJAAN = "Lainnya"


# Technical text of each own-NIK / age gate code: job error_message + logs
# (sync_failure_reason maps "wali flow not yet supported" to the staff sentence).
_WALI_BLOCK_TEXT = {
    skip.TANGGAL_LAHIR_KOSONG: "no birth_date on record — cannot age-gate the create",
    skip.PERLU_WALI_BALITA: "under 6 at exam date — ASIK requires wali data",
    skip.PERLU_WALI_NIK: "minor whose NIK does not match their birth date — likely a guardian's NIK",
}


def _wali_block_reason(nik: str, birth_date: date | None, exam_date: date) -> str | None:
    """Why this patient can't be auto-created via the own-NIK path — i.e. needs the
    (not-yet-built) wali flow — or None if creatable. The gate itself is
    `create_skip_reason.wali_block`, shared with the patient list's reasons."""
    code = skip.wali_block(nik, birth_date, exam_date)
    return _WALI_BLOCK_TEXT[code] if code else None


def _decrypt_visit(blob: bytes | None) -> dict | None:
    """Decrypt a SIMPUS visit blob; None (logged by the caller) when absent/bad."""
    if blob is None:
        return None
    try:
        data = decrypt_json(blob)
    except Exception as exc:
        log.warning("SIMPUS visit decrypt failed: %s", exc)
        return None
    return data if isinstance(data, dict) and data else None


def _title_case_name(nama: str) -> str:
    """"SANTI" → "Santi", per word. ASIK stores names in title case.

    Word-based (not str.title) so punctuation rides along untouched: "SANTI, ANI"
    → "Santi, Ani", "BUDI" → "Budi". Robust to empty / stray tokens.
    """
    return " ".join(w[:1].upper() + w[1:].lower() for w in (nama or "").split())


def _asik_nama(nama: str) -> str:
    """The name to type into ASIK's "Nama Lengkap": the part before a "|".

    SIMPUS staff sometimes append a note after a pipe ("BUDI | SUTRISNO"); ASIK's
    name field rejects "|" and keeps "Selanjutnya" disabled (BONANG I,
    2026-12-22). If nothing stands before the pipe, the pipes are dropped instead.
    """
    head = (nama or "").split("|", 1)[0]
    return _title_case_name(head if head.strip() else (nama or "").replace("|", " "))


def _whatsapp_from_simpus(simpus: dict) -> tuple[str, bool]:
    """Normalize the SIMPUS phone to an ASIK-fillable number.

    ASIK's field carries a +62 prefix and requires the local part to start with
    8. SIMPUS stores it in `pasien.nomor_telepon` (e.g. "081319373789").
    Strip non-digits, drop a single leading 0, and accept it only if it then
    starts with 8 and is 9-14 digits long. Otherwise fall back to a placeholder.

    Returns (whatsapp, used_default) — used_default=True is worth logging to
    asik_default_fills so a fabricated number is never mistaken for real data.
    """
    raw = ((simpus or {}).get("pasien") or {}).get("nomor_telepon")
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if digits.startswith("0"):
        digits = digits[1:]
    if digits.startswith("8") and 9 <= len(digits) <= 14:
        return digits, False
    return _DEFAULT_WHATSAPP, True


def _build_step2(patient: Patient, simpus: dict, puskesmas: Puskesmas) -> dict[str, Any] | None:
    """Assemble the ASIK step-2 "Isi data pendukung" values for a live create.

    Returns None when the puskesmas has NO configured default alamat — the caller
    must then SKIP the patient, because the 4-level Alamat Domisili cascade is
    required and we never guess a domicile.

    Sourcing (FINDINGS.md §Step2): Status Pernikahan + disabilitas read the SIMPUS
    visit the same way `simpus_to_asik` does. An empty status (or address) is
    never defaulted — `skip.simpus_data_kurang` holds the patient first (decided
    2026-12-28); disabilitas defaults to "Tidak memiliki disabilitas";
    Pekerjaan → always "Lainnya" (SIMPUS pekerjaan codes are not mapped); the
    Alamat cascade uses the puskesmas' configured Prov/Kota/Kec/Kel names;
    Detail Alamat = the SIMPUS address line (alamat, dusun, RT/RW).
    Defaulted fields should be logged to `patient.asik_default_fills` by the live
    create task that commits the registration.
    """
    alamat_cfg = puskesmas.asik_default_alamat
    if not alamat_cfg:
        return None
    simpus = simpus or {}
    pasien = simpus.get("pasien") or {}
    status = _STATUS_KAWIN.get((_clean_text(pasien.get("status")) or "").lower())
    # catatan_medis.penyandang_cacat 1..6 = a disability type; 0 is also the unfilled
    # column default, so only 1..6 counts (same rule as simpus_to_asik).
    cacat = _code(_latest(simpus.get("catatan_medis")), "penyandang_cacat")
    disabilitas = (
        "Memiliki disablilitas"
        if cacat in {"1", "2", "3", "4", "5", "6"}
        else _DEFAULT_DISABILITAS
    )
    raw_alamat = _map_identitas(simpus).get("Alamat Domisili")
    detail_alamat = re.sub(r"\s+", " ", str(raw_alamat)).strip() if raw_alamat else ""
    return {
        "status_pernikahan": status,
        "disabilitas": disabilitas,
        "pekerjaan": _DEFAULT_PEKERJAAN,
        "alamat": {
            "provinsi": (alamat_cfg.get("provinsi") or {}).get("name"),
            "kota": (alamat_cfg.get("kota") or {}).get("name"),
            "kecamatan": (alamat_cfg.get("kecamatan") or {}).get("name"),
            "kelurahan": (alamat_cfg.get("kelurahan") or {}).get("name"),
        },
        "detail_alamat": detail_alamat,
    }


def _build_register_config(
    *,
    asik_creds: dict,
    base_url: str,
    patient: Patient,
    simpus: dict,
    exam_date: date,
    dry_run_probe: bool,
    captcha_solver: dict[str, Any],
    headless: bool,
    step2: dict[str, Any] | None = None,
    commit: bool = False,
) -> dict[str, Any]:
    """Build the config.json the `register.py` scraper reads.

    Identity is derived here, not taken from the ORM: name from the SIMPUS
    `pasien.nama_lengkap` (title-cased), DOB + gender from the NIK,
    whatsapp normalized from SIMPUS. `_derive_from_nik` may raise ValueError for a
    malformed NIK — the caller treats that as an un-probable patient. `step2` is
    the assembled step-2 fill (from `_build_step2`) — supplied only on the LIVE
    path; the dry-run probe stops before step 2 and omits it.
    """
    register = _register_identity(patient, simpus, exam_date)
    if step2 is not None:
        register["step2"] = step2
    # commit=True enables register.py's live create path (step 3 "Daftarkan dengan
    # NIK" = THE COMMIT → Konfirmasi Hadir). Only the create task sets this; the
    # dry-run probe never does, so a probe can never write an ASIK record.
    register["commit"] = bool(commit)
    return {
        **_runner_config(asik_creds, base_url, captcha_solver, headless),
        # True = fill step-1, click Selanjutnya, read the guard, and STOP before
        # any commit (Daftarkan dengan NIK). No ASIK record is created.
        "dry_run_probe": dry_run_probe,
        "register": register,
    }


def _register_identity(patient: Patient, simpus: dict, exam_date: date) -> dict[str, Any]:
    """What step 1 of ASIK's registration form gets (and the register-pre
    precheck sends). May raise ValueError for a malformed NIK."""
    birth_date, gender = _derive_from_nik(patient.nik)
    nama_raw = ((simpus or {}).get("pasien") or {}).get("nama_lengkap") or patient.nama
    whatsapp, _used_default = _whatsapp_from_simpus(simpus)
    return {
        "nik": patient.nik,
        "nama": _asik_nama(nama_raw),
        "dob": birth_date.isoformat(),
        "gender": gender,
        "whatsapp": whatsapp,
        "exam_date": exam_date.isoformat(),
    }


def _runner_config(
    asik_creds: dict, base_url: str, captcha_solver: dict[str, Any], headless: bool,
) -> dict[str, Any]:
    return {
        "base_url": base_url,
        "login_path": "/login",
        "headless": headless,
        "timeout": 60000,
        "slow_mo": 0,
        # "persistent" = own the Chromium profile and log in (the probe runs one
        # patient at a time, so there is no shared-session parallelism here).
        "session_mode": "persistent",
        "use_session": True,
        "credentials": {
            "username": asik_creds.get("email", ""),
            "password": asik_creds.get("password", ""),
        },
        # CAPTCHA solver mirrors the scrape/sync pipeline: LLM when configured,
        # manual fallback. A warm saved session skips CAPTCHA on the happy path.
        "captcha_solver": captcha_solver,
    }


# register-pre answers that settle the patient without opening the form
# (register.py `precheck`, decided 2026-12-23). VALID or anything else → the
# normal register flow, so a failed precheck never skips a patient.
_PRECHECK_OUTCOME = {"ALREADY_SCREENED": "already_served", "INVALID_DATA": "dukcapil_invalid"}


def _precheck_batch(
    *, items: list[dict[str, Any]], asik_creds: dict, base_url: str,
    captcha_solver: dict[str, Any], headless: bool, session_dir: Path,
) -> dict[str, Any]:
    """Ask ASIK's register-pre for every candidate in ONE runner (one login,
    ~0.2 s each). Returns register.py's output: `precheck` = {patient id:
    {code, is_valid, served}}, plus `login_exhausted` when the login gave up."""
    cfg = {
        **_runner_config(asik_creds, base_url, captcha_solver, headless),
        "register": {},
        "precheck": items,
    }
    timeout = max(1, int(settings.SYNC_SUBPROCESS_TIMEOUT_SECONDS))
    return _run_register(cfg=cfg, session_dir=session_dir, timeout=timeout)


def _read_register_output(out_path: Path) -> dict[str, Any]:
    """Parse register.py's output.json, mapping every failure to an error dict."""
    try:
        return json.loads(out_path.read_text())
    except FileNotFoundError:
        return {"outcome": "error", "error": "register produced no output file"}
    except (ValueError, OSError) as exc:
        return {"outcome": "error", "error": f"unreadable register output: {exc}"}


def _run_register(
    *,
    cfg: dict[str, Any],
    session_dir: Path,
    timeout: int,
    redis_client: "redis.Redis | None" = None,
    log_key: str | None = None,
    stream_chan: str | None = None,
    cancel_key_str: str | None = None,
) -> dict[str, Any]:
    """Run the `register.py` scraper subprocess for ONE patient and return its
    parsed output.json. Never raises: a launch/exit/timeout/parse failure comes
    back as `{"outcome": "error", "error": <msg>}` so a caller loop keeps going.

    Two modes:
    - PROBE (redis_client None): capture stdout in one shot (logged at debug), no
      cancel polling — a dry-run probe is short and one-shot.
    - STREAMED (redis_client + log_key given): drain stdout LIVE to the SyncJob log
      (RPUSH log_key + PUBLISH stream_chan via `_drain_to_redis`) and poll
      `cancel_key_str` so the register phase shows in the same live log as the fill.
    Both kill a hung Chromium subprocess at the wall-clock timeout. A failed run
    whose ASIK login loop gave up carries `"login_exhausted": True` (breaker).
    """
    streaming = redis_client is not None and log_key is not None
    with tempfile.TemporaryDirectory(prefix="create-asik-") as tmp:
        tmp_path = Path(tmp)
        cfg_path = tmp_path / "config.json"
        out_path = tmp_path / "out.json"
        output_dir = tmp_path / "output"
        screenshot_dir = tmp_path / "screenshots"
        output_dir.mkdir(parents=True, exist_ok=True)
        screenshot_dir.mkdir(parents=True, exist_ok=True)

        cfg_path.write_text(json.dumps(cfg))
        os.chmod(cfg_path, 0o600)

        scraper_dir = SCRAPERS_ROOT / "asik_sync"
        env = _build_subprocess_env(cfg_path, output_dir, session_dir, screenshot_dir)
        cmd = [sys.executable, "-u", "register.py", "--output", str(out_path)]

        # Headed Chromium needs an X display. The Linux worker container has none,
        # so wrap with xvfb-run; on a macOS/Windows dev host (no xvfb-run) skip it.
        exec_cmd = cmd
        if not cfg.get("headless", True) and shutil.which("xvfb-run"):
            exec_cmd = ["xvfb-run", "-a", "--", *cmd]

        proc = subprocess.Popen(
            exec_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1 if streaming else -1,
            cwd=str(scraper_dir),
            env=env,
        )

        if not streaming:
            try:
                stdout, _ = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                proc.communicate()  # reap the pipe so the tempdir can be cleaned up
                return {
                    "outcome": "error",
                    "error": f"register subprocess exceeded {timeout}s wall clock — killed",
                }
            if stdout:
                log.debug("register stdout:\n%s", stdout)
            if proc.returncode != 0:
                tail = "\n".join((stdout or "").splitlines()[-30:])
                return {
                    "outcome": "error",
                    "error": f"exit={proc.returncode}\n{tail}"[:2000],
                    "login_exhausted": breaker.output_has_exhausted(stdout),
                }
            return _read_register_output(out_path)

        # Streamed: a daemon thread pumps stdout → Redis; this loop watches for the
        # subprocess exit, the wall-clock timeout, and the cancel flag (throttled to
        # ~2s so a ~90s register doesn't hammer Redis).
        markers: set[str] = set()
        drain = threading.Thread(
            target=_drain_to_redis,
            args=(proc.stdout, redis_client, log_key, stream_chan, [], markers),
            daemon=True,
        )
        drain.start()
        t0 = time.monotonic()
        last_cancel_check = 0.0
        cancelled = False
        timed_out = False
        while proc.poll() is None:
            time.sleep(0.25)
            now = time.monotonic()
            if now - t0 > timeout:
                timed_out = True
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                break
            if cancel_key_str and now - last_cancel_check >= 2.0:
                last_cancel_check = now
                try:
                    if redis_client.get(cancel_key_str) == "1":
                        cancelled = True
                        proc.terminate()
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                        break
                except Exception:
                    pass
        drain.join(timeout=5)
        if cancelled:
            return {"outcome": "cancelled"}
        if timed_out:
            return {
                "outcome": "error",
                "error": f"register subprocess exceeded {timeout}s wall clock — killed",
            }
        if proc.returncode not in (0, None):
            # register.py writes its result (with the exception text) even when it
            # fails — keep that text, or every failure reads "exited 1".
            written = _read_register_output(out_path).get("error") or ""
            return {
                "outcome": "error",
                "error": f"register exited {proc.returncode}: {written}"[:2000],
                "login_exhausted": breaker.LOGIN_EXHAUSTED_MARKER in markers,
            }
        return _read_register_output(out_path)


def probe_batch(
    db: Session,
    puskesmas_id: uuid.UUID,
    *,
    limit: int,
    dry_run: bool = True,
    headless: bool = True,
    adults_only: bool = False,
) -> dict[str, Any]:
    """Dry-run probe the `epus_only + tandai_ckg` population of one puskesmas.

    For up to `limit` current-year candidates (most-recent visit first — past
    years are greyed on ASIK's registration calendar and cannot be created),
    run register.py in dry-run mode: fill step-1, click Selanjutnya, read the
    guard, commit nothing. Returns a tally of outcomes, the list of `would_create`
    NIKs (genuinely not-yet-in-ASIK), and the FIRST captured step2_dom.
    """
    puskesmas = db.scalar(
        select(Puskesmas)
        .options(load_only(
            Puskesmas.id, Puskesmas.name, Puskesmas.asik_cred,
            Puskesmas.asik_login_paused_at, Puskesmas.asik_login_pause_reason,
        ))
        .where(Puskesmas.id == puskesmas_id)
    )
    if puskesmas is None:
        raise RuntimeError(f"puskesmas {puskesmas_id} not found")
    if puskesmas.asik_login_paused_at is not None:
        raise RuntimeError(breaker.paused_message(puskesmas.asik_login_pause_reason))

    creds = puskesmas_crud.get_cred_decrypted(puskesmas, "asik")
    if creds is None:
        raise RuntimeError("asik credentials not set for this puskesmas")
    base_url = f"https://{settings.ASIK_HOST}"

    captcha_solver = _build_captcha_solver(db)
    session_dir = _asik_session_dir(puskesmas_id)
    timeout = max(1, int(settings.SYNC_SUBPROCESS_TIMEOUT_SECONDS))

    today = date.today()
    exam_date = today
    year_start = date(today.year, 1, 1)
    conds = [
        Patient.puskesmas_id == puskesmas_id,
        Patient.match_status == MatchStatus.EPUS_ONLY,
        Patient.epus_tandai_ckg.is_(True),
        Patient.filter_date >= year_start,
    ]
    if adults_only:
        # 18+ only: excludes balita/children, who need mandatory guardian (wali)
        # data we don't scrape and therefore cannot be registered anyway.
        adult_cutoff = date(today.year - 18, today.month, today.day)
        conds.append(Patient.birth_date.isnot(None))
        conds.append(Patient.birth_date <= adult_cutoff)
    patients = list(db.scalars(
        select(Patient)
        .options(load_only(
            Patient.id, Patient.puskesmas_id, Patient.nik, Patient.nama,
            Patient.birth_date, Patient.filter_date,
        ))
        .where(*conds)
        .order_by(Patient.filter_date.desc())
        .limit(limit)
    ).all())

    blobs = simpus_visit_crud.blobs_for_patients(db, [p.id for p in patients])
    tally = {
        "would_create": 0, "already_served": 0, "dukcapil_invalid": 0, "needs_wali": 0, "error": 0,
    }
    would_create_niks: list[str] = []
    first_step2_dom: Any = None

    log.info(
        "probe start: puskesmas=%s (%s) candidates=%d dry_run=%s",
        puskesmas.name, puskesmas_id, len(patients), dry_run,
    )
    total = len(patients)
    for i, patient in enumerate(patients, start=1):
        nik = patient.nik
        simpus = _decrypt_visit(blobs.get(patient.id))
        if not simpus:
            log.warning("probe %d/%d NIK=%s: no SIMPUS visit", i, total, nik)
            tally["error"] += 1
            continue
        # Same own-NIK / age gate as create_batch: the CREATE step never sends
        # these to ASIK, so the probe must not count them as errors.
        block = _wali_block_reason(nik, patient.birth_date, patient.filter_date)
        if block:
            log.info("probe %d/%d NIK=%s: needs wali flow — skip (%s)", i, total, nik, block)
            tally["needs_wali"] += 1
            continue

        try:
            cfg = _build_register_config(
                asik_creds=creds,
                base_url=base_url,
                patient=patient,
                simpus=simpus,
                exam_date=exam_date,
                dry_run_probe=dry_run,
                captcha_solver=captcha_solver,
                headless=headless,
            )
        except ValueError as exc:
            log.warning("probe %d/%d NIK=%s: not derivable: %s", i, total, nik, exc)
            tally["error"] += 1
            continue

        log.info("probe %d/%d NIK=%s → register (dry_run=%s)", i, total, nik, dry_run)
        out = _run_register(cfg=cfg, session_dir=session_dir, timeout=timeout)
        outcome = out.get("outcome") or "error"
        if out.get("login_exhausted"):
            breaker.record_login_exhausted(db, puskesmas_id)
            tally["error"] += 1
            log.error("probe %d/%d NIK=%s: ASIK login exhausted → stop probe", i, total, nik)
            break

        if outcome == "would_create":
            tally["would_create"] += 1
            would_create_niks.append(nik)
        elif outcome == "already_served":
            tally["already_served"] += 1
        elif outcome == "dukcapil_invalid":
            tally["dukcapil_invalid"] += 1
        else:
            tally["error"] += 1
            log.warning(
                "probe %d/%d NIK=%s: unexpected outcome=%s error=%s",
                i, total, nik, outcome, out.get("error"),
            )

        if first_step2_dom is None and out.get("step2_dom"):
            first_step2_dom = out.get("step2_dom")
        log.info("probe %d/%d NIK=%s → %s", i, total, nik, outcome)

    log.info("probe done: puskesmas=%s tally=%s", puskesmas.name, tally)
    return {
        "puskesmas_id": str(puskesmas_id),
        "puskesmas_name": puskesmas.name,
        "dry_run": dry_run,
        "probed": total,
        "tally": tally,
        "would_create_niks": would_create_niks,
        "step2_dom": first_step2_dom,
    }


def _log_line(
    redis_client: "redis.Redis", log_key: str, chan: str, line: str
) -> None:
    """Append one annotation line to the SyncJob live log (same ring/TTL/publish
    contract as `_drain_to_redis`), so the create phase reads like a normal sync log."""
    try:
        redis_client.rpush(log_key, line)
        redis_client.ltrim(log_key, -LOG_RING_MAX, -1)
        redis_client.expire(log_key, LOG_TTL_SECONDS)
        redis_client.publish(chan, line)
    except Exception:
        pass


# Human-readable reasons for the register outcomes that stop the flow before a fill.
_REGISTER_FAIL_REASON = {
    "already_served": "patient already registered in ASIK (sudah menerima layanan)",
    "dukcapil_invalid": "Dukcapil validation failed (NIK / name / DOB mismatch)",
    "step2_filled": "stopped after step 2 (commit disabled)",
    "login_exhausted": "ASIK login failed after every CAPTCHA attempt",
}


def create_one_patient(
    db: Session,
    *,
    job: "SyncJob",
    patient: Patient,
    simpus: dict,
    puskesmas: Puskesmas,
    base_url: str,
    creds: dict,
    captcha_solver: dict[str, Any],
    headless: bool,
    redis_client: "redis.Redis",
    cancel_key_str: str,
    celery_task_id: str = "",
    precheck: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """The ONE create+fill flow for a single SIMPUS-only patient, tracked on an EXISTING
    SyncJob (created by the caller — the manual route or the cron batch). Streams both
    the register subprocess AND the fill subprocess to that job's live log, so it shows
    in the sync-jobs history/log UI exactly like a normal sync.

    Steps: mark job running → register into ASIK (register.py COMMIT, exam date =
    patient.filter_date) → on `created`, fill the exam via the existing `_execute_sync`
    (builds merged live from the SIMPUS visit via `simpus_to_asik`, stamps `asik_synced_at`, logs
    `asik_default_fills`, finalizes the job). Any non-`created` register outcome finalizes
    the job FAILED with a clear reason and publishes the SSE terminal event itself (so a
    watcher's stream closes). Returns (register_outcome, job_terminal_status).

    NOTE: deliberately bypasses `run_sync`'s `ALLOW_EPUS_ONLY_SYNC` gate — filling an
    epus_only patient is the whole point here, and `_execute_sync` takes the pre-built
    `merged` blob directly.
    """
    log_key = _log_key(str(job.id))
    chan = _stream_chan(str(job.id))
    sync_job_crud.mark_running(db, job, celery_task_id, datetime.now(UTC), 0)

    # Own-NIK / age gate (defense in depth — the batch pre-filters, but the manual
    # single-create route reaches here directly). A patient needing the wali flow
    # must never be registered via "Daftarkan dengan NIK".
    block = _wali_block_reason(patient.nik, patient.birth_date, patient.filter_date)
    if block:
        msg = f"cannot create via own NIK — {block} (wali flow not yet supported)"
        _log_line(redis_client, log_key, chan, f"[create] {msg}")
        sync_job_crud.mark_failed(db, job, msg, datetime.now(UTC))
        try:
            redis_client.publish(chan, "__failed__")
        except Exception:
            pass
        return "needs_wali", "failed"

    # Fields ASIK's registration requires and SIMPUS lacks (the pull already
    # holds such rows; the manual route reaches here directly). Not defaulted.
    kurang = skip.simpus_data_kurang(simpus)
    if kurang:
        msg = f"{sfr.SIMPUS_DATA_KURANG_MARKER} {', '.join(kurang)} kosong di SIMPUS"
        _log_line(redis_client, log_key, chan, f"[create] {msg}")
        sync_job_crud.mark_failed(db, job, msg, datetime.now(UTC))
        try:
            redis_client.publish(chan, "__failed__")
        except Exception:
            pass
        return "simpus_data_kurang", "failed"

    step2 = _build_step2(patient, simpus, puskesmas)
    if step2 is None:
        msg = "puskesmas has no ASIK default alamat configured — cannot register"
        _log_line(redis_client, log_key, chan, f"[create] {msg}")
        sync_job_crud.mark_failed(db, job, msg, datetime.now(UTC))
        try:
            redis_client.publish(chan, "__failed__")
        except Exception:
            pass
        return "skipped_no_alamat", "failed"

    try:
        cfg = _build_register_config(
            asik_creds=creds,
            base_url=base_url,
            patient=patient,
            simpus=simpus,
            exam_date=patient.filter_date,  # SIMPUS visit date = ASIK Tanggal Pemeriksaan
            dry_run_probe=False,
            captcha_solver=captcha_solver,
            headless=headless,
            step2=step2,
            commit=True,
        )
    except ValueError as exc:
        msg = f"cannot derive DOB/gender from NIK — not registerable: {exc}"
        _log_line(redis_client, log_key, chan, f"[create] {msg}")
        sync_job_crud.mark_failed(db, job, msg, datetime.now(UTC))
        try:
            redis_client.publish(chan, "__failed__")
        except Exception:
            pass
        return "error", "failed"

    session_dir = _asik_session_dir(puskesmas.id)
    timeout = max(1, int(settings.SYNC_SUBPROCESS_TIMEOUT_SECONDS))
    t_register = time.monotonic()
    pre_outcome = _PRECHECK_OUTCOME.get((precheck or {}).get("code"))
    if pre_outcome is not None:
        # ASIK already answered register-pre for this identity: the form would
        # end on the same answer, so don't open it.
        _log_line(
            redis_client, log_key, chan,
            f"[create] cek ASIK sebelum daftar (register-pre): {precheck['code']}",
        )
        out: dict[str, Any] = {"outcome": pre_outcome}
    else:
        _log_line(
            redis_client, log_key, chan,
            f"[create] registering NIK {patient.nik} into ASIK "
            f"(exam date {patient.filter_date.isoformat()})",
        )
        out = _run_register(
            cfg=cfg,
            session_dir=session_dir,
            timeout=timeout,
            redis_client=redis_client,
            log_key=log_key,
            stream_chan=chan,
            cancel_key_str=cancel_key_str,
        )
    outcome = out.get("outcome") or "error"
    register_s = time.monotonic() - t_register
    if out.get("login_exhausted"):
        # Breaker: count it; the caller (a batch) stops on this outcome.
        outcome = "login_exhausted"
        try:
            breaker.record_login_exhausted(db, puskesmas.id)
        except Exception as exc:
            db.rollback()
            log.warning("failed to record ASIK login failure: %s", exc)

    if outcome == "cancelled":
        _log_line(redis_client, log_key, chan, "[create] cancelled during registration")
        sync_job_crud.mark_cancelled(db, job)
        try:
            redis_client.publish(chan, "__cancelled__")
        except Exception:
            pass
        return "cancelled", "cancelled"

    if outcome != "created":
        reason = _REGISTER_FAIL_REASON.get(outcome) or out.get("error") or f"outcome {outcome}"
        _log_line(
            redis_client, log_key, chan,
            f"[create] not created — {outcome}: {reason} (daftar {register_s:.1f}s)",
        )
        if outcome in skip.CREATE_BLOCK_OUTCOMES:
            # Same SIMPUS data → same answer: not retried until the visit changes.
            served = (precheck or {}).get("served") if outcome == "already_served" else None
            db.execute(
                update(Patient)
                .where(Patient.id == patient.id, Patient.deleted_at.is_(None))
                .values(
                    asik_create_block=outcome,
                    asik_create_block_detail=served or None,
                    updated_at=func.now(),
                )
            )
        sync_job_crud.mark_failed(db, job, f"{outcome}: {reason}"[:2000], datetime.now(UTC))
        try:
            redis_client.publish(chan, "__failed__")
        except Exception:
            pass
        return outcome, "failed"

    # Registered + attended → fill the exam via the existing sync machinery. It streams
    # to the SAME job log and finalizes the job (success/failed + SSE terminal event).
    _log_line(
        redis_client, log_key, chan,
        f"[create] registered (ticket={out.get('ticket')} hadir={out.get('hadir')}) "
        f"in {register_s:.1f}s → filling exam via sync",
    )
    merged = simpus_to_asik(simpus)
    # No merge on this path: apply the merge's numeric bounds here, so an
    # impossible SIMPUS value is never sent to ASIK (decided 2026-12-17).
    implausible = clear_out_of_range(
        merged, _age_years(patient.birth_date, patient.filter_date)
    )
    if implausible:
        db.execute(
            update(Patient)
            .where(Patient.id == patient.id, Patient.deleted_at.is_(None))
            .values(implausible_fields=implausible, updated_at=func.now())
        )
        db.commit()
        _log_line(
            redis_client, log_key, chan,
            "[create] di luar batas wajar, tidak dikirim: "
            + ", ".join(f["field"] for f in implausible),
        )
    forms_total = sum(
        1 for v in (merged or {}).values()
        if isinstance(v, dict) and any(x is not None and x != "" for x in v.values())
    )
    status = _execute_sync(
        db=db,
        redis_client=redis_client,
        job=job,
        patient=patient,
        base_url_full=base_url,
        creds=creds,
        captcha_solver=captcha_solver,
        merged=merged,
        forms_total=forms_total,
        headless=headless,
        celery_task_id=celery_task_id,
        cancel_key_str=cancel_key_str,
        hold_fields=[f["field"] for f in implausible],
    )
    return "created", status


def create_batch(
    db: Session,
    puskesmas_id: uuid.UUID,
    *,
    target_date: date | None = None,
    limit: int,
    headless: bool = True,
    triggered_by_id: uuid.UUID | None = None,
    cron_run_id: uuid.UUID | None = None,
    only_ids: list[uuid.UUID] | None = None,
) -> dict[str, Any]:
    """Register `epus_only + tandai_ckg` patients into ASIK, then fill — ONE SyncJob per
    patient (streamed to the sync-jobs log/history, exactly like a normal sync).

    `target_date` set → this specific date's cohort (`filter_date == target_date`) — the
    cron/backfill per-date step, mirroring the sync step. None → every still-creatable
    candidate this year (`filter_date >= Jan 1`) — a manual bulk run. Patients already
    stamped `asik_synced_at` are skipped (a prior create+fill handled them). The ASIK EXAM
    date is set PER PATIENT to `patient.filter_date` (the SIMPUS visit date), so the
    created record carries the same visit date as SIMPUS; prior YEARS are greyed on
    ASIK's calendar and excluded. Most-recent-first.

    Each candidate runs through `create_one_patient` (register COMMIT → Konfirmasi Hadir →
    fill via `_execute_sync`), SEQUENTIALLY on the one shared ASIK session. Returns a tally
    + the created NIKs.

    Cron batches stop for a deploy drain (app/core/worker_drain.py) before the next
    patient and return its id and the rest as `drained_ids`; `only_ids` is how the
    replacement task resumes them (same gates, and sync_total is not added again).
    """
    # cron cancel key lives in cron.py; import lazily to avoid an import cycle.
    from app.tasks.cron import cancel_key as _cron_cancel_key

    puskesmas = db.scalar(
        select(Puskesmas)
        .options(load_only(
            Puskesmas.id, Puskesmas.name, Puskesmas.asik_cred,
            Puskesmas.asik_default_alamat,
            Puskesmas.asik_login_paused_at, Puskesmas.asik_login_pause_reason,
        ))
        .where(Puskesmas.id == puskesmas_id)
    )
    if puskesmas is None:
        raise RuntimeError(f"puskesmas {puskesmas_id} not found")
    # ASIK login breaker gate (once per batch; cron.advance gates first).
    if puskesmas.asik_login_paused_at is not None:
        raise RuntimeError(breaker.paused_message(puskesmas.asik_login_pause_reason))

    creds = puskesmas_crud.get_cred_decrypted(puskesmas, "asik")
    if creds is None:
        raise RuntimeError(f"{CRED_NOT_SET_MARKER} for this puskesmas")
    base_url = f"https://{settings.ASIK_HOST}"

    # No default alamat → the required 4-level domicile cascade can't be filled. Skip the
    # WHOLE batch cleanly (one early return) rather than failing one job per patient.
    if not puskesmas.asik_default_alamat:
        log.info("create: puskesmas %s has no asik_default_alamat → batch skipped", puskesmas.name)
        return {
            "puskesmas_id": str(puskesmas_id), "puskesmas_name": puskesmas.name,
            "candidates": 0, "tally": {}, "created_niks": [], "skipped_no_alamat_config": True,
        }

    captcha_solver = _build_captcha_solver(db)
    redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    trig_id = triggered_by_id or puskesmas_id

    today = date.today()
    # A prior-year target date is greyed on ASIK's registration calendar and can't be
    # registered at all → the whole cohort is unreachable, so short-circuit to a no-op.
    # (Per-patient exam date = patient.filter_date; see create_one_patient.)
    if target_date is not None and target_date.year < today.year:
        log.info("create: target_date %s is a prior year (calendar greyed) → no-op", target_date)
        return {
            "puskesmas_id": str(puskesmas_id), "puskesmas_name": puskesmas.name,
            "candidates": 0, "tally": {}, "created_niks": [], "skipped_prior_year": True,
        }
    conds = [
        Patient.puskesmas_id == puskesmas_id,
        Patient.match_status == MatchStatus.EPUS_ONLY,
        Patient.epus_tandai_ckg.is_(True),
        # Skip anyone a previous create+fill already synced (mirrors sync NORMAL mode).
        Patient.asik_synced_at.is_(None),
    ]
    if target_date is not None:
        # Cron/backfill per-date step: this date's epus_only cohort (mirrors sync).
        conds.append(Patient.filter_date == target_date)
    else:
        # Manual bulk run: everyone still creatable this year (prior years are greyed).
        conds.append(Patient.filter_date >= date(today.year, 1, 1))
    # Stream-A create gate: only patients creatable via their OWN NIK. Coarse SQL
    # floor drops anyone clearly under 6 (ASIK mandates wali for <6 — unsupported).
    # `today - 6y` is over-inclusive vs the per-patient exam-date age (age only grows,
    # so nobody ≥6 at their exam date is dropped); the precise age + own-NIK guard runs
    # per patient in the loop (`_wali_block_reason`). birth_date is required to age-gate.
    conds.append(Patient.birth_date.isnot(None))
    conds.append(Patient.birth_date <= date(today.year - 6, today.month, today.day))
    # CKG is one screening per person per year: a same-NIK row with ASIK data in the
    # same year means ASIK already has this person. Decision: leave those alone — no
    # job, no retry. A previous already_served / dukcapil_invalid answer is skipped
    # until a SIMPUS pull sees the visit changed (else the cron lookback re-picks
    # the same patient every run). Both shared with the patient list's reasons
    # (app/services/create_skip_reason.py). The manual single create (create.run_one)
    # does not go through here.
    conds.append(~skip.has_same_year_asik())
    conds.append(Patient.asik_create_block.is_(None))
    if only_ids is not None:
        conds.append(Patient.id.in_(only_ids))
    patients = list(db.scalars(
        select(Patient)
        .options(load_only(
            Patient.id, Patient.puskesmas_id, Patient.nik, Patient.nama,
            Patient.birth_date, Patient.filter_date,
        ))
        .where(*conds)
        .order_by(Patient.filter_date.desc())
        .limit(limit)
    ).all())

    tally = {
        "created": 0, "filled": 0, "fill_failed": 0,
        "already_served": 0, "dukcapil_invalid": 0,
        "cancelled": 0, "skipped_active_job": 0, "needs_wali": 0, "error": 0,
    }
    created_niks: list[str] = []
    blobs = simpus_visit_crud.blobs_for_patients(db, [p.id for p in patients])
    total = len(patients)
    if cron_run_id is not None and only_ids is None:
        # The run page's "Isi dan daftarkan" row counts every SyncJob of the run
        # (sync AND create) against CronRun.sync_total, which the sync step
        # stamped with its own count only — add the patients this step will open
        # a job for (same skips as the loop below), or the row reads e.g. "4/1".
        expected = sum(
            1 for p in patients
            if blobs.get(p.id) is not None
            and not _wali_block_reason(p.nik, p.birth_date, p.filter_date)
        )
        db.execute(
            update(CronRun)
            .where(CronRun.id == cron_run_id, CronRun.deleted_at.is_(None))
            .values(sync_total=func.coalesce(CronRun.sync_total, 0) + expected)
        )
        db.commit()
    login_ok_recorded = False  # breaker: reset the failure counter at most once
    log.info("create start: puskesmas=%s (%s) candidates=%d", puskesmas.name, puskesmas_id, total)

    # Ask ASIK first (register-pre, one runner for the whole batch): patients it
    # already served or Dukcapil rejects are settled without opening the form.
    visits = {p.id: _decrypt_visit(blobs.get(p.id)) for p in patients}
    items = []
    for p in patients:
        if not visits[p.id] or _wali_block_reason(p.nik, p.birth_date, p.filter_date):
            continue
        try:
            items.append({"key": str(p.id), **_register_identity(p, visits[p.id], p.filter_date)})
        except ValueError:
            continue  # create_one_patient reports it
    prechecked: dict[str, Any] = {}
    if items:
        pre = _precheck_batch(
            items=items, asik_creds=creds, base_url=base_url,
            captcha_solver=captcha_solver, headless=headless,
            session_dir=_asik_session_dir(puskesmas_id),
        )
        if pre.get("login_exhausted"):
            # Same as a patient's exhausted login: count it, stop the batch.
            log.error("create precheck: ASIK login exhausted for puskesmas %s → stop batch", puskesmas_id)
            try:
                breaker.record_login_exhausted(db, puskesmas_id)
            except Exception as exc:
                db.rollback()
                log.warning("failed to record ASIK login failure: %s", exc)
            patients = []
        prechecked = pre.get("precheck") or {}
        log.info(
            "create precheck: puskesmas=%s asked=%d answered=%d codes=%s",
            puskesmas_id, len(items), len(prechecked),
            dict(Counter(str(r.get("code")) for r in prechecked.values())),
        )

    drained_ids: list[uuid.UUID] = []
    for i, patient in enumerate(patients, start=1):
        if cron_run_id is not None and worker_drain.is_draining(redis_client):
            drained_ids = [p.id for p in patients[i - 1:]]
            log.info("create: drain → %d patients handed to the next worker", len(drained_ids))
            break
        nik = patient.nik
        simpus = visits.get(patient.id)
        if not simpus:
            log.warning("create %d/%d NIK=%s: no SIMPUS visit", i, total, nik)
            tally["error"] += 1
            continue

        # Own-NIK / age gate — skip anyone needing the (unbuilt) wali flow BEFORE
        # opening a SyncJob, so no noisy failed job is created for them.
        block = _wali_block_reason(nik, patient.birth_date, patient.filter_date)
        if block:
            log.info("create %d/%d NIK=%s: needs wali flow — skip (%s)", i, total, nik, block)
            tally["needs_wali"] += 1
            continue

        # One SyncJob per patient. The active-per-patient unique index means a patient
        # already mid-sync is skipped rather than double-registered.
        try:
            job = sync_job_crud.create(
                db,
                puskesmas_id=puskesmas_id,
                patient_id=patient.id,
                triggered_by_id=trig_id,
                triggered_by_type=TriggererType.CRON,
                cron_run_id=cron_run_id,
            )
        except IntegrityError:
            db.rollback()
            log.info("create %d/%d NIK=%s: active sync job exists → skip", i, total, nik)
            tally["skipped_active_job"] += 1
            continue

        cancel_key_str = (
            _cron_cancel_key(str(cron_run_id)) if cron_run_id is not None
            else _sync_cancel_key(str(job.id))
        )
        try:
            outcome, status = create_one_patient(
                db,
                job=job,
                patient=patient,
                simpus=simpus,
                puskesmas=puskesmas,
                base_url=base_url,
                creds=creds,
                captcha_solver=captcha_solver,
                headless=headless,
                redis_client=redis_client,
                cancel_key_str=cancel_key_str,
                precheck=prechecked.get(str(patient.id)),
            )
        except Exception as exc:
            log.warning("create %d/%d NIK=%s: create_one_patient raised: %s", i, total, nik, exc)
            outcome, status = "error", "failed"

        if outcome == "created":
            tally["created"] += 1
            created_niks.append(nik)
            tally["filled" if status == "success" else "fill_failed"] += 1
        elif outcome in ("already_served", "dukcapil_invalid", "needs_wali"):
            tally[outcome] += 1
        elif outcome == "cancelled":
            tally["cancelled"] += 1
            log.info("create: cancelled at NIK=%s → stop batch", nik)
            break
        else:
            tally["error"] += 1
        log.info("create %d/%d NIK=%s → %s (job=%s status=%s)", i, total, nik, outcome, job.id, status)
        if "login_exhausted" in (outcome, status):
            # The next patient would log in again with the same credential.
            log.error("create: ASIK login exhausted at NIK=%s → stop batch", nik)
            break
        if status == "success" and not login_ok_recorded:
            try:
                breaker.record_login_ok(db, puskesmas_id)
                login_ok_recorded = True
            except Exception as exc:
                db.rollback()
                log.warning("failed to reset ASIK login failures: %s", exc)

    log.info("create done: puskesmas=%s tally=%s", puskesmas.name, tally)
    return {
        "puskesmas_id": str(puskesmas_id),
        "puskesmas_name": puskesmas.name,
        "candidates": total,
        "tally": tally,
        "created_niks": created_niks,
        "drained_ids": drained_ids,
    }


@celery_app.task(name="create.probe_batch")
def run_probe_batch(puskesmas_id: str, limit: int = 20) -> None:
    """Celery wrapper around `probe_batch` (for later scheduled/triggered use).

    Kept thin: opens a Session, runs the probe, logs the tally. The rich result
    (would_create NIKs, step2_dom) is returned by `probe_batch` for the CLI
    (scripts/probe_create_yield.py); here it is only logged.
    """
    db = SessionLocal()
    try:
        result = probe_batch(db, uuid.UUID(puskesmas_id), limit=limit)
        log.info("create.probe_batch: tally=%s", result.get("tally"))
    finally:
        db.close()


@celery_app.task(name="create.run_batch")
def run_create_batch(
    puskesmas_id: str, limit: int = 20, target_date: str | None = None
) -> None:
    """Celery wrapper around `create_batch` (for cron/triggered use). Opens a Session,
    runs the batch (register + Konfirmasi Hadir + fill per candidate), logs the tally.
    `target_date` (ISO) → that date's cohort (the cron per-date step); None → bulk."""
    db = SessionLocal()
    try:
        td = date.fromisoformat(target_date) if target_date else None
        result = create_batch(db, uuid.UUID(puskesmas_id), target_date=td, limit=limit)
        log.info("create.run_batch: tally=%s", result.get("tally"))
    finally:
        db.close()


@celery_app.task(bind=True, name="create.run_cron_batch")
def run_create_cron_batch(self, cron_run_id: str, patient_ids: list[str] | None = None) -> None:
    """Cron CREATE step: register this (puskesmas, target_date)'s epus_only + tandai_ckg
    patients into ASIK, then fill — SEQUENTIALLY in one ASIK session. Dispatched by
    cron.advance only when the parent config/backfill has create_new set (itself gated on
    sync_mode != OFF, and it runs AFTER the sync step so the account is free). Mirrors
    sync.run_cron_batch: RAISES on a fatal (missing puskesmas/creds) so cron's link_error
    marks the step failed; per-patient failures are recorded and don't stop the batch."""
    db = SessionLocal()
    try:
        run = db.scalar(
            select(CronRun)
            .options(load_only(CronRun.id, CronRun.puskesmas_id, CronRun.target_date))
            .where(CronRun.id == uuid.UUID(cron_run_id))
        )
        if run is None:
            return
        # limit high enough to cover a single date's whole epus_only cohort.
        result = create_batch(
            db, run.puskesmas_id, target_date=run.target_date, limit=10_000,
            cron_run_id=run.id,
            only_ids=None if patient_ids is None else [uuid.UUID(p) for p in patient_ids],
        )
        log.info("create.run_cron_batch: run=%s tally=%s", cron_run_id, result.get("tally"))
        drained = result.get("drained_ids") or []
        if drained:
            # Deploy drain: the replacement keeps this task's link / link_error,
            # so the cron chain advances only when the LAST patient is done.
            raise self.replace(run_create_cron_batch.si(
                cron_run_id, patient_ids=[str(p) for p in drained],
            ))
    finally:
        db.close()


@celery_app.task(bind=True, name="create.run_one")
def run_create_one(self, job_id: str, headless: bool = True) -> None:
    """Manual single-patient CREATE: register ONE epus_only + tandai_ckg patient into ASIK
    then fill, tracked on the SyncJob the route already created (so it streams to the same
    sync-jobs log/history UI as a normal sync). Mirrors sync.run_sync's entity-loading +
    error handling; the create+fill itself lives in `create_one_patient`, which never raises
    for a normal failure — it records it on the job."""
    db = SessionLocal()
    redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    chan = _stream_chan(job_id)
    try:
        job = db.scalar(select(SyncJob).where(SyncJob.id == uuid.UUID(job_id)))
        if job is None:
            return
        if job.status == SyncStatus.CANCELLED:
            try:
                redis_client.publish(chan, "__cancelled__")
            except Exception:
                pass
            return

        patient = db.scalar(
            select(Patient)
            .options(load_only(
                Patient.id, Patient.puskesmas_id, Patient.nik, Patient.nama,
                Patient.match_status, Patient.epus_tandai_ckg,
                Patient.filter_date, Patient.birth_date,
            ))
            .where(Patient.id == job.patient_id)
        )
        if patient is None:
            sync_job_crud.mark_failed(db, job, "patient not found", datetime.now(UTC))
            _publish_terminal(redis_client, chan, "__failed__")
            return
        simpus = _decrypt_visit(
            simpus_visit_crud.blobs_for_patients(db, [patient.id]).get(patient.id)
        )
        if not (
            patient.match_status == MatchStatus.EPUS_ONLY
            and patient.epus_tandai_ckg
            and simpus
        ):
            sync_job_crud.mark_failed(
                db, job,
                "patient is not a source-only + tandai_ckg candidate with a SIMPUS visit",
                datetime.now(UTC),
            )
            _publish_terminal(redis_client, chan, "__failed__")
            return

        puskesmas = db.scalar(
            select(Puskesmas)
            .options(load_only(
                Puskesmas.id, Puskesmas.asik_cred,
                Puskesmas.asik_default_alamat,
                Puskesmas.asik_login_paused_at, Puskesmas.asik_login_pause_reason,
            ))
            .where(Puskesmas.id == job.puskesmas_id)
        )
        if puskesmas is None:
            sync_job_crud.mark_failed(db, job, "puskesmas not found", datetime.now(UTC))
            _publish_terminal(redis_client, chan, "__failed__")
            return
        # ASIK login breaker gate (once per task): paused → never log in.
        if puskesmas.asik_login_paused_at is not None:
            sync_job_crud.mark_failed(
                db, job, breaker.paused_message(puskesmas.asik_login_pause_reason),
                datetime.now(UTC),
            )
            _publish_terminal(redis_client, chan, "__failed__")
            return

        creds = puskesmas_crud.get_cred_decrypted(puskesmas, "asik")
        if creds is None:
            sync_job_crud.mark_failed(db, job, "asik credentials not set", datetime.now(UTC))
            _publish_terminal(redis_client, chan, "__failed__")
            return
        base_url = f"https://{settings.ASIK_HOST}"

        captcha_solver = _build_captcha_solver(db)
        _outcome, status = create_one_patient(
            db,
            job=job,
            patient=patient,
            simpus=simpus,
            puskesmas=puskesmas,
            base_url=base_url,
            creds=creds,
            captcha_solver=captcha_solver,
            headless=headless,
            redis_client=redis_client,
            cancel_key_str=_sync_cancel_key(job_id),
            celery_task_id=self.request.id or "",
        )
        if status == "success":
            try:
                breaker.record_login_ok(db, puskesmas.id)
            except Exception as exc:  # never turn a finished job into a failure
                db.rollback()
                log.warning("failed to reset ASIK login failures: %s", exc)
    except Exception as e:
        db.rollback()
        try:
            j = db.scalar(select(SyncJob).where(SyncJob.id == uuid.UUID(job_id)))
            if j is not None:
                db.refresh(j, ["status"])
                if j.status != SyncStatus.CANCELLED:
                    sync_job_crud.mark_failed(db, j, str(e)[:2000], datetime.now(UTC))
        except Exception:
            pass
        _publish_terminal(redis_client, chan, "__failed__")
        raise
    finally:
        db.close()


def _publish_terminal(redis_client: "redis.Redis", chan: str, sentinel: str) -> None:
    try:
        redis_client.publish(chan, sentinel)
    except Exception:
        pass
