import logging
import uuid
from datetime import datetime
from typing import Any, NamedTuple

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, contains_eager, load_only

from app.api.deps import get_current_user_id, get_db, get_token_payload
from app.api.routes.admin_auth_ops import logout
from app.config import settings
from app.core.rate_limit import enforce_sso_rate_limit, redis_client
from app.core.security import create_access_token
from app.core.simpus_sso import (
    REPLAY_TTL_S,
    InvalidLaunchToken,
    LaunchClaims,
    SsoKeyUnavailable,
    public_key,
    verify_launch_token,
)
from app.crud.cron_config import compute_next_run_at
from app.models.cron_config import CronConfig, CronMergeMode, CronSyncMode
from app.models.puskesmas import Puskesmas
from app.models.user import User
from app.schemas.auth import SimpusSsoRequest, TokenResponse
from app.schemas.user import UserMeOut
from app.tasks.asik_alamat import autofill as asik_alamat_autofill

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

# SIMPUS id_role allowed into CKG Bot (admin puskesmas).
SIMPUS_ADMIN_PUSKESMAS_ROLE = 3


@router.post("/login", response_model=TokenResponse)
def user_login() -> TokenResponse:
    # Puskesmas staff sign in only via SIMPUS (POST /auth/simpus-sso). The route
    # stays so old clients get a clear message instead of a 404/405.
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Login petugas hanya lewat SIMPUS.")


def _find_sso_user(db: Session, simpus_user_id: int) -> User | None:
    # include_deleted: a soft-deleted row is the admin's revocation switch and
    # must block the login, not be silently replaced by a fresh row.
    return db.scalar(
        select(User)
        .options(
            load_only(
                User.id, User.username, User.full_name, User.puskesmas_id, User.deleted_at
            )
        )
        .where(User.simpus_user_id == simpus_user_id)
        .execution_options(include_deleted=True)
    )


# Schedule of an auto-provisioned puskesmas: present but OFF, no ASIK steps —
# nothing logs in to ASIK until an admin or the petugas switches it on.
_PROVISIONED_CRON_HOUR = 20
_PROVISIONED_CRON_MINUTE = 0


class _SsoPuskesmas(NamedTuple):
    id: uuid.UUID
    deleted_at: datetime | None
    simpus_wilayah: dict[str, Any] | None
    has_alamat: bool  # asik_default_alamat set (truthiness, like the create batch)


def _find_sso_puskesmas(db: Session, simpus_puskesmas_id: int) -> _SsoPuskesmas | None:
    # include_deleted: a soft-deleted puskesmas means CKG Bot access was revoked;
    # it must block the login, never be silently recreated.
    pk = db.scalar(
        select(Puskesmas)
        .options(
            load_only(
                Puskesmas.id, Puskesmas.deleted_at, Puskesmas.simpus_wilayah,
                Puskesmas.asik_default_alamat,
            )
        )
        .where(Puskesmas.simpus_puskesmas_id == simpus_puskesmas_id)
        .execution_options(include_deleted=True)
    )
    if pk is None:
        return None
    return _SsoPuskesmas(pk.id, pk.deleted_at, pk.simpus_wilayah, bool(pk.asik_default_alamat))


