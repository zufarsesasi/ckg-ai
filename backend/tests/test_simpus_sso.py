"""SIMPUS -> CKG Bot SSO (POST /auth/simpus-sso): token checks, user upsert,
puskesmas lookup by simpus_puskesmas_id (incl. revoked = soft-deleted) and
auto-provisioning a puskesmas + disabled cron config from the puskesmas_name
claim.

Offline: an RSA key pair is generated here, Redis and the rate limiter are
stubbed, and the DB is a small fake session. The ``*_db`` tests at the bottom
repeat the DB-touching paths against a real, migrated Postgres (rolled-back
transaction) and self-skip when none is reachable.
"""

import base64
import hashlib
import hmac
import json
import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import jwt
import pytest
import sqlalchemy as sa
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api.deps import get_db
from app.api.routes import auth as auth_route
from app.config import settings
from app.core import simpus_sso
from app.main import app
from app.models.cron_config import CronConfig, CronMergeMode, CronSyncMode
from app.models.puskesmas import Puskesmas
from app.models.user import User

SIMPUS_PK = 77
SIMPUS_USER = 4242
_DROP = object()


def _keypair():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return priv, pub_pem


PRIV, PUB_PEM = _keypair()
OTHER_PRIV, _ = _keypair()


def _claims(**over):
    now = int(datetime.now(UTC).timestamp())
    c = {
        "iss": "simpus",
        "aud": "ckg-bot",
        "sub": str(SIMPUS_USER),
        "username": "adminpkm",
        "name": "Admin Puskesmas",
        "role": 3,
        "puskesmas_id": SIMPUS_PK,
        "iat": now,
        "exp": now + 60,
        "jti": uuid.uuid4().hex,
    }
    c.update(over)
    return {k: v for k, v in c.items() if v is not _DROP}


