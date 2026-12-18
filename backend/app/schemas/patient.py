import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.patient import MatchStatus


class ImplausibleField(BaseModel):
    """A field whose source value broke the merge's numeric bounds."""

    field: str
    lo: float
    hi: float


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    puskesmas_id: uuid.UUID
    nik: str
    nama: str
    match_status: MatchStatus
    has_asik_data: bool
    has_epus_data: bool
    # A paired SIMPUS visit (same NIK + date) — the single-entry source.
    has_simpus_data: bool = False
    has_merged_data: bool
    merged_at: datetime | None
    # Last successful sync / create into ASIK (None = not sent yet).
    asik_synced_at: datetime | None = None
    filter_date: date
    ruangan: str
    birth_date: date | None = None
    # CKG "Tandai-CKG" flag (epus_only + this true = a create-in-ASIK candidate).
    epus_tandai_ckg: bool | None = None
    match_group_id: uuid.UUID | None = None
    # Merge numeric-bounds flags (None = none), see app/services/plausibility.py.
    implausible_fields: list[ImplausibleField] | None = None
    # List endpoint only (None on the detail endpoint).
    puskesmas_name: str | None = None
    # "Hanya SIMPUS" (epus_only) only: why it is not / not yet registered in
    # ASIK — a code + one plain sentence, computed on read
    # (app/services/create_skip_reason.py). None for every other status.
    asik_status: str | None = None
    asik_status_alasan: str | None = None
    # epus_only only: registering needs the (unbuilt) wali flow.
    asik_perlu_wali: bool | None = None
    created_at: datetime
    updated_at: datetime


class PatientDecryptedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    puskesmas_id: uuid.UUID
    nik: str
    nama: str
    match_status: MatchStatus
    scraped_asik_data: Any | None = None
    scraped_epus_data: Any | None = None
    merged_data: Any | None = None
    merged_at: datetime | None = None
    filter_date: date
    match_group_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class AsikPreviewOutOfRange(BaseModel):
    """A converted value outside its field's numeric bounds: blanked in
    ``forms`` (never sent to ASIK) and listed here so the preview can say so."""

    form: str
    field: str
    value: Any
    lo: float
    hi: float


class AsikPreviewOut(BaseModel):
    id: uuid.UUID
    forms: dict[str, dict[str, Any]]
    out_of_range: list[AsikPreviewOutOfRange] = []
