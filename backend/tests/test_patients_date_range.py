"""The patients list filters by a visit-date range (date_from / date_to,
inclusive) — the /patients page's "Tanggal" filter. ``*_db`` tests self-skip
without a migrated Postgres."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app
from tests.test_create_skip_reason import _patient, _seed_puskesmas, real_db  # noqa: F401  (fixture)


def _ids(user, **params):
    h = {"Authorization": f"Bearer {create_access_token(user.id, 'user')}"}
    r = TestClient(app).get("/patients", params={"size": 100, **params}, headers=h)
    return r


def test_date_range_is_inclusive_on_both_ends_db(real_db):  # noqa: F811
    db = real_db
    pk, user = _seed_puskesmas(db)
    rows = {d: _patient(db, pk, f"33000001018000{d:02d}", day=date(2026, 12, d))
            for d in (19, 20, 21, 22, 23)}

    def got(**params):
        r = _ids(user, **params)
        assert r.status_code == 200, r.text
        return {i["id"] for i in r.json()["items"]}

    assert got(date_from="2026-12-20", date_to="2026-12-22") == {
        str(rows[d].id) for d in (20, 21, 22)
    }
    assert got(date_from="2026-12-22") == {str(rows[d].id) for d in (22, 23)}
    assert got(date_to="2026-12-19") == {str(rows[19].id)}
    assert got(date_from="2026-12-21", date_to="2026-12-21") == {str(rows[21].id)}


def test_reversed_range_is_refused_with_one_message_db(real_db):  # noqa: F811
    _, user = _seed_puskesmas(real_db)
    r = _ids(user, date_from="2026-12-22", date_to="2026-12-20")
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)
