import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Select, Text, and_, case, cast, false, or_, select
from sqlalchemy.orm import Session, load_only

from app.api.deps import (
    Principal,
    get_current_admin_id,
    get_dashboard_principal,
    get_db,
)
from app.api.pagination import Page, PageParams, page_params, paginate_execute
from app.core.rate_limit import enforce_decrypt_rate_limit
from app.core.security import decrypt_json
from app.crud import patient as crud
from app.crud import simpus_visit as simpus_visit_crud
from app.models.cron_config import CronConfig
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.scrape_job import ScrapeKind
from app.models.sync_job import SyncJob, SyncStatus
from app.schemas.patient import AsikPreviewOut, PatientDecryptedOut, PatientOut
from app.services import create_skip_reason as skip
from app.services.epus_to_asik import epus_to_asik
from app.services.plausibility import flag_out_of_range
from app.services.simpus_to_asik import simpus_to_asik
from app.services.sync_failure_reason import failure_reason
from app.tasks.merge import _age_years

router = APIRouter(prefix="/patients", tags=["patients"])


def _authorize(principal: Principal, puskesmas_id: uuid.UUID) -> None:
    # Object-level access: a user touching another clinic's patient gets the SAME
    # 404 as a nonexistent one, so it can't be used to probe which patient ids
    # exist in other clinics (no 403-vs-404 existence oracle).
    if principal.typ == "user" and principal.puskesmas_id != puskesmas_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")


def _years_ago(d: date, years: int) -> date:
    """`d` shifted back `years`, clamping a Feb-29 source to Feb-28 in a
    non-leap target year (conventional legal-age behavior)."""
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def _asik_status_cols() -> tuple:
    """Inputs of the "Hanya SIMPUS" reason (create_skip_reason.create_block),
    read in the patient query itself: the cron config + puskesmas prerequisites
    from the LEFT JOINs (_with_asik_status_joins), and the per-patient
    subqueries only for an unsent epus_only row (CASE: Postgres runs a subplan
    only for the rows that reach its branch)."""
    unsent_epus_only = and_(
        Patient.match_status == MatchStatus.EPUS_ONLY, Patient.asik_synced_at.is_(None)
    )
    alamat = Puskesmas.asik_default_alamat
    return (
        case((unsent_epus_only, skip.same_year_asik_date())).label("same_year_asik_date"),
        Patient.asik_create_block,
        Patient.asik_create_block_detail,
        case((unsent_epus_only, skip.any_sync_job_exists(probe=True)), else_=false())
        .label("has_sync_job"),
        CronConfig.id.isnot(None).label("cfg_ada"),
        CronConfig.enabled.label("cfg_enabled"),
        CronConfig.sync_mode.label("cfg_sync_mode"),
        CronConfig.create_new.label("cfg_create_new"),
        CronConfig.lookback_days.label("cfg_lookback_days"),
        CronConfig.target_offset_days.label("cfg_target_offset_days"),
        Puskesmas.asik_cred.isnot(None).label("pk_has_cred"),  # never load the blob
        Puskesmas.asik_login_paused_at.isnot(None).label("pk_paused"),
        # Truthiness like the create batch (a JSON null / {} is "not set").
        and_(
            alamat.isnot(None),
            cast(alamat, Text).notin_(("null", "{}", "[]", '""', "false", "0")),
        ).label("pk_has_alamat"),
    )


def _with_asik_status_joins(stmt: Select) -> Select:
    # OUTER joins: the row count never depends on the puskesmas / config rows.
    # One live config per puskesmas (partial unique uq_cron_configs_puskesmas_id);
    # deleted_at explicit in ON so a soft-deleted config never matches.
    return stmt.outerjoin(Puskesmas, Puskesmas.id == Patient.puskesmas_id).outerjoin(
        CronConfig,
        and_(
            CronConfig.puskesmas_id == Patient.puskesmas_id,
            CronConfig.deleted_at.is_(None),
        ),
    )


def _patient_out(row, today) -> PatientOut:
    m = row._mapping
    sched = skip.Schedule(
        ada=bool(m["cfg_ada"]),
        enabled=bool(m["cfg_enabled"]),
        sync_mode=m["cfg_sync_mode"],
        create_new=bool(m["cfg_create_new"]),
        lookback_days=m["cfg_lookback_days"] or 3,
        target_offset_days=m["cfg_target_offset_days"] or 0,
        has_cred=bool(m["pk_has_cred"]),
        paused=bool(m["pk_paused"]),
        has_alamat=bool(m["pk_has_alamat"]),
    )
    block = skip.create_block(row, today, sched)
    perlu_wali = (
        skip.needs_wali(row.nik, row.birth_date, row.filter_date)
        if row.match_status == MatchStatus.EPUS_ONLY
        else None
    )
    return PatientOut(
        **m,
        asik_status=block[0] if block else None,
        asik_status_alasan=block[1] if block else None,
        asik_perlu_wali=perlu_wali,
    )


