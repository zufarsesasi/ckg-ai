"""Test fixtures.

Required settings are stubbed into the environment BEFORE app import so
``Settings()`` (instantiated at ``app.config`` import time) succeeds without a
real ``.env``. The summary tests run fully offline (mocked DB + stub redis); the
login-partition tests use a real Postgres and self-skip when one isn't reachable.
"""

import os

from cryptography.fernet import Fernet

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://ckg:ckg@localhost:5432/ckg_test"
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ADMIN_EMAIL", "admin@test.com")
os.environ.setdefault("ADMIN_PASSWORD", "Admin123!")
os.environ.setdefault("ADMIN_FULL_NAME", "Root Admin")
os.environ.setdefault("JWT_SECRET", "test-secret-key")
os.environ.setdefault("CRED_ENCRYPTION_KEY", Fernet.generate_key().decode())


import pytest  # noqa: E402

from app.core import soft_delete  # noqa: F401  global filter, as in app.main / celery_app


class StubRedis:
    """Minimal in-memory stand-in for the redis client used by the summary routes."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key):
        return self.store.get(key)

    def mget(self, keys):
        return [self.store.get(k) for k in keys]

    def set(self, key, value, **_kwargs):
        self.store[key] = value
        return True

    def delete(self, *keys):
        for k in keys:
            self.store.pop(k, None)


@pytest.fixture
def stub_redis():
    return StubRedis()


