"""Petugas "Cek kredensial": an on-demand, login-only ASIK check (decided
2026-12-17, CLAUDE.md §7.15).

The one ASIK action a petugas may trigger. Started by
``POST /me/puskesmas/asik-credential/check``, run by the ``asik_cred.check``
task (``scraper.py --login-only``: a FRESH login, session saved on success).
Never automatic — saving a credential does not check it.

Guards: refused while no credential is set or ASIK login is paused, while a
check runs, and more than once per ``RATE_LIMIT_SECONDS`` per puskesmas
(Redis ``SET NX EX``). The verdict never trips the ASIK login breaker: only
``ok`` touches it, via ``record_login_ok`` (resets the counter, never lifts a
pause).

State lives in Redis only, one key per puskesmas (``state_key``), JSON:
``{check_id, status, message, checked_at, checked_by}``; status is
``running | ok | wrong_credentials | failed``. A credential set / clear deletes
it (``forget``), and the task writes its verdict only while the key still
holds its own ``check_id`` (``finish``), so a check that raced a credential
change never reports on the old credential.
"""

import json
import logging
import uuid
from datetime import UTC, datetime

from redis import RedisError
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from app.models.cron_run import CronRun, CronRunStatus, CronStep
from app.models.scrape_job import ScrapeJob, ScrapeKind, ScrapeStatus
from app.models.sync_job import SyncJob, SyncStatus
from app.services import asik_login_breaker as breaker

log = logging.getLogger(__name__)

# Printed by scrapers/asik (scraper.py --login-only / helpers/auth.py);
# tests/test_asik_cred_check.py pins both strings against the scraper source.
LOGIN_OK_MARKER = "ASIK_LOGIN_OK"
WRONG_CREDENTIALS_MARKER = "ASIK_LOGIN_WRONG_CREDENTIALS"

CHECK_TIMEOUT_SECONDS = 120  # wall clock for the scraper subprocess
RATE_LIMIT_SECONDS = 300  # one check per 5 minutes per puskesmas
TASK_EXPIRES_SECONDS = 300  # a check still queued after this is dropped
RESULT_TTL_SECONDS = 86400
# Covers queue wait + run; after it a lost "running" (worker died / task
# dropped) disappears instead of blocking new checks forever.
RUNNING_TTL_SECONDS = TASK_EXPIRES_SECONDS + CHECK_TIMEOUT_SECONDS + 60

RUNNING = "running"
OK = "ok"
WRONG_CREDENTIALS = "wrong_credentials"
FAILED = "failed"
TERMINAL = (OK, WRONG_CREDENTIALS, FAILED)

MSG_RUNNING = "Mengecek login ASIK…"
MSG_OK = "Kredensial benar, login ASIK berhasil."
MSG_WRONG = "Email atau kata sandi ASIK salah."
_NOT_WRONG = "Ini belum berarti kredensial salah — coba lagi nanti."
MSG_TIMEOUT = f"Pengecekan tidak selesai dalam 2 menit. {_NOT_WRONG}"
MSG_CAPTCHA = f"Captcha ASIK gagal dipecahkan berulang kali. {_NOT_WRONG}"
MSG_SOLVER = f"Pemecah captcha belum tersedia di server. {_NOT_WRONG}"
MSG_FAILED = (
    f"Pengecekan tidak bisa diselesaikan (ASIK tidak bisa dihubungi atau terjadi "
    f"kesalahan). {_NOT_WRONG}"
)
MSG_LOST = f"Pengecekan tidak berjalan. {_NOT_WRONG}"

# Refusals of the start route (all {"detail": ...}).
MSG_NO_CRED = "Kredensial ASIK belum disimpan."
MSG_PAUSED = "Login ASIK sedang dijeda. Simpan ulang kredensial untuk membuka jeda, lalu cek lagi."
MSG_ALREADY_RUNNING = "Pengecekan kredensial sedang berjalan."
MSG_ASIK_BUSY = (
    "Proses ASIK puskesmas ini sedang berjalan. Cek kredensial setelah proses selesai."
)