def _provision_puskesmas(db: Session, claims: LaunchClaims) -> _SsoPuskesmas:
    """First CKG Bot launch from a SIMPUS puskesmas (SIDAK-BE only mints the
    puskesmas_name claim for allowlisted ones): create the puskesmas + a
    disabled cron config in ONE transaction. A concurrent first launch that won
    the unique simpus_puskesmas_id insert → roll back and use its row."""
    pk = Puskesmas(
        name=claims.puskesmas_name,
        simpus_puskesmas_id=claims.puskesmas_id,
        simpus_wilayah=claims.wilayah,
    )
    db.add(pk)
    try:
        db.flush()
        pk_id = pk.id
        db.add(CronConfig(
            puskesmas_id=pk.id,
            hour=_PROVISIONED_CRON_HOUR,
            minute=_PROVISIONED_CRON_MINUTE,
            enabled=False,
            merge_mode=CronMergeMode.NORMAL,
            sync_mode=CronSyncMode.OFF,
            create_new=False,
            next_run_at=compute_next_run_at(_PROVISIONED_CRON_HOUR, _PROVISIONED_CRON_MINUTE),
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _find_sso_puskesmas(db, claims.puskesmas_id)
        if existing is None:
            raise
        return existing
    logger.info(
        "simpus-sso: provisioned puskesmas %s for SIMPUS id_puskesmas=%s",
        pk_id, claims.puskesmas_id,
    )
    return _SsoPuskesmas(pk_id, None, claims.wilayah, False)


def _sso_puskesmas(db: Session, claims: LaunchClaims) -> _SsoPuskesmas:
    pk = _find_sso_puskesmas(db, claims.puskesmas_id)
    if pk is None and claims.puskesmas_name is not None:
        pk = _provision_puskesmas(db, claims)
    if pk is None:
        # Older SIDAK-BE (no allowlist, no puskesmas_name claim): never provision.
        logger.warning(
            "simpus-sso refused: SIMPUS id_puskesmas=%s not linked and no puskesmas_name "
            "claim (simpus_user=%s)", claims.puskesmas_id, claims.simpus_user_id,
        )
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Puskesmas belum terhubung ke CKG Bot")
    if pk.deleted_at is not None:
        logger.warning(
            "simpus-sso refused: puskesmas %s (SIMPUS id_puskesmas=%s) is revoked "
            "(simpus_user=%s)", pk.id, claims.puskesmas_id, claims.simpus_user_id,
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Akses CKG Bot untuk puskesmas ini telah dicabut."
        )
    return pk


def _refresh_wilayah(db: Session, pk: _SsoPuskesmas, wilayah: dict[str, Any] | None) -> None:
    """Store the launch token's wilayah when it differs. An absent / malformed
    claim (older SIDAK-BE) keeps the stored value."""
    if wilayah is None or wilayah == pk.simpus_wilayah:
        return
    db.execute(
        update(Puskesmas)
        .where(Puskesmas.id == pk.id, Puskesmas.deleted_at.is_(None))
        .values(simpus_wilayah=wilayah)
    )
    db.commit()


def _enqueue_alamat_autofill(puskesmas_id: uuid.UUID) -> None:
    try:
        asik_alamat_autofill.delay(str(puskesmas_id))
    except Exception as e:  # noqa: BLE001 - never fail the login on a broker problem; the next SSO retries
        logger.warning("simpus-sso: cannot enqueue asik_alamat.autofill: %s", e)


def _upsert_sso_user(db: Session, claims: LaunchClaims, puskesmas_id: uuid.UUID) -> uuid.UUID:
    user = _find_sso_user(db, claims.simpus_user_id)
    if user is None:
        user = User(
            simpus_user_id=claims.simpus_user_id,
            username=claims.username,
            full_name=claims.name,
            puskesmas_id=puskesmas_id,
        )
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            # A concurrent first launch of the same SIMPUS user won the insert.
            db.rollback()
            user = _find_sso_user(db, claims.simpus_user_id)
            if user is None:
                raise
    if user.deleted_at is not None:
        logger.warning(
            "simpus-sso refused: user %s (simpus_user=%s) is revoked", user.id, claims.simpus_user_id,
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Akses CKG Bot untuk akun ini telah dicabut."
        )
    # SIMPUS is the system of record: follow name / puskesmas changes. Unchanged
    # values emit no UPDATE.
    user.username = claims.username
    user.full_name = claims.name
    user.puskesmas_id = puskesmas_id
    user_id = user.id
    db.commit()
    return user_id


@router.post("/simpus-sso", response_model=TokenResponse)
def simpus_sso(
    data: SimpusSsoRequest, request: Request, db: Session = Depends(get_db)
) -> TokenResponse:
    """Exchange a SIMPUS launch token for a puskesmas-user session (8 h)."""
    enforce_sso_rate_limit(request)
    try:
        key = public_key()
    except SsoKeyUnavailable as e:
        logger.error("simpus-sso disabled: %s", e)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Login SIMPUS belum dikonfigurasi."
        ) from e
    try:
        claims = verify_launch_token(data.token, key)
    except InvalidLaunchToken as e:
        logger.info("simpus-sso rejected token: %s", e)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Token SIMPUS tidak valid atau kedaluwarsa."
        ) from e

    # Single use: the first presentation of a jti claims it. Fail closed — if
    # Redis can't record the jti, a replay could not be detected either.
    try:
        fresh = redis_client().set(
            f"sso:simpus:jti:{claims.jti}", "1", nx=True, ex=REPLAY_TTL_S
        )
    except Exception as e:  # any Redis failure must reject
        logger.error("simpus-sso replay guard unavailable: %s", e)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Layanan login sementara tidak tersedia. Coba lagi.",
        ) from e
    if not fresh:
        logger.warning(
            "simpus-sso refused: token already used (simpus_user=%s, SIMPUS id_puskesmas=%s)",
            claims.simpus_user_id, claims.puskesmas_id,
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token SIMPUS sudah dipakai.")

    if claims.role != SIMPUS_ADMIN_PUSKESMAS_ROLE:
        logger.warning(
            "simpus-sso refused: role %s is not admin puskesmas (simpus_user=%s, "
            "SIMPUS id_puskesmas=%s)", claims.role, claims.simpus_user_id, claims.puskesmas_id,
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Hanya admin puskesmas yang dapat membuka CKG Bot."
        )
    pk = _sso_puskesmas(db, claims)
    user_id = _upsert_sso_user(db, claims, pk.id)
    _refresh_wilayah(db, pk, claims.wilayah)
    # No ASIK call in the request path: the resolver runs in the worker.
    autofill = not pk.has_alamat and bool(claims.wilayah or pk.simpus_wilayah)
    if autofill:
        _enqueue_alamat_autofill(pk.id)
    logger.info(
        "simpus-sso ok: user %s (simpus_user=%s) puskesmas %s (SIMPUS id_puskesmas=%s), "
        "alamat autofill %s",
        user_id, claims.simpus_user_id, pk.id, claims.puskesmas_id,
        "enqueued" if autofill else "not needed",
    )
    return TokenResponse(
        access_token=create_access_token(
            user_id, "user", ttl_minutes=settings.USER_SESSION_TTL_MINUTES
        )
    )


@router.post("/logout")
def user_logout(payload: dict = Depends(get_token_payload)) -> dict[str, str]:
    return logout(payload)


@router.get("/me", response_model=UserMeOut)
def user_me(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> UserMeOut:
    user = db.scalar(
        select(User)
        .join(User.puskesmas)
        .options(
            load_only(
                User.id, User.email, User.username, User.full_name, User.puskesmas_id,
                User.created_at, User.updated_at,
            ),
            contains_eager(User.puskesmas).load_only(Puskesmas.name),
        )
        .where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return UserMeOut(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        puskesmas_id=user.puskesmas_id,
        puskesmas_name=user.puskesmas.name,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )
