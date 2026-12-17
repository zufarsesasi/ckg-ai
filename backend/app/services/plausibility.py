"""Per-field numeric bounds for the merge: catch source values that cannot be
true (a typo like weight ``2`` for ``62``), not merely abnormal ones.

The bounds are deliberately wide — they mark what is physically impossible,
never what is clinically unusual (a GDS of 450 is alarming but real; a GDS of
4 000 is a typo). Keyed by the exact ASIK field label the converters emit
(``SIMPUS_BREADCRUMBS`` / ``EPUS_BREADCRUMBS``); a label not listed here is
never judged. Fields whose unit differs between sources (Trombosit: ribu/µL vs
/µL; Berat Lahir: gram vs kg) are left out on purpose — a unit mismatch would
read as an impossible value.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Bounds:
    lo: float
    hi: float
    # Tighter minimum once the patient is an adult (age >= 18).
    adult_lo: float | None = None

    def for_age(self, age: int | None) -> tuple[float, float]:
        if age is not None and age >= 18 and self.adult_lo is not None:
            return self.adult_lo, self.hi
        return self.lo, self.hi


_WEIGHT = Bounds(0.3, 300, adult_lo=20)
_HEIGHT = Bounds(20, 250, adult_lo=80)
_SYSTOLIC = Bounds(50, 300)
_DIASTOLIC = Bounds(20, 200)
_GLUCOSE = Bounds(10, 2000)
_HB = Bounds(2, 25)

FIELD_BOUNDS: dict[str, Bounds] = {
    "Berat Badan": _WEIGHT,
    "Berat Badan (Kg)": _WEIGHT,
    "Berat Badan Balita": Bounds(0.3, 60),
    "Berat Badan Saat Ini (usia >24 jam)": Bounds(0.3, 60),
    "Tinggi Badan": _HEIGHT,
    "Pengukuran Tinggi Badan (cm)": _HEIGHT,
    "Pengukuran Lingkar Perut": Bounds(20, 250),
    "Tekanan Darah Sistol": _SYSTOLIC,
    "Tekanan Darah Sistolik": _SYSTOLIC,
    "Tekanan Darah Sistolik Ke-2": _SYSTOLIC,
    "Tekanan Darah Diastol": _DIASTOLIC,
    "Tekanan darah diastolik": _DIASTOLIC,
    "Tekanan darah diastolik ke-2": _DIASTOLIC,
    "Gula Darah Sewaktu (GDS)": _GLUCOSE,
    "Gula Darah Sewaktu (GDS) (mg/dl)": _GLUCOSE,
    "Gula Darah Puasa (GDP) (mg/dl)": _GLUCOSE,
    "Gula Darah 2 Jam PP (mg/dl)": _GLUCOSE,
    "Gula Darah Sewaktu Kedua (GDS 2). Lakukan jika hasil GDS 1 Prediabetes "
    "(≥140-199mg/dl) atau Hiperglikemia (≥200mg/dl) dan BELUM PERNAH "
    "didiagnosis Diabetes": _GLUCOSE,
    "Kadar Hemoglobin": _HB,
    "Hasil Pemeriksaan Hemoglobin (Hb) dalam g/dL": _HB,
    "Kolesterol Total": Bounds(40, 1000),
    "LDL": Bounds(5, 800),
    "HDL": Bounds(5, 200),
    "Trigliserida": Bounds(10, 10000),
    "Hasil Pemeriksaan Kreatinin": Bounds(0.05, 30),
}


def as_number(value: Any) -> float | None:
    """``"62"`` / ``62`` / ``"62,5"`` → float; anything non-numeric → None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(str(value).strip().replace(",", "."))
    except ValueError:
        return None


def out_of_range(field: str, value: Any, age: int | None) -> tuple[float, float] | None:
    """The ``(lo, hi)`` bounds the value violates, or None when it is within
    them, not numeric, or the field is not judged."""
    bounds = FIELD_BOUNDS.get(field)
    num = as_number(value)
    if bounds is None or num is None:
        return None
    lo, hi = bounds.for_age(age)
    return None if lo <= num <= hi else (lo, hi)


def flag_out_of_range(converted: dict, age: int | None) -> list[dict]:
    """Set every out-of-bounds value of a converter dict (``{form: {field:
    value}}``) to None in place — the sync runner skips None — and return one
    ``{form, field, value, lo, hi}`` per cleared value (the value as it was)."""
    flagged: list[dict] = []
    for form, fields in (converted or {}).items():
        if not isinstance(fields, dict):
            continue
        for field, value in fields.items():
            bad = out_of_range(field, value, age)
            if bad is not None:
                fields[field] = None
                flagged.append(
                    {"form": form, "field": field, "value": value, "lo": bad[0], "hi": bad[1]}
                )
    return flagged


def clear_out_of_range(converted: dict, age: int | None) -> list[dict]:
    """For a converter dict sent to ASIK WITHOUT a merge (the CREATE step:
    ``{form: {field: value}}``, no ASIK value to fall back to): set every
    out-of-bounds value to None in place — the sync runner skips None — and
    return ``[{field, lo, hi}]`` (one per label, no values) for the notification."""
    flagged: dict[str, dict] = {}
    for f in flag_out_of_range(converted, age):
        flagged.setdefault(f["field"], {"field": f["field"], "lo": f["lo"], "hi": f["hi"]})
    return list(flagged.values())
