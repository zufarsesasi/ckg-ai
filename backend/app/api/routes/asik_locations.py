"""Read-only proxy over ASIK's public teritorial-service location cascade.

The puskesmas form (frontend-internal) lets an admin — and, since Round 2, the
puskesmas' own petugas (/me/puskesmas/alamat-default) — pick a default domicile
(Provinsi / Kota / Kecamatan / Kelurahan) for the ASIK "create new patient"
flow. Public data, so internal admins and puskesmas users may read it (prod /
Pemantau has no use for it: default-deny). The HTTP client and the
parent_code scoping live in app/integrations/asik_teritorial.py.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.api.deps import Principal, get_principal
from app.integrations.asik_teritorial import LEVELS, TeritorialUnavailable, fetch_locations

router = APIRouter(prefix="/asik-locations", tags=["asik-locations"])


class AsikLocationOut(BaseModel):
    name: str
    code: str


@router.get("/{level}", response_model=list[AsikLocationOut])
def list_asik_locations(
    level: str,
    search: str = Query(default="", max_length=100),
    parent_code: str | None = Query(default=None, max_length=16),
    _: Principal = Depends(get_principal),
) -> list[AsikLocationOut]:
    if level not in LEVELS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown location level")
    if level != "province" and not parent_code:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "parent_code is required for this level",
        )
    if parent_code is not None and not parent_code.isdigit():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "parent_code must be numeric")

    try:
        items = fetch_locations(level, search, parent_code)
    except TeritorialUnavailable as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "ASIK location service unavailable"
        ) from exc
    return [AsikLocationOut(name=name, code=code) for name, code in items]
