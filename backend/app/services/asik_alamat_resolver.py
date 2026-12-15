"""SIMPUS wilayah (launch-token claim, puskesmas.simpus_wilayah) → ASIK alamat.

SIMPUS stores the puskesmas' provinsi / kabupaten / kecamatan / kelurahan codes
(kecamatan may be a 7-digit BPS code or a 6-digit Kemendagri code; kelurahan is
often empty) plus names from its own master tables. ASIK's create-patient
cascade needs ASIK's own names, so every level is looked up in ASIK's
teritorial-service (the same source as the admin picker) and the ASIK
name/code is returned — never the SIMPUS spelling.

Rules, level by level; stop at the first level that does not resolve uniquely:
- provinsi: exact code;
- kota: exact code within the provinsi;
- kecamatan: exact code if it is 6-digit, else normalized-name match within the kota;
- kelurahan: exact code, else normalized-name match within the kecamatan.
A level whose SIMPUS name is null is matched by code only — which works for
provinsi and kota only (an unfiltered page holds every provinsi / all ~514
kota; ASIK has no code search and ~7k kecamatan / ~83k kelurahan), so a
nameless kecamatan / kelurahan stops.
"""

import re
from typing import Any

from app.integrations.asik_teritorial import fetch_locations
from app.schemas.puskesmas import AsikAlamatLevel

# (SIMPUS claim key, ASIK teritorial level)
_LEVELS = (
    ("provinsi", "province"),
    ("kabupaten", "city"),
    ("kecamatan", "district"),
    ("kelurahan", "subdistrict"),
)
# ASIK's search is a name match with no parent filter: a common kelurahan name
# can have >100 hits nationwide, so ask for a bigger page than the picker does.
# 1000 also holds every kota for the name-less (code-only) kota lookup.
_LIMIT = 1000
_PREFIX_WORDS = frozenset({"KABUPATEN", "KAB", "KOTA", "KECAMATAN", "KELURAHAN", "DESA"})


def normalize_name(name: str) -> str:
    """Uppercase, punctuation → space, drop administrative prefix words
    (KABUPATEN / KAB. / KOTA / KECAMATAN / KELURAHAN / DESA), collapse spaces."""
    words = re.sub(r"[^0-9A-Z]+", " ", name.upper()).split()
    return " ".join(w for w in words if w not in _PREFIX_WORDS)


def _level(wilayah: dict[str, Any], key: str) -> tuple[str, str | None] | None:
    lv = wilayah.get(key)
    if not isinstance(lv, dict):
        return None
    kode = lv.get("kode")
    nama = lv.get("nama")
    if not isinstance(kode, str) or not kode:
        return None
    return kode, (nama if isinstance(nama, str) and nama.strip() else None)


def _pick(
    asik_level: str, kode: str, nama: str | None, parent_code: str | None
) -> tuple[str, str] | None:
    if asik_level == "province":
        # ~38 provinces: one unfiltered page holds them all — pure code match.
        candidates = fetch_locations("province", "", limit=_LIMIT)
        by_code = [c for c in candidates if c[1] == kode]
        return by_code[0] if len(by_code) == 1 else None
    if nama is None and asik_level != "city":
        return None  # code-only below kota: the code can't be searched for
    norm = normalize_name(nama) if nama else ""
    candidates = fetch_locations(asik_level, norm, parent_code, limit=_LIMIT)
    use_code = asik_level in ("city", "subdistrict") or len(kode) == 6
    if use_code:
        by_code = [c for c in candidates if c[1] == kode]
        if len(by_code) == 1:
            return by_code[0]
        if asik_level == "city":
            return None
    if not norm:
        return None
    by_name = [c for c in candidates if normalize_name(c[0]) == norm]
    return by_name[0] if len(by_name) == 1 else None


def resolve(wilayah: dict[str, Any] | None) -> list[AsikAlamatLevel]:
    """Resolved prefix (0–4 levels: provinsi, kota, kecamatan, kelurahan) with
    ASIK names/codes. Raises TeritorialUnavailable on network / ASIK errors."""
    out: list[AsikAlamatLevel] = []
    if not isinstance(wilayah, dict):
        return out
    parent_code: str | None = None
    for key, asik_level in _LEVELS:
        lv = _level(wilayah, key)
        if lv is None:
            break
        hit = _pick(asik_level, lv[0], lv[1], parent_code)
        if hit is None:
            break
        out.append(AsikAlamatLevel(name=hit[0], code=hit[1]))
        parent_code = hit[1]
    return out
