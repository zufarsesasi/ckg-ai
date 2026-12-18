"""Adversarial tests for the pentest-hardening changes.

Each block attacks one fix the way an external tester would, then confirms the
guard holds at the boundary. No DB needed; Redis is faked where touched.
"""

import os
import re
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

# conftest stubs the required env before app import.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://ckg:ckg@localhost:5432/ckg_test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")


# ───────────────────────── merge date-range DoS cap ──────────────────────────

from app.schemas.merge_job import MAX_MERGE_RANGE_DAYS, MergeStart  # noqa: E402


def test_merge_range_within_cap_ok():
    base = date(2025, 1, 1)
    m = MergeStart(date_from=base, date_to=base + timedelta(days=MAX_MERGE_RANGE_DAYS - 1))
    assert m.date_from is not None


def test_merge_range_exactly_at_cap_ok():
    base = date(2025, 1, 1)
    # span == MAX (inclusive) is allowed; span == MAX+1 is not.
    MergeStart(date_from=base, date_to=base + timedelta(days=MAX_MERGE_RANGE_DAYS - 1))


def test_merge_range_over_cap_rejected():
    base = date(1900, 1, 1)
    with pytest.raises(ValidationError, match="date range too large"):
        MergeStart(date_from=base, date_to=date(2100, 1, 1))


def test_merge_range_one_over_cap_rejected():
    base = date(2025, 1, 1)
    with pytest.raises(ValidationError, match="date range too large"):
        MergeStart(date_from=base, date_to=base + timedelta(days=MAX_MERGE_RANGE_DAYS))


def test_merge_single_date_unaffected():
    MergeStart(date=date(2025, 6, 1))
    MergeStart()  # defaults to today server-side


def test_merge_reversed_range_rejected():
    with pytest.raises(ValidationError, match="must be <="):
        MergeStart(date_from=date(2025, 6, 2), date_to=date(2025, 6, 1))


# ───────────────────── SSRF: puskesmas epus/asik base domain ──────────────────

from app.schemas.puskesmas import PuskesmasCreate, _validate_base_url  # noqa: E402


@pytest.mark.parametrize("good", ["sik.kemkes.go.id", "epuskesmas.example.com", "a.b.c.id"])
def test_puskesmas_url_public_domain_ok(good):
    assert _validate_base_url(good) == good


@pytest.mark.parametrize(
    "bad",
    [
        "169.254.169.254",          # link-local / cloud metadata (IPv4 literal)
        "127.0.0.1",                # loopback literal
        "10.0.0.5",                 # private literal
        "localhost",                # no-dot internal
        "metadata.google.internal", # GCP metadata
        "vault.internal",           # intranet suffix
        "host.local",               # mDNS / k8s
        "https://evil.com",         # scheme included
        "evil.com/login",           # path included
        "evil.com:8080",            # port included
        "foo .com",                 # space
        "",                         # empty
    ],
)
def test_puskesmas_url_ssrf_and_malformed_rejected(bad):
    with pytest.raises(ValueError):
        _validate_base_url(bad)


def test_puskesmas_create_rejects_internal_url():
    with pytest.raises(ValidationError):
        PuskesmasCreate(name="x", epus_url="metadata.google.internal")


# ───────────────────────── SSRF: LLM base_url (full URL) ──────────────────────

from app.schemas.llm import LlmConfigCreate, _validate_llm_base_url  # noqa: E402


@pytest.mark.parametrize(
    "good",
    [
        "https://api.openai.com/v1",
        "http://local.juxtalabs.io/v1",   # 'local' in name but public .io TLD
        "https://riset.ai",
        "https://8.8.8.8/v1",             # public IP literal is allowed
    ],
)
def test_llm_base_url_public_ok(good):
    assert _validate_llm_base_url(good) == good


@pytest.mark.parametrize(
    "bad",
    [
        "file:///etc/passwd",                 # local file read
        "gopher://127.0.0.1:6379/_",          # redis via gopher
        "ftp://internal/x",                   # non-http scheme
        "http://169.254.169.254/latest/meta", # cloud metadata
        "http://127.0.0.1:11434/v1",          # loopback (local ollama)
        "http://10.1.2.3/v1",                 # private
        "http://192.168.1.1/v1",              # private
        "http://[::1]/v1",                    # IPv6 loopback
        "http://localhost/v1",                # blocked host
        "http://metadata.google.internal/",   # metadata host
        "http://db.internal/v1",              # intranet suffix
        "api.openai.com/v1",                  # no scheme
        "",                                    # empty
    ],
)
def test_llm_base_url_ssrf_rejected(bad):
    with pytest.raises(ValueError):
        _validate_llm_base_url(bad)


