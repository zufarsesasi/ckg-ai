"""Keadaan data untuk Ep. 3 "Konflik dan Batas Wajar".

Hanya DB lokal `ckg_video`. Tidak ada permintaan ke ASIK / SatuSehat / BPJS: sisi ASIK tetap blob fiktif
(`scraped_asik_data`), sisi SIMPUS ditarik dari SIMPUS LOKAL (https://sidak.test/api), merge ASLI in-process
(MERGE_USE_LLM=false). Rancangan lengkap: record/seed_ep3_design.md.

    DATABASE_URL=postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video \
        backend/.venv/bin/python video/record/seed_ep3.py warm|sukamaju-koreksi|cek|hapus

- warm             : hangatkan cache Analisis Konflik Sukamaju (Redis) sebelum klip pagi; tanpa tulis DB.
                     (Cache dingin = endpoint mengirim tugas `report.warm_one` ke worker.)
- sukamaju-koreksi : "malam kedua" setelah Siti memperbaiki BB Lestari (6->60) dan Hendra (7->72) di SIMPUS:
                     tarik SIMPUS (content_hash berubah) -> Baca ASIK fiktif (Lestari & Fajar kini terdaftar)
                     -> merge asli -> riwayat sync -> hangatkan cache. Tanpa CREATE (tidak ada kandidat).
- cek              : ringkasan keadaan pasien Sukamaju, tanpa rahasia.
- hapus            : kembalikan ke keadaan "pagi setelah malam pertama" (hapus baris job fase ini, pulihkan
                     kolom pasien dari snapshot di marker). simpus_visits TIDAK dipulihkan: untuk rekam ulang,
                     BB di SIMPUS harus dikembalikan ke 6/7 (tulis SIMPUS, milik pemilik Ep. 2) lalu tarik ulang.
"""

from __future__ import annotations

import base64
import json
import os
import random
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
PHASE = sys.argv[1] if len(sys.argv) > 1 else ""
sys.argv = [sys.argv[0], "ep3"]  # PHASE seed_video bukan "sukamaju-malam"; nilai ini tidak dipakai di sana
sys.path.insert(0, str(HERE))

import seed_video as sv  # noqa: E402  (guard ckg_video@localhost, chdir backend, import model)
from sqlalchemy import func, select, update  # noqa: E402

from app.api.routes.merge_conflicts import CACHE_KEY_ALL, CACHE_TTL_SECONDS, warm_conflict_summary  # noqa: E402
from app.config import settings  # noqa: E402
from app.core.security import decrypt_json  # noqa: E402
from app.integrations.simpus import fetch_ckg_visits  # noqa: E402
from app.models.cron_backfill import CronBackfill, CronBackfillStatus  # noqa: E402
from app.models.cron_config import CronConfig, CronMergeMode, CronSourceScope, CronSyncMode  # noqa: E402
from app.models.cron_run import CronRun, CronRunStatus  # noqa: E402
from app.models.merge_job import MergeJob  # noqa: E402
from app.models.patient import MatchStatus, Patient  # noqa: E402
from app.models.puskesmas import Puskesmas  # noqa: E402
from app.models.scrape_job import ScrapeJob, ScrapeKind  # noqa: E402
from app.models.sync_job import SyncJob  # noqa: E402
from app.services.simpus_to_asik import simpus_to_asik  # noqa: E402
from app.tasks.merge import _age_years  # noqa: E402
from app.tasks.simpus import store_visits  # noqa: E402

# SIMPUS_API_URL dari backend/.env = SIDAK lokal (https://sidak.test/api, CA lokal). Tolak host lain.
if not settings.SIMPUS_API_URL.startswith(("https://sidak.test/", "http://127.0.0.1", "http://localhost")):
    sys.exit(f"Ditolak: SIMPUS_API_URL harus SIMPUS lokal (dapat {settings.SIMPUS_API_URL}).")
if settings.SIMPUS_API_URL.startswith("https://sidak.test/"):
    # Sertifikat daun Valet untuk sidak.test kedaluwarsa 2026-07-15 (CA masih berlaku): verifikasi TLS dimatikan
    # HANYA untuk host lokal ini, HANYA di skrip ini. Jalur tarik tetap fetch_ckg_visits asli.
    import app.integrations.simpus as _simpus  # noqa: E402
    _simpus._verify = lambda: False

