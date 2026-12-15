"""Petugas schedule: GET / PUT /me/puskesmas/jadwal.

Offline: the handler runs against a small fake Session, through the REAL
cron_config crud + the admin PATCH helper (apply_cron_config_update), so the
no-downgrade rules and the next_run_at computation are the production code.
The ``*_db`` test repeats the round trip against a real, migrated Postgres
(rolled-back transaction) and self-skips when none is reachable. Nothing here
talks to ASIK or enqueues a task.
"""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api import deps
from app.api.deps import get_db
from app.api.routes import cron_config as cron_config_route
from app.api.routes.me import jadwal_sync_mode
from app.core.security import create_access_token
from app.crud.cron_config import compute_next_run_at
from app.main import app
from app.models.cron_config import CronConfig, CronMergeMode, CronSyncMode
from app.models.cron_run import CronRun
from app.models.puskesmas import Puskesmas
from app.models.user import User

URL = "/me/puskesmas/jadwal"
PK_A, PK_B = uuid.uuid4(), uuid.uuid4()
USER_A, USER_B = uuid.uuid4(), uuid.uuid4()
ALAMAT = {"provinsi": {"name": "P", "code": "1"}}


@pytest.fixture(autouse=True)
def _no_revocation(monkeypatch):
    monkeypatch.setattr(deps, "is_revoked", lambda payload: False)


def _auth(sub: uuid.UUID, typ: str = "user") -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(sub, typ)}"}


def _body(**over):
    b = {"aktif": True, "jam": 21, "menit": 15, "isi_asik": True, "daftarkan_pasien_baru": False}
    b.update(over)
    return b


def _cfg(pk_id: uuid.UUID, **over) -> CronConfig:
    vals = {
        "id": uuid.uuid4(), "puskesmas_id": pk_id, "hour": 20, "minute": 0,
        "target_offset_days": 0, "lookback_days": 3, "enabled": False,
        "merge_mode": CronMergeMode.NORMAL, "sync_mode": CronSyncMode.OFF, "create_new": False,
        "next_run_at": datetime(2026, 1, 1, 13, 0, tzinfo=UTC), "last_fired_at": None,
    }
    vals.update(over)
    return CronConfig(**vals)


class FakeSession:
    """The queries the jadwal handlers issue: staff lookup (users JOIN
    puskesmas, keyed on the token's user id), prerequisite columns, cron config
    by puskesmas, the active-run gate, and the disable fan-out."""

    def __init__(self, configs=None, active_run=False, prereq=(False, None, None)):
        self.user_pk = {USER_A: PK_A, USER_B: PK_B}
        self.configs: dict[uuid.UUID, CronConfig] = dict(configs or {})
        self.active_run = active_run
        self.prereq = prereq
        self.prereq_sql: list[str] = []
        self.added: list = []
        self.commits = 0

    def execute(self, stmt):
        sql = str(stmt.compile())
        params = list(stmt.compile().params.values())
        if "FROM users" in sql:
            (user_id,) = params
            pk = self.user_pk.get(user_id)
            row = (pk, "Petugas Uji", "petugas") if pk else None
        else:
            self.prereq_sql.append(sql)
            row = self.prereq
        return SimpleNamespace(one_or_none=lambda: row)

    def scalar(self, stmt):
        entity = stmt.column_descriptions[0]["entity"]
        if entity is CronConfig:
            (pk_id,) = stmt.compile().params.values()
            return self.configs.get(pk_id)
        assert entity is CronRun
        return uuid.uuid4() if self.active_run else None

    def scalars(self, _stmt):
        return SimpleNamespace(all=list)

    def add(self, obj):
        assert isinstance(obj, CronConfig)
        obj.id = uuid.uuid4()
        self.added.append(obj)
        self.configs[obj.puskesmas_id] = obj

    def commit(self):
        self.commits += 1

    def refresh(self, _obj):
        pass

    def rollback(self):
        pass


@pytest.fixture
def fake():
    session = FakeSession()
    app.dependency_overrides[get_db] = lambda: session
    yield session
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def client(fake):
    return TestClient(app)


# ───────────────────────────── pure mapping ───────────────────────────────────


@pytest.mark.parametrize("isi_asik,current,expected", [
    (False, None, CronSyncMode.OFF),
    (False, CronSyncMode.NORMAL, CronSyncMode.OFF),
    (False, CronSyncMode.FORCE_RESYNC, CronSyncMode.OFF),
    (True, None, CronSyncMode.NORMAL),
    (True, CronSyncMode.OFF, CronSyncMode.NORMAL),
    (True, CronSyncMode.NORMAL, None),  # keep
    (True, CronSyncMode.FORCE_RESYNC, None),  # keep — never downgrade the admin's choice
])
def test_jadwal_sync_mode(isi_asik, current, expected):
    assert jadwal_sync_mode(isi_asik, current) is expected


# ───────────────────────────── auth / scoping ─────────────────────────────────