def test_llm_config_create_rejects_metadata_url():
    with pytest.raises(ValidationError):
        LlmConfigCreate(model="gpt-4o", base_url="http://169.254.169.254/v1", api_key="k")


@pytest.mark.parametrize(
    "bypass",
    [
        "http://2130706433/v1",            # decimal-encoded 127.0.0.1
        "http://0x7f000001/v1",            # hex-encoded 127.0.0.1
        "http://0177.0.0.1/v1",            # octal-encoded 127.0.0.1
        "http://127.1/v1",                 # short-form 127.0.0.1
        "http://[::ffff:127.0.0.1]/v1",    # IPv4-mapped IPv6 loopback
        "http://[::ffff:169.254.169.254]/", # IPv4-mapped IPv6 metadata
    ],
)
def test_llm_base_url_ip_encoding_bypasses_rejected(bypass):
    # These all resolve to loopback/link-local but evade a naive ip_address()
    # check — inet_aton + ipv4_mapped normalization must catch them.
    with pytest.raises(ValueError):
        _validate_llm_base_url(bypass)


# ─────────────────── X-Forwarded-For client-IP de-spoofing ────────────────────

from app.core import rate_limit  # noqa: E402


def _req(xff=None, peer="203.0.113.9"):
    headers = {}
    if xff is not None:
        headers["x-forwarded-for"] = xff
    return SimpleNamespace(
        headers=SimpleNamespace(get=headers.get),
        client=SimpleNamespace(host=peer),
    )


def test_xff_one_proxy_takes_rightmost(monkeypatch):
    # nginx appends the real client last; a spoofed prefix must be ignored.
    monkeypatch.setattr(rate_limit.settings, "TRUSTED_PROXY_COUNT", 1)
    assert rate_limit._client_ip(_req("1.1.1.1, 2.2.2.2")) == "2.2.2.2"
    assert rate_limit._client_ip(_req("9.9.9.9")) == "9.9.9.9"
    assert rate_limit._client_ip(_req(None, peer="8.8.8.8")) == "8.8.8.8"


def test_xff_spoof_attempt_cannot_win(monkeypatch):
    monkeypatch.setattr(rate_limit.settings, "TRUSTED_PROXY_COUNT", 1)
    # Attacker stuffs many fake entries; nginx still appends the true peer last.
    spoof = "evil, 1.2.3.4, 5.6.7.8, 6.6.6.6, 10.0.0.1"
    assert rate_limit._client_ip(_req(spoof)) == "10.0.0.1"


def test_xff_zero_proxies_ignores_header(monkeypatch):
    monkeypatch.setattr(rate_limit.settings, "TRUSTED_PROXY_COUNT", 0)
    assert rate_limit._client_ip(_req("1.1.1.1, 2.2.2.2", peer="8.8.8.8")) == "8.8.8.8"


def test_xff_two_proxies_indexes_from_right(monkeypatch):
    monkeypatch.setattr(rate_limit.settings, "TRUSTED_PROXY_COUNT", 2)
    assert rate_limit._client_ip(_req("client, cdn")) == "client"
    assert rate_limit._client_ip(_req("a, b, c")) == "b"
    # Fewer entries than trusted hops → fall back to socket peer, never a guess.
    assert rate_limit._client_ip(_req("only-one", peer="8.8.8.8")) == "8.8.8.8"


# ──────────────────────────── JWT revocation ─────────────────────────────────

from app.core import token_revocation as tr  # noqa: E402


class _FakeRedis:
    def __init__(self):
        self.store: dict[str, str] = {}

    def set(self, k, v, ex=None):
        self.store[k] = str(v)
        return True

    def mget(self, keys):
        return [self.store.get(k) for k in keys]


class _FailingRedis:
    def set(self, *a, **k):
        raise ConnectionError("redis down")

    def mget(self, *a, **k):
        raise ConnectionError("redis down")


def _payload(jti="j1", typ="user", sub="u1", iat=1000):
    return {"jti": jti, "typ": typ, "sub": sub, "iat": iat}


