"""``asik_cred.check``: the petugas' "Cek kredensial" (decided 2026-12-17).

One FRESH ASIK login with the stored credential (``scraper.py --login-only``),
the session saved on success for the night run. Reuses scrape.py's config /
env / session-dir / captcha plumbing. The verdict lives in Redis
(app/services/asik_cred_check.py), never in a job table, and never trips the
ASIK login breaker: only ``ok`` resets the failure counter.
"""

import json
import logging
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import redis
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import load_only

from app.celery_app import celery_app
from app.config import settings
from app.crud import puskesmas as puskesmas_crud
from app.database import SessionLocal
from app.models.puskesmas import Puskesmas
from app.models.scrape_job import ScrapeKind
from app.services import asik_cred_check as check
from app.services import asik_login_breaker as breaker
from app.tasks.scrape import (
    SCRAPERS_ROOT,
    LlmConfigUnreadable,
    _asik_session_dir,
    _build_config,
    _build_subprocess_env,
)

log = logging.getLogger(__name__)


def _run_login_only(cfg_json: str, session_dir: Path) -> tuple[int | None, str, bool]:
    """(returncode, output, timed_out) of one --login-only run. The config
    (with the credential) goes through a 0600 temp file, never argv / logs."""
    with tempfile.TemporaryDirectory(prefix="asik-cred-check-") as tmp:
        tmp_path = Path(tmp)
        cfg_path = tmp_path / "config.json"
        cfg_path.touch(mode=0o600)
        cfg_path.write_text(cfg_json)
        (tmp_path / "output").mkdir()
        (tmp_path / "screenshots").mkdir()
        env = _build_subprocess_env(
            cfg_path, tmp_path / "output", session_dir, tmp_path / "screenshots"
        )
        proc = subprocess.Popen(
            [sys.executable, "-u", "scraper.py", "--login-only", "--headless"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=str(SCRAPERS_ROOT / "asik"),
            env=env,
        )
        try:
            out, _ = proc.communicate(timeout=check.CHECK_TIMEOUT_SECONDS)
            return proc.returncode, out or "", False
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                out, _ = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:  # a child still holds the pipe
                out = ""
            return None, out or "", True


def _redact(text: str, creds: dict[str, str]) -> str:
    """Scraper output with the credential blanked, before it is ever logged
    (a Playwright error's call log can echo a fill() value)."""
    for secret in (creds.get("password"), creds.get("email")):
        if secret:
            text = text.replace(secret, "***")
    return text


@celery_app.task(name="asik_cred.check")
def run_check(puskesmas_id: str, check_id: str, checked_by: str) -> str:
    pk_id = uuid.UUID(puskesmas_id)
    rc = redis.from_url(settings.REDIS_URL, decode_responses=True)

    def _finish(status: str, message: str) -> bool:
        return check.finish(rc, pk_id, {
            "check_id": check_id, "status": status, "message": message,
            "checked_at": check.now_iso(), "checked_by": checked_by,
        })

    # The credential changed (state dropped) or a newer check took over while
    # this one sat in the queue: do not log in at all.
    if not check.is_current(rc, pk_id, check_id):
        return "stale"

    db = SessionLocal()
    try:
        pk = db.scalar(
            select(Puskesmas)
            .options(load_only(
                Puskesmas.id, Puskesmas.asik_cred,
                Puskesmas.asik_login_paused_at,
            ))
            .where(Puskesmas.id == pk_id)
        )
        if pk is None:
            _finish(check.FAILED, check.MSG_LOST)
            return check.FAILED
        # Breaker gate, once, as every ASIK task: paused → never log in.
        if pk.asik_login_paused_at is not None:
            _finish(check.FAILED, check.MSG_PAUSED)
            return check.FAILED
        creds = puskesmas_crud.get_cred_decrypted(pk, "asik")
        if creds is None:
            _finish(check.FAILED, check.MSG_NO_CRED)
            return check.FAILED
        try:
            cfg = _build_config(
                ScrapeKind.ASIK, creds, None, f"https://{settings.ASIK_HOST}", db,
            )
        except LlmConfigUnreadable:
            _finish(check.FAILED, check.MSG_SOLVER)
            return check.FAILED
        db.rollback()  # end the read transaction before the ~1 min browser run
        returncode, output, timed_out = _run_login_only(
            json.dumps(cfg), _asik_session_dir(pk_id)
        )
        status, message = check.classify(returncode, output, timed_out)
        if status != check.OK:
            tail = "\n".join(_redact(output, creds).splitlines()[-15:])
            log.info("credential check %s for %s: %s\n%s", check_id, pk_id, status, tail)
        if status == check.OK:
            try:
                breaker.record_login_ok(db, pk_id)
            except SQLAlchemyError as exc:
                db.rollback()
                log.warning("failed to reset ASIK login failures: %s", exc)
        if not _finish(status, message) and status == check.OK:
            # The credential changed mid-check: the session just saved belongs
            # to the OLD credential — drop it so it can't hide a wrong new one.
            breaker.invalidate_session(pk_id)
        return status
    except Exception:
        log.exception("credential check %s failed", check_id)
        try:
            _finish(check.FAILED, check.MSG_FAILED)
        except redis.RedisError as exc:
            log.warning("failed to store credential check failure: %s", exc)
        return check.FAILED
    finally:
        db.close()
