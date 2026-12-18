import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.scrape_job import TriggererType
from app.models.sync_job import SyncStatus


class SyncStart(BaseModel):
    headless: bool = True


class SyncJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    puskesmas_id: uuid.UUID
    puskesmas_name: str
    patient_id: uuid.UUID
    patient_name: str
    patient_nik: str
    status: SyncStatus
    triggered_by_id: uuid.UUID
    triggered_by_type: TriggererType
    celery_task_id: str | None
    forms_total: int | None
    forms_succeeded: int | None
    forms_failed: int | None
    forms_skipped: int | None
    duration_seconds: float | None
    cpu_avg_pct: float | None
    cpu_peak_pct: float | None
    mem_avg_mb: float | None
    mem_peak_mb: float | None
    resource_samples: int | None
    notes: str | None
    started_at: datetime | None
    finished_at: datetime | None
    error_message: str | None
    # Plain-language reason for staff (app/services/sync_failure_reason.py).
    failure_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class AsikDefaultFill(BaseModel):
    """One required ASIK question the sync filled with a safe default
    (``patients.asik_default_fills`` entry)."""

    layanan: str | None = None
    question: str | None = None
    value: Any = None
    kind: str | None = None


class SyncJobDetailOut(SyncJobOut):
    # The patient keeps only its LATEST sync's defaults (overwritten each
    # sync), so they are returned only when this job is that sync.
    asik_default_fills: list[AsikDefaultFill] | None = None
    asik_default_fills_is_latest: bool = False


class SyncJobLogOut(BaseModel):
    lines: list[str]
