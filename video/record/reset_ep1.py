"""Kembalikan DB video ke keadaan SEBELUM Ep. 1 (Sukamaju belum ada di CKG Bot).

SSO pertama Rina membuat puskesmas Sukamaju (simpus_puskesmas_id=30), baris users-nya,
dan cron_config mati (CLAUDE.md §7.15 auto-provision). Ep. 1 lalu menambah kredensial
ASIK fiktif, alamat default, dan jadwal. Skrip ini menghapus KERAS semua itu agar
SSO pertama bisa direkam ulang. Hanya untuk DB `ckg_video` di localhost.

    DATABASE_URL=postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video \
        backend/.venv/bin/python video/record/reset_ep1.py          # hanya daftar
    ... reset_ep1.py --hapus                                        # daftar lalu hapus
"""

from __future__ import annotations

import os
import sys

import redis
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

SIMPUS_PUSKESMAS_ID = 30
SIMPUS_USER_ID = 1753  # Rina (record/.dibuat-simpus.json)

raw = os.environ.get("DATABASE_URL", "")
url = make_url(raw) if raw else None
if not url or url.database != "ckg_video" or url.host not in ("localhost", "127.0.0.1"):
    sys.exit(f"Ditolak: hanya DB ckg_video di localhost (dapat {url.host if url else '-'}/{url.database if url else '-'}).")

eng = create_engine(url)
rc = redis.Redis(host="localhost", port=6379, decode_responses=True)
HAPUS = "--hapus" in sys.argv

with eng.begin() as c:
    pk_ids = [r[0] for r in c.execute(text("SELECT id FROM puskesmas WHERE simpus_puskesmas_id = :s"), {"s": SIMPUS_PUSKESMAS_ID})]
    # Rina bisa saja tertaut ke puskesmas lain (mis. bila SSO terjadi saat penautan salah): ikut dihapus.
    user_ids = [r[0] for r in c.execute(text(
        "SELECT id FROM users WHERE simpus_user_id = :u OR puskesmas_id = ANY(:p)"), {"u": SIMPUS_USER_ID, "p": pk_ids})]
    if not pk_ids and not user_ids:
        print("Tidak ada data Sukamaju di ckg_video. Tidak ada yang dihapus.")
        sys.exit(0)
    p = {"p": pk_ids, "u": user_ids}
    job_ids: list[str] = []
    for t in ("scrape_jobs", "merge_jobs", "sync_jobs", "cron_runs", "cron_backfills"):
        job_ids += [str(r[0]) for r in c.execute(text(f"SELECT id FROM {t} WHERE puskesmas_id = ANY(:p)"), p)]

    # Urutan aman terhadap FK (dari pg_constraint ckg_video): putus rujukan silang dulu, anak sebelum induk.
    steps = [
        ("cron_backfills (lepas current_cron_run_id)", "UPDATE cron_backfills SET current_cron_run_id = NULL WHERE puskesmas_id = ANY(:p)"),
        ("cron_runs (lepas rujukan job)", "UPDATE cron_runs SET asik_scrape_job_id = NULL, epus_scrape_job_id = NULL,"
         " merge_job_id = NULL, cron_backfill_id = NULL WHERE puskesmas_id = ANY(:p)"),
        ("llm_logs", "DELETE FROM llm_logs WHERE puskesmas_id = ANY(:p)"),
        ("sync_jobs", "DELETE FROM sync_jobs WHERE puskesmas_id = ANY(:p)"),
        ("merge_jobs", "DELETE FROM merge_jobs WHERE puskesmas_id = ANY(:p)"),
        ("scrape_jobs", "DELETE FROM scrape_jobs WHERE puskesmas_id = ANY(:p)"),
        ("cron_runs", "DELETE FROM cron_runs WHERE puskesmas_id = ANY(:p)"),
        ("cron_backfills", "DELETE FROM cron_backfills WHERE puskesmas_id = ANY(:p)"),
        ("cron_configs", "DELETE FROM cron_configs WHERE puskesmas_id = ANY(:p)"),
        ("simpus_visits", "DELETE FROM simpus_visits WHERE puskesmas_id = ANY(:p)"),
        ("patients", "DELETE FROM patients WHERE puskesmas_id = ANY(:p)"),
        ("gdp_report_jobs", "DELETE FROM gdp_report_jobs WHERE puskesmas_id = ANY(:p)"),
        ("school_patients", "DELETE FROM school_patients WHERE puskesmas_id = ANY(:p)"),
        ("school_cron_configs", "DELETE FROM school_cron_configs WHERE puskesmas_id = ANY(:p)"),
        ("loop_runs", "DELETE FROM loop_runs WHERE puskesmas_id = ANY(:p)"),
        ("users", "DELETE FROM users WHERE id = ANY(:u)"),
        ("puskesmas", "DELETE FROM puskesmas WHERE id = ANY(:p)"),
    ]
    print(f"Puskesmas simpus_id={SIMPUS_PUSKESMAS_ID}: {[str(i) for i in pk_ids]}  users: {[str(i) for i in user_ids]}")
    for label, sql in steps:
        if sql.startswith("UPDATE"):
            continue
        table = label.split()[0]
        col = "id" if table in ("users", "puskesmas") else "puskesmas_id"
        param = "u" if table == "users" else "p"
        n = c.execute(text(f"SELECT count(*) FROM {table} WHERE {col} = ANY(:{param})"), p).scalar()
        if n:
            print(f"  {table:20s} {n} baris")

    # Kunci Redis yang memuat id puskesmas / user / job (mis. log job). Tidak memakai KEYS * buta:
    # SCAN dengan pola per id.
    keys: set[str] = set()
    for ident in [str(i) for i in pk_ids] + [str(i) for i in user_ids] + job_ids:
        keys.update(rc.scan_iter(match=f"*{ident}*", count=1000))
    for k in sorted(keys):
        print(f"  redis {k}")

    if not HAPUS:
        print("\nHanya daftar. Jalankan dengan --hapus untuk menghapus.")
        c.rollback()
        sys.exit(0)
    for _, sql in steps:
        c.execute(text(sql), p)
    if keys:
        rc.delete(*keys)
    print("Terhapus.")
