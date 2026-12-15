"""SIMPUS -> CKG Bot SSO (POST /auth/simpus-sso) and the SIMPUS pull persisting
puskesmas.simpus_puskesmas_id.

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
from datetime import UTC, date, datetime
from types import SimpleNamespace

import httpx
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
from app.integrations.simpus import fetch_ckg_pull
from app.main import app
from app.models.puskesmas import Puskesmas
from app.models.user import User
from app.tasks import simpus as simpus_task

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


class FakeDB:
    """Just enough Session for the SSO handler: puskesmas lookup by
    simpus_puskesmas_id, user lookup by simpus_user_id (must bypass the
    soft-delete filter), add / flush / commit."""

    def __init__(self, puskesmas: dict[int, uuid.UUID], users: list[User] | None = None):
        self.puskesmas = puskesmas
        self.users = {u.simpus_user_id: u for u in users or []}
        self.pending: list[User] = []
        self.commits = 0

    def scalar(self, stmt):
        entity = stmt.column_descriptions[0]["entity"]
        (value,) = stmt.compile().params.values()
        if entity is Puskesmas:
            return self.puskesmas.get(value)
        assert entity is User
        assert stmt.get_execution_options().get("include_deleted") is True
        return self.users.get(value)

    def add(self, obj):
        self.pending.append(obj)

    def flush(self):
        for obj in self.pending:
            obj.id = obj.id or uuid.uuid4()
            self.users[obj.simpus_user_id] = obj
        self.pending.clear()

    def commit(self):
        self.flush()
        self.commits += 1

    def rollback(self):
        self.pending.clear()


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
    db.puskesmas[88] = new_pk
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


def test_unmapped_puskesmas_forbidden(client, db):
    r = _post(client, _mint(puskesmas_id=999))
    assert r.status_code == 403
    assert r.json()["detail"] == "Puskesmas belum terhubung ke CKG Bot"
    assert db.users == {}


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


# ─────────────────── SIMPUS pull: simpus_puskesmas_id ─────────────────────────


def _pull_response(**extra):
    def handler(_req):
        return httpx.Response(200, json={"error": False, "data": [], **extra})
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("extra,expected", [
    ({"id_puskesmas": 77}, 77),
    ({}, None),  # older SIDAK-BE without the field
    ({"id_puskesmas": "77"}, None),
    ({"id_puskesmas": True}, None),
])
def test_fetch_reads_id_puskesmas(extra, expected):
    with _pull_response(**extra) as c:
        _items, pid = fetch_ckg_pull("https://h/api", "u", "t", date(2026, 1, 1), date(2026, 1, 1), client=c)
    assert pid == expected


class _PullDB:
    def __init__(self, current, fail=False):
        self.p = SimpleNamespace(
            id=uuid.uuid4(), simpus_api_url="https://h/api", simpus_cred=b"x",
            simpus_puskesmas_id=current,
        )
        self.fail = fail
        self.executed: list = []
        self.commits = 0
        self.rollbacks = 0

    def scalar(self, _stmt):
        return self.p

    def execute(self, stmt):
        if self.fail:
            raise IntegrityError("UPDATE", {}, Exception("duplicate key"))
        self.executed.append(stmt)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


def _run_pull(monkeypatch, current, reported, fail=False):
    fake = _PullDB(current, fail=fail)
    monkeypatch.setattr(simpus_task, "SessionLocal", lambda: fake)
    monkeypatch.setattr(simpus_task, "decrypt_cred", lambda _c: {"email": "u", "password": "t"})
    monkeypatch.setattr(simpus_task, "fetch_ckg_pull", lambda *a, **k: ([], reported))
    monkeypatch.setattr(simpus_task, "store_visits", lambda *a, **k: {"stored": 0})
    out = simpus_task.pull(str(fake.p.id), "2026-01-01", "2026-01-01")
    return fake, out


def test_pull_sets_simpus_puskesmas_id_when_null(monkeypatch):
    fake, out = _run_pull(monkeypatch, current=None, reported=77)
    assert out["stored"] == 0
    (stmt,) = fake.executed
    sql = str(stmt.compile())
    assert sql.startswith("UPDATE puskesmas")
    assert "simpus_puskesmas_id IS NULL" in sql and "deleted_at IS NULL" in sql
    assert 77 in stmt.compile().params.values()
    assert fake.commits == 1


def test_pull_does_not_overwrite_different_value(monkeypatch, caplog):
    fake, out = _run_pull(monkeypatch, current=55, reported=77)
    assert out["stored"] == 0
    assert fake.executed == []
    assert "not overwriting" in caplog.text


@pytest.mark.parametrize("current,reported", [(77, 77), (None, None), (55, None)])
def test_pull_noop_when_same_or_absent(monkeypatch, current, reported):
    fake, _ = _run_pull(monkeypatch, current=current, reported=reported)
    assert fake.executed == []


def test_pull_unique_conflict_logged_and_pull_succeeds(monkeypatch, caplog):
    fake, out = _run_pull(monkeypatch, current=None, reported=77, fail=True)
    assert out["stored"] == 0
    assert fake.rollbacks == 1
    assert "already belongs to another puskesmas" in caplog.text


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
    assert _post(real_client, _mint(puskesmas_id=_DB_PK)).status_code == 403
    pk = _seed_pk(real_db, _DB_PK)
    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk.id).values(deleted_at=sa.func.now())
    )
    real_db.flush()
    assert _post(real_client, _mint(puskesmas_id=_DB_PK)).status_code == 403


def test_record_simpus_puskesmas_id_db(real_db):
    a = _seed_pk(real_db, None)
    b = _seed_pk(real_db, _DB_PK)

    def stored(pk):
        return real_db.scalar(
            sa.select(Puskesmas.simpus_puskesmas_id).where(Puskesmas.id == pk.id)
        )

    simpus_task.record_simpus_puskesmas_id(real_db, a.id, None, _DB_PK - 5)
    assert stored(a) == _DB_PK - 5
    simpus_task.record_simpus_puskesmas_id(real_db, a.id, _DB_PK - 5, _DB_PK - 6)
    assert stored(a) == _DB_PK - 5  # different value never overwritten
    c = _seed_pk(real_db, None)
    simpus_task.record_simpus_puskesmas_id(real_db, c.id, None, _DB_PK)  # b owns it
    assert stored(c) is None
    assert stored(b) == _DB_PK
