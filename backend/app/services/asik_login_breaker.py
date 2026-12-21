"""ASIK login breaker: stop logging in to ASIK after repeated login failure.

Every ASIK subprocess (scrape / sync / register) logs in through
``scrapers/asik/helpers/auth.py::login``. When its CAPTCHA retry loop is
exhausted it prints ``ASIK_LOGIN_EXHAUSTED`` on its own line before raising.
The backend counts those runs per puskesmas: at ``PAUSE_THRESHOLD`` consecutive
exhausted runs ASIK logins for that puskesmas are paused, so a wrong password
cannot keep hammering (and lock) the ASIK account. A successful ASIK job resets
the counter; setting / clearing the ASIK credential or the admin resume route
clears the pause.

Gate: every ASIK task checks the pause ONCE at start (columns ride on the
puskesmas query it already runs), ``cron.advance`` checks it before enqueuing
an ASIK / SYNC / CREATE step, and a batch stops at the first exhausted login.

All writes are Core UPDATEs keyed by id, so ``deleted_at IS NULL`` is explicit
(the soft-delete auto-filter only covers SELECTs, CLAUDE.md §6).
"""

import logging
import shutil
import uuid

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.models.puskesmas import Puskesmas

logger = logging.getLogger(__name__)

# Printed by scrapers/asik/helpers/auth.py. tests/test_asik_cred_staff.py pins
# both strings against the scraper source, so a rename on either side fails CI.
LOGIN_EXHAUSTED_MARKER = "ASIK_LOGIN_EXHAUSTED"
LOGIN_MODAL_MARKER = "ASIK_LOGIN_MODAL:"

PAUSE_THRESHOLD = 2
PAUSE_REASON = "Login ASIK gagal berulang — periksa kredensial"


def paused_message(reason: str | None) -> str:
    """The failure message of a job refused because ASIK login is paused."""
    return f"Login ASIK dijeda: {reason or PAUSE_REASON}"


def is_exhausted_line(line: str) -> bool:
    return line.strip() == LOGIN_EXHAUSTED_MARKER


def output_has_exhausted(text: str | None) -> bool:
    return any(is_exhausted_line(ln) for ln in (text or "").splitlines())


def record_login_exhausted(db: Session, puskesmas_id: uuid.UUID) -> bool:
    """Count one exhausted ASIK login run; pause at the threshold. Commits.
    Returns True when ASIK login is now paused for this puskesmas."""
    new_count = Puskesmas.asik_login_failures + 1
    trips = new_count >= PAUSE_THRESHOLD
    row = db.execute(
        update(Puskesmas)
        .where(Puskesmas.id == puskesmas_id, Puskesmas.deleted_at.is_(None))
        .values(
            asik_login_failures=new_count,
            asik_login_paused_at=case(
                (trips, func.coalesce(Puskesmas.asik_login_paused_at, func.now())),
                else_=Puskesmas.asik_login_paused_at,
            ),
            asik_login_pause_reason=case(
                (trips, func.coalesce(Puskesmas.asik_login_pause_reason, PAUSE_REASON)),
                else_=Puskesmas.asik_login_pause_reason,
            ),
        )
        .returning(Puskesmas.asik_login_paused_at, Puskesmas.asik_login_failures)
        .execution_options(synchronize_session=False)
    ).one_or_none()
    db.commit()
    paused = row is not None and row[0] is not None
    logger.warning(
        "asik login breaker: puskesmas %s exhausted login, failures=%s%s",
        puskesmas_id, row[1] if row is not None else "?",
        " → ASIK login PAUSED" if paused else "",
    )
    return paused


def record_login_ok(db: Session, puskesmas_id: uuid.UUID) -> None:
    """A successful ASIK job: reset the consecutive-failure counter. Commits.
    No-op UPDATE (0 rows) when the counter is already 0. Leaves a pause alone —
    only a credential change or the admin resume clears it."""
    res = db.execute(
        update(Puskesmas)
        .where(
            Puskesmas.id == puskesmas_id,
            Puskesmas.deleted_at.is_(None),
            Puskesmas.asik_login_failures > 0,
        )
        .values(asik_login_failures=0)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if res.rowcount:
        logger.info("asik login breaker: puskesmas %s login ok, failure counter reset", puskesmas_id)


def reset_values() -> dict:
    """Column values that clear the breaker (counter + pause)."""
    return {
        "asik_login_failures": 0,
        "asik_login_paused_at": None,
        "asik_login_pause_reason": None,
    }


def resume(db: Session, puskesmas_id: uuid.UUID) -> bool:
    """Admin resume: clear pause + counter without touching the credential.
    Commits. Returns False when the puskesmas does not exist."""
    row = db.execute(
        update(Puskesmas)
        .where(Puskesmas.id == puskesmas_id, Puskesmas.deleted_at.is_(None))
        .values(**reset_values())
        .returning(Puskesmas.id)
        .execution_options(synchronize_session=False)
    ).one_or_none()
    db.commit()
    if row is not None:
        logger.info("asik login breaker: puskesmas %s resumed by admin", puskesmas_id)
    return row is not None


def invalidate_session(puskesmas_id: uuid.UUID) -> None:
    """Delete this puskesmas' saved ASIK browser session, so the next run logs
    in with the NEW credential instead of riding the old session (a wrong new
    password would otherwise only surface when the old session expires). The
    API and the worker share SCRAPER_SESSIONS_ROOT (one compose volume)."""
    from app.tasks.scrape import _asik_session_path  # lazy: tasks import this module

    path = _asik_session_path(puskesmas_id)
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)


def status_row(db: Session, puskesmas_id: uuid.UUID) -> dict | None:
    """AsikCredStatus fields for one puskesmas, without loading the asik_cred
    blob (has_credential is a SQL expression)."""
    row = db.execute(
        select(
            Puskesmas.id,
            Puskesmas.name,
            Puskesmas.asik_cred.isnot(None),
            Puskesmas.asik_cred_updated_at,
            Puskesmas.asik_cred_updated_by,
            Puskesmas.asik_login_failures,
            Puskesmas.asik_login_paused_at,
            Puskesmas.asik_login_pause_reason,
        ).where(Puskesmas.id == puskesmas_id)
    ).one_or_none()
    if row is None:
        return None
    return {
        "puskesmas_id": row[0],
        "puskesmas_name": row[1],
        "has_credential": bool(row[2]),
        "updated_at": row[3],
        "updated_by": row[4],
        "login_failures": row[5],
        "paused_at": row[6],
        "pause_reason": row[7],
    }