MARKER = HERE / ".dibuat-ep3.json"
BB = sv.GIZI_BB
# Nilai koreksi yang diketik Siti di Ep. 3.5 (Hendra disamakan dengan ASIK fiktif, 72).
EXPECT_BB = {"lestari": 60.0, "hendra": 72.0}
# Kolom pasien yang diubah fase ini; disalin ke marker supaya `hapus` bisa memulihkan.
SNAP_COLS = ("match_status", "scraped_asik_data", "merged_data", "merged_at", "implausible_fields",
             "asik_synced_at", "asik_default_fills", "has_mandiri", "birth_date")


def _pk(db) -> Puskesmas:
    pk = db.scalar(select(Puskesmas).where(Puskesmas.simpus_puskesmas_id == 30))
    if pk is None:
        sys.exit("Puskesmas Sukamaju (SIMPUS id 30) belum ada di ckg_video.")
    return pk


def _rows(db, pk_id, d: date) -> dict[str, Patient]:
    return {p.nik: p for p in db.scalars(select(Patient).where(
        Patient.puskesmas_id == pk_id, Patient.filter_date == d))}


def _bb(item: dict) -> float | None:
    for fields in simpus_to_asik(item).values():
        if isinstance(fields, dict) and fields.get(BB) is not None:
            return float(str(fields[BB]).replace(",", "."))
    return None


def _snap_val(v):
    if isinstance(v, bytes | bytearray | memoryview):
        return {"b64": base64.b64encode(bytes(v)).decode()}
    if isinstance(v, datetime | date):
        return {"iso": v.isoformat(), "dt": isinstance(v, datetime)}
    if isinstance(v, MatchStatus):
        return {"enum": v.value}
    return v


def _unsnap(v):
    if isinstance(v, dict) and "b64" in v:
        return base64.b64decode(v["b64"])
    if isinstance(v, dict) and "iso" in v:
        return datetime.fromisoformat(v["iso"]) if v["dt"] else date.fromisoformat(v["iso"])
    if isinstance(v, dict) and "enum" in v:
        return MatchStatus(v["enum"])
    return v


def warm(db, pk_id, computed_at: datetime | None = None) -> None:
    RC = sv.RC
    RC.delete(CACHE_KEY_ALL)
    payload = warm_conflict_summary(db, RC, pk_id, CACHE_TTL_SECONDS)
    if computed_at is not None:
        # "Dihitung …" di Analisis Konflik: pagi setelah malam kedua, bukan jam seeder dijalankan.
        payload["computed_at"] = computed_at.isoformat()
        RC.set(f"merge:conflicts:summary:puskesmas:{pk_id}", json.dumps(payload), ex=CACHE_TTL_SECONDS)
    print(f"cache Analisis Konflik: {payload['total_patients']} pasien cocok, "
          + ", ".join(f"{c['merged_key']}={c['conflict_count']}" for c in payload["conflicts"]))


def phase_warm() -> None:
    db = sv.SessionLocal()
    try:
        warm(db, _pk(db).id)
    finally:
        db.close()


