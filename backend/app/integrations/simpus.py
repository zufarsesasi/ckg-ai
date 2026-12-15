"""HTTP client for SIDAK-BE `ckgpull/kunjungan` (SIMPUS CKG visits).

The endpoint caps one request at 31 days; `fetch_ckg_visits` splits longer
ranges. Auth is `X-Authorization: Basic base64(username:token)` — SIDAK-BE reads
that header, not `Authorization`.
"""

import base64
import logging
import ssl
from datetime import date, timedelta
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

MAX_RANGE_DAYS = 31
ENDPOINT = "ckgpull/kunjungan"


class SimpusError(RuntimeError):
    pass


def _verify() -> ssl.SSLContext | bool:
    """Default: system/certifi CAs. With SIMPUS_CA_BUNDLE (a private CA such as
    the local valet one) the chain is still fully verified against that CA, but
    without Python 3.13+'s VERIFY_X509_STRICT, which rejects CAs lacking the
    keyUsage extension (valet's self-signed CA does)."""
    if not settings.SIMPUS_CA_BUNDLE:
        return True
    ctx = ssl.create_default_context(cafile=settings.SIMPUS_CA_BUNDLE)
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return ctx


def _chunks(start: date, end: date) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    cur = start
    while cur <= end:
        stop = min(end, cur + timedelta(days=MAX_RANGE_DAYS - 1))
        out.append((cur, stop))
        cur = stop + timedelta(days=1)
    return out


def fetch_ckg_visits(
    api_url: str, username: str, token: str, id_puskesmas: int, start: date, end: date,
    *, client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """All CKG visits (is_ckg=1, terlayani) of SIMPUS puskesmas `id_puskesmas`
    with start <= tanggal <= end. Every chunk's response must echo the requested
    `id_puskesmas` (top-level field); a missing or different echo raises — an
    older SIDAK-BE that ignores the parameter must never have its data stored
    under this puskesmas (the caller replaces the whole window)."""
    if end < start:
        raise ValueError("end before start")
    auth = base64.b64encode(f"{username}:{token}".encode()).decode()
    own = client is None
    client = client or httpx.Client(
        timeout=settings.SIMPUS_TIMEOUT_S,
        verify=_verify(),
    )
    try:
        items: list[dict[str, Any]] = []
        for a, b in _chunks(start, end):
            resp = client.get(
                f"{api_url.rstrip('/')}/{ENDPOINT}",
                params={
                    "id_puskesmas": id_puskesmas,
                    "tanggal_awal": a.isoformat(),
                    "tanggal_akhir": b.isoformat(),
                },
                headers={"X-Authorization": f"Basic {auth}", "Accept": "application/json"},
            )
            try:
                body = resp.json()
            except ValueError:
                body = None
            # Strict shape check: SIDAK-BE answers a mis-routed URL with HTTP 200
            # + {"error_message": ...}. Treating that as "no visits" would make
            # the caller delete the whole window from the mirror.
            ok = (
                resp.status_code == 200 and isinstance(body, dict)
                and body.get("error") is False and isinstance(body.get("data"), list)
            )
            if not ok:
                msg = (body.get("message") or body.get("error_message")) if isinstance(body, dict) else None
                raise SimpusError(f"SIMPUS {a}..{b}: HTTP {resp.status_code} {msg or 'unexpected response'}")
            echoed = body.get("id_puskesmas")
            if isinstance(echoed, bool) or echoed != id_puskesmas:
                logger.error(
                    "SIMPUS %s..%s: asked id_puskesmas=%s, response says %r", a, b, id_puskesmas, echoed,
                )
                raise SimpusError(
                    f"SIMPUS {a}..{b}: response id_puskesmas={echoed!r} does not match "
                    f"requested {id_puskesmas}"
                )
            items.extend(body["data"])
        return items
    finally:
        if own:
            client.close()