def msg_rate_limited(seconds_left: int) -> str:
    # The slot deliberately survives a credential change: ASIK locks the
    # account after 5 rejected submits in a short window.
    minutes = max(1, -(-int(seconds_left) // 60))
    return (
        "Pengecekan dibatasi sekali per 5 menit untuk mencegah akun ASIK terkunci. "
        f"Coba lagi dalam {minutes} menit."
    )


_ASIK_CRON_STEPS = (CronStep.ASIK, CronStep.SYNC, CronStep.CREATE)


def asik_job_running(db: Session, puskesmas_id: uuid.UUID) -> bool:
    """True while this puskesmas has ASIK work pending / running: an ASIK
    scrape, a sync or create (both SyncJob), or a cron run at an ASIK / SYNC /
    CREATE step. A fresh login would end that job's ASIK session ("login dari
    perangkat lain"). One round-trip; the soft-delete auto-filter drops
    deleted rows."""
    return bool(db.scalar(select(or_(
        exists(select(ScrapeJob.id).where(
            ScrapeJob.puskesmas_id == puskesmas_id,
            ScrapeJob.kind == ScrapeKind.ASIK,
            ScrapeJob.status.in_((ScrapeStatus.PENDING, ScrapeStatus.RUNNING)),
        )),
        exists(select(SyncJob.id).where(
            SyncJob.puskesmas_id == puskesmas_id,
            SyncJob.status.in_((SyncStatus.PENDING, SyncStatus.RUNNING)),
        )),
        exists(select(CronRun.id).where(
            CronRun.puskesmas_id == puskesmas_id,
            CronRun.status.in_((CronRunStatus.PENDING, CronRunStatus.RUNNING)),
            CronRun.current_step.in_(_ASIK_CRON_STEPS),
        )),
    ))))


def state_key(puskesmas_id: uuid.UUID | str) -> str:
    return f"asik_cred_check:{puskesmas_id}:state"


def rate_key(puskesmas_id: uuid.UUID | str) -> str:
    return f"asik_cred_check:{puskesmas_id}:rate"


def stream_chan(puskesmas_id: uuid.UUID | str) -> str:
    return f"asik_cred_check:{puskesmas_id}:stream"


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def parse_state(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        obj = json.loads(raw)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) and obj.get("status") else None


def public_state(state: dict | None) -> dict | None:
    """The fields the API exposes (check_id stays internal)."""
    if state is None:
        return None
    return {k: state.get(k) for k in ("status", "message", "checked_at", "checked_by")}


def read_state(rc, puskesmas_id: uuid.UUID) -> dict | None:
    try:
        return parse_state(rc.get(state_key(puskesmas_id)))
    except RedisError as exc:  # Redis down: no last result, nothing else breaks
        log.warning("credential check state unreadable: %s", exc)
        return None


def forget(rc, puskesmas_id: uuid.UUID) -> None:
    """A credential set / clear: the stored verdict no longer describes it."""
    try:
        rc.delete(state_key(puskesmas_id))
    except RedisError as exc:
        log.warning("failed to drop credential check state: %s", exc)


# Compare-and-set on check_id: write the verdict only if the key still holds
# this check's state (not deleted by a credential change, not a newer check).
_FINISH_LUA = """
local cur = redis.call('GET', KEYS[1])
if not cur then return 0 end
local ok, obj = pcall(cjson.decode, cur)
if not ok or type(obj) ~= 'table' or obj['check_id'] ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', tonumber(ARGV[3]))
return 1
"""


def finish(rc, puskesmas_id: uuid.UUID, state: dict) -> bool:
    """Store + publish a terminal verdict. False when the check is no longer
    current (credential changed meanwhile) — then nothing is written."""
    payload = json.dumps(state)
    written = rc.eval(
        _FINISH_LUA, 1, state_key(puskesmas_id), state["check_id"], payload, RESULT_TTL_SECONDS
    )
    if written:
        try:
            rc.publish(stream_chan(puskesmas_id), json.dumps(public_state(state)))
        except RedisError as exc:  # the stream re-reads the key every 15 s
            log.warning("failed to publish credential check verdict: %s", exc)
    return bool(written)


def is_current(rc, puskesmas_id: uuid.UUID, check_id: str) -> bool:
    state = read_state(rc, puskesmas_id)
    return state is not None and state.get("check_id") == check_id


def classify(returncode: int | None, output: str, timed_out: bool) -> tuple[str, str]:
    """(status, message) of a ``scraper.py --login-only`` run."""
    lines = {ln.strip() for ln in (output or "").splitlines()}
    if timed_out:
        return FAILED, MSG_TIMEOUT
    if returncode == 0 and LOGIN_OK_MARKER in lines:
        return OK, MSG_OK
    if WRONG_CREDENTIALS_MARKER in lines:
        return WRONG_CREDENTIALS, MSG_WRONG
    if "CaptchaSolverUnavailable" in (output or ""):
        return FAILED, MSG_SOLVER
    if breaker.LOGIN_EXHAUSTED_MARKER in lines:  # 20 captcha attempts, not the password
        return FAILED, MSG_CAPTCHA
    return FAILED, MSG_FAILED
