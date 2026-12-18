import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.models.cron_config import CronMergeMode, CronSyncMode


class CronConfigCreate(BaseModel):
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)
    target_offset_days: int = Field(ge=-1, le=0)
    lookback_days: int = Field(default=3, ge=1, le=14)
    enabled: bool = True
    merge_mode: CronMergeMode = CronMergeMode.NORMAL
    sync_mode: CronSyncMode = CronSyncMode.OFF
    # ASIK create step after sync — only meaningful when sync is on.
    create_new: bool = False

    @model_validator(mode="after")
    def _create_requires_sync(self) -> "CronConfigCreate":
        if self.create_new and self.sync_mode is CronSyncMode.OFF:
            raise ValueError("create_new requires sync_mode to be enabled (not OFF)")
        return self


class CronConfigUpdate(BaseModel):
    hour: int | None = Field(default=None, ge=0, le=23)
    minute: int | None = Field(default=None, ge=0, le=59)
    target_offset_days: int | None = Field(default=None, ge=-1, le=0)
    lookback_days: int | None = Field(default=None, ge=1, le=14)
    enabled: bool | None = None
    merge_mode: CronMergeMode | None = None
    sync_mode: CronSyncMode | None = None
    create_new: bool | None = None


class CronConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    puskesmas_id: uuid.UUID
    hour: int
    minute: int
    target_offset_days: int
    lookback_days: int
    enabled: bool
    merge_mode: CronMergeMode
    sync_mode: CronSyncMode
    create_new: bool
    next_run_at: datetime
    last_fired_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JadwalIn(BaseModel):
    """Petugas schedule (PUT /me/puskesmas/jadwal) in plain fields. Admin-only
    knobs (merge mode, lookback, offset) are deliberately absent."""

    aktif: bool
    jam: int = Field(ge=0, le=23)  # WIB
    menit: int = Field(ge=0, le=59)
    isi_asik: bool
    daftarkan_pasien_baru: bool

    @field_validator("daftarkan_pasien_baru")
    @classmethod
    def _daftarkan_requires_isi_asik(cls, v: bool, info: ValidationInfo) -> bool:
        if v and info.data.get("isi_asik") is False:
            raise PydanticCustomError(
                "daftarkan_requires_isi_asik",
                "hanya bisa aktif bila isi_asik aktif",
            )
        return v


class ProsesTerakhir(BaseModel):
    """Outcome of the latest SCHEDULED run (the backfill dispatch_due spawned)
    for the petugas. `alasan` is a mapped plain sentence, never the raw error
    (app/services/sync_failure_reason.py::cron_failure_reason)."""

    status: Literal["berjalan", "berhasil", "gagal", "dibatalkan"]
    mulai: datetime | None
    selesai: datetime | None
    tanggal_gagal: date | None = None
    langkah_gagal: str | None = None
    alasan: str | None = None


class JadwalOut(BaseModel):
    """GET / PUT /me/puskesmas/jadwal. When `ada` is false (no cron config yet)
    the schedule fields carry the defaults and next_run_at is null."""

    ada: bool
    aktif: bool
    jam: int
    menit: int
    isi_asik: bool
    daftarkan_pasien_baru: bool
    next_run_at: datetime | None
    last_fired_at: datetime | None
    kredensial_asik_terisi: bool
    login_asik_dijeda: bool
    alamat_default_terisi: bool
    proses_terakhir: ProsesTerakhir | None = None
