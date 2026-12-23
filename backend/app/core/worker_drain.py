"""Deploy without cutting a cron batch mid-patient.

Recreating `celery_worker` sends SIGTERM: Celery stops consuming and waits for
its running tasks (warm shutdown), and Docker kills it after
`stop_grace_period`. A cron SYNC / CREATE batch runs for hours, so on its own it
would be killed in the middle of a patient — and a killed task's message only
comes back after the broker's 24 h visibility timeout, leaving its cron run
"running" (which blocks that puskesmas' next schedule).

So the worker's main process sets DRAIN_KEY when shutdown starts (a Redis key,
because the batches run in prefork children that never see the signal). Each
cron batch checks it before starting a patient: when it is set, the batch stops
after the patients already in progress and replaces itself (`Task.replace`)
with a task for the patients it did not reach. The replacement keeps the cron
chain's link / link_error and waits in the queue for the new worker, which
clears the key when it is ready.
"""

from __future__ import annotations

import logging

import redis

log = logging.getLogger(__name__)

DRAIN_KEY = "celery:worker:draining"
# Upper bound if a worker never comes back to clear it.
DRAIN_TTL_SECONDS = 3600


def is_draining(rc: redis.Redis) -> bool:
    try:
        return rc.get(DRAIN_KEY) == "1"
    except Exception:  # noqa: BLE001 - Redis down → keep working, never stop a batch on a guess
        return False


def start_drain(rc: redis.Redis) -> None:
    rc.set(DRAIN_KEY, "1", ex=DRAIN_TTL_SECONDS)


def clear_drain(rc: redis.Redis) -> None:
    rc.delete(DRAIN_KEY)
