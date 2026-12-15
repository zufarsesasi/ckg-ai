"""A puskesmas user (role "user") on the client dashboard sees only their own
puskesmas: Conflict Analysis and the puskesmas detail are scoped server-side,
not just hidden in the UI. Offline: redis / warm / rate limit are stubbed."""

import uuid

import pytest
from fastapi import HTTPException

from app.api.deps import Principal
from app.api.routes import merge_conflicts as mc
from app.api.routes import puskesmas as pk

OWN = uuid.uuid4()
OTHER = uuid.uuid4()
USER = Principal(typ="user", id=uuid.uuid4(), puskesmas_id=OWN)
ADMIN = Principal(typ="admin", id=uuid.uuid4(), puskesmas_id=None)


class _Redis:
    def __init__(self):
        self.deleted: list[str] = []

    def get(self, key):
        return None

    def delete(self, key):
        self.deleted.append(key)


@pytest.fixture
def stubs(monkeypatch):
    rc = _Redis()
    warmed: list[str] = []
    monkeypatch.setattr(mc, "redis_client", lambda: rc)
    monkeypatch.setattr(mc, "enforce_conflicts_rate_limit", lambda _id: None)
    monkeypatch.setattr(mc, "request_warm", lambda _rc, key, *_a, **_k: warmed.append(key))
    return rc, warmed


def test_user_summary_defaults_to_own_puskesmas(stubs):
    _rc, warmed = stubs
    out = mc.get_conflict_summary(puskesmas_id=None, top=50, db=None, principal=USER)
    assert out.puskesmas_id == OWN
    assert warmed == [mc._cache_key(OWN)]  # never the all-puskesmas aggregate


def test_user_summary_for_other_puskesmas_is_forbidden(stubs):
    with pytest.raises(HTTPException) as e:
        mc.get_conflict_summary(puskesmas_id=OTHER, top=50, db=None, principal=USER)
    assert e.value.status_code == 403


def test_admin_summary_unscoped(stubs):
    out = mc.get_conflict_summary(puskesmas_id=None, top=50, db=None, principal=ADMIN)
    assert out.puskesmas_id is None


def test_user_cache_clear_only_touches_own_key(stubs):
    rc, _warmed = stubs
    mc.clear_conflict_cache(puskesmas_id=None, principal=USER)
    assert rc.deleted == [mc._cache_key(OWN)]
    with pytest.raises(HTTPException) as e:
        mc.clear_conflict_cache(puskesmas_id=OTHER, principal=USER)
    assert e.value.status_code == 403


def test_user_cannot_read_other_puskesmas_detail():
    with pytest.raises(HTTPException) as e:
        pk.get_puskesmas(id=OTHER, db=None, principal=USER)
    assert e.value.status_code == 404