def _mint(key=PRIV, **over) -> str:
    return jwt.encode(_claims(**over), key, algorithm="RS256")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _hs256_with_public_key(**over) -> str:
    # Algorithm-confusion attempt: HMAC-sign with the RSA public key as secret.
    # PyJWT refuses to encode this itself, so build it by hand.
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps(_claims(**over)).encode())
    sig = hmac.new(PUB_PEM, f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


class FakeRedis:
    def __init__(self):
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.store:
            return None
        self.store[key] = value
        self.ttls[key] = ex
        return True


class RaisingRedis:
    def set(self, *a, **k):
        raise ConnectionError("redis down")


def _pk_row(id=None, deleted_at=None, simpus_wilayah=None, asik_default_alamat=None):
    return SimpleNamespace(
        id=id or uuid.uuid4(), deleted_at=deleted_at,
        simpus_wilayah=simpus_wilayah, asik_default_alamat=asik_default_alamat,
    )


class FakeDB:
    """Just enough Session for the SSO handler: puskesmas lookup by
    simpus_puskesmas_id and user lookup by simpus_user_id (both must bypass the
    soft-delete filter — a soft-deleted row is a revocation), add / flush /
    commit / rollback. `race_winner`: the next Puskesmas insert loses a unique
    race to this row (IntegrityError, the winner becomes visible)."""

    def __init__(self, puskesmas: dict[int, uuid.UUID], users: list[User] | None = None,
                 race_winner=None):
        self.puskesmas = {k: _pk_row(v) for k, v in puskesmas.items()}
        self.users = {u.simpus_user_id: u for u in users or []}
        self.created_puskesmas: list[Puskesmas] = []
        self.cron_configs: list[CronConfig] = []
        self.pending: list = []
        self.commits = 0
        self.rollbacks = 0
        self.race_winner = race_winner
        self.updates: list[tuple[str, dict]] = []  # (compiled SQL, params)

    def scalar(self, stmt):
        entity = stmt.column_descriptions[0]["entity"]
        (value,) = stmt.compile().params.values()
        assert stmt.get_execution_options().get("include_deleted") is True, entity
        if entity is Puskesmas:
            return self.puskesmas.get(value)
        assert entity is User
        return self.users.get(value)

    def add(self, obj):
        self.pending.append(obj)

    def execute(self, stmt):
        compiled = stmt.compile()
        self.updates.append((str(compiled), dict(compiled.params)))

    def flush(self):
        for obj in self.pending:
            if isinstance(obj, Puskesmas) and self.race_winner is not None:
                self.puskesmas[obj.simpus_puskesmas_id] = self.race_winner
                self.race_winner = None
                raise IntegrityError("INSERT", {}, Exception("duplicate simpus_puskesmas_id"))
        for obj in self.pending:
            obj.id = obj.id or uuid.uuid4()
            if isinstance(obj, Puskesmas):
                self.created_puskesmas.append(obj)
                self.puskesmas[obj.simpus_puskesmas_id] = obj
            elif isinstance(obj, CronConfig):
                self.cron_configs.append(obj)
            else:
                self.users[obj.simpus_user_id] = obj
        self.pending.clear()

    def commit(self):
        self.flush()
        self.commits += 1

    def rollback(self):
        self.pending.clear()
        self.rollbacks += 1


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    path = tmp_path / "simpus_sso_public.pem"
    path.write_bytes(PUB_PEM)
    monkeypatch.setattr(settings, "SIMPUS_SSO_PUBLIC_KEY_FILE", str(path))
    simpus_sso._load_key.cache_clear()
    yield path
    simpus_sso._load_key.cache_clear()


@pytest.fixture
def redis(monkeypatch):
    rc = FakeRedis()
    monkeypatch.setattr(auth_route, "redis_client", lambda: rc)
    return rc


@pytest.fixture
def rate_limited(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(
        auth_route, "enforce_sso_rate_limit", lambda req: calls.append(req.url.path)
    )
    return calls


@pytest.fixture(autouse=True)
def enqueued(monkeypatch):
    """asik_alamat.autofill enqueues (never reaches a real broker)."""
    calls: list[uuid.UUID] = []
    monkeypatch.setattr(auth_route, "_enqueue_alamat_autofill", calls.append)
    return calls


@pytest.fixture
def pk_id():
    return uuid.uuid4()


@pytest.fixture
def db(pk_id):
    fake = FakeDB({SIMPUS_PK: pk_id})
    app.dependency_overrides[get_db] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def client(key_file, redis, rate_limited, db):
    return TestClient(app)


def _post(client, token):
    return client.post("/auth/simpus-sso", json={"token": token})


# ───────────────────────────── happy path ─────────────────────────────────────


def test_valid_token_creates_user_and_returns_8h_user_token(client, db, redis, rate_limited, pk_id):
    token = _mint()
    r = _post(client, token)
    assert r.status_code == 200, r.text
    assert rate_limited == ["/auth/simpus-sso"]

    payload = jwt.decode(r.json()["access_token"], settings.JWT_SECRET, algorithms=["HS256"])
    assert payload["typ"] == "user"
    now = datetime.now(UTC).timestamp()
    assert abs(payload["exp"] - (now + 8 * 3600)) < 60

    user = db.users[SIMPUS_USER]
    assert payload["sub"] == str(user.id)
    assert (user.username, user.full_name, user.puskesmas_id) == (
        "adminpkm", "Admin Puskesmas", pk_id,
    )
    assert user.email is None and user.password_hash is None
    jti = jwt.decode(token, options={"verify_signature": False})["jti"]
    assert redis.ttls[f"sso:simpus:jti:{jti}"] == 120


def test_name_falls_back_to_username(client, db):
    assert _post(client, _mint(name="")).status_code == 200
    assert db.users[SIMPUS_USER].full_name == "adminpkm"


def test_existing_user_is_updated(client, db, pk_id):
    new_pk = uuid.uuid4()
    db.puskesmas[88] = _pk_row(new_pk)
    old = User(
        id=uuid.uuid4(), simpus_user_id=SIMPUS_USER, username="old",
        full_name="Old Name", puskesmas_id=pk_id, deleted_at=None,
    )
    db.users[SIMPUS_USER] = old
    r = _post(client, _mint(username="baru", name="Nama Baru", puskesmas_id=88))
    assert r.status_code == 200, r.text
    payload = jwt.decode(r.json()["access_token"], settings.JWT_SECRET, algorithms=["HS256"])
    assert payload["sub"] == str(old.id)  # same row, not a new user
    assert (old.username, old.full_name, old.puskesmas_id) == ("baru", "Nama Baru", new_pk)
    assert len(db.users) == 1


# ───────────────────────────── rejections ─────────────────────────────────────


def test_replayed_jti_rejected(client):
    token = _mint()
    assert _post(client, token).status_code == 200
    r = _post(client, token)
    assert r.status_code == 401
    assert r.json()["detail"] == "Token SIMPUS sudah dipakai."


def test_redis_error_fails_closed(client, db, monkeypatch):
    monkeypatch.setattr(auth_route, "redis_client", lambda: RaisingRedis())
    r = _post(client, _mint())
    assert r.status_code == 503
    assert db.users == {}


@pytest.mark.parametrize("make", [
    pytest.param(lambda: _mint(key=OTHER_PRIV), id="forged-signature"),
    pytest.param(lambda: jwt.encode(_claims(), None, algorithm="none"), id="alg-none"),
    pytest.param(_hs256_with_public_key, id="alg-hs256-confusion"),
    pytest.param(lambda: _mint(iat=1000, exp=1060), id="expired"),
    pytest.param(
        lambda: _mint(exp=int(datetime.now(UTC).timestamp()) - 31), id="expired-past-leeway"
    ),
    pytest.param(lambda: _mint(aud="other-app"), id="wrong-aud"),
    pytest.param(lambda: _mint(iss="evil"), id="wrong-iss"),
    pytest.param(lambda: _mint(jti=_DROP), id="missing-jti"),
    pytest.param(lambda: _mint(exp=_DROP), id="missing-exp"),
    pytest.param(lambda: _mint(jti="not-hex"), id="bad-jti"),
    pytest.param(lambda: _mint(sub="abc"), id="non-numeric-sub"),
    pytest.param(lambda: _mint(puskesmas_id="77"), id="string-puskesmas-id"),
    pytest.param(lambda: _mint(role="3"), id="string-role"),
    pytest.param(lambda: _mint(username=""), id="empty-username"),
    pytest.param(
        lambda: _mint(exp=int(datetime.now(UTC).timestamp()) + 3600), id="lifetime-too-long"
    ),
    pytest.param(lambda: "not.a.jwt", id="garbage"),
])
def test_invalid_tokens_rejected_401(client, db, make):
    r = _post(client, make())
    assert r.status_code == 401, r.text
    assert db.users == {}


def test_role_not_admin_puskesmas_forbidden(client, db):
    r = _post(client, _mint(role=2))
    assert r.status_code == 403
    assert db.users == {}


def test_unmapped_puskesmas_without_name_claim_forbidden(client, db):
    # Older SIDAK-BE (no allowlist check, no puskesmas_name claim): never provision.
    r = _post(client, _mint(puskesmas_id=999))
    assert r.status_code == 403
    assert r.json()["detail"] == "Puskesmas belum terhubung ke CKG Bot"
    assert db.users == {} and db.created_puskesmas == [] and db.cron_configs == []


@pytest.mark.parametrize("name", ["", "   ", None])
def test_blank_name_claim_counts_as_absent(client, db, name):
    r = _post(client, _mint(puskesmas_id=999, puskesmas_name=name))
    assert r.status_code == 403
    assert r.json()["detail"] == "Puskesmas belum terhubung ke CKG Bot"
    assert db.created_puskesmas == []


@pytest.mark.parametrize("name", [123, ["Puskesmas"], True])
def test_non_string_name_claim_is_invalid_token(client, db, name):
    r = _post(client, _mint(puskesmas_id=999, puskesmas_name=name))
    assert r.status_code == 401
    assert db.created_puskesmas == [] and db.users == {}


# ─────────────────────────── auto-provisioning ────────────────────────────────


def test_auto_provision_creates_puskesmas_and_disabled_cron(client, db):
    r = _post(client, _mint(puskesmas_id=500, puskesmas_name="  Puskesmas Uji  "))
    assert r.status_code == 200, r.text
    (pk,) = db.created_puskesmas
    assert (pk.name, pk.simpus_puskesmas_id) == ("Puskesmas Uji", 500)
    (cfg,) = db.cron_configs
    assert cfg.puskesmas_id == pk.id
    assert (cfg.hour, cfg.minute, cfg.enabled) == (20, 0, False)
    assert (cfg.merge_mode, cfg.sync_mode, cfg.create_new) == (
        CronMergeMode.NORMAL, CronSyncMode.OFF, False,
    )
    # next_run_at: the next 20:00 WIB, as the admin create route computes it.
    local = cfg.next_run_at.astimezone(ZoneInfo("Asia/Jakarta"))
    assert (local.hour, local.minute) == (20, 0)
    assert timedelta(0) < cfg.next_run_at - datetime.now(UTC) <= timedelta(days=1)
    # Puskesmas + cron config committed together, before the user row.
    assert db.commits == 2
    assert db.users[SIMPUS_USER].puskesmas_id == pk.id


def test_second_launch_reuses_provisioned_puskesmas(client, db):
    assert _post(client, _mint(puskesmas_id=500, puskesmas_name="Puskesmas Uji")).status_code == 200
    assert _post(client, _mint(puskesmas_id=500, puskesmas_name="Nama Lain")).status_code == 200
    assert len(db.created_puskesmas) == 1 and len(db.cron_configs) == 1
    assert db.created_puskesmas[0].name == "Puskesmas Uji"


def test_long_name_claim_is_cut_to_200(client, db):
    r = _post(client, _mint(puskesmas_id=500, puskesmas_name="P" * 300))
    assert r.status_code == 200, r.text
    assert db.created_puskesmas[0].name == "P" * 200


def test_existing_puskesmas_is_not_reprovisioned(client, db, pk_id):
    r = _post(client, _mint(puskesmas_name="Apa Saja"))
    assert r.status_code == 200, r.text
    assert db.created_puskesmas == [] and db.cron_configs == []
    assert db.users[SIMPUS_USER].puskesmas_id == pk_id


def test_revoked_puskesmas_forbidden_and_never_recreated(client, db, pk_id):
    db.puskesmas[SIMPUS_PK].deleted_at = datetime.now(UTC)
    r = _post(client, _mint(puskesmas_name="Puskesmas Uji"))
    assert r.status_code == 403
    assert r.json()["detail"] == "Akses CKG Bot untuk puskesmas ini telah dicabut."
    assert db.created_puskesmas == [] and db.cron_configs == [] and db.users == {}


def test_provision_race_uses_winner_row(client, pk_id):
    winner = _pk_row()
    racing = FakeDB({}, race_winner=winner)
    app.dependency_overrides[get_db] = lambda: racing
    r = _post(client, _mint(puskesmas_id=500, puskesmas_name="Puskesmas Uji"))
    assert r.status_code == 200, r.text
    assert racing.rollbacks == 1
    assert racing.created_puskesmas == [] and racing.cron_configs == []
    assert racing.users[SIMPUS_USER].puskesmas_id == winner.id


def test_provision_race_winner_revoked_is_forbidden(client):
    racing = FakeDB({}, race_winner=_pk_row(deleted_at=datetime.now(UTC)))
    app.dependency_overrides[get_db] = lambda: racing
    r = _post(client, _mint(puskesmas_id=500, puskesmas_name="Puskesmas Uji"))
    assert r.status_code == 403
    assert racing.users == {}


def test_soft_deleted_user_forbidden(client, db, pk_id):
    revoked = User(
        id=uuid.uuid4(), simpus_user_id=SIMPUS_USER, username="adminpkm",
        full_name="Admin", puskesmas_id=pk_id, deleted_at=datetime.now(UTC),
    )
    db.users[SIMPUS_USER] = revoked
    r = _post(client, _mint(name="Should Not Apply"))
    assert r.status_code == 403
    assert revoked.full_name == "Admin" and db.commits == 0


def test_missing_key_file_returns_503(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "SIMPUS_SSO_PUBLIC_KEY_FILE", str(tmp_path / "nope.pem"))
    simpus_sso._load_key.cache_clear()
    assert _post(client, _mint()).status_code == 503


def test_unset_key_file_returns_503(client, monkeypatch):
    monkeypatch.setattr(settings, "SIMPUS_SSO_PUBLIC_KEY_FILE", None)
    assert _post(client, _mint()).status_code == 503


def test_key_is_cached_after_first_read(client, key_file):
    assert _post(client, _mint()).status_code == 200
    key_file.unlink()
    assert _post(client, _mint()).status_code == 200


def test_password_login_disabled():
    r = TestClient(app).post("/auth/login", json={"email": "a@b.com", "password": "x"})
    assert r.status_code == 403
    assert r.json()["detail"] == "Login petugas hanya lewat SIMPUS."


def test_sso_rate_limit_keys_on_client_ip(monkeypatch):
    from app.core import rate_limit

    seen: list[tuple] = []
    monkeypatch.setattr(
        rate_limit, "_fixed_window_counts", lambda keys, window: seen.append(keys) or (31,)
    )
    monkeypatch.setattr(rate_limit, "_client_ip", lambda req: "203.0.113.5")
    with pytest.raises(Exception) as ei:
        rate_limit.enforce_sso_rate_limit(SimpleNamespace())
    assert ei.value.status_code == 429
    assert seen == [("rl:sso:ip:203.0.113.5",)]


# ───────────────────── real Postgres (self-skip) ──────────────────────────────


def _db_available() -> bool:
    try:
        from app.database import engine

        with engine.connect() as conn:
            conn.execute(sa.text("SELECT simpus_user_id FROM users LIMIT 1"))
            conn.execute(sa.text("SELECT simpus_puskesmas_id FROM puskesmas LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def real_db():
    if not _db_available():
        pytest.skip("Postgres (migrated to 0043) not reachable")
    from app.database import SessionLocal, engine

    conn = engine.connect()
    trans = conn.begin()
    # create_savepoint: the code under test commits / rolls back (unique-conflict
    # path); those act on a SAVEPOINT so the outer transaction still rolls back.
    session = SessionLocal(bind=conn, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture
def real_client(real_db, key_file, redis, rate_limited):
    app.dependency_overrides[get_db] = lambda: real_db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _seed_pk(db, simpus_id):
    pk = Puskesmas(name=f"uji-sso-{uuid.uuid4()}", simpus_puskesmas_id=simpus_id)
    db.add(pk)
    db.flush()
    return pk


# Unlikely-to-collide ids for rows inserted inside the rolled-back transaction.
_DB_PK = 2_000_000_001
_DB_USER = 2_000_000_002


def test_sso_create_update_revoke_db(real_client, real_db):
    pk = _seed_pk(real_db, _DB_PK)
    r = _post(real_client, _mint(sub=str(_DB_USER), puskesmas_id=_DB_PK))
    assert r.status_code == 200, r.text
    row = real_db.execute(
        sa.select(User.id, User.username, User.full_name, User.puskesmas_id, User.email)
        .where(User.simpus_user_id == _DB_USER)
    ).one()
    assert (row.username, row.full_name, row.puskesmas_id, row.email) == (
        "adminpkm", "Admin Puskesmas", pk.id, None,
    )

    pk2 = _seed_pk(real_db, _DB_PK - 1)
    r = _post(real_client, _mint(sub=str(_DB_USER), puskesmas_id=_DB_PK - 1, name="Baru"))
    assert r.status_code == 200, r.text
    row2 = real_db.execute(
        sa.select(User.id, User.full_name, User.puskesmas_id).where(User.simpus_user_id == _DB_USER)
    ).one()
    assert (row2.id, row2.full_name, row2.puskesmas_id) == (row.id, "Baru", pk2.id)

    # /auth/me works for an SSO user (email null, username set).
    token = r.json()["access_token"]
    me = real_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    assert me.json()["email"] is None and me.json()["username"] == "adminpkm"

    real_db.execute(
        sa.update(User).where(User.id == row.id).values(deleted_at=sa.func.now())
    )
    real_db.flush()
    assert _post(real_client, _mint(sub=str(_DB_USER), puskesmas_id=_DB_PK)).status_code == 403


def test_sso_unmapped_or_deleted_puskesmas_db(real_client, real_db):
    r = _post(real_client, _mint(puskesmas_id=_DB_PK))
    assert r.status_code == 403
    assert r.json()["detail"] == "Puskesmas belum terhubung ke CKG Bot"
    pk = _seed_pk(real_db, _DB_PK)
    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk.id).values(deleted_at=sa.func.now())
    )
    real_db.flush()
    # Revoked: refused even with a name claim, and no second row is created.
    r = _post(real_client, _mint(puskesmas_id=_DB_PK, puskesmas_name="Puskesmas Baru"))
    assert r.status_code == 403
    assert r.json()["detail"] == "Akses CKG Bot untuk puskesmas ini telah dicabut."
    n = real_db.scalar(
        sa.select(sa.func.count()).select_from(Puskesmas)
        .where(Puskesmas.simpus_puskesmas_id == _DB_PK)
        .execution_options(include_deleted=True)
    )
    assert n == 1


def test_sso_auto_provision_db(real_client, real_db):
    r = _post(real_client, _mint(
        sub=str(_DB_USER), puskesmas_id=_DB_PK, puskesmas_name="Puskesmas Uji Provisi",
    ))
    assert r.status_code == 200, r.text
    pk_id, name = real_db.execute(
        sa.select(Puskesmas.id, Puskesmas.name).where(Puskesmas.simpus_puskesmas_id == _DB_PK)
    ).one()
    assert name == "Puskesmas Uji Provisi"
    cfg = real_db.execute(
        sa.select(
            CronConfig.hour, CronConfig.minute, CronConfig.enabled, CronConfig.merge_mode,
            CronConfig.sync_mode, CronConfig.create_new, CronConfig.lookback_days,
            CronConfig.target_offset_days,
        ).where(CronConfig.puskesmas_id == pk_id)
    ).one()
    assert tuple(cfg) == (
        20, 0, False, CronMergeMode.NORMAL, CronSyncMode.OFF, False, 3, 0,
    )
    user_pk = real_db.scalar(sa.select(User.puskesmas_id).where(User.simpus_user_id == _DB_USER))
    assert user_pk == pk_id


def test_cron_simpus_step_fails_fast_when_unlinked_or_unconfigured_db(real_db, monkeypatch):
    from app.models.cron_config import CronSourceScope
    from app.models.cron_run import CronRun, CronRunStatus, CronStep
    from app.tasks import cron as cron_mod
    from app.tasks import simpus as simpus_task

    def _no_enqueue(*a, **k):
        raise AssertionError("SIMPUS step enqueued without a usable configuration")

    monkeypatch.setattr(cron_mod, "SessionLocal", lambda: real_db)
    monkeypatch.setattr(cron_mod, "_redis", lambda: SimpleNamespace(get=lambda k: None))
    monkeypatch.setattr(cron_mod, "_dispatch_child", _no_enqueue)
    monkeypatch.setattr(settings, "SIMPUS_API_URL", "https://sidak.example.id/api")
    monkeypatch.setattr(settings, "SIMPUS_PULL_USERNAME", "ckg-ai")
    monkeypatch.setattr(settings, "SIMPUS_PULL_TOKEN", "f" * 64)

    def run_for(pk):
        run = CronRun(
            puskesmas_id=pk.id, target_date=date(2026, 12, 1),
            source_scope=CronSourceScope.BOTH, status=CronRunStatus.PENDING,
        )
        real_db.add(run)
        real_db.flush()
        run_id = run.id
        cron_mod.advance.run(str(run_id), CronStep.SIMPUS.value)
        return real_db.execute(
            sa.select(CronRun.status, CronRun.failed_step, CronRun.error_message)
            .where(CronRun.id == run_id)
        ).one()

    assert tuple(run_for(_seed_pk(real_db, None))) == (
        CronRunStatus.FAILED, CronStep.SIMPUS, simpus_task.NOT_LINKED_MSG,
    )
    monkeypatch.setattr(settings, "SIMPUS_PULL_TOKEN", None)
    assert tuple(run_for(_seed_pk(real_db, _DB_PK))) == (
        CronRunStatus.FAILED, CronStep.SIMPUS, simpus_task.NOT_CONFIGURED_MSG,
    )