@pytest.mark.parametrize("method", ["get", "put"])
def test_admin_token_refused(method):
    kwargs = {"json": _body()} if method == "put" else {}
    r = getattr(TestClient(app), method)(URL, headers=_auth(uuid.uuid4(), "admin"), **kwargs)
    assert r.status_code == 403
    assert r.json() == {"detail": "User token required"}


def test_unknown_user_refused(client, fake):
    r = client.put(URL, headers=_auth(uuid.uuid4()), json=_body())
    assert r.status_code == 403
    assert fake.added == [] and fake.commits == 0


def test_user_only_touches_own_puskesmas(client, fake):
    other = _cfg(PK_A, hour=5, enabled=True)
    fake.configs[PK_A] = other
    r = client.put(URL, headers=_auth(USER_B), json=_body(jam=7))
    assert r.status_code == 200, r.text
    (created,) = fake.added
    assert created.puskesmas_id == PK_B
    assert (other.hour, other.enabled) == (5, True)  # PK_A's config untouched


# ───────────────────────────────── GET ────────────────────────────────────────


def test_get_defaults_when_absent(client, fake):
    fake.prereq = (True, None, ALAMAT)
    r = client.get(URL, headers=_auth(USER_A))
    assert r.status_code == 200, r.text
    assert r.json() == {
        "ada": False, "aktif": False, "jam": 20, "menit": 0, "isi_asik": False,
        "daftarkan_pasien_baru": False, "next_run_at": None, "last_fired_at": None,
        "kredensial_asik_terisi": True, "login_asik_dijeda": False,
        "alamat_default_terisi": True,
    }
    assert fake.commits == 0


@pytest.mark.parametrize("prereq,expected", [
    ((False, None, None), (False, False, False)),
    ((True, datetime.now(UTC), {}), (True, True, False)),  # {} is "not set"
    ((False, None, ALAMAT), (False, False, True)),
])
def test_get_prerequisites(client, fake, prereq, expected):
    fake.prereq = prereq
    body = client.get(URL, headers=_auth(USER_A)).json()
    assert (
        body["kredensial_asik_terisi"], body["login_asik_dijeda"], body["alamat_default_terisi"]
    ) == expected
    # The ASIK credential blob is never selected — only IS NOT NULL on it.
    (sql,) = fake.prereq_sql
    assert "asik_cred IS NOT NULL" in sql


def test_get_existing_config(client, fake):
    fired = datetime(2026, 12, 14, 13, 0, tzinfo=UTC)
    fake.configs[PK_A] = _cfg(
        PK_A, hour=6, minute=30, enabled=True, sync_mode=CronSyncMode.FORCE_RESYNC,
        create_new=True, last_fired_at=fired,
    )
    body = client.get(URL, headers=_auth(USER_A)).json()
    assert (body["ada"], body["aktif"], body["jam"], body["menit"]) == (True, True, 6, 30)
    assert (body["isi_asik"], body["daftarkan_pasien_baru"]) == (True, True)
    assert body["next_run_at"] is not None
    assert datetime.fromisoformat(body["last_fired_at"]) == fired


# ───────────────────────────────── PUT ────────────────────────────────────────


def test_put_creates_config_when_absent(client, fake):
    r = client.put(URL, headers=_auth(USER_A), json=_body(daftarkan_pasien_baru=True))
    assert r.status_code == 200, r.text
    (cfg,) = fake.added
    assert (cfg.puskesmas_id, cfg.hour, cfg.minute, cfg.enabled) == (PK_A, 21, 15, True)
    assert (cfg.sync_mode, cfg.create_new, cfg.merge_mode) == (
        CronSyncMode.NORMAL, True, CronMergeMode.NORMAL,
    )
    assert (cfg.lookback_days, cfg.target_offset_days) == (3, 0)
    local = cfg.next_run_at.astimezone(ZoneInfo("Asia/Jakarta"))
    assert (local.hour, local.minute) == (21, 15)
    assert timedelta(0) < cfg.next_run_at - datetime.now(UTC) <= timedelta(days=1)
    body = r.json()
    assert (body["ada"], body["aktif"], body["jam"], body["isi_asik"]) == (True, True, 21, True)


def test_put_updates_without_downgrading_admin_values(client, fake):
    old_next = datetime(2026, 1, 1, 13, 0, tzinfo=UTC)
    cfg = _cfg(
        PK_A, enabled=True, merge_mode=CronMergeMode.FORCE_REMERGE, lookback_days=7,
        target_offset_days=-1, sync_mode=CronSyncMode.FORCE_RESYNC, next_run_at=old_next,
    )
    fake.configs[PK_A] = cfg
    r = client.put(URL, headers=_auth(USER_A), json=_body(jam=22, menit=45, daftarkan_pasien_baru=True))
    assert r.status_code == 200, r.text
    assert fake.added == []
    assert (cfg.hour, cfg.minute, cfg.create_new) == (22, 45, True)
    assert cfg.sync_mode is CronSyncMode.FORCE_RESYNC
    assert (cfg.merge_mode, cfg.lookback_days, cfg.target_offset_days) == (
        CronMergeMode.FORCE_REMERGE, 7, -1,
    )
    assert cfg.next_run_at == compute_next_run_at(22, 45, from_=datetime.now(UTC))


def test_put_isi_asik_on_turns_off_sync_to_normal(client, fake):
    cfg = _cfg(PK_A, sync_mode=CronSyncMode.OFF)
    fake.configs[PK_A] = cfg
    assert client.put(URL, headers=_auth(USER_A), json=_body()).status_code == 200
    assert cfg.sync_mode is CronSyncMode.NORMAL


def test_put_isi_asik_off_turns_sync_and_create_off(client, fake):
    cfg = _cfg(PK_A, sync_mode=CronSyncMode.FORCE_RESYNC, create_new=True)
    fake.configs[PK_A] = cfg
    r = client.put(URL, headers=_auth(USER_A), json=_body(isi_asik=False))
    assert r.status_code == 200, r.text
    assert (cfg.sync_mode, cfg.create_new) == (CronSyncMode.OFF, False)
    assert r.json()["isi_asik"] is False


def test_put_disable_cancels_config_runs_like_admin_patch(client, fake, monkeypatch):
    cancelled = []
    monkeypatch.setattr(
        cron_config_route, "_cancel_active_runs_for_config", lambda db, cid: cancelled.append(cid)
    )
    cfg = _cfg(PK_A, enabled=True)
    fake.configs[PK_A] = cfg
    r = client.put(URL, headers=_auth(USER_A), json=_body(aktif=False, jam=20, menit=0, isi_asik=False))
    assert r.status_code == 200, r.text
    assert cfg.enabled is False
    assert cancelled == [cfg.id]


def test_put_schedule_change_during_active_run_is_409(client, fake):
    cfg = _cfg(PK_A, hour=20)
    fake.configs[PK_A] = cfg
    fake.active_run = True
    r = client.put(URL, headers=_auth(USER_A), json=_body(jam=6))
    assert r.status_code == 409
    assert cfg.hour == 20


@pytest.mark.parametrize("body,field", [
    (_body(isi_asik=False, daftarkan_pasien_baru=True), "daftarkan_pasien_baru"),
    (_body(jam=24), "jam"),
    (_body(jam=-1), "jam"),
    (_body(menit=60), "menit"),
    ({"aktif": True, "jam": 1, "menit": 0, "isi_asik": True}, "daftarkan_pasien_baru"),
])
def test_put_validation_422(client, fake, body, field):
    r = client.put(URL, headers=_auth(USER_A), json=body)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, str) and detail.startswith(f"{field}: ")
    assert fake.added == [] and fake.commits == 0


# ───────────────────── real Postgres (self-skip) ──────────────────────────────


def _db_available() -> bool:
    try:
        from app.database import engine

        with engine.connect() as conn:
            conn.execute(sa.text("SELECT create_new FROM cron_configs LIMIT 1"))
            conn.execute(sa.text("SELECT simpus_puskesmas_id FROM puskesmas LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def real_db():
    if not _db_available():
        pytest.skip("Postgres (migrated) not reachable")
    from app.database import SessionLocal, engine

    conn = engine.connect()
    trans = conn.begin()
    session = SessionLocal(bind=conn, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


def test_jadwal_round_trip_db(real_db):
    pk = Puskesmas(name=f"uji-jadwal-{uuid.uuid4()}")
    real_db.add(pk)
    real_db.flush()
    user = User(full_name="Petugas Uji", username="petugas.jadwal", puskesmas_id=pk.id)
    real_db.add(user)
    real_db.commit()
    app.dependency_overrides[get_db] = lambda: real_db
    try:
        client = TestClient(app)
        h = _auth(user.id)
        assert client.get(URL, headers=h).json()["ada"] is False
        r = client.put(URL, headers=h, json=_body())
        assert r.status_code == 200, r.text
        real_db.execute(
            sa.update(CronConfig)
            .where(CronConfig.puskesmas_id == pk.id, CronConfig.deleted_at.is_(None))
            .values(sync_mode=CronSyncMode.FORCE_RESYNC, lookback_days=9)
        )
        real_db.commit()
        r = client.put(URL, headers=h, json=_body(jam=5))
        assert r.status_code == 200, r.text
        row = real_db.execute(
            sa.select(CronConfig.hour, CronConfig.sync_mode, CronConfig.lookback_days)
            .where(CronConfig.puskesmas_id == pk.id)
        ).one()
        assert tuple(row) == (5, CronSyncMode.FORCE_RESYNC, 9)
        assert client.get(URL, headers=h).json()["ada"] is True
    finally:
        app.dependency_overrides.pop(get_db, None)
