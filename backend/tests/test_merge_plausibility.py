"""Deterministic merge + per-field numeric bounds (app/services/plausibility.py).

Pure tests run anywhere; the run_merge test needs a migrated Postgres and
self-skips without one (rolled-back savepoint session, fake Redis).
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

import pytest
import sqlalchemy as sa

from app.core.security import decrypt_json, encrypt_json
from app.database import engine
from app.services.plausibility import FIELD_BOUNDS, out_of_range
from app.services.simpus_to_asik import SIMPUS_BREADCRUMBS
from app.tasks import merge as merge_mod
from app.tasks.merge import _age_years, _apply_plausibility, _postprocess

FORM = "Gizi (BB - TB - Lingkar Perut) Laki-laki"


def _items(node):
    """Every merged item (dict with merged_key), whatever the paket nesting."""
    if isinstance(node, dict):
        if "merged_key" in node:
            yield node
        else:
            for v in node.values():
                yield from _items(v)
    elif isinstance(node, list):
        for v in node:
            yield from _items(v)


def _item(merged: dict, key: str) -> dict:
    found = [it for it in _items(merged.get("sections")) if it["merged_key"] == key]
    assert len(found) == 1, (key, found)
    return found[0]


def _asik(form_data: dict) -> dict:
    return {"pelayanan_nakes": [{"layanan": FORM, "form_data": form_data}]}


# ── bounds table ────────────────────────────────────────────────────────────

def test_adult_weight_2kg_is_out_of_range_but_a_babys_is_not():
    assert out_of_range("Berat Badan (Kg)", 2, age=40) == (20, 300)
    assert out_of_range("Berat Badan (Kg)", 2, age=0) is None
    assert out_of_range("Berat Badan (Kg)", "62,5", age=40) is None


def test_unknown_field_and_non_numeric_are_never_judged():
    assert out_of_range("Catatan", 99999, age=40) is None
    assert out_of_range("Berat Badan (Kg)", "tidak diukur", age=40) is None
    assert out_of_range("Berat Badan (Kg)", None, age=40) is None
    assert out_of_range("Berat Badan (Kg)", True, age=40) is None


def test_every_bounded_label_is_one_the_simpus_converter_emits():
    # A label typo would silently disable its bound (CLAUDE.md §12.3). The EPUS
    # converter emits the same labels; SIMPUS is the live source.
    emitted = {f for fields in SIMPUS_BREADCRUMBS.values() for f in fields}
    missing = set(FIELD_BOUNDS) - emitted
    assert not missing, missing


def test_gizi_form_measurements_are_all_bounded():
    # The adult Gizi form's own labels (not the generic "Tinggi Badan") — a
    # missing one leaves the main height/weight entry unchecked.
    gizi = SIMPUS_BREADCRUMBS[FORM]
    for label in ("Berat Badan (Kg)", "Pengukuran Tinggi Badan (cm)", "Pengukuran Lingkar Perut"):
        assert label in gizi
        assert label in FIELD_BOUNDS, label
    assert out_of_range("Pengukuran Tinggi Badan (cm)", 15, age=40) == (80, 250)


def test_age_years():
    assert _age_years(date(1990, 12, 18), date(2026, 12, 17)) == 35
    assert _age_years(date(1990, 12, 17), date(2026, 12, 17)) == 36
    assert _age_years(None, date(2026, 12, 17)) is None


# ── merge pass ──────────────────────────────────────────────────────────────

def test_out_of_range_source_falls_back_to_plausible_asik():
    merged, flags = _postprocess(
        {"sections": {}},
        {FORM: {"Berat Badan (Kg)": 2, "Tinggi Badan": 160}},
        _asik({"Berat Badan (Kg)": 62, "Tinggi Badan": 160}),
        SIMPUS_BREADCRUMBS,
        age=40,
    )
    it = _item(merged, "Berat Badan (Kg)")
    assert it["merged_value"] == 62
    assert it["epus_implausible"] is True
    assert it["is_conflict"] is True
    assert "di luar batas wajar 20–300" in it["reasoning"]
    assert flags == [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    assert _item(merged, "Tinggi Badan")["merged_value"] == 160


def test_out_of_range_source_without_plausible_asik_is_not_sent():
    merged, flags = _postprocess(
        {"sections": {}},
        {FORM: {"Berat Badan (Kg)": 2}},
        {},
        SIMPUS_BREADCRUMBS,
        age=40,
    )
    it = _item(merged, "Berat Badan (Kg)")
    # Sync skips merged_value None, so the 2 kg never reaches ASIK.
    assert it["merged_value"] is None
    assert it["epus_value"] == 2
    assert it["epus_implausible"] is True
    assert it["is_conflict"] is False
    assert "tidak dikirim ke ASIK" in it["reasoning"]
    assert flags == [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]


def test_asik_also_out_of_range_is_not_used():
    merged = {"sections": {"x": [{"merged_key": "Berat Badan (Kg)",
                                  "epus_value": 2, "asik_value": 3, "merged_value": 2}]}}
    flags = _apply_plausibility(merged, age=40)
    assert merged["sections"]["x"][0]["merged_value"] is None
    assert len(flags) == 1


def test_identitas_is_never_judged():
    merged = {"sections": {"identitas_pasien": [{"merged_key": "Berat Badan (Kg)",
                                                 "epus_value": 2, "merged_value": 2}]}}
    assert _apply_plausibility(merged, age=40) == []
    assert merged["sections"]["identitas_pasien"][0]["merged_value"] == 2


def test_clean_patient_has_no_flags_and_deterministic_status():
    merged, flags = _postprocess(
        {"sections": {}},
        {FORM: {"Berat Badan (Kg)": 62, "Tinggi Badan": 160}},
        _asik({"Berat Badan (Kg)": 60, "Tinggi Badan": 160}),
        SIMPUS_BREADCRUMBS,
        age=40,
    )
    assert flags is None
    bb = _item(merged, "Berat Badan (Kg)")
    assert bb["merged_value"] == 62 and bb["is_conflict"] is True
    assert bb["epus_implausible"] is False
    tb = _item(merged, "Tinggi Badan")
    assert tb["is_conflict"] is False and tb["reasoning"]


# ── run_merge without an LLM ────────────────────────────────────────────────

class _FakeRedis:
    def get(self, *_a, **_k):
        return None

    def __getattr__(self, _name):
        return lambda *_a, **_k: None


def _db_available() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(sa.text("SELECT implausible_fields FROM patients LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def db_conn():
    if not _db_available():
        pytest.skip("Postgres (migrated to 0046) not reachable")
    conn = engine.connect()
    trans = conn.begin()
    try:
        yield conn
    finally:
        trans.rollback()
        conn.close()


def test_run_merge_default_mode_never_reads_llm_config(db_conn, monkeypatch):
    from sqlalchemy.orm import Session

    from app.models.merge_job import MergeJob, MergeStatus
    from app.models.patient import MatchStatus, Patient
    from app.models.puskesmas import Puskesmas
    from app.models.scrape_job import TriggererType

    def _session():
        return Session(bind=db_conn, join_transaction_mode="create_savepoint")

    def _boom(_db):
        raise AssertionError("deterministic merge must not read llm_config")

    monkeypatch.setattr(merge_mod.settings, "MERGE_USE_LLM", False)
    monkeypatch.setattr(merge_mod.llm_config_crud, "get_active", _boom)
    monkeypatch.setattr(merge_mod, "SessionLocal", _session)
    monkeypatch.setattr(merge_mod.redis, "from_url", lambda *_a, **_k: _FakeRedis())

    s = _session()
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    s.add(pk)
    s.flush()
    p = Patient(
        puskesmas_id=pk.id, nik="3201010101900001", nama="UJI",
        match_status=MatchStatus.MATCHED, filter_date=date(2026, 12, 14),
        birth_date=date(1990, 1, 1),
        scraped_asik_data=encrypt_json(_asik({"Berat Badan (Kg)": 62})),
        scraped_epus_data=encrypt_json({}),
    )
    s.add(p)
    s.flush()
    job = MergeJob(
        puskesmas_id=pk.id, patient_id=p.id, triggered_by_id=uuid.uuid4(),
        triggered_by_type=TriggererType.ADMIN, status=MergeStatus.PENDING,
        force_remerge=True,
    )
    s.add(job)
    s.commit()
    pid, job_id = p.id, str(job.id)
    s.close()

    # The EPUS converter yields nothing for {}, so feed a SIMPUS-converted dict.
    monkeypatch.setattr(
        merge_mod.simpus_visit_crud, "blobs_for_patients",
        lambda _db, ids: {i: encrypt_json({}) for i in ids},
    )
    monkeypatch.setattr(
        merge_mod, "simpus_to_asik", lambda _raw: {FORM: {"Berat Badan (Kg)": 2}}
    )

    merge_mod.run_merge.run(job_id)

    s = _session()
    row = s.get(Patient, pid)
    assert row.implausible_fields == [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    item = _item(decrypt_json(row.merged_data), "Berat Badan (Kg)")
    assert item["merged_value"] == 62
    assert s.get(MergeJob, uuid.UUID(job_id)).status == MergeStatus.SUCCESS
    s.close()


def _seed_patient(s, *, asik_form: dict):
    from app.models.merge_job import MergeJob, MergeStatus
    from app.models.patient import MatchStatus, Patient
    from app.models.puskesmas import Puskesmas
    from app.models.scrape_job import TriggererType

    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    s.add(pk)
    s.flush()
    p = Patient(
        puskesmas_id=pk.id, nik="3201010101900002", nama="UJI",
        match_status=MatchStatus.MATCHED, filter_date=date(2026, 12, 14),
        birth_date=date(1990, 1, 1),
        scraped_asik_data=encrypt_json(_asik(asik_form)),
        scraped_epus_data=encrypt_json({}),
    )
    s.add(p)
    s.flush()
    job = MergeJob(
        puskesmas_id=pk.id, patient_id=p.id, triggered_by_id=uuid.uuid4(),
        triggered_by_type=TriggererType.ADMIN, status=MergeStatus.PENDING,
        force_remerge=True,
    )
    s.add(job)
    s.commit()
    return pk.id, p.id, str(job.id)


def test_run_merge_llm_mode_still_calls_the_llm_and_applies_bounds(db_conn, monkeypatch):
    from types import SimpleNamespace

    from sqlalchemy.orm import Session

    from app.models.merge_job import MergeJob, MergeStatus
    from app.models.patient import Patient

    def _session():
        return Session(bind=db_conn, join_transaction_mode="create_savepoint")

    active = SimpleNamespace(
        id=uuid.uuid4(), provider="openai", model="m", base_url="http://x",
        api_key_enc=encrypt_json({"api_key": "k"}), input_price_per_1m=None,
        output_price_per_1m=None, reasoning_effort=None, route_order=None,
    )
    calls, logs = [], []

    def _fake_chat(**kw):
        calls.append(kw)
        resp = SimpleNamespace(input_tokens=1, output_tokens=1, total_tokens=2,
                               reasoning_tokens=0, latency_ms=1, text="{}")
        return {"sections": {}}, resp

    monkeypatch.setattr(merge_mod.settings, "MERGE_USE_LLM", True)
    monkeypatch.setattr(merge_mod.llm_config_crud, "get_active", lambda _db: active)
    monkeypatch.setattr(merge_mod, "_chat_and_parse_with_retry", _fake_chat)
    monkeypatch.setattr(merge_mod.llm_log_crud, "record", lambda _db, **kw: logs.append(kw))
    monkeypatch.setattr(merge_mod, "SessionLocal", _session)
    monkeypatch.setattr(merge_mod.redis, "from_url", lambda *_a, **_k: _FakeRedis())

    s = _session()
    _, pid, job_id = _seed_patient(s, asik_form={"Berat Badan (Kg)": 62})
    s.close()
    monkeypatch.setattr(
        merge_mod.simpus_visit_crud, "blobs_for_patients",
        lambda _db, ids: {i: encrypt_json({}) for i in ids},
    )
    monkeypatch.setattr(
        merge_mod, "simpus_to_asik", lambda _raw: {FORM: {"Berat Badan (Kg)": 2}}
    )

    merge_mod.run_merge.run(job_id)

    assert len(calls) == 1 and calls[0]["api_key"] == "k"
    assert [entry["success"] for entry in logs] == [True]
    s = _session()
    row = s.get(Patient, pid)
    assert row.implausible_fields == [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    assert s.get(MergeJob, uuid.UUID(job_id)).status == MergeStatus.SUCCESS
    s.close()


def test_patient_list_implausible_filter(db_conn):
    from sqlalchemy import update
    from sqlalchemy.orm import Session

    from app.api.routes.patients import _patient_list_stmt
    from app.models.patient import Patient
    from app.models.puskesmas import Puskesmas

    s = Session(bind=db_conn, join_transaction_mode="create_savepoint")
    pk_id, pid, _ = _seed_patient(s, asik_form={})
    flags = [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    s.execute(update(Patient).where(Patient.id == pid).values(implausible_fields=flags))

    def _ids(implausible):
        stmt = _patient_list_stmt(pk_id, None, None, None, None, None, None, implausible)
        return [r.id for r in s.execute(stmt)]

    assert _ids(True) == [pid]
    # The list carries the puskesmas name (admin "Semua puskesmas" column).
    stmt = _patient_list_stmt(pk_id, None, None, None, None, None, None, True)
    assert [r.puskesmas_name for r in s.execute(stmt)] == [
        s.get(Puskesmas, pk_id).name
    ]
    s.execute(update(Patient).where(Patient.id == pid).values(implausible_fields=None))
    assert _ids(True) == []
    assert _ids(None) == [pid]
    s.close()


# ── CREATE path (converter output sent without a merge) ─────────────────────

def test_clear_out_of_range_nulls_impossible_values_in_place():
    from app.services.plausibility import clear_out_of_range

    conv = {FORM: {"Berat Badan (Kg)": 2, "Tinggi Badan": 160}, "x": None}
    flags = clear_out_of_range(conv, age=40)
    assert conv[FORM] == {"Berat Badan (Kg)": None, "Tinggi Badan": 160}
    assert flags == [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    assert clear_out_of_range({FORM: {"Berat Badan (Kg)": 62}}, age=40) == []


def test_create_path_applies_bounds_before_sending():
    # The CREATE step sends simpus_to_asik output straight to the sync runner;
    # dropping this call would send impossible values to ASIK (§12.3).
    import inspect

    from app.tasks import create_patient

    src = inspect.getsource(create_patient.create_one_patient)
    built = src.index("merged = simpus_to_asik(simpus)")
    cleared = src.index("clear_out_of_range(", built)
    assert cleared < src.index("_execute_sync(", built)


# ── sync: held fields are never default-filled ──────────────────────────────

def test_sync_config_carries_normalized_held_labels():
    from app.services.asik_defaults import normalize_label
    from app.tasks.sync import _build_config, _held_labels

    held = _held_labels([{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}, {"x": 1}])
    assert held == ["Berat Badan (Kg)"]
    cfg = _build_config(
        asik_creds={}, base_url="http://x", nik="1", merged_data={},
        captcha_solver={}, hold_fields=held,
    )
    assert cfg["no_default_fields"] == [normalize_label("Berat Badan (Kg)")]
    assert _build_config(asik_creds={}, base_url="http://x", nik="1", merged_data={},
                         captcha_solver={})["no_default_fields"] == []


def test_every_sync_entry_passes_held_fields():
    # Manual sync, cron batch and CREATE all reach ASIK via _execute_sync; one
    # that drops hold_fields would let a default replace a held value (§12.3).
    import inspect

    from app.tasks import create_patient, sync

    src = inspect.getsource(sync)
    assert src.count("hold_fields=_held_labels(patient.implausible_fields)") == 2
    assert src.count("Patient.implausible_fields,") == 2
    assert "hold_fields=hold_fields," in inspect.getsource(sync._execute_sync)
    assert 'hold_fields=[f["field"] for f in implausible]' in inspect.getsource(
        create_patient.create_one_patient
    )


def test_released_hold():
    held = [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    assert merge_mod._released_hold(held, None) is True
    assert merge_mod._released_hold(held, held) is False
    assert merge_mod._released_hold(None, held) is False
    assert merge_mod._released_hold(None, None) is False


def _run_merge_once(db_conn, monkeypatch, *, simpus_bb, old_implausible):
    """MATCHED patient already stamped synced, ASIK has no weight; merge it
    with SIMPUS weight `simpus_bb`. Returns the row after the merge."""
    from sqlalchemy.orm import Session

    from app.models.merge_job import MergeJob, MergeStatus
    from app.models.patient import MatchStatus, Patient
    from app.models.puskesmas import Puskesmas
    from app.models.scrape_job import TriggererType

    def _session():
        return Session(bind=db_conn, join_transaction_mode="create_savepoint")

    monkeypatch.setattr(merge_mod.settings, "MERGE_USE_LLM", False)
    monkeypatch.setattr(merge_mod, "SessionLocal", _session)
    monkeypatch.setattr(merge_mod.redis, "from_url", lambda *_a, **_k: _FakeRedis())
    monkeypatch.setattr(
        merge_mod.simpus_visit_crud, "blobs_for_patients",
        lambda _db, ids: {i: encrypt_json({}) for i in ids},
    )
    monkeypatch.setattr(
        merge_mod, "simpus_to_asik", lambda _raw: {FORM: {"Berat Badan (Kg)": simpus_bb}}
    )
    s = _session()
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    s.add(pk)
    s.flush()
    p = Patient(
        puskesmas_id=pk.id, nik="3201010101900002", nama="UJI",
        match_status=MatchStatus.MATCHED, filter_date=date(2026, 12, 14),
        birth_date=date(1985, 1, 1),
        scraped_asik_data=encrypt_json(_asik({})),
        scraped_epus_data=encrypt_json({}),
        implausible_fields=old_implausible,
        asik_synced_at=datetime(2026, 12, 14, 20, 0, tzinfo=UTC),
    )
    s.add(p)
    s.flush()
    job = MergeJob(
        puskesmas_id=pk.id, patient_id=p.id, triggered_by_id=uuid.uuid4(),
        triggered_by_type=TriggererType.ADMIN, status=MergeStatus.PENDING,
    )
    s.add(job)
    s.commit()
    pid, job_id = p.id, str(job.id)
    s.close()
    merge_mod.run_merge.run(job_id)
    s = _session()
    row = s.get(Patient, pid)
    out = (row.implausible_fields, row.asik_synced_at)
    s.close()
    return out


def test_created_row_with_held_form_is_resynced_once_simpus_is_fixed(db_conn, monkeypatch):
    # CREATE registered the patient with Gizi held (BB 6) and stamped it
    # synced; SIMPUS fixed BB to 60 before the row turned MATCHED, so the
    # correction reset never saw it. The merge must release the hold.
    held = [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    implausible, synced = _run_merge_once(
        db_conn, monkeypatch, simpus_bb=60, old_implausible=held,
    )
    assert implausible is None
    assert synced is None


def test_still_out_of_range_keeps_the_sync_stamp(db_conn, monkeypatch):
    held = [{"field": "Berat Badan (Kg)", "lo": 20, "hi": 300}]
    implausible, synced = _run_merge_once(
        db_conn, monkeypatch, simpus_bb=6, old_implausible=held,
    )
    assert implausible == held
    assert synced is not None


# ── SIMPUS → ASIK preview shows what will really be sent ────────────────────

def test_flag_out_of_range_keeps_form_and_value():
    from app.services.plausibility import flag_out_of_range

    conv = {FORM: {"Berat Badan (Kg)": 6, "Tinggi Badan": 160}, "x": None}
    flags = flag_out_of_range(conv, age=40)
    assert conv[FORM] == {"Berat Badan (Kg)": None, "Tinggi Badan": 160}
    assert flags == [
        {"form": FORM, "field": "Berat Badan (Kg)", "value": 6, "lo": 20, "hi": 300}
    ]


def test_asik_preview_blanks_and_lists_out_of_range_values(monkeypatch):
    # The route itself, not just the helper: a preview showing an impossible
    # value as one to fill would contradict what sync / CREATE send (§12.3).
    from types import SimpleNamespace

    from app.api.deps import Principal
    from app.api.routes import patients as routes

    pid, pk = uuid.uuid4(), uuid.uuid4()
    obj = SimpleNamespace(
        id=pid, puskesmas_id=pk, scraped_epus_data=None,
        birth_date=date(1980, 1, 1), filter_date=date(2026, 12, 1),
    )
    db = SimpleNamespace(scalar=lambda stmt: obj)
    monkeypatch.setattr(routes.simpus_visit_crud, "blobs_for_patients", lambda db, ids: {pid: b"x"})
    monkeypatch.setattr(routes, "decrypt_json", lambda blob: {})
    monkeypatch.setattr(routes, "enforce_decrypt_rate_limit", lambda *a: None)
    monkeypatch.setattr(
        routes, "simpus_to_asik",
        lambda simpus: {FORM: {"Berat Badan (Kg)": 6, "Tinggi Badan": 160}},
    )
    out = routes.asik_preview(
        pid, db=db, principal=Principal(typ="user", id=uuid.uuid4(), puskesmas_id=pk)
    )
    assert out.forms[FORM] == {"Berat Badan (Kg)": None, "Tinggi Badan": 160}
    assert [(o.form, o.field, o.value, o.lo, o.hi) for o in out.out_of_range] == [
        (FORM, "Berat Badan (Kg)", 6, 20, 300)
    ]


def test_merge_reasoning_names_simpus_not_epuskesmas():
    # SIMPUS is the only source since 2026-12-14 (CLAUDE.md §10).
    texts = [v for k, v in vars(merge_mod).items() if k.startswith("_REASONING_")]
    assert len(texts) >= 10
    assert not [t for t in texts if "ePuskesmas" in t or "is_same_answer" in t]
    merged = {"sections": {"gizi": [{
        "merged_key": "Berat Badan (Kg)", "epus_value": 6, "asik_value": None,
    }]}}
    _apply_plausibility(merged, 40)
    assert merged["sections"]["gizi"][0]["reasoning"].startswith("Nilai SIMPUS (6)")
