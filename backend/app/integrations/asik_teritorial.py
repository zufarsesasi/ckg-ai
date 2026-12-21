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

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from redis.exceptions import RedisError

from app.core.rate_limit import redis_client

logger = logging.getLogger(__name__)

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


# ─────────────── whole-level index (picker lists without a search) ───────────────
# The service has no parent filter and returns items in no useful order, so an
# empty search below province cannot be answered from one page (the first 100
# of 7285 kecamatan nationwide rarely include the chosen kota's). Instead the
# whole level is downloaded once, grouped by parent_code and kept in a Redis
# hash for a week. province/city/district fit in one page (<= 7285 items);
# subdistrict (~84k) is paged, a few pages at a time.
_INDEX_TTL_S = 7 * 86400
_INDEX_PAGE_LIMIT = {"subdistrict": 2000}
_INDEX_DEFAULT_PAGE_LIMIT = 10000
_INDEX_WORKERS = 4
_INDEX_HTTP_TIMEOUT = 60.0
_INDEX_LOCK_TTL_S = 180
_INDEX_WAIT_S = 90.0
# total_records can run a few rows ahead of what the pages hold: on 2026-12-21
# subdistrict gave 84209 unique codes of 84211 on every download, which broke
# the kelurahan picker for everyone. A gap of at most 1 per 1000 rows (never
# more than this many) is accepted and logged; a lost page (1000s of rows) or a
# short small level is still refused.
_INDEX_MAX_MISSING = 10


def _index_key(level: str) -> str:
    return f"asik:teritorial:v1:{level}"


def _download_level(level: str) -> dict[str, list[list[str]]]:
    """Every item of `level` as {parent_code: [[name, code], ...]}. Raises
    TeritorialUnavailable — a partial download is never returned."""
    limit = _INDEX_PAGE_LIMIT.get(level, _INDEX_DEFAULT_PAGE_LIMIT)
    try:
        with httpx.Client(timeout=_INDEX_HTTP_TIMEOUT) as client:
            def page(n: int) -> dict:
                resp = client.post(
                    f"{_ASIK_TERITORIAL_BASE}/{level}",
                    json={"search": "", "limit": limit, "page": n},
                )
                resp.raise_for_status()
                return resp.json()

            first = page(1)
            pagination = first.get("pagination") or {}
            # Computed, not read: the service floors total_pages (83774 rows at
            # 2000/page reports 41, dropping the last partial page).
            total = int(pagination.get("total_records") or 0)
            total_pages = max(1, -(-total // limit), int(pagination.get("total_pages") or 1))
            payloads = [first]
            if total_pages > 1:
                with ThreadPoolExecutor(max_workers=_INDEX_WORKERS) as pool:
                    payloads += list(pool.map(page, range(2, total_pages + 1)))
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise TeritorialUnavailable(str(exc)) from exc

    grouped: dict[str, list[list[str]]] = {}
    seen: set[str] = set()
    received = nameless = duplicate = 0
    for payload in payloads:
        for item in payload.get("data") or []:
            received += 1
            name, code = item.get("name"), item.get("code")
            if not name or not code:
                nameless += 1
                continue
            if str(code) in seen:
                duplicate += 1
                continue
            seen.add(str(code))
            grouped.setdefault(str(item.get("parent_code") or ""), []).append([str(name), str(code)])
    counts = (
        f"{len(seen)} unique of {total}; received {received} rows in {len(payloads)} pages, "
        f"{duplicate} duplicate codes, {nameless} without name/code"
    )
    allowed_gap = min(_INDEX_MAX_MISSING, total // 1000)
    if not seen or len(seen) + allowed_gap < total:
        raise TeritorialUnavailable(f"{level}: incomplete download ({counts})")
    if len(seen) < total:
        logger.warning("asik teritorial %s: accepted with a small gap (%s)", level, counts)
    for items in grouped.values():
        items.sort(key=lambda nc: nc[0].casefold())
    return grouped


def _cached_children(level: str, parent_code: str) -> list[list[str]]:
    """The parent's children from the Redis index, building it on first use
    (one builder at a time; others wait for it)."""
    rc = redis_client()
    key = _index_key(level)
    deadline = time.monotonic() + _INDEX_WAIT_S
    while True:
        if rc.exists(key):
            raw = rc.hget(key, parent_code)
            return json.loads(raw) if raw else []
        if rc.set(f"{key}:lock", "1", nx=True, ex=_INDEX_LOCK_TTL_S):
            try:
                grouped = _download_level(level)
                pipe = rc.pipeline()
                pipe.delete(key)
                pipe.hset(key, mapping={p: json.dumps(v) for p, v in grouped.items()})
                pipe.expire(key, _INDEX_TTL_S)
                pipe.execute()
                logger.info("asik teritorial: cached %s (%d parents)", level, len(grouped))
                return grouped.get(parent_code, [])
            finally:
                rc.delete(f"{key}:lock")
        if time.monotonic() > deadline:
            raise TeritorialUnavailable(f"{level}: index build still running")
        time.sleep(0.5)


def list_locations(level: str, search: str = "", parent_code: str | None = None) -> list[tuple[str, str]]:
    """The picker list: all of `level` under `parent_code` (no parent for
    province), filtered by a case-insensitive name substring, sorted by name.
    Served from the Redis index; if Redis itself fails, falls back to the
    one-page name search (fetch_locations). Raises TeritorialUnavailable."""
    parent = "" if level == "province" else str(parent_code or "")
    try:
        items = _cached_children(level, parent)
    except RedisError as exc:  # Redis down: degrade to the old one-page search
        logger.warning("asik teritorial index unavailable (%s); falling back to search", exc)
        return fetch_locations(level, search, parent_code)
    needle = search.strip().casefold()
    return [(n, c) for n, c in items if needle in n.casefold()]