def _patient_list_stmt(
    puskesmas_id: uuid.UUID | None,
    match_status: MatchStatus | None,
    filter_date: date | None,
    q: str | None,
    merged: bool | None,
    min_age: int | None,
    max_age: int | None,
    implausible: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Select:
    stmt = select(
        Patient.id,
        Patient.puskesmas_id,
        Patient.nik,
        Patient.nama,
        Patient.match_status,
        Patient.scraped_asik_data.isnot(None).label("has_asik_data"),
        Patient.scraped_epus_data.isnot(None).label("has_epus_data"),
        simpus_visit_crud.has_simpus_visit().label("has_simpus_data"),
        Patient.merged_data.isnot(None).label("has_merged_data"),
        Patient.merged_at,
        Patient.asik_synced_at,
        Patient.filter_date,
        Patient.ruangan,
        Patient.birth_date,
        Patient.epus_tandai_ckg,
        Patient.match_group_id,
        Patient.implausible_fields,
        Patient.created_at,
        Patient.updated_at,
        # For the admin "Semua puskesmas" view, from the same LEFT JOIN.
        Puskesmas.name.label("puskesmas_name"),
        *_asik_status_cols(),
    )
    stmt = _with_asik_status_joins(stmt).order_by(Patient.created_at.desc())
    if puskesmas_id is not None:
        stmt = stmt.where(Patient.puskesmas_id == puskesmas_id)
    if match_status is not None:
        stmt = stmt.where(Patient.match_status == match_status)
    if q:
        stmt = stmt.where(
            or_(Patient.nama.ilike(f"%{q}%"), Patient.nik.ilike(f"%{q}%"))
        )
    if filter_date is not None:
        stmt = stmt.where(Patient.filter_date == filter_date)
    if date_from is not None:
        stmt = stmt.where(Patient.filter_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Patient.filter_date <= date_to)
    if merged is True:
        # Hits partial index ix_patients_merged_at (WHERE merged_at IS NOT NULL).
        stmt = stmt.where(Patient.merged_at.isnot(None))
    elif merged is False:
        stmt = stmt.where(Patient.merged_at.is_(None))
    if implausible is True:
        # Hits partial index ix_patients_implausible.
        stmt = stmt.where(Patient.implausible_fields.isnot(None))
    # Age (umur) = current age = today - birth_date. NULL birth_date rows are
    # excluded by these range predicates (unknown age never matches a bound).
    if min_age is not None or max_age is not None:
        today = date.today()
        if min_age is not None:
            stmt = stmt.where(Patient.birth_date <= _years_ago(today, min_age))
        if max_age is not None:
            stmt = stmt.where(Patient.birth_date > _years_ago(today, max_age + 1))
    return stmt


@router.get("", response_model=Page[PatientOut])
def list_patients(
    params: PageParams = Depends(page_params),
    puskesmas_id: uuid.UUID | None = Query(None),
    match_status: MatchStatus | None = Query(None),
    filter_date: date | None = Query(None),
    # Visit-date range (inclusive), the list page's filter.
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    q: str | None = Query(None, max_length=64),
    merged: bool | None = Query(None),
    min_age: int | None = Query(None, ge=0, le=150),
    max_age: int | None = Query(None, ge=0, le=150),
    # Only patients whose merge flagged a value outside the numeric bounds
    # (the dashboard notification).
    implausible: bool | None = Query(None),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_dashboard_principal),
) -> Page[PatientOut]:
    if principal.typ == "user":
        if puskesmas_id is None:
            puskesmas_id = principal.puskesmas_id
        elif puskesmas_id != principal.puskesmas_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "date_from: tanggal awal tidak boleh setelah tanggal akhir",
        )
    stmt = _patient_list_stmt(
        puskesmas_id, match_status, filter_date, q, merged, min_age, max_age,
        implausible, date_from, date_to,
    )
    items, total, pages = paginate_execute(db, stmt, params)
    today = skip.today_wib()
    return Page[PatientOut](
        items=[_patient_out(row, today) for row in items],
        total=total,
        page=params.page,
        size=params.size,
        pages=pages,
    )


