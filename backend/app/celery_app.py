import logging

import redis
from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_ready, worker_shutting_down

from app.config import settings

# The worker never imports app.main, so register the global soft-delete SELECT
# filter here too — without it, worker queries see soft-deleted rows (e.g. the
# SIMPUS-pruned patient rows the CREATE step must never pick up).
from app.core import (
    soft_delete,  # noqa: F401
    worker_drain,
)

_log = logging.getLogger(__name__)

celery_app = Celery(
    "ckg",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.tasks.scrape",
        "app.tasks.merge",
        "app.tasks.cron",
        "app.tasks.sync",
        "app.tasks.create_patient",
        "app.tasks.simpus",
        "app.tasks.asik_alamat",
        "app.tasks.asik_cred",
    ],
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    # Default Redis-broker visibility_timeout is 3600s. Long tasks (a
    # whole-date ASIK scrape, a sync/create batch) can outlive 1h — the broker
    # would re-deliver the message and a second instance would run. Bump to 24h.
    broker_transport_options={"visibility_timeout": 86400},
    # Business timezone — crontab beat entries below fire in WIB.
    timezone="Asia/Jakarta",
    beat_schedule={
        "cron-dispatch-due-every-minute": {
            "task": "cron.dispatch_due",
            "schedule": 60.0,
        },
        # Pre-warm the Conflict Analysis caches daily so
        # users hit a warm cache instead of paying the cold-cache decrypt scan.
        "warm-reports-daily-0500": {
            "task": "cron.warm_reports",
            "schedule": crontab(hour=5, minute=0),
        },
        # SIMPUS pull of the last SIMPUS_PULL_DAYS days (the cron SIMPUS step
        # pulls its own date too). No-op unless SIMPUS_API_URL /
        # SIMPUS_PULL_USERNAME / SIMPUS_PULL_TOKEN are set; pulls every
        # puskesmas with simpus_puskesmas_id set.
        "simpus-pull-daily-0130": {
            "task": "simpus.pull_due",
            "schedule": crontab(hour=1, minute=30),
        },
    },
)


# Graceful drain on deploy (app/core/worker_drain.py): flag shutdown so the cron
# batches hand their unreached patients to the next worker; the next worker
# clears the flag once it is ready. Main process only — beat and one-off
# `docker exec python` sessions never fire these.
@worker_shutting_down.connect
def _start_drain(sig=None, how=None, **_kwargs) -> None:
    try:
        worker_drain.start_drain(redis.from_url(settings.REDIS_URL, decode_responses=True))
        _log.info("worker shutting down (%s, %s): drain flag set", sig, how)
    except Exception as exc:  # noqa: BLE001 - a Redis problem must never block worker start/stop
        _log.warning("could not set the drain flag: %s", exc)


@worker_ready.connect
def _clear_drain(**_kwargs) -> None:
    try:
        worker_drain.clear_drain(redis.from_url(settings.REDIS_URL, decode_responses=True))
    except Exception as exc:  # noqa: BLE001 - a Redis problem must never block worker start/stop
        _log.warning("could not clear the drain flag: %s", exc)
