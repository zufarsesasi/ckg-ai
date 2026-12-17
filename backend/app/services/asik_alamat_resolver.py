"""SIMPUS wilayah (launch-token claim, puskesmas.simpus_wilayah) → ASIK alamat.

SIMPUS stores the puskesmas' provinsi / kabupaten / kecamatan / kelurahan codes
(kecamatan may be a 7-digit BPS code or a 6-digit Kemendagri code; kelurahan is
often empty) plus names from its own master tables. ASIK's create-patient
cascade needs ASIK's own names, so every level is looked up in ASIK's
teritorial list and the ASIK name/code is returned — never the SIMPUS spelling.

The lists come from the same Redis index as the alamat picker
(`list_locations`: all children of the parent, cached a week), not a live
search per level — so the SSO autofill task and the jadwal page's `saran` do
not call ASIK while the index is warm (decided 2026-12-17; the video
production found both paths calling kemkes on every load).

Rules, level by level; stop at the first level that does not resolve uniquely:
- provinsi: exact code;
- kota: exact code within the provinsi;
- kecamatan: exact code if it is 6-digit, else normalized-name match within the kota;
- kelurahan: exact code, else normalized-name match within the kecamatan.
A BPS (7-digit) kecamatan without a name cannot be matched and stops.
"""

import re
from typing import Any

from app.integrations.asik_teritorial import list_locations
from app.schemas.puskesmas import AsikAlamatLevel

# (SIMPUS claim key, ASIK teritorial level)
_LEVELS = (
    ("provinsi", "province"),
    ("kabupaten", "city"),
    ("kecamatan", "district"),
    ("kelurahan", "subdistrict"),
)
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
    # Every child of the parent (every provinsi at the top), from the index.
    candidates = list_locations(asik_level, "", parent_code)
    use_code = asik_level != "district" or len(kode) == 6
    if use_code:
        by_code = [c for c in candidates if c[1] == kode]
        if len(by_code) == 1:
            return by_code[0]
        if asik_level in ("province", "city"):
            return None
    if nama is None:
        return None
    norm = normalize_name(nama)
    by_name = [c for c in candidates if normalize_name(c[0]) == norm]
    return by_name[0] if len(by_name) == 1 else None


def resolve(wilayah: dict[str, Any] | None) -> list[AsikAlamatLevel]:
    """Resolved prefix (0–4 levels: provinsi, kota, kecamatan, kelurahan) with
    ASIK names/codes. Raises TeritorialUnavailable when the index can't be
    built (cold cache + ASIK unreachable)."""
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