def test_fresh_token_not_revoked(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(tr, "redis_client", lambda: fake)
    assert tr.is_revoked(_payload()) is False


def test_logout_denylists_single_token(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(tr, "redis_client", lambda: fake)
    p = _payload(jti="abc")
    tr.revoke_token("abc", exp_ts=tr._now_ts() + 3600)
    assert tr.is_revoked(p) is True
    # A different token (different jti) for the same user stays valid.
    assert tr.is_revoked(_payload(jti="xyz")) is False


def test_revoke_all_invalidates_old_tokens_only(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(tr, "redis_client", lambda: fake)
    import uuid
    uid = uuid.uuid4()
    cutoff = tr._now_ts()
    tr.revoke_all_for("user", uid)
    old = _payload(jti="o", typ="user", sub=str(uid), iat=cutoff - 10)
    new = _payload(jti="n", typ="user", sub=str(uid), iat=cutoff + 10)
    assert tr.is_revoked(old) is True       # issued before password change
    assert tr.is_revoked(new) is False      # issued after → still valid
    # Different user is unaffected.
    assert tr.is_revoked(_payload(sub="other", iat=cutoff - 10)) is False


def test_token_without_jti_still_cutoff_checked(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(tr, "redis_client", lambda: fake)
    import uuid
    uid = uuid.uuid4()
    tr.revoke_all_for("admin", uid)
    p = {"typ": "admin", "sub": str(uid), "iat": tr._now_ts() - 5}  # legacy token, no jti
    assert tr.is_revoked(p) is True


def test_revocation_fails_open_on_redis_error(monkeypatch):
    monkeypatch.setattr(tr, "redis_client", lambda: _FailingRedis())
    # Must not lock everyone out if Redis is unreachable.
    assert tr.is_revoked(_payload()) is False
    tr.revoke_token("j", exp_ts=tr._now_ts() + 60)  # must not raise
    import uuid
    tr.revoke_all_for("user", uuid.uuid4())          # must not raise


def test_revoke_token_past_exp_clamps_ttl(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(tr, "redis_client", lambda: fake)
    tr.revoke_token("j", exp_ts=tr._now_ts() - 999)  # already expired → ttl>=1, no crash
    assert fake.store.get("jwt:bl:j") == "1"


# ───────── payload / parameter tampering (Network-tab editing the request) ────

import uuid as _uuid  # noqa: E402

from app.api.pagination import MAX_PAGE_SIZE, PageParams  # noqa: E402


def test_pagination_size_cannot_be_inflated():
    # Attacker edits ?size=999999 to mass-extract / DoS — must be rejected.
    PageParams(page=1, size=MAX_PAGE_SIZE)  # boundary OK
    for bad in (MAX_PAGE_SIZE + 1, 10_000, 1_000_000):
        with pytest.raises(ValidationError):
            PageParams(page=1, size=bad)
    for bad in (0, -1):  # page/size must be >= 1
        with pytest.raises(ValidationError):
            PageParams(page=bad, size=20)
        with pytest.raises(ValidationError):
            PageParams(page=1, size=bad)


def test_job_start_schemas_drop_server_owned_and_unknown_fields():
    # Attacker adds tenant/identity/status fields to the body hoping they're
    # written. Pydantic (extra='ignore') must drop everything not declared.
    from app.schemas.scrape_job import ScrapeStart
    from app.schemas.sync_job import SyncStart

    attack = {
        "headless": True,
        "puskesmas_id": str(_uuid.uuid4()),       # try to override tenant
        "patient_id": str(_uuid.uuid4()),
        "triggered_by_id": str(_uuid.uuid4()),    # try to forge the triggerer
        "triggered_by_type": "ADMIN",
        "status": "SUCCEEDED",                     # try to pre-set state
        "scraped_count": 999999,
        "is_admin": True,
        "evil": "x",
    }
    assert set(ScrapeStart.model_validate({**attack, "date": None}).model_dump()) == {
        "date",
        "headless",
    }
    assert set(SyncStart.model_validate(attack).model_dump()) == {"headless"}


def test_merge_start_only_exposes_date_and_force():
    m = MergeStart.model_validate(
        {"date": "2025-06-01", "force": True, "puskesmas_id": str(_uuid.uuid4()), "status": "X"}
    )
    assert set(m.model_dump()) == {"date", "date_from", "date_to", "force"}


def test_usercreate_ignores_privilege_escalation_fields():
    from app.schemas.user import UserCreate

    m = UserCreate.model_validate(
        {
            "email": "a@b.com",
            "password": "password123",
            "full_name": "X",
            "puskesmas_id": str(_uuid.uuid4()),
            "is_admin": True,        # no such field → dropped
            "scope": "internal",     # cannot self-assign admin scope
            "password_hash": "$2b$forged",
            "deleted_at": None,
        }
    )
    d = m.model_dump()
    assert "is_admin" not in d
    assert "scope" not in d
    assert "password_hash" not in d
    assert "deleted_at" not in d


# ───────────────────── production secret-strength guard ───────────────────────

from app.config import Settings  # noqa: E402

_STRONG_JWT = "x" * 48
_VALID_FERNET = Fernet.generate_key().decode()


def _settings(**over):
    base = dict(
        APP_ENV="production",
        DATABASE_URL="postgresql+psycopg://ckg:ckg@localhost:5432/ckg",
        REDIS_URL="redis://localhost:6379/0",
        ADMIN_EMAIL="a@b.com",
        ADMIN_PASSWORD="pw",
        JWT_SECRET=_STRONG_JWT,
        CRED_ENCRYPTION_KEY=_VALID_FERNET,
    )
    base.update(over)
    return Settings(_env_file=None, **base)


def test_production_strong_secrets_ok():
    s = _settings()
    assert s.is_production


def test_production_short_jwt_rejected():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _settings(JWT_SECRET="too-short")


def test_production_placeholder_jwt_rejected():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _settings(JWT_SECRET="replace-with-32-byte-random-secret-string-here")


def test_production_invalid_fernet_rejected():
    with pytest.raises(ValidationError, match="CRED_ENCRYPTION_KEY"):
        _settings(CRED_ENCRYPTION_KEY="not-a-valid-fernet-key")


# ───── read-only roles least privilege: prod token's reachable surface ──────────

from fastapi import HTTPException  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402

from app.api import deps  # noqa: E402
from app.api.routes import merge as _merge  # noqa: E402
from app.api.routes import patients as _patients  # noqa: E402
from app.api.routes import scrape as _scrape  # noqa: E402
from app.api.routes import sync as _sync  # noqa: E402

# Deps that accept a prod-scope admin token (the external dashboard pool).
_PROD_DATA_DEPS = {
    deps.get_dashboard_admin_id,
    deps.get_dashboard_principal,
    deps.get_current_prod_admin_id,
}

# The COMPLETE set a prod token may reach: the read-only dashboard endpoints +
# the prod session check. If a new endpoint appears here, it was accidentally
# exposed to the external team — this test fails until it's deliberate.
_EXPECTED_PROD_SURFACE = {
    "GET /puskesmas",
    "GET /puskesmas/{id}",
    "GET /merge-conflicts/summary",
    "DELETE /merge-conflicts/cache",
    # Patient list + detail (read-only) for the dashboard's Patients page.
    # decrypt / asik-preview are POST by convention (PII rides in the body, never
    # the URL) but mutate nothing — they only read + decrypt / convert.
    "GET /patients",
    "GET /patients/{id}",
    "POST /patients/{id}/decrypt",
    "POST /patients/{id}/asik-preview",
    # Sync-job list (read-only) for the dashboard's sync-progress page.
    "GET /sync/jobs",
    "GET /prod/auth/me",
}


def _dep_calls(dependant):
    out = set()
    for sub in dependant.dependencies:
        if sub.call is not None:
            out.add(sub.call)
        out |= _dep_calls(sub)
    return out


def _api_routes(routes, prefix: str = "", deps_above: frozenset = frozenset()):
    # FastAPI >=0.16x keeps include_router() lazy: app.routes holds
    # _IncludedRouter wrappers, not the APIRoutes. Walk into them (with their
    # prefix + router-level deps) or this guard silently sees an empty surface.
    for route in routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route, deps_above
        elif hasattr(route, "original_router"):
            ctx = route.include_context
            extra = frozenset(d.dependency for d in ctx.dependencies)
            yield from _api_routes(
                route.original_router.routes, prefix + ctx.prefix, deps_above | extra
            )


def _prod_reachable_surface() -> set[str]:
    surface: set[str] = set()
    for path, route, router_deps in _api_routes(app.routes):
        if (_dep_calls(route.dependant) | router_deps) & _PROD_DATA_DEPS:
            for m in route.methods:
                if m in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    surface.add(f"{m} {path}")
    return surface


def test_route_walker_sees_the_app():
    # Guard the guard: an empty walk would make the allowlist test vacuous.
    assert sum(1 for _ in _api_routes(app.routes)) > 50


def test_prod_token_data_surface_is_exactly_the_allowlist():
    # Default-deny: every endpoint NOT on the allowlist must reject a prod token.
    assert _prod_reachable_surface() == _EXPECTED_PROD_SURFACE


# POSTs reachable by prod that mutate NO patient/business data: patient decrypt /
# asik-preview are read-only in effect; POST only so PII travels in the request
# body, never the URL / query / access logs.
_PROD_WRITE_EXCEPTIONS = {
    "POST /patients/{id}/decrypt",
    "POST /patients/{id}/asik-preview",
}


def test_prod_surface_is_read_only_or_cache_clear():
    # No data mutation reachable: only GETs, plus DELETE on derived /cache keys,
    # plus the explicitly-allowlisted read-only POSTs.
    for entry in _prod_reachable_surface():
        if entry in _PROD_WRITE_EXCEPTIONS:
            continue
        method, path = entry.split(" ", 1)
        assert method in {"GET", "DELETE"}, f"prod can mutate via {entry}"
        if method == "DELETE":
            assert path.endswith("/cache"), f"prod DELETE on real resource: {entry}"


# Deps that accept a puskesmas-user token. Users are READ-ONLY: every action
# (start / cancel scrape, merge, sync, ASIK registration; set / clear / decrypt
# puskesmas credentials) is internal-admin only via get_internal_admin_principal.
# Deliberate exceptions (_USER_WRITE_EXCEPTIONS), OWN puskesmas only, via /me:
# set / clear — write-only — the ASIK credential, set the daily schedule, and
# set the ASIK default alamat; plus the ONE ASIK action a user may trigger, the
# rate-limited credential check (_USER_ASIK_ACTIONS, decided 2026-12-17).
_USER_DATA_DEPS = {
    deps.get_principal,
    deps.get_principal_from_query,
    deps.get_dashboard_principal,
    deps.get_current_user_id,
    deps.get_current_user_id_from_query,
}

# The COMPLETE set a user token may reach (each handler also scopes the user to
# their own puskesmas). A new entry here means a user can reach something new —
# this test fails until it's deliberate.
_EXPECTED_USER_SURFACE = {
    "GET /auth/me",
    "GET /patients",
    "GET /patients/{id}",
    "POST /patients/{id}/decrypt",
    "POST /patients/{id}/asik-preview",
    "GET /puskesmas/{id}",
    "GET /puskesmas/{puskesmas_id}/merge/preview",
    "GET /merge-conflicts/summary",
    "DELETE /merge-conflicts/cache",
    "GET /merge/jobs",
    "GET /merge/jobs/{job_id}",
    "GET /merge/jobs/{job_id}/log",
    "GET /merge/jobs/{job_id}/stream",
    "GET /scrape/jobs",
    "GET /scrape/jobs/{job_id}",
    "GET /scrape/jobs/{job_id}/log",
    "GET /scrape/jobs/{job_id}/stream",
    "GET /sync/jobs",
    "GET /sync/jobs/{job_id}",
    "GET /sync/jobs/{job_id}/log",
    "GET /sync/jobs/{job_id}/stream",
    # Petugas self-service ASIK credential (puskesmas from the user row, never
    # the URL; write-only — the status response never carries the credential).
    "GET /me/puskesmas/asik-credential",
    "PUT /me/puskesmas/asik-credential",
    "DELETE /me/puskesmas/asik-credential",
    # Petugas "Cek kredensial": login-only ASIK check of their own puskesmas'
    # credential, rate-limited, never automatic (decided 2026-12-17) + its SSE.
    "POST /me/puskesmas/asik-credential/check",
    "GET /me/puskesmas/asik-credential/check/stream",
    # Petugas own-puskesmas schedule in plain fields (decided 2026-12-15).
    "GET /me/puskesmas/jadwal",
    "PUT /me/puskesmas/jadwal",
    # Petugas own-puskesmas ASIK default alamat (decided 2026-12-15, Round 2).
    "GET /me/puskesmas/alamat-default",
    "PUT /me/puskesmas/alamat-default",
    # ASIK's public location cascade (read-only proxy) for the alamat picker.
    "GET /asik-locations/{level}",
}

# The ONLY real writes a user token may make (CLAUDE.md §7.15 / §10). User-only
# on purpose: never folded into _PROD_WRITE_EXCEPTIONS (prod stays read-only).
_USER_WRITE_EXCEPTIONS = {
    "PUT /me/puskesmas/asik-credential",
    "DELETE /me/puskesmas/asik-credential",
    "POST /me/puskesmas/asik-credential/check",
    "PUT /me/puskesmas/jadwal",
    "PUT /me/puskesmas/alamat-default",
}

# Every task a user-reachable route may enqueue, per route. A petugas may
# trigger exactly ONE kind of ASIK action — the rate-limited credential check
# (CLAUDE.md §7.15); no scrape / sync / create / run-now / backfill. The
# conflict-report recompute reads our own DB only (no ASIK). A new entry here
# needs an explicit decision.
_USER_ENQUEUES = {
    "POST /me/puskesmas/asik-credential/check": {"asik_cred.check"},
    "GET /merge-conflicts/summary": {"report.warm_one"},
    "DELETE /merge-conflicts/cache": {"report.warm_one"},
}
_USER_ASIK_ACTIONS = {"POST /me/puskesmas/asik-credential/check"}

def _user_reachable_surface() -> set[str]:
    surface: set[str] = set()
    for path, route, router_deps in _api_routes(app.routes):
        if (_dep_calls(route.dependant) | router_deps) & _USER_DATA_DEPS:
            for m in route.methods:
                if m in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    surface.add(f"{m} {path}")
    return surface


def test_user_token_surface_is_exactly_the_allowlist():
    assert _user_reachable_surface() == _EXPECTED_USER_SURFACE


def test_user_surface_is_read_only_or_cache_clear():
    # Same rule as prod: only GETs, DELETE on derived /cache keys, and the
    # read-only POSTs (PII in the body, nothing mutated).
    for entry in _user_reachable_surface():
        if entry in _PROD_WRITE_EXCEPTIONS or entry in _USER_WRITE_EXCEPTIONS:
            continue
        method, path = entry.split(" ", 1)
        assert method in {"GET", "DELETE"}, f"user can mutate via {entry}"
        if method == "DELETE":
            assert path.endswith("/cache"), f"user DELETE on real resource: {entry}"


_ENQUEUE_RE = re.compile(r"send_task\(|\.delay\(|\.apply_async\(|\.s\(|\.si\(")
_SEND_TASK_NAME_RE = re.compile(r'send_task\(\s*"([^"]+)"')


def _code_names(code) -> set[str]:
    """Every global / attribute name a code object uses, nested functions
    (e.g. an SSE generator) included."""
    import types

    names = set(code.co_names)
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            names |= _code_names(const)
    return names


def _reachable_app_sources(fn, seen: set | None = None) -> list[str]:
    """Source of fn plus every app.* function it can reach (transitively),
    whether imported by name (``helper()``) or called through an app.* module
    (``crud.set_cred()``), so an enqueue moved into a helper is still seen."""
    import inspect
    import types

    seen = set() if seen is None else seen
    fn = inspect.unwrap(fn)
    if fn in seen or not isinstance(fn, types.FunctionType):
        return []
    if not (fn.__module__ or "").startswith("app."):
        return []
    seen.add(fn)
    out = [inspect.getsource(fn)]
    names = _code_names(fn.__code__)
    modules = [
        g for n in names
        if isinstance(g := fn.__globals__.get(n), types.ModuleType)
        and g.__name__.startswith("app.")
    ]
    for name in names:
        targets = [fn.__globals__.get(name)] + [getattr(m, name, None) for m in modules]
        for target in targets:
            if isinstance(target, types.FunctionType):
                out += _reachable_app_sources(target, seen)
    return out


def test_enqueue_walk_follows_module_calls_and_nested_functions():
    # Guard the guard: the walk must see through `crud.set_cred(...)` (module
    # attribute) down to `_write_cred`, and into the SSE route's generator.
    from app.api.routes import me as _me

    src = "\n".join(_reachable_app_sources(_me.set_my_asik_credential))
    assert "def _write_cred(" in src
    src = "\n".join(_reachable_app_sources(_me.start_my_asik_credential_check))
    assert 'send_task(\n            "asik_cred.check"' in src or '"asik_cred.check"' in src
    assert _code_names(_me.stream_my_asik_credential_check.__code__) >= {"pubsub", "get_message"}


def test_user_surface_enqueues_only_the_credential_check():
    # A user token may start exactly the background tasks pinned in
    # _USER_ENQUEUES — the only ASIK one being the rate-limited credential
    # check. Any other user-reachable route that enqueues work (an ASIK scrape /
    # sync / create, a run-now, ...) fails here, even via a helper it calls.
    endpoints = {}
    for path, route, _router_deps in _api_routes(app.routes):
        for m in route.methods:
            endpoints[f"{m} {path}"] = route.endpoint
    found = {}
    for entry in _user_reachable_surface():
        src = "\n".join(_reachable_app_sources(endpoints[entry]))
        if _ENQUEUE_RE.search(src):
            # Every enqueue must name its task literally, so it can be pinned.
            names = set(_SEND_TASK_NAME_RE.findall(src))
            assert names and len(_ENQUEUE_RE.findall(src)) == len(
                _SEND_TASK_NAME_RE.findall(src)
            ), f"{entry}: enqueue without a literal send_task name"
            found[entry] = names
    assert found == _USER_ENQUEUES
    asik_routes = {e for e, names in found.items() if any(n != "report.warm_one" for n in names)}
    assert asik_routes == _USER_ASIK_ACTIONS
    assert _USER_ASIK_ACTIONS <= _USER_WRITE_EXCEPTIONS


def test_credential_check_is_rate_limited_and_own_puskesmas_only(monkeypatch):
    # Offline (no DB / Redis): the start route takes the puskesmas from the
    # user row only (no id parameter), refuses a second start within the window
    # with 429, and enqueues for that puskesmas alone.
    import inspect

    from app.api.routes import me as _me

    params = inspect.signature(_me.start_my_asik_credential_check).parameters
    assert set(params) == {"user_id", "db"}
    # The busy-ASIK-job guard runs before the slot is taken (a refusal must
    # not burn the 5 minutes).
    src = inspect.getsource(_me.start_my_asik_credential_check)
    assert src.index("asik_job_running(") < src.index("nx=True")

    class _Redis:
        def __init__(self):
            self.kv: dict[str, str] = {}

        def get(self, k):
            return self.kv.get(k)

        def set(self, k, v, nx=False, ex=None):
            if nx and k in self.kv:
                return None
            self.kv[k] = v
            return True

        def ttl(self, k):
            return 240

        def delete(self, *ks):
            for k in ks:
                self.kv.pop(k, None)

    own = _uuid.uuid4()
    fake = _Redis()
    sent: list = []
    row = {
        "puskesmas_id": own, "puskesmas_name": "P", "has_credential": True,
        "updated_at": None, "updated_by": None, "login_failures": 0,
        "paused_at": None, "pause_reason": None,
    }
    monkeypatch.setattr(_me, "_staff_puskesmas", lambda db, uid: (own, "Petugas"))
    monkeypatch.setattr(_me, "_status_row", lambda db, pid: dict(row))
    monkeypatch.setattr(_me.cred_check, "asik_job_running", lambda db, pid: False)
    monkeypatch.setattr(_me, "redis_client", lambda: fake)
    monkeypatch.setattr(
        _me.celery_app, "send_task", lambda name, args, **kw: sent.append((name, args, kw))
    )
    out = _me.start_my_asik_credential_check(user_id=_uuid.uuid4(), db=None)
    assert out.last_check.status == "running"
    assert [(n, a[0]) for n, a, _ in sent] == [("asik_cred.check", str(own))]
    # the verdict arrives (no longer running) — still inside the 5-minute window
    fake.kv.pop(f"asik_cred_check:{own}:state")
    with pytest.raises(HTTPException) as ei:
        _me.start_my_asik_credential_check(user_id=_uuid.uuid4(), db=None)
    assert ei.value.status_code == 429
    assert ei.value.detail == (
        "Pengecekan dibatasi sekali per 5 menit untuk mencegah akun ASIK terkunci. "
        "Coba lagi dalam 4 menit."
    )
    assert len(sent) == 1


def test_action_endpoints_require_internal_admin():
    # Pin the action routes to the internal-admin dep, so dropping it can't pass
    # silently just because some other dep happens to keep the surface tests green.
    actions = {
        "POST /puskesmas/{puskesmas_id}/scrape/{kind}",
        "POST /patients/{patient_id}/scrape/{kind}",
        "POST /scrape/jobs/{job_id}/cancel",
        "POST /puskesmas/{puskesmas_id}/merge",
        "POST /patients/{patient_id}/merge",
        "POST /merge/jobs/{job_id}/cancel",
        "POST /patients/{patient_id}/sync-asik",
        "POST /patients/{patient_id}/create-asik",
        "POST /sync/jobs/{job_id}/cancel",
        "PUT /puskesmas/{id}/credentials/{kind}",
        "DELETE /puskesmas/{id}/credentials/{kind}",
        "POST /puskesmas/{id}/credentials/{kind}/decrypt",
        "POST /puskesmas/{id}/asik-login/resume",
    }
    found = {}
    for path, route, router_deps in _api_routes(app.routes):
        for m in route.methods:
            found[f"{m} {path}"] = _dep_calls(route.dependant) | router_deps
    for a in actions:
        assert a in found, f"action route moved/renamed: {a}"
        assert deps.get_internal_admin_principal in found[a], a


def test_user_write_exceptions_are_user_only_and_reachable():
    # The exception set must stay exact: every entry reachable by a user token,
    # none reachable by prod, and only the user-only token dep on them.
    user_surface = _user_reachable_surface()
    assert _USER_WRITE_EXCEPTIONS <= user_surface
    assert not (_USER_WRITE_EXCEPTIONS & _prod_reachable_surface())
    found = {}
    for path, route, router_deps in _api_routes(app.routes):
        for m in route.methods:
            found[f"{m} {path}"] = _dep_calls(route.dependant) | router_deps
    for entry in _USER_WRITE_EXCEPTIONS:
        assert deps.get_current_user_id in found[entry], entry
        assert not (found[entry] & (_USER_DATA_DEPS - {deps.get_current_user_id})), entry


def test_internal_admin_principal_rejects_user_token(monkeypatch):
    from fastapi.security import HTTPAuthorizationCredentials

    monkeypatch.setattr(deps, "_decode", lambda creds: {"typ": "user", "sub": str(_uuid.uuid4())})
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="x")
    with pytest.raises(HTTPException) as ei:
        deps.get_internal_admin_principal(creds, db=None)
    assert ei.value.status_code == 403


def test_prod_login_is_rate_limited():
    # prod_login routes through login_admin, which must call the rate limiter
    # BEFORE doing the (DB) auth — same guard as internal + user login.
    from unittest.mock import MagicMock

    import app.api.routes.admin_auth_ops as ops
    from app.schemas.auth import LoginRequest

    enforced: list[str] = []
    monkeypatch_calls = []
    orig_enforce = ops.enforce_login_rate_limit
    orig_record = ops.record_failed_login_attempt
    ops.enforce_login_rate_limit = lambda req, email: enforced.append(email)
    ops.record_failed_login_attempt = lambda req, email: monkeypatch_calls.append(email)
    try:
        fake_db = MagicMock()
        fake_db.execute.return_value.one_or_none.return_value = None  # no such admin
        with pytest.raises(HTTPException) as ei:
            ops.login_admin(
                LoginRequest(email="attacker@x.com", password="guess"),
                MagicMock(),
                fake_db,
                scope="prod",
            )
        assert ei.value.status_code == 401
        assert enforced == ["attacker@x.com"]  # rate limit ran first
    finally:
        ops.enforce_login_rate_limit = orig_enforce
        ops.record_failed_login_attempt = orig_record


# ───────── object-level authz hides existence (403→404 oracle fix) ────────────


def test_object_level_authz_returns_404_not_403():
    from types import SimpleNamespace

    other = _uuid.uuid4()
    user = deps.Principal("user", _uuid.uuid4(), _uuid.uuid4())  # different clinic
    job = SimpleNamespace(puskesmas_id=other)
    cases = [
        (lambda: _patients._authorize(user, other), "Patient not found"),
        (lambda: _sync._authorize(user, other), "Patient not found"),
        (lambda: _sync._authorize_job(user, job), "Job not found"),
        (lambda: _scrape._authorize_job(user, job), "Job not found"),
        (lambda: _merge._authorize_job(user, job), "Job not found"),
    ]
    for fn, detail in cases:
        with pytest.raises(HTTPException) as ei:
            fn()
        assert ei.value.status_code == 404, detail
        assert ei.value.detail == detail


def test_puskesmas_scope_checks_stay_403():
    # These run before the resource fetch → foreign==nonexistent==403 already,
    # so there's no existence oracle and they must NOT be softened to 404.
    other = _uuid.uuid4()
    user = deps.Principal("user", _uuid.uuid4(), _uuid.uuid4())
    for fn in (
        lambda: _merge._authorize(user, other),
        lambda: _scrape._authorize(user, other),
    ):
        with pytest.raises(HTTPException) as ei:
            fn()
        assert ei.value.status_code == 403


def test_admin_principal_bypasses_object_authz():
    admin = deps.Principal("admin", _uuid.uuid4(), None)
    _patients._authorize(admin, _uuid.uuid4())  # must not raise
    _sync._authorize(admin, _uuid.uuid4())  # must not raise


# ───────────────────── security response headers (e2e) ───────────────────────

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_security_headers_present_on_api():
    # /health has no deps, so this exercises the middleware fully offline.
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"


def test_docs_paths_are_csp_exempt():
    # Swagger needs to load assets, so the strict CSP must not apply there —
    # but the anti-framing / anti-sniffing headers still should.
    with TestClient(app) as client:
        r = client.get("/openapi.json")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff"


def test_local_env_skips_secret_guard():
    # Weak secrets are fine in local/dev — the guard is production-only.
    s = Settings(
        _env_file=None,
        APP_ENV="local",
        DATABASE_URL="postgresql+psycopg://ckg:ckg@localhost:5432/ckg",
        REDIS_URL="redis://localhost:6379/0",
        ADMIN_EMAIL="a@b.com",
        ADMIN_PASSWORD="pw",
        JWT_SECRET="short",
        CRED_ENCRYPTION_KEY="not-a-valid-fernet-key",
    )
    assert not s.is_production
