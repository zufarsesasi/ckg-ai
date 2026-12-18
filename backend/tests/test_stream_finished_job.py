"""A job that ended before its SSE stream opened must still end the stream
(merge, sync and scrape share the stream shape).

Bug seen 2026-12-18: a fast local merge published ``__done__`` before the detail
page subscribed, so the page sat on "Menunggu" until reloaded. The stream now
subscribes first, then reads the backlog and the job's status.
"""

import asyncio
import uuid

import pytest

from app.api.routes import merge as merge_routes
from app.api.routes import scrape as scrape_routes
from app.api.routes import sync as sync_routes
from app.models.merge_job import MergeStatus
from app.models.scrape_job import ScrapeStatus
from app.models.sync_job import SyncStatus

_ROUTES = [
    (merge_routes, MergeStatus),
    (sync_routes, SyncStatus),
    (scrape_routes, ScrapeStatus),
]


class _FakePubSub:
    def __init__(self, log: list[str]) -> None:
        self.log = log

    async def subscribe(self, chan):
        self.log.append("subscribe")

    async def get_message(self, **_kw):
        raise AssertionError("a finished job must not wait for pub/sub")

    async def unsubscribe(self, chan):
        pass

    async def close(self):
        pass


class _FakeRedis:
    def __init__(self) -> None:
        self.log: list[str] = []

    def pubsub(self):
        return _FakePubSub(self.log)

    async def lrange(self, key, start, end):
        self.log.append("lrange")
        return ["done: succeeded=3 failed=0 skipped=0"]

    async def aclose(self):
        pass


def _run_stream(monkeypatch, routes, status):
    fake = _FakeRedis()
    monkeypatch.setattr(routes.aioredis, "from_url", lambda *a, **k: fake)

    def finished(job_id):
        fake.log.append("status")
        return routes._FINISHED_EVENT.get(status)

    monkeypatch.setattr(routes, "_finished_event", finished)

    class _Db:
        def scalar(self, _stmt):
            return object()

    monkeypatch.setattr(routes, "_authorize_job", lambda p, o: None)
    resp = asyncio.run(
        routes.stream_job(uuid.uuid4(), backlog=200, db=_Db(), principal=None)
    )

    async def collect():
        return [chunk async for chunk in resp.body_iterator]

    return fake.log, asyncio.run(collect())


@pytest.mark.parametrize(("routes", "St"), _ROUTES)
def test_finished_job_ends_the_stream_at_once(monkeypatch, routes, St):
    log, chunks = _run_stream(monkeypatch, routes, St.SUCCESS)
    assert log == ["subscribe", "lrange", "status"]
    assert chunks[-1] == "event: done\ndata: __done__\n\n"
    assert "done: succeeded=3" in chunks[0]


@pytest.mark.parametrize(("routes", "St"), _ROUTES)
def test_failed_and_cancelled_map_to_their_events(routes, St):
    assert routes._FINISHED_EVENT[St.FAILED] == "failed"
    assert routes._FINISHED_EVENT[St.CANCELLED] == "cancelled"
    assert St.RUNNING not in routes._FINISHED_EVENT
    assert St.PENDING not in routes._FINISHED_EVENT
