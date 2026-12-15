"""HTTP client for ASIK's public teritorial-service location cascade.

Shared by the read-only proxy (`routes/asik_locations.py`, the admin / petugas
alamat picker) and the SIMPUS-wilayah resolver
(`services/asik_alamat_resolver.py`). The names MUST match ASIK's registration
cascade exactly, so we source them from ASIK's own teritorial-service (a PUBLIC,
plain-JSON API — no auth) rather than a third-party dataset. See
documents/create-patient-asik/FINDINGS.md §6.

Contract (per level, POST body): `search` (server-side name match — the only
working filter), `page`, `limit`. There is NO server-side parent filter, so we
request a page and scope children by their `parent_code` here. Each item is
`{name, code, parent_code}`; `code` is the official Kemendagri wilayah code
(province "33", city "3321", district "332101", subdistrict "3321012001").
"""

import httpx

_ASIK_TERITORIAL_BASE = "https://sehatindonesiaku.kemkes.go.id/api/teritorial-service"
# province → city → district (kecamatan) → subdistrict (kelurahan)
LEVELS = ("province", "city", "district", "subdistrict")
# One page is enough: a name search narrows to a handful of matches, then the
# parent_code filter narrows further. 100 comfortably covers a searched level.
_PAGE_LIMIT = 100
_HTTP_TIMEOUT = 10.0


class TeritorialUnavailable(RuntimeError):
    """Network error, non-2xx or a non-JSON body from the teritorial-service."""


def fetch_locations(
    level: str, search: str = "", parent_code: str | None = None, limit: int = _PAGE_LIMIT
) -> list[tuple[str, str]]:
    """(name, code) pairs of `level` whose name matches `search`, scoped to
    `parent_code` (required below province), de-duplicated by code, in ASIK's
    order. `limit` caps the ONE page requested (before the parent scoping).
    Raises TeritorialUnavailable."""
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
            resp = client.post(
                f"{_ASIK_TERITORIAL_BASE}/{level}",
                json={"search": search or "", "limit": limit},
            )
            resp.raise_for_status()
            payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise TeritorialUnavailable(str(exc)) from exc

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in payload.get("data") or []:
        name = item.get("name")
        code = item.get("code")
        if not name or not code:
            continue
        # Scope children to the chosen parent (the API returns cross-parent
        # name matches — e.g. "Cipondoh" exists in two kecamatan).
        if level != "province" and str(item.get("parent_code")) != str(parent_code):
            continue
        if str(code) in seen:
            continue
        seen.add(str(code))
        out.append((str(name), str(code)))
    return out