@router.get("/{id}", response_model=PatientOut)
def get_patient(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_dashboard_principal),
) -> PatientOut:
    stmt = select(
        Patient.id,
        Patient.puskesmas_id,
        Patient.nik,
        Patient.nama,
        Patient.match_status,
        Patient.scraped_asik_data.isnot(None).label("has_asik_data"),
        Patient.scraped_epus_data.isnot(None).label("has_epus_data"),
        simpus_visit_crud.has_simpus_visit().label("has_simpus_data"),
        Patient.merged_data.isnot(None).label("has_merged_data"),
        Patient.merged_at,
        Patient.asik_synced_at,
        Patient.filter_date,
        Patient.ruangan,
        Patient.birth_date,
        Patient.epus_tandai_ckg,
        Patient.match_group_id,
        Patient.implausible_fields,
        Patient.created_at,
        Patient.updated_at,
        *_asik_status_cols(),
    )
    row = db.execute(_with_asik_status_joins(stmt).where(Patient.id == id)).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    _authorize(principal, row.puskesmas_id)
    out = _patient_out(row, skip.today_wib())
    if out.asik_status in (skip.MENUNGGU_JADWAL, skip.GAGAL_DAFTAR):
        # Nothing else blocks it — if the last register attempt failed, say why
        # (detail page only: one indexed lookup, ix_sync_jobs_patient_id).
        last = db.execute(
            select(SyncJob.status, SyncJob.error_message, SyncJob.forms_failed, SyncJob.notes)
            .where(SyncJob.patient_id == id)
            .order_by(SyncJob.created_at.desc())
            .limit(1)
        ).one_or_none()
        if last is not None and last.status == SyncStatus.FAILED:
            out.asik_status = skip.GAGAL_DAFTAR
            out.asik_status_alasan = failure_reason(
                last.status, last.error_message, last.forms_failed, last.notes
            )
    return out


@router.post("/{id}/decrypt", response_model=PatientDecryptedOut)
def decrypt_patient(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_dashboard_principal),
) -> PatientDecryptedOut:
    # TODO(audit): record decrypt access in audit_logs once that table lands.
    obj = db.scalar(
        select(Patient)
        .options(load_only(
            Patient.id, Patient.puskesmas_id, Patient.nik, Patient.nama,
            Patient.match_status, Patient.scraped_asik_data, Patient.scraped_epus_data,
            Patient.merged_data, Patient.merged_at, Patient.match_group_id,
            Patient.filter_date, Patient.created_at, Patient.updated_at,
        ))
        .where(Patient.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    _authorize(principal, obj.puskesmas_id)
    # Rate-limit after authorize so unauth probes don't burn the requester's budget on foreign IDs.
    enforce_decrypt_rate_limit(principal.id, id)
    return PatientDecryptedOut(
        id=obj.id,
        puskesmas_id=obj.puskesmas_id,
        nik=obj.nik,
        nama=obj.nama,
        match_status=obj.match_status,
        scraped_asik_data=crud.decrypt_field(obj, ScrapeKind.ASIK),
        scraped_epus_data=crud.decrypt_field(obj, ScrapeKind.EPUS),
        merged_data=crud.decrypt_merged(obj),
        merged_at=obj.merged_at,
        filter_date=obj.filter_date,
        match_group_id=obj.match_group_id,
        created_at=obj.created_at,
        updated_at=obj.updated_at,
    )


@router.post("/{id}/asik-preview", response_model=AsikPreviewOut)
def asik_preview(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_dashboard_principal),
) -> AsikPreviewOut:
    obj = db.scalar(
        select(Patient)
        .options(load_only(
            Patient.id, Patient.puskesmas_id, Patient.scraped_epus_data,
            Patient.birth_date, Patient.filter_date,
        ))
        .where(Patient.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    _authorize(principal, obj.puskesmas_id)
    # SIMPUS replaces EPUS: a paired SIMPUS visit is the source when present.
    simpus_blob = simpus_visit_crud.blobs_for_patients(db, [obj.id]).get(obj.id)
    if simpus_blob is None and obj.scraped_epus_data is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Patient has no SIMPUS visit to convert",
        )
    enforce_decrypt_rate_limit(principal.id, id)
    if simpus_blob is not None:
        forms = simpus_to_asik(decrypt_json(simpus_blob))
    else:
        forms = epus_to_asik(crud.decrypt_field(obj, ScrapeKind.EPUS) or {})
    # Same numeric bounds as the merge / CREATE step: an impossible value is
    # never sent to ASIK, so the preview must not show it as a value to fill.
    out_of_range = flag_out_of_range(forms, _age_years(obj.birth_date, obj.filter_date))
    return AsikPreviewOut(id=obj.id, forms=forms, out_of_range=out_of_range)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_patient(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    _: uuid.UUID = Depends(get_current_admin_id),
) -> None:
    obj = db.scalar(
        select(Patient).options(load_only(Patient.id)).where(Patient.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    crud.soft_delete(db, obj)
