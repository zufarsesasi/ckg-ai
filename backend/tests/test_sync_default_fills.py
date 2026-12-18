"""patients.asik_default_fills: stored as SQL NULL (not JSON 'null') and shown
on the sync job detail only when that job is the patient's latest sync."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from test_merge_plausibility import _seed_patient, db_conn  # noqa: F401

from app.api.deps import Principal
from app.api.routes import sync as sync_routes
from app.models.patient import Patient
from app.models.scrape_job import TriggererType
from app.models.sync_job import SyncStatus

FILLS = [{"layanan": "Gizi", "question": "Lingkar Perut", "value": "80", "kind": "number"}]


def test_column_writes_sql_null():
    assert Patient.__table__.c.asik_default_fills.type.none_as_null is True


def test_migration_rewrites_json_null_rows():
    versions = Path(__file__).resolve().parents[1] / "alembic" / "versions"
    src = (versions / "0048_default_fills_sql_null.py").read_text()
    assert 'down_revision: str | None = "0047_simpus_visit_content_hash"' in src
    assert "SET asik_default_fills = NULL" in src
    assert "WHERE asik_default_fills = 'null'::jsonb" in src


def test_set_default_fills_none_is_sql_null(db_conn):  # noqa: F811
    import sqlalchemy as sa
    from sqlalchemy.orm import Session

    from app.crud.patient import set_asik_default_fills

    s = Session(bind=db_conn, join_transaction_mode="create_savepoint")
    _pk, pid, _ = _seed_patient(s, asik_form={})
    set_asik_default_fills(s, pid, FILLS)
    set_asik_default_fills(s, pid, None)
    s.flush()
    assert s.execute(
        sa.text("SELECT asik_default_fills IS NULL FROM patients WHERE id = :id"), {"id": pid}
    ).scalar_one() is True
    s.close()


class _FakeDB:
    def __init__(self, job, latest_id):
        self._answers = [job, latest_id]

    def scalar(self, _stmt):
        return self._answers.pop(0)


def _job(fills):
    now = datetime.now(UTC)
    pk = uuid.uuid4()
    return SimpleNamespace(
        id=uuid.uuid4(), puskesmas_id=pk, patient_id=uuid.uuid4(),
        status=SyncStatus.SUCCESS, triggered_by_id=uuid.uuid4(),
        triggered_by_type=TriggererType.CRON, celery_task_id=None,
        forms_total=2, forms_succeeded=2, forms_failed=0, forms_skipped=0,
        duration_seconds=1.0, cpu_avg_pct=None, cpu_peak_pct=None,
        mem_avg_mb=None, mem_peak_mb=None, resource_samples=None, notes=None,
        started_at=now, finished_at=now, error_message=None,
        created_at=now, updated_at=now,
        puskesmas=SimpleNamespace(name="P"),
        patient=SimpleNamespace(nama="N", nik="1", asik_default_fills=fills),
    )


def _admin():
    return Principal(typ="admin", id=uuid.uuid4(), puskesmas_id=None)


def test_detail_shows_default_fills_of_the_latest_sync():
    job = _job(FILLS)
    out = sync_routes.get_job(job.id, db=_FakeDB(job, job.id), principal=_admin())
    assert out.asik_default_fills_is_latest is True
    assert [f.model_dump() for f in out.asik_default_fills] == FILLS


def test_detail_hides_default_fills_of_an_older_sync():
    job = _job(FILLS)
    out = sync_routes.get_job(job.id, db=_FakeDB(job, uuid.uuid4()), principal=_admin())
    assert out.asik_default_fills_is_latest is False
    assert out.asik_default_fills is None