def phase_koreksi() -> None:
    niks, tgl = sv.read_simpus_file()
    d = tgl or sv.today_jkt()
    marker = sv.load_json(MARKER)
    if marker.get("koreksi"):
        sys.exit("Fase ini sudah dijalankan: `seed_ep3.py hapus` dulu.")
    db = sv.SessionLocal()
    try:
        pk = _pk(db)
        rows = _rows(db, pk.id, d)
        le, he, fa = rows.get(niks["lestari"]), rows.get(niks["hendra"]), rows.get(niks["fajar"])
        # 0) Prasyarat: keadaan akhir Ep. 2 (malam pertama).
        problems = []
        if not le or le.match_status != MatchStatus.EPUS_ONLY or not le.implausible_fields or not le.asik_synced_at:
            problems.append("Lestari harus Hanya SIMPUS + implausible_fields + sudah didaftarkan (asik_synced_at)")
        if not he or he.match_status != MatchStatus.MATCHED or not he.merged_at or not he.implausible_fields:
            problems.append("Hendra harus Cocok + tergabung + implausible_fields")
        if not fa or fa.match_status != MatchStatus.EPUS_ONLY or not fa.asik_synced_at:
            problems.append("Fajar harus Hanya SIMPUS + sudah didaftarkan")
        if problems:
            sys.exit("Keadaan malam pertama tidak cocok: " + "; ".join(problems))

        # 1) Ambil dari SIMPUS lokal DULU (tanpa tulis), pastikan koreksi Siti sudah ada.
        items = fetch_ckg_visits(settings.SIMPUS_API_URL, settings.SIMPUS_PULL_USERNAME,
                                 settings.SIMPUS_PULL_TOKEN, 30, d, d)
        by_nik = {}
        for it in items:  # kunjungan dengan id_kunjungan terbesar per NIK, sama dengan merge
            n = (it.get("pasien") or {}).get("nik", "").strip()
            if n and (n not in by_nik or int(it["id_kunjungan"]) > int(by_nik[n]["id_kunjungan"])):
                by_nik[n] = it
        for key, want in EXPECT_BB.items():
            got = _bb(by_nik.get(niks[key], {})) if niks[key] in by_nik else None
            if got != want:
                sys.exit(f"SIMPUS belum dikoreksi: BB {key} = {got}, harus {want} (rekam klip ep3-simpus dulu).")

        # 2) Snapshot kolom pasien yang akan berubah (untuk `hapus`).
        touched = [p.id for p in rows.values()]
        snap = {}
        for p in db.scalars(select(Patient).where(Patient.id.in_(touched))):
            snap[str(p.id)] = {c: _snap_val(getattr(p, c)) for c in SNAP_COLS}
        mine = marker.setdefault("koreksi", {})
        mine.update({"puskesmas_id": str(pk.id), "tanggal": d.isoformat(), "snapshot": snap, "redis_keys": [],
                     "cron_runs": [], "backfills": [], "scrape_jobs": [], "merge_jobs": [], "sync_jobs": []})
        sv.save_json(MARKER, marker)

        # 3) Tarik SIMPUS = store_visits asli (deteksi content_hash, _reset_corrected untuk Hendra).
        res = store_visits(db, pk.id, d, d, items)
        print("tarik SIMPUS:", res)
        if res["patients_remerge"] < 1:
            print("PERINGATAN: patients_remerge = 0 (Hendra seharusnya di-reset).")

        # 4) Baca ASIK fiktif malam kedua: Lestari (didaftarkan semalam, form Gizi ditahan -> tidak ada di ASIK)
        #    dan Fajar (didaftarkan semalam, semua form). Pasien lain: blob ASIK tidak berubah.
        rng = random.Random("ckg-video-sukamaju-koreksi")
        new_blobs = {}
        for key, mode in (("lestari", "tanpa_gizi"), ("fajar", "sama")):
            it = by_nik[niks[key]]
            ps = it.get("pasien") or {}
            p = {"rng": rng, "nik": niks[key], "nama": ps.get("nama_lengkap") or key.title(),
                 "jk": "P" if str(ps.get("jenis_kelamin", "")).upper().startswith(("P", "W")) else "L",
                 "birth": date.fromisoformat(str(ps.get("tanggal_lahir"))[:10]), "tanggal": d,
                 "tempat": ps.get("tempat_lahir"), "alamat": ps.get("alamat") or "Kp. Sukamaju",
                 "kecamatan": "SUKAMAJU", "pekerjaan": rng.choice(sv.PEKERJAAN)}
            new_blobs[key] = (p, sv.asik_blob(p, it, mode))
            sv.patient_crud.upsert_from_scrape(db, pk.id, ScrapeKind.ASIK, p["nik"], p["nama"].upper(),
                                               new_blobs[key][1], d.isoformat())
        db.commit()

        # 5) Riwayat malam kedua: backfill + cron run + Baca ASIK + merge asli + sync.
        cfg = db.scalar(select(CronConfig).where(CronConfig.puskesmas_id == pk.id))
        last = db.scalar(select(func.max(SyncJob.finished_at)).where(SyncJob.puskesmas_id == pk.id))
        # Malam kedua = d+1 pada jam jadwal (Ep. 2: malam pertama = d). Bisa masih di masa depan saat direkam
        # (rekaman siang d+1); waktu itu hanya tampil sebagai tanggal-jam absolut di Progress Sync.
        start = sv.at(d + timedelta(days=1), cfg.hour, cfg.minute) if cfg else datetime.now(UTC)
        if last and start <= last:
            sys.exit(f"malam kedua {start} tidak sesudah sync terakhir {last}")
        hist = sv.History(db, mine["redis_keys"])
        bf = CronBackfill(puskesmas_id=pk.id, date_from=d, date_to=d, cursor_date=d,
                          merge_mode=CronMergeMode.NORMAL, source_scope=CronSourceScope.BOTH,
                          sync_mode=CronSyncMode.NORMAL, create_new=True,
                          cron_config_id=cfg.id if cfg else None, total_dates=1, completed_dates=1,
                          status=CronBackfillStatus.SUCCESS, started_at=start, created_at=start)
        db.add(bf)
        db.flush()
        run = CronRun(puskesmas_id=pk.id, target_date=d, source_scope=CronSourceScope.BOTH,
                      cron_backfill_id=bf.id, status=CronRunStatus.RUNNING, current_step_attempt=1,
                      started_at=start, created_at=start)
        db.add(run)
        db.flush()
        mine["backfills"].append(str(bf.id))
        mine["cron_runs"].append(str(run.id))
        rows = _rows(db, pk.id, d)
        asik_rows = [{"kind": "asik_only" if p.match_status == MatchStatus.ASIK_ONLY else "matched",
                      "nama": p.nama, "blob": decrypt_json(p.scraped_asik_data), "tab": "selesai"}
                     for p in rows.values() if p.scraped_asik_data is not None]
        sj = hist.scrape_job(pk.id, rng, d, start + timedelta(seconds=9), asik_rows, cron_run_id=run.id)
        run.asik_scrape_job_id = sj.id
        mine["scrape_jobs"].append(str(sj.id))
        sv.save_json(MARKER, marker)
        db.commit()

        t_merge = datetime.now(UTC) - timedelta(seconds=1)
        mj = sv.run_real_merge(db, pk.id, d, cron_run_id=run.id)  # NORMAL: Lestari, Fajar, Hendra
        mine["merge_jobs"].append(str(mj.id))
        sv.save_json(MARKER, marker)
        t = sv.backdate_merge(db, mj, sj.finished_at + timedelta(seconds=3), rng)
        # backdate_merge hanya memundurkan merged_at yang lebih BARU dari jam malam; malam kedua bisa masih di masa
        # depan saat direkam, jadi samakan merged_at pasien yang digabung job ini dengan jam selesai job-nya.
        db.execute(update(Patient).where(Patient.puskesmas_id == pk.id, Patient.filter_date == d,
                                         Patient.merged_at >= t_merge).values(merged_at=t))
        db.commit()
        t += timedelta(seconds=4)

        # Sync NORMAL persis seperti sync.run_cron_batch: merged + ASIK ada + belum tersinkron.
        db.expire_all()
        due = list(db.scalars(select(Patient).where(
            Patient.puskesmas_id == pk.id, Patient.filter_date == d, Patient.merged_data.isnot(None),
            Patient.scraped_asik_data.isnot(None), Patient.asik_synced_at.is_(None))))
        names = sorted(p.nama for p in due)
        print("sync malam kedua:", names)
        expect = {niks["lestari"], niks["hendra"]}
        if {p.nik for p in due} != expect:
            raise RuntimeError(f"pasien sync tak terduga: {names} (harus Lestari dan Hendra)")
        run = db.get(CronRun, run.id)
        run.merge_job_id = mj.id
        run.sync_total = len(due)
        for p in due:
            it = by_nik[p.nik]
            forms = sv.sync_forms(simpus_to_asik(it))  # PRUNE_UNCHANGED_FORMS=False: semua form dikirim
            if any(st != "submitted" for _, _, st, _ in forms):
                raise RuntimeError(f"{p.nama}: masih ada form yang ditahan")
            defaults = sv.jiwa_defaults(it)
            j = hist.sync_job(pk.id, p.id, rng, t, cron_run_id=run.id, forms=forms,
                              log_lines=sv.sync_log({"nik": p.nik, "tanggal": d}, forms, defaults))
            mine["sync_jobs"].append(str(j.id))
            db.execute(update(Patient).where(Patient.id == p.id).values(
                asik_default_fills=defaults or None, asik_synced_at=j.finished_at))
            t = j.finished_at + timedelta(seconds=3)
        # CREATE: tidak ada kandidat (Hanya SIMPUS + tandai CKG + belum tersinkron) — pastikan.
        n_create = db.scalar(select(func.count()).select_from(Patient).where(
            Patient.puskesmas_id == pk.id, Patient.filter_date == d,
            Patient.match_status == MatchStatus.EPUS_ONLY, Patient.epus_tandai_ckg.is_(True),
            Patient.asik_synced_at.is_(None)))
        if n_create:
            raise RuntimeError(f"{n_create} kandidat CREATE tak terduga")
        run.status, run.current_step, run.finished_at, run.updated_at = CronRunStatus.SUCCESS, None, t, t
        db.get(CronBackfill, bf.id).finished_at = t
        db.commit()
        mine["redis_keys"] += sv.MERGE_LOG_KEYS
        sv.save_json(MARKER, marker)

        # 6) Hasil akhir yang diharapkan Ep. 3, lalu cache Analisis Konflik segar.
        left = db.scalar(select(func.count()).select_from(Patient).where(
            Patient.puskesmas_id == pk.id, Patient.implausible_fields.isnot(None)))
        if left:
            raise RuntimeError(f"masih {left} pasien di luar batas wajar (banner tidak akan hilang)")
        warm(db, pk.id, computed_at=t + timedelta(minutes=7))
        print(f"sukamaju-koreksi selesai untuk {d}: merge {mj.total_count} pasien, {len(due)} sync")
    finally:
        db.close()


