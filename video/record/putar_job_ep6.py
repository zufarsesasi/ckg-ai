"""Mode R untuk Ep. 6 (rancangan §5.1 no. 3): progres job yang aslinya menyentuh ASIK, DIPUTAR ULANG.

DRAF FASE A — BELUM PERNAH DIJALANKAN. Jalankan hanya di fase B, dari record/ep6.mjs (atau manual saat uji).

Skrip ini tidak pernah menjalankan pekerjaan sungguhan: tidak mengimpor Celery, tidak mengirim tugas, tidak
membuka browser, tidak menghubungi ASIK/SIMPUS. Ia hanya menulis baris job ke DB `ckg_video` (plus satu kolom
pasien, asik_default_fills pasien A, yang dipulihkan persis oleh `hapus`) dan log ke Redis
lokal DENGAN CARA YANG SAMA seperti tugas aslinya, sehingga halaman CKG Bot (termasuk log langsung lewat SSE)
bergerak seperti proses sungguhan:

  - per baris log: RPUSH <resource>:job:<id>:log, LTRIM -500, EXPIRE 86400, PUBLISH <resource>:job:<id>:stream
    (sama dengan app/tasks/scrape.py::_drain_to_redis, merge.py::_publish_line, create_patient.py::_log_line);
  - akhir job: baris job di-COMMIT dulu (status, hitungan, finished_at, notes), BARU PUBLISH "__done__" /
    "__failed__" — halaman memuat ulang job saat menerima event itu (use-*-stream.ts) lalu pindah ke log riwayat.

Teks log meniru cetakan asli scraper (scrapers/asik/helpers/auth.py, captcha_local.py, patient_scraper.py,
scrapers/asik_sync/sync.py, register.py) dan anotasi backend (merge.py, create_patient.py). URL ASIK tidak
pernah ditulis ke log (baris "submit XHR ..." sengaja tidak ditiru).

Skenario (bawaan: Puskesmas Cibening, tiga tanggal terakhir yang run-nya gagal di Baca ASIK — kasus nyata untuk
backfill setelah login dilanjutkan di Ep. 5.4):

  siapkan    backfill RUNNING 1/3; run tanggal-1 BERHASIL (dengan job Baca ASIK + Penggabungan);
             run tanggal-2 BERJALAN di langkah Baca ASIK, job Baca ASIK RUNNING dengan 3 baris log awal.
  baca-asik  memutar log Baca ASIK (login, captcha model lokal, daftar pasien) -> BERHASIL; lalu Penggabungan
             (1 pasien) -> BERHASIL; run pindah ke langkah sync, job sync pasien A RUNNING (2 baris log awal).
  sync       memutar log sync pasien A (cari NIK, isi form, "default-filled N required field(s)") -> BERHASIL;
             run pindah ke langkah daftarkan, job daftarkan pasien B RUNNING (1 baris log awal).
  daftarkan  memutar pendaftaran B (terdaftar + isi pemeriksaan) -> BERHASIL; lalu C (Dukcapil tidak cocok) -> GAGAL.
  selesai    run tanggal-2 BERHASIL; backfill 2/3, run tanggal-3 BERJALAN (Tarik SIMPUS).
  hapus      hapus SEMUA baris + kunci Redis yang tercatat di .dibuat-ep6.json (hanya buatan skrip ini).
  status     cetak id yang tercatat (JSON), tanpa rahasia.

Pakai (dari folder video/):
  DATABASE_URL=postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video \\
      ../backend/.venv/bin/python record/putar_job_ep6.py siapkan [--puskesmas "Puskesmas Cibening"]
  ... baca-asik [--tempo 0.55] | sync | daftarkan | selesai | hapus
Setiap perintah mencetak satu baris JSON di stdout (dibaca ep6.mjs).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"
STATE = HERE / ".dibuat-ep6.json"  # di-gitignore (record/.dibuat-*.json)
AKUN = HERE / ".akun-video.json"
LOCAL_HOSTS = ("localhost", "127.0.0.1")
LOG_RING_MAX = 500  # = app/tasks/{scrape,merge}.py
LOG_TTL_SECONDS = 86400


def _die(msg: str) -> None:
    sys.exit(f"putar_job_ep6: {msg}")


# ───────────────────────────── pengaman ─────────────────────────────
def _guard_db() -> None:
    from sqlalchemy.engine import make_url

    raw = os.environ.get("DATABASE_URL")
    if not raw:
        _die("DATABASE_URL belum di-set (harus .../ckg_video di localhost).")
    url = make_url(raw)
    if url.database != "ckg_video" or url.host not in LOCAL_HOSTS:
        _die(f"ditolak: hanya DB ckg_video di localhost (dapat {url.host}/{url.database}).")


_guard_db()
os.chdir(BACKEND)  # settings membaca backend/.env relatif terhadap cwd
sys.path.insert(0, str(BACKEND))

import redis  # noqa: E402
from sqlalchemy import delete, select, text, update  # noqa: E402

from app.config import settings  # noqa: E402

if urlparse(settings.REDIS_URL).hostname not in LOCAL_HOSTS:
    _die("ditolak: REDIS_URL bukan Redis lokal.")

import app.core.soft_delete  # noqa: E402,F401  filter soft-delete global, sama seperti backend
from app.database import SessionLocal, engine  # noqa: E402

if engine.url.database != "ckg_video" or engine.url.host not in LOCAL_HOSTS:  # yang benar-benar dipakai, bukan hanya env
    _die(f"ditolak: engine menunjuk {engine.url.host}/{engine.url.database}, bukan ckg_video lokal.")
from app.models.admin import Admin  # noqa: E402
from app.models.cron_backfill import CronBackfill, CronBackfillStatus  # noqa: E402
from app.models.cron_config import CronMergeMode, CronSourceScope, CronSyncMode  # noqa: E402
from app.models.cron_run import CronRun, CronRunStatus, CronStep  # noqa: E402
from app.models.merge_job import MergeJob, MergeStatus  # noqa: E402
from app.models.patient import MatchStatus, Patient  # noqa: E402
from app.models.puskesmas import Puskesmas  # noqa: E402
from app.models.scrape_job import ScrapeJob, ScrapeKind, ScrapeStatus, TriggererType  # noqa: E402
from app.models.sync_job import SyncJob, SyncStatus  # noqa: E402

# Tidak boleh ada Celery / modul tugas yang ikut termuat: skrip ini tidak boleh bisa mengirim tugas.
_bad = [m for m in sys.modules if m == "celery" or m.startswith(("celery.", "app.celery_app", "app.tasks", "kombu"))]
if _bad:
    _die(f"modul terlarang termuat: {', '.join(sorted(_bad))}")

RC = redis.from_url(settings.REDIS_URL, decode_responses=True)
RNG = random.Random()


# ───────────────────────────── bantuan ─────────────────────────────
def now() -> datetime:
    return datetime.now(UTC)


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(st: dict) -> None:
    STATE.write_text(json.dumps(st, indent=2))
    os.chmod(STATE, 0o600)


def out(obj: dict) -> None:
    print(json.dumps(obj), flush=True)


def keys_for(resource: str, job_id) -> tuple[str, str]:
    return f"{resource}:job:{job_id}:log", f"{resource}:job:{job_id}:stream"


def push(st: dict, resource: str, job_id, line: str, publish: bool = True) -> None:
    """Satu baris log, persis kontrak tugas asli (RPUSH/LTRIM/EXPIRE/PUBLISH)."""
    log_key, chan = keys_for(resource, job_id)
    if log_key not in st.setdefault("redis_keys", []):
        st["redis_keys"].append(log_key)
        save_state(st)
    RC.rpush(log_key, line)
    RC.ltrim(log_key, -LOG_RING_MAX, -1)
    RC.expire(log_key, LOG_TTL_SECONDS)
    if publish:
        RC.publish(chan, line)


def play(st: dict, resource: str, job_id, lines: list[str], tempo: float) -> None:
    """Putar baris log dengan jeda; baris kosong/indentasi pendek lebih cepat agar ritmenya alami.
    Server mengirim SSE per 1 dtk (FLUSH_S), jadi beberapa baris bisa tiba bersamaan — itu juga seperti aslinya."""
    for line in lines:
        push(st, resource, job_id, line)
        time.sleep(tempo * (0.35 if not line.strip() else RNG.uniform(0.7, 1.3)))


def terminal(resource: str, job_id, event: str) -> None:
    RC.publish(keys_for(resource, job_id)[1], event)  # "__done__" | "__failed__"


def metrics(dur: float, heavy: bool = True) -> dict:
    return {
        "duration_seconds": round(dur, 1),
        "cpu_avg_pct": round(RNG.uniform(28, 55) if heavy else RNG.uniform(4, 12), 1),
        "cpu_peak_pct": round(RNG.uniform(85, 160) if heavy else RNG.uniform(15, 40), 1),
        "mem_avg_mb": round(RNG.uniform(380, 540) if heavy else RNG.uniform(140, 190), 1),
        "mem_peak_mb": round(RNG.uniform(620, 860) if heavy else RNG.uniform(200, 260), 1),
        "resource_samples": max(1, int(dur / 2)),
    }


def task_id() -> str:
    return str(uuid.uuid4())


def ticket(d: date) -> str:
    # Tidak ada deret >= 11 digit (pemeriksa OCR NIK menganggapnya NIK yang bocor).
    return f"CKG-{d:%y%m%d}-{RNG.randint(1000, 9999)}"


def need(st: dict, *keys: str) -> None:
    missing = [k for k in keys if k not in st]
    if missing:
        _die(f"state belum lengkap ({', '.join(missing)}): jalankan langkah sebelumnya dulu.")


# ───────────────────────────── teks log ─────────────────────────────
def login_lines() -> list[str]:
    """Login segar dengan captcha model lokal (helpers/auth.py + captcha_local.py). Satu-satunya bukti di layar
    untuk Ep. 6.8 bahwa captcha dijawab model lokal, tanpa LLM."""
    conf = RNG.uniform(0.91, 0.98)
    return [
        "", "Step 1: Login",
        "  Restored session rejected by server — forcing fresh login",
        "  Login page detected. Filling in credentials...",
        "    Filled password",
        "", "  CAPTCHA attempt 1/20",
        f"CAPTCHA_LOCAL: svm conf={conf:.2f}",
        f"  Filled CAPTCHA answer: {RNG.randint(1000, 9999)}",
        "  Login successful!",
        "", "Step 2: Navigate to CKG Umum → Pelayanan",
        "  Navigated directly to /ckg-pelayanan",
    ]


def scrape_lines(d: date, found: list[dict]) -> list[str]:
    """Daftar pemeriksaan per tab (scraper.py + patient_scraper.py). Token/URL tidak ditulis."""
    out_: list[str] = [f"  Clicking day {d.day} (first click — start date)",
                       f"  Clicking day {d.day} (second click — end date)",
                       "  Date filter set!"]
    for tab, items in (("Sedang Pemeriksaan", []), ("Selesai Pemeriksaan", found)):
        out_ += ["", f"Scraping tab: {tab}", f"  Clicked tab: '{tab}'",
                 f"  Expected records (from badge): {len(items)}"]
        if not items:
            out_.append("  No list-claim records captured — tab might be empty")
            continue
        out_ += ["  Detected total pages: 1", f"  Total rows for '{tab}': {len(items)}",
                 "", f"  API scraping page 1/1 ({len(items)} patients)"]
        for p in items:
            out_ += ["", f"    Patient (API): {p['nama'].upper()} ({p['ticket']})",
                     "      Mandiri: 3 forms → batch tabs",
                     "          Read 9 fields",
                     "      Nakes:   6 forms → batch tabs",
                     "          Read 17 fields"]
        out_.append("  No more pages (finished at page 1)")
    return out_


SKIP_FORMS = [  # baris "skip" redup seperti sync.py (form ASIK yang tidak punya data di SIMPUS)
    ("nakes", "Pemeriksaan Calon Pengantin Perempuan", "calon-pengantin", "lainnya"),
    ("nakes", "Skrining Fungsi Ginjal", "fungsi-ginjal", "lainnya"),
]
FILL_FORMS = [  # (kind, layanan, slug, fields, defaults)
    ("nakes", "Tekanan Darah Dewasa Lansia", "tekanan-darah-dewasa-lansia", 3, 0),
    ("nakes", "Gizi (BB - TB - Lingkar Perut) Perempuan", "gizi-bb-tb-lingkar-perut", 3, 0),
    ("nakes", "Pemeriksaan Gula Darah Dewasa Lansia", "pemeriksaan-gula-darah", 2, 0),
    ("mandiri", "Kesehatan Jiwa", "kesehatan-jiwa", 4, 4),  # tanpa data SIMPUS -> 4 pertanyaan wajib diisi default
    ("mandiri", "Penapisan Risiko Kanker Paru", "penapisan-risiko-kanker-paru", 1, 0),
]


def sync_lines(p: dict, tab: str, started_exam: bool = False) -> list[str]:
    lines = ["", f"Searching NIK={p['nik']} (expected name='{p['nama'].upper()}')",
             f"  Trying tab: {tab}",
             "    filter=NIK badge=1 mulai_buttons=1 search_rows=1",
             f"  Patient found in: {tab} (ASIK [{p['tanggal'].year}] / ePus {p['tanggal'].year})"]
    if started_exam:
        lines.append("    started exam (Mulai Pemeriksaan → Simpan) — Nakes forms unlocked")
    lines.append(f"  Detected {31 + RNG.randint(0, 4)} forms on detail page")
    for kind, lay, slug, n, dflt in FILL_FORMS:
        lines.append(f"      → {kind}: {lay} (matched={slug}, {n} fields)")
        if dflt:
            lines.append(f"          default-filled {dflt} required field(s)")
    for kind, lay, paket, parent in SKIP_FORMS:
        lines.append(f"      skip ({kind}): {lay} (no slug match; tried paket={paket}, parent={parent})")
    return lines


# Yang ditulis sync asli ke patients.asik_default_fills (pertanyaan wajib tanpa data SIMPUS). Halaman detail sync
# menampilkannya di kartu "Nilai default yang diisi CKG Bot" untuk sync terakhir pasien itu.
_JIWA = "Dalam 2 minggu terakhir, seberapa sering anda "
DEFAULT_FILLS = [
    {"kind": "radio", "value": "Tidak sama sekali", "layanan": "Kesehatan Jiwa", "question": _JIWA + q}
    for q in ("kurang/ tidak bersemangat dalam melakukan kegiatan sehari-hari?",
              "merasa murung, tertekan, atau putus asa?",
              "merasa gugup, cemas, atau gelisah?",
              "tidak mampu mengendalikan rasa khawatir?")
]


def sync_notes(tab_slug: str) -> str:
    lines = [f"Patient found in tab: {tab_slug}",
             f"Elimination (shadow): 0/{len(FILL_FORMS)} matched forms already identical to ASIK"]
    lines += [f"  {k}: {lay} → submitted (filled={n}, skipped=0)" for k, lay, _, n, _d in FILL_FORMS]
    return "\n".join(lines)


def register_lines(p: dict, *, until_outcome: str) -> list[str]:
    lines = ["Reusing saved session...",
             "", "Step 2: Open Cari/Daftarkan Individu",
             "Step 3: Daftar Baru → Formulir Pendaftaran",
             "Step 4: Fill identitas",
             "Step 5: Tanggal Lahir (vue2-datepicker)",
             "Step 6: Tanggal Pemeriksaan",
             "Step 7: Selanjutnya",
             "Step 8: Read outcome",
             f"    outcome = {until_outcome}"]
    if until_outcome == "would_create":
        lines += ["Step 9: Fill step-2 (Isi data pendukung)",
                  "    · Status Pernikahan", "    · Pekerjaan",
                  "    · Alamat Domisili (cascade)", "    · Detail Alamat Domisili",
                  "Step 10: Selanjutnya → List Data Individu",
                  "Step 11: Pilih matching individu",
                  "Step 12: Daftarkan dengan NIK (COMMIT)",
                  f"    committed — ticket = {p['ticket']}"]
    return lines


# ───────────────────────────── langkah ─────────────────────────────
def pick_dates(db, pk_id) -> list[date]:
    """Tiga tanggal terakhir yang run-nya gagal di Baca ASIK (riwayat seeder: login dijeda)."""
    rows = db.scalars(
        select(CronRun.target_date).where(CronRun.puskesmas_id == pk_id, CronRun.status == CronRunStatus.FAILED,
                                          CronRun.failed_step == CronStep.ASIK)
        .order_by(CronRun.target_date.desc()).limit(3)
    ).all()
    if len(rows) < 3:
        _die("kurang dari 3 tanggal gagal untuk puskesmas ini; beri --dari/--sampai.")
    return sorted(rows)


def cmd_siapkan(a) -> None:
    st = load_state()
    if st.get("backfill_id"):
        _die("sudah ada replay tercatat di .dibuat-ep6.json: jalankan `hapus` dulu.")
    akun = json.loads(AKUN.read_text())["internal"]
    db = SessionLocal()
    try:
        pk = db.scalar(select(Puskesmas).where(Puskesmas.name == a.puskesmas))
        if pk is None:
            _die(f"puskesmas '{a.puskesmas}' tidak ada.")
        if pk.asik_login_paused_at is not None and not a.boleh_dijeda:
            _die(f"login ASIK {pk.name} masih dijeda: backfill sungguhan akan langsung gagal. Lanjutkan login "
                 "dulu (Ep. 5.4) atau pakai --puskesmas lain.")
        admin = db.scalar(select(Admin).where(Admin.email == akun["email"]))
        if admin is None:
            _die("akun admin video tidak ada di DB.")
        busy = db.scalar(select(CronRun.id).where(CronRun.puskesmas_id == pk.id,
                         CronRun.status.in_((CronRunStatus.PENDING, CronRunStatus.RUNNING))).limit(1)) or \
            db.scalar(select(CronBackfill.id).where(CronBackfill.puskesmas_id == pk.id,
                      CronBackfill.status.in_((CronBackfillStatus.PENDING, CronBackfillStatus.RUNNING))).limit(1))
        if busy:
            _die("puskesmas ini sedang punya run/backfill aktif.")
        if a.dari and a.sampai:
            d0, d2 = date.fromisoformat(a.dari), date.fromisoformat(a.sampai)
            dates = [d0 + timedelta(days=i) for i in range((d2 - d0).days + 1)]
        else:
            dates = pick_dates(db, pk.id)
        if len(dates) != 3:
            _die("skenario butuh tepat 3 tanggal.")
        d1, d2 = dates[0], dates[1]
        pts = db.scalars(
            select(Patient).where(Patient.puskesmas_id == pk.id, Patient.filter_date == d2,
                                  Patient.match_status == MatchStatus.EPUS_ONLY, Patient.epus_tandai_ckg.is_(True))
            .order_by(Patient.nama)
        ).all()
        if len(pts) < 3:
            _die(f"butuh 3 pasien Hanya SIMPUS bertanda CKG pada {d2} (ada {len(pts)}).")
        active = db.scalar(select(SyncJob.id).where(SyncJob.patient_id.in_([p.id for p in pts[:3]]),
                           SyncJob.status.in_((SyncStatus.PENDING, SyncStatus.RUNNING))).limit(1))
        if active:
            _die("salah satu pasien punya job sync aktif.")

        t = now()
        st.update({"puskesmas_id": str(pk.id), "puskesmas_name": pk.name, "admin_id": str(admin.id),
                   "dates": [d.isoformat() for d in dates], "redis_keys": [], "scrape_jobs": [],
                   "merge_jobs": [], "sync_jobs": [], "cron_runs": [],
                   "pasien": {k: {"id": str(p.id), "nik": p.nik, "nama": p.nama}
                              for k, p in zip(("a", "b", "c"), pts[:3])}})
        bf = CronBackfill(puskesmas_id=pk.id, date_from=dates[0], date_to=dates[-1], cursor_date=d2,
                          status=CronBackfillStatus.RUNNING, merge_mode=CronMergeMode.NORMAL,
                          source_scope=CronSourceScope.BOTH, mandiri_only=False, sync_mode=CronSyncMode.NORMAL,
                          create_new=True, triggered_by_id=admin.id, total_dates=3, completed_dates=1,
                          started_at=t - timedelta(minutes=6), created_at=t - timedelta(minutes=6))
        db.add(bf)
        db.flush()
        st["backfill_id"] = str(bf.id)
        save_state(st)

        # Tanggal pertama: sudah selesai. Baca ASIK tidak menemukan pasien; penggabungan 0 pasien.
        r1s = t - timedelta(minutes=6)
        r1 = CronRun(puskesmas_id=pk.id, target_date=d1, source_scope=CronSourceScope.BOTH, cron_backfill_id=bf.id,
                     triggered_by_id=admin.id, status=CronRunStatus.SUCCESS, current_step_attempt=1,
                     sync_total=0, started_at=r1s, finished_at=r1s + timedelta(minutes=3, seconds=40),
                     created_at=r1s)
        db.add(r1)
        db.flush()
        st["cron_runs"].append(str(r1.id))
        sj1 = ScrapeJob(puskesmas_id=pk.id, kind=ScrapeKind.ASIK, date_filter=d1.isoformat(),
                        triggered_by_id=admin.id, triggered_by_type=TriggererType.CRON, status=ScrapeStatus.SUCCESS,
                        cron_run_id=r1.id, celery_task_id=task_id(), scraped_count=0, inserted_count=0,
                        updated_count=0, started_at=r1s + timedelta(seconds=8),
                        finished_at=r1s + timedelta(minutes=3), created_at=r1s + timedelta(seconds=8),
                        **metrics(172))
        mj1 = MergeJob(puskesmas_id=pk.id, date_filter=d1.isoformat(), triggered_by_id=admin.id,
                       triggered_by_type=TriggererType.CRON, status=MergeStatus.SUCCESS, cron_run_id=r1.id,
                       celery_task_id=task_id(), force_remerge=False, total_count=0, processed_count=0,
                       succeeded_count=0, failed_count=0, skipped_count=0,
                       started_at=r1s + timedelta(minutes=3, seconds=4),
                       finished_at=r1s + timedelta(minutes=3, seconds=5),
                       created_at=r1s + timedelta(minutes=3, seconds=4), **metrics(1.1, heavy=False))
        db.add_all([sj1, mj1])
        db.flush()
        r1.asik_scrape_job_id, r1.merge_job_id = sj1.id, mj1.id
        st["scrape_jobs"].append(str(sj1.id))
        st["merge_jobs"].append(str(mj1.id))
        save_state(st)
        for line in login_lines() + scrape_lines(d1, []) + [f"Saved to: output/ckg_pelayanan_{d1}.json"]:
            push(st, "scrape", sj1.id, line, publish=False)
        for line in ["start: 0 matched patient(s) targeted (force=False)", "done: succeeded=0 failed=0 skipped=0"]:
            push(st, "merge", mj1.id, line, publish=False)

        # Tanggal kedua: SEDANG berjalan di Baca ASIK (Tarik SIMPUS sudah selesai).
        r2s = r1.finished_at + timedelta(seconds=2)
        r2 = CronRun(puskesmas_id=pk.id, target_date=d2, source_scope=CronSourceScope.BOTH, cron_backfill_id=bf.id,
                     triggered_by_id=admin.id, status=CronRunStatus.RUNNING, current_step=CronStep.ASIK,
                     current_step_attempt=1, started_at=r2s, created_at=r2s)
        db.add(r2)
        db.flush()
        st["cron_runs"].append(str(r2.id))
        bf.current_cron_run_id = r2.id
        sj2 = ScrapeJob(puskesmas_id=pk.id, kind=ScrapeKind.ASIK, date_filter=d2.isoformat(),
                        triggered_by_id=admin.id, triggered_by_type=TriggererType.CRON, status=ScrapeStatus.RUNNING,
                        cron_run_id=r2.id, celery_task_id=task_id(), started_at=r2s + timedelta(seconds=6),
                        created_at=r2s + timedelta(seconds=6))
        db.add(sj2)
        db.flush()
        r2.asik_scrape_job_id = sj2.id
        st.update({"run_id": str(r2.id), "scrape_job_id": str(sj2.id)})
        st["scrape_jobs"].append(str(sj2.id))
        db.commit()
        save_state(st)
        # Tiga baris awal sudah ada sebelum halaman dibuka (backlog SSE), sisanya diputar `baca-asik`.
        for line in login_lines()[:4]:
            push(st, "scrape", sj2.id, line, publish=False)
        out({"backfill_id": st["backfill_id"], "run_id": st["run_id"], "scrape_job_id": st["scrape_job_id"],
             "puskesmas": pk.name, "dates": st["dates"], "backlog_last": login_lines()[3].strip()})
    finally:
        db.close()


def cmd_baca_asik(a) -> None:
    st = load_state()
    need(st, "run_id", "scrape_job_id")
    d2 = date.fromisoformat(st["dates"][1])
    pa = {**st["pasien"]["a"], "ticket": ticket(d2)}
    sj_id = uuid.UUID(st["scrape_job_id"])
    time.sleep(a.tunda)  # beri waktu SSE berlangganan setelah backlog terkirim
    play(st, "scrape", sj_id, login_lines()[4:] + scrape_lines(d2, [pa]), a.tempo)
    push(st, "scrape", sj_id, f"Saved to: output/ckg_pelayanan_{d2}.json")
    db = SessionLocal()
    try:
        sj = db.get(ScrapeJob, sj_id)
        t = now()
        dur = (t - sj.started_at).total_seconds()
        sj.status, sj.finished_at = ScrapeStatus.SUCCESS, t
        sj.scraped_count, sj.inserted_count, sj.updated_count = 1, 0, 1
        for k, v in metrics(dur).items():
            setattr(sj, k, v)
        db.commit()  # baris dulu, baru event terminal
        terminal("scrape", sj_id, "__done__")

        # cron.advance -> Penggabungan (lokal, cepat). 1 pasien: pasien A kini Cocok.
        run = db.get(CronRun, uuid.UUID(st["run_id"]))
        run.current_step = CronStep.MERGE
        mj = MergeJob(puskesmas_id=run.puskesmas_id, date_filter=d2.isoformat(),
                      triggered_by_id=uuid.UUID(st["admin_id"]), triggered_by_type=TriggererType.CRON,
                      status=MergeStatus.RUNNING, cron_run_id=run.id, celery_task_id=task_id(),
                      force_remerge=False, total_count=1, processed_count=0, succeeded_count=0, failed_count=0,
                      skipped_count=0, started_at=now(), created_at=now())
        db.add(mj)
        db.flush()
        run.merge_job_id = mj.id
        st["merge_jobs"].append(str(mj.id))
        st["merge_job_id"] = str(mj.id)
        db.commit()
        save_state(st)
        play(st, "merge", mj.id, ["start: 1 matched patient(s) targeted (force=False)",
                                  f"[run] {pa['nik']} {pa['nama'].upper()}"], 0.5)
        mj.processed_count = mj.succeeded_count = 1
        mj.status, mj.finished_at = MergeStatus.SUCCESS, now()
        for k, v in metrics((mj.finished_at - mj.started_at).total_seconds(), heavy=False).items():
            setattr(mj, k, v)
        db.commit()
        push(st, "merge", mj.id, "done: succeeded=1 failed=0 skipped=0")
        terminal("merge", mj.id, "__done__")

        # cron.advance -> Isi ASIK (sync). Job pasien A berjalan.
        run.current_step, run.sync_total = CronStep.SYNC, 1
        sy = SyncJob(puskesmas_id=run.puskesmas_id, patient_id=uuid.UUID(pa["id"]), cron_run_id=run.id,
                     triggered_by_id=uuid.UUID(st["admin_id"]), triggered_by_type=TriggererType.CRON,
                     status=SyncStatus.RUNNING, celery_task_id=task_id(), forms_total=len(FILL_FORMS),
                     started_at=now(), created_at=now())
        db.add(sy)
        db.flush()
        st["sync_jobs"].append(str(sy.id))
        st["sync_a"] = str(sy.id)
        db.commit()
        save_state(st)
        push(st, "sync", sy.id, "", publish=False)
        push(st, "sync", sy.id, "Step 1: Login", publish=False)
        push(st, "sync", sy.id, "  Already logged in! (session reuse worked)", publish=False)
        out({"scrape_job_id": str(sj_id), "merge_job_id": str(mj.id), "sync_job_id": str(sy.id)})
    finally:
        db.close()


def cmd_sync(a) -> None:
    st = load_state()
    need(st, "sync_a")
    d2 = date.fromisoformat(st["dates"][1])
    pa = {**st["pasien"]["a"], "tanggal": d2}
    sy_id = uuid.UUID(st["sync_a"])
    time.sleep(a.tunda)
    play(st, "sync", sy_id, ["", "Step 2: Navigate to CKG Umum → Pelayanan", "  Navigated directly to /ckg-pelayanan"]
         + sync_lines(pa, "Selesai Pemeriksaan"), a.tempo)
    db = SessionLocal()
    try:
        sy = db.get(SyncJob, sy_id)
        t = now()
        sy.status, sy.finished_at = SyncStatus.SUCCESS, t
        sy.forms_succeeded, sy.forms_failed, sy.forms_skipped = len(FILL_FORMS), 0, 0
        sy.notes = sync_notes("selesai_pemeriksaan")
        # Satu-satunya tulisan ke baris pasien: kolom ini saja, lewat SQL mentah (updated_at tidak ikut berubah).
        # Nilai asli (termasuk beda SQL NULL vs JSON null) dicatat dulu dan dipulihkan persis oleh `hapus`.
        if "fills_asli" not in st:
            is_null, asli = db.execute(text("SELECT asik_default_fills IS NULL, asik_default_fills::text FROM patients "
                                            "WHERE id = CAST(:id AS uuid)"), {"id": pa["id"]}).one()
            st["fills_asli"] = {"id": pa["id"], "sql_null": is_null, "json": asli}
            save_state(st)
        db.execute(text("UPDATE patients SET asik_default_fills = CAST(:v AS jsonb) WHERE id = CAST(:id AS uuid)"),
                   {"v": json.dumps(DEFAULT_FILLS, ensure_ascii=False), "id": pa["id"]})
        for k, v in metrics((t - sy.started_at).total_seconds()).items():
            setattr(sy, k, v)
        db.commit()
        terminal("sync", sy_id, "__done__")

        # create.run_cron_batch: langkah Daftarkan ke ASIK. sync_total ditambah jumlah job yang akan dibuka (2).
        run = db.get(CronRun, uuid.UUID(st["run_id"]))
        run.current_step = CronStep.CREATE
        run.sync_total = (run.sync_total or 0) + 2
        jb = new_create_job(db, st, run, "b")
        db.commit()
        save_state(st)
        pb = st["pasien"]["b"]
        push(st, "sync", jb, f"[create] registering NIK {pb['nik']} into ASIK (exam date {d2.isoformat()})",
             publish=False)
        out({"sync_job_id": str(sy_id), "create_b": str(jb)})
    finally:
        db.close()


def new_create_job(db, st: dict, run: CronRun, key: str) -> uuid.UUID:
    p = st["pasien"][key]
    job = SyncJob(puskesmas_id=run.puskesmas_id, patient_id=uuid.UUID(p["id"]), cron_run_id=run.id,
                  triggered_by_id=uuid.UUID(st["admin_id"]), triggered_by_type=TriggererType.CRON,
                  status=SyncStatus.RUNNING, celery_task_id=task_id(), forms_total=0,
                  started_at=now(), created_at=now())
    db.add(job)
    db.flush()
    st["sync_jobs"].append(str(job.id))
    st[f"create_{key}"] = str(job.id)
    return job.id


def cmd_daftarkan(a) -> None:
    st = load_state()
    need(st, "create_b")
    d2 = date.fromisoformat(st["dates"][1])
    pb = {**st["pasien"]["b"], "tanggal": d2, "ticket": ticket(d2)}
    jb = uuid.UUID(st["create_b"])
    time.sleep(a.tunda)
    play(st, "sync", jb, register_lines(pb, until_outcome="would_create")
         + [f"[create] registered (ticket={pb['ticket']} hadir=True) → filling exam via sync",
            "", "Step 1: Login", "  Already logged in! (session reuse worked)",
            "", "Step 2: Navigate to CKG Umum → Pelayanan", "  Navigated directly to /ckg-pelayanan"]
         + sync_lines(pb, "Belum Pemeriksaan", started_exam=True), a.tempo)
    db = SessionLocal()
    try:
        job = db.get(SyncJob, jb)
        t = now()
        job.status, job.finished_at = SyncStatus.SUCCESS, t
        job.forms_total = job.forms_succeeded = len(FILL_FORMS)
        job.forms_failed, job.forms_skipped = 0, 0
        job.notes = sync_notes("belum_pemeriksaan")
        for k, v in metrics((t - job.started_at).total_seconds()).items():
            setattr(job, k, v)
        db.commit()
        terminal("sync", jb, "__done__")

        # Pasien C: Dukcapil menolak -> GAGAL (create_patient.py _REGISTER_FAIL_REASON).
        run = db.get(CronRun, uuid.UUID(st["run_id"]))
        jc = new_create_job(db, st, run, "c")
        db.commit()
        save_state(st)
        pc = st["pasien"]["c"]
        reason = "dukcapil_invalid: Dukcapil validation failed (NIK / name / DOB mismatch)"
        play(st, "sync", jc, [f"[create] registering NIK {pc['nik']} into ASIK (exam date {d2.isoformat()})"]
             + register_lines(pc, until_outcome="dukcapil_invalid")
             + [f"[create] not created — {reason}"], a.tempo)
        job_c = db.get(SyncJob, jc)
        job_c.status, job_c.finished_at, job_c.error_message = SyncStatus.FAILED, now(), reason
        job_c.forms_succeeded = job_c.forms_failed = job_c.forms_skipped = 0
        db.commit()
        terminal("sync", jc, "__failed__")
        out({"create_b": str(jb), "create_c": str(jc)})
    finally:
        db.close()


def cmd_selesai(a) -> None:
    st = load_state()
    need(st, "run_id", "backfill_id")
    d3 = date.fromisoformat(st["dates"][2])
    db = SessionLocal()
    try:
        run = db.get(CronRun, uuid.UUID(st["run_id"]))
        t = now()
        run.status, run.current_step, run.finished_at = CronRunStatus.SUCCESS, None, t
        bf = db.get(CronBackfill, uuid.UUID(st["backfill_id"]))
        r3 = CronRun(puskesmas_id=run.puskesmas_id, target_date=d3, source_scope=CronSourceScope.BOTH,
                     cron_backfill_id=bf.id, triggered_by_id=uuid.UUID(st["admin_id"]),
                     status=CronRunStatus.RUNNING, current_step=CronStep.SIMPUS, current_step_attempt=1,
                     started_at=t + timedelta(seconds=2), created_at=t + timedelta(seconds=2))
        db.add(r3)
        db.flush()
        st["cron_runs"].append(str(r3.id))
        bf.completed_dates, bf.cursor_date, bf.current_cron_run_id = 2, d3, r3.id
        db.commit()
        save_state(st)
        out({"run_id": st["run_id"], "next_run_id": str(r3.id)})
    finally:
        db.close()


def cmd_hapus(a) -> None:
    """Hapus hanya yang tercatat di state (buatan skrip ini). Urutan mengikuti FK melingkar run <-> job."""
    st = load_state()
    if not st:
        out({"hapus": "tidak ada state"})
        return
    ids = lambda k: [uuid.UUID(i) for i in st.get(k, [])]  # noqa: E731
    db = SessionLocal()
    try:
        if st.get("backfill_id"):
            db.execute(update(CronBackfill).where(CronBackfill.id == uuid.UUID(st["backfill_id"]))
                       .values(current_cron_run_id=None).execution_options(synchronize_session=False))
        if ids("cron_runs"):
            db.execute(update(CronRun).where(CronRun.id.in_(ids("cron_runs")))
                       .values(asik_scrape_job_id=None, merge_job_id=None)
                       .execution_options(synchronize_session=False))
        n = {}
        for model, k in ((SyncJob, "sync_jobs"), (MergeJob, "merge_jobs"), (ScrapeJob, "scrape_jobs"),
                         (CronRun, "cron_runs")):
            if ids(k):
                n[k] = db.execute(delete(model).where(model.id.in_(ids(k)))
                                  .execution_options(synchronize_session=False)).rowcount
        fa = st.get("fills_asli")
        if fa:
            db.execute(text("UPDATE patients SET asik_default_fills = "
                            + ("NULL" if fa["sql_null"] else "CAST(:v AS jsonb)") + " WHERE id = CAST(:id AS uuid)"),
                       {"v": fa["json"], "id": fa["id"]} if not fa["sql_null"] else {"id": fa["id"]})
            n["fills_dipulihkan"] = 1
        if st.get("backfill_id"):
            n["backfill"] = db.execute(delete(CronBackfill).where(CronBackfill.id == uuid.UUID(st["backfill_id"]))
                                       .execution_options(synchronize_session=False)).rowcount
        db.commit()
    finally:
        db.close()
    keys = st.get("redis_keys", [])
    if keys:
        RC.delete(*keys)
    STATE.unlink()
    out({"hapus": n, "redis_keys": len(keys)})


def cmd_status(a) -> None:
    st = load_state()
    out({k: v for k, v in st.items() if k not in ("redis_keys",)})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("siapkan")
    s.add_argument("--puskesmas", default="Puskesmas Cibening")
    s.add_argument("--dari")
    s.add_argument("--sampai")
    s.add_argument("--boleh-dijeda", action="store_true", help="hanya untuk uji; cerita butuh login sudah dilanjutkan")
    for name in ("baca-asik", "sync", "daftarkan"):
        p = sub.add_parser(name)
        p.add_argument("--tempo", type=float, default=0.55, help="detik per baris log (rata-rata)")
        p.add_argument("--tunda", type=float, default=1.5, help="jeda sebelum baris pertama")
    for name in ("selesai", "hapus", "status"):
        sub.add_parser(name)
    args = ap.parse_args()
    {"siapkan": cmd_siapkan, "baca-asik": cmd_baca_asik, "sync": cmd_sync, "daftarkan": cmd_daftarkan,
     "selesai": cmd_selesai, "hapus": cmd_hapus, "status": cmd_status}[args.cmd](args)