def phase_hapus() -> None:
    marker = sv.load_json(MARKER)
    mine = marker.get("koreksi")
    if not mine:
        print("Tidak ada yang perlu dihapus.")
        return
    db = sv.SessionLocal()
    try:
        ids = lambda k: [uuid.UUID(i) for i in mine.get(k, [])]  # noqa: E731
        if mine.get("cron_runs"):
            db.execute(update(CronRun).where(CronRun.id.in_(ids("cron_runs"))).values(
                asik_scrape_job_id=None, merge_job_id=None, cron_backfill_id=None))
            db.execute(update(CronBackfill).where(CronBackfill.id.in_(ids("backfills")))
                       .values(current_cron_run_id=None))
        for model, k in ((SyncJob, "sync_jobs"), (MergeJob, "merge_jobs"), (ScrapeJob, "scrape_jobs"),
                         (CronRun, "cron_runs"), (CronBackfill, "backfills")):
            if mine.get(k):
                db.execute(model.__table__.delete().where(model.id.in_(ids(k))))
        for pid, cols in mine.get("snapshot", {}).items():
            db.execute(update(Patient).where(Patient.id == uuid.UUID(pid), Patient.deleted_at.is_(None))
                       .values(**{c: _unsnap(v) for c, v in cols.items()}))
        db.commit()
        sv.drop_redis(mine.get("redis_keys", []))
        sv.RC.delete(CACHE_KEY_ALL, f"merge:conflicts:summary:puskesmas:{mine['puskesmas_id']}")
        marker.pop("koreksi")
        sv.save_json(MARKER, marker)
        print("dipulihkan ke keadaan pagi setelah malam pertama (simpus_visits tidak disentuh).")
    finally:
        db.close()


def phase_cek() -> None:
    niks, tgl = sv.read_simpus_file()
    d = tgl or sv.today_jkt()
    who = {v: k for k, v in niks.items()}
    db = sv.SessionLocal()
    try:
        pk = _pk(db)
        for p in sorted(_rows(db, pk.id, d).values(), key=lambda p: p.nama):
            age = _age_years(p.birth_date, d)
            flags = ", ".join(f["field"] for f in p.implausible_fields or []) or "-"
            print(f"{who.get(p.nik, 'wati?'):<9} {p.match_status.value:<10} tergabung={'ya' if p.merged_at else 'tidak':<5}"
                  f" tersinkron={'ya' if p.asik_synced_at else 'tidak':<5} di_luar_batas={flags} umur={age}")
        print("jadwal aktif di seluruh DB:", db.scalar(select(func.count()).select_from(CronConfig)
                                                       .where(CronConfig.enabled.is_(True))))
    finally:
        db.close()


if __name__ == "__main__":
    phases = {"warm": phase_warm, "sukamaju-koreksi": phase_koreksi, "cek": phase_cek, "hapus": phase_hapus}
    if PHASE not in phases:
        sys.exit(f"pakai: seed_ep3.py {'|'.join(phases)}")
    phases[PHASE]()
