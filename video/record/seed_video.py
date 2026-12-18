"""Seeder data FIKTIF untuk seri video tutorial CKG Bot.

Hanya untuk database lokal `ckg_video` (rancangan-series-tutorial-ckg-bot.md §3).
Tidak ada permintaan ke ASIK: sisi ASIK diisi sebagai blob `scraped_asik_data`
berbentuk keluaran scraper, sisi SIMPUS lewat `store_visits` (atau pull dari
SIMPUS lokal), lalu MERGE ASLI dijalankan in-process (MERGE_USE_LLM=false).
Riwayat job (Baca ASIK, sync, daftarkan, jadwal harian) ditulis sebagai baris
job yang sudah selesai, dengan log di kunci Redis yang dibaca halaman detail.

    DATABASE_URL=postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video \
        backend/.venv/bin/python video/record/seed_video.py latar|sukamaju-malam|cek

- latar          : akun, 3 puskesmas latar, pasien sebulan, riwayat job. Bisa diulang
                   (hapus lalu buat ulang baris yang tercatat di .dibuat-video.json).
- sukamaju-malam : sisi ASIK Sukamaju + pull SIMPUS lokal + merge + "jalan malam".
                   Butuh puskesmas Sukamaju (dari SSO) dan .dibuat-simpus.json.
- cek            : ringkasan jumlah, tanpa rahasia.
"""

from __future__ import annotations

import json
import os
import random
import secrets
import sys
import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"
MARKER = HERE / ".dibuat-video.json"
AKUN = HERE / ".akun-video.json"
SIMPUS_FILE = HERE / ".dibuat-simpus.json"
JKT = ZoneInfo("Asia/Jakarta")


def _guard_url() -> None:
    from sqlalchemy.engine import make_url

    raw = os.environ.get("DATABASE_URL")
    if not raw:
        sys.exit("DATABASE_URL belum di-set (harus .../ckg_video di localhost).")
    url = make_url(raw)
    if url.database != "ckg_video" or url.host not in ("localhost", "127.0.0.1"):
        sys.exit(f"Ditolak: hanya DB ckg_video di localhost (dapat {url.host}/{url.database}).")


_guard_url()
PHASE = sys.argv[1] if len(sys.argv) > 1 else ""
os.environ["MERGE_USE_LLM"] = "false"
if PHASE == "sukamaju-malam":
    # Sama dengan worker yang berjalan: SIMPUS lokal (SIDAK-BE) di :8001.
    os.environ.setdefault("SIMPUS_API_URL", "http://127.0.0.1:8001")
os.chdir(BACKEND)  # settings membaca backend/.env relatif terhadap cwd
sys.path.insert(0, str(BACKEND))

import redis  # noqa: E402
from sqlalchemy import func, select, text, update  # noqa: E402

from app.config import settings  # noqa: E402
from app.core.security import decrypt_json, hash_password  # noqa: E402
from app.crud import patient as patient_crud  # noqa: E402
from app.crud import puskesmas as puskesmas_crud  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models.admin import Admin  # noqa: E402
from app.models.cron_backfill import CronBackfill, CronBackfillStatus  # noqa: E402
from app.models.cron_config import CronConfig, CronMergeMode, CronSourceScope, CronSyncMode  # noqa: E402
from app.models.cron_run import CronRun, CronRunStatus, CronStep  # noqa: E402
from app.models.merge_job import MergeJob, MergeStatus  # noqa: E402
from app.models.patient import MatchStatus, Patient  # noqa: E402
from app.models.puskesmas import Puskesmas  # noqa: E402
from app.models.scrape_job import ScrapeJob, ScrapeKind, ScrapeStatus, TriggererType  # noqa: E402
from app.models.simpus_visit import SimpusVisit  # noqa: E402
from app.models.sync_job import SyncJob, SyncStatus  # noqa: E402
from app.models.user import User  # noqa: E402
from app.schemas.puskesmas import CredIn  # noqa: E402
from app.services import asik_login_breaker as breaker  # noqa: E402
from app.services.plausibility import clear_out_of_range  # noqa: E402
from app.services.simpus_to_asik import simpus_to_asik  # noqa: E402
from app.tasks.merge import _age_years, run_merge  # noqa: E402
from app.tasks.simpus import NOT_LINKED_MSG, store_visits  # noqa: E402

if engine.url.database != "ckg_video" or engine.url.host not in ("localhost", "127.0.0.1"):
    sys.exit("Ditolak: engine aplikasi tidak menunjuk ke ckg_video lokal.")

RC = redis.from_url(settings.REDIS_URL, decode_responses=True)
MERGE_LOG_KEYS: list[str] = []  # kunci log merge yang dibuat run ini (dicatat ke marker)

# ─────────────────────────── data fiktif ─────────────────────────────────────

BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]
NAMA_L = ["Agus", "Asep", "Bambang", "Cecep", "Dadang", "Dedi", "Endang", "Eko", "Fauzi",
          "Gilang", "Hadi", "Iwan", "Jajang", "Kurnia", "Lukman", "Maman", "Nandang", "Opik",
          "Rahmat", "Ridwan", "Saepul", "Tatang", "Ujang", "Wawan", "Yayan", "Yusuf",
          "Rizki", "Hendri", "Dodi", "Aep"]
NAMA_P = ["Ai", "Ani", "Cucu", "Dewi", "Euis", "Fitri", "Imas", "Iis", "Lilis", "Neneng",
          "Nining", "Nur", "Popon", "Rina", "Rosita", "Siti", "Tati", "Tuti", "Wulan", "Yanti",
          "Yeni", "Eneng", "Mimin", "Ratna", "Sri", "Leni", "Heni", "Nia", "Rika", "Ela"]
NAMA_B = ["Hidayat", "Suryana", "Rohmat", "Saputra", "Permana", "Kusnadi", "Sunarya",
          "Gunawan", "Setiadi", "Mulyana", "Nurjanah", "Rahayu", "Hasanah", "Komariah",
          "Maryani", "Sumarna", "Wijaya", "Hermawan", "Supriatna", "Ruhiyat", "Kurniasih",
          "Sopiah", "Fauziah", "Juhaeni", "Setiawati", "Nurhayati"]
TEMPAT = ["Bekasi", "Karawang", "Bogor", "Cianjur", "Garut", "Purwakarta", "Subang",
          "Sumedang", "Tasikmalaya", "Kuningan", "Majalengka", "Indramayu"]
KAMPUNG = ["Kp. Babakan", "Kp. Cikuda", "Kp. Pasirgede", "Kp. Sukasari", "Kp. Cilalung",
           "Kp. Gardu", "Kp. Rawabebek", "Kp. Pulo", "Kp. Ciherang", "Kp. Legok"]
PEKERJAAN = ["Ibu Rumah Tangga", "Wiraswasta", "Buruh Harian Lepas", "Petani/Pekebun",
             "Karyawan Swasta", "Pedagang", "Pensiunan", "Belum/Tidak Bekerja"]

# Wilayah fiktif: "Kabupaten Sukajaya" (kode 3299, tidak dipakai kabupaten nyata).
PROV = {"name": "JAWA BARAT", "code": "32"}
KAB = {"name": "KAB. SUKAJAYA", "code": "3299"}

PUSKESMAS = {
    "mekarsari": {"name": "Puskesmas Mekarsari", "simpus_id": 990101, "kec": "01",
                  "kecamatan": "MEKARSARI", "kelurahan": "MEKARSARI",
                  "petugas": ("Dewi Kartika, A.Md.Keb.", 990201, "dewi.mekarsari")},
    "cibening": {"name": "Puskesmas Cibening", "simpus_id": 990102, "kec": "02",
                 "kecamatan": "CIBENING", "kelurahan": "CIBENING",
                 "petugas": ("Asep Saepudin, S.Kep.", 990202, "asep.cibening")},
    # Puskesmas lama yang belum ditautkan ke SIMPUS (Ep. 5.2): simpus_id kosong.
    "sindangsari": {"name": "Puskesmas Sindangsari", "simpus_id": None, "kec": "03",
                    "kecamatan": "SINDANGSARI", "kelurahan": "SINDANGSARI", "petugas": None},
}
KEC_SUKAMAJU = "04"

# Formulir yang di ASIK diisi pasien sendiri (Pemeriksaan Mandiri).
MANDIRI_PREFIX = ("Demografi", "Kesehatan Jiwa", "Penapisan Risiko Kanker Paru")
JIWA_QS = [
    "Dalam 2 minggu terakhir, seberapa sering anda kurang/ tidak bersemangat dalam melakukan kegiatan sehari-hari?",
    "Dalam 2 minggu terakhir, seberapa sering anda merasa murung, tertekan, atau putus asa?",
    "Dalam 2 minggu terakhir, seberapa sering anda merasa gugup, cemas, atau gelisah?",
    "Dalam 2 minggu terakhir, seberapa sering anda tidak mampu mengendalikan rasa khawatir?",
]
GIZI_BB = "Berat Badan (Kg)"
GIZI_TB = "Pengukuran Tinggi Badan (cm)"


def today_jkt() -> date:
    return datetime.now(JKT).date()


def at(d: date, hh: int, mm: int = 0, ss: int = 0) -> datetime:
    return datetime.combine(d, time(hh, mm, ss), JKT).astimezone(UTC)


def years(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def fmt_id(d: date) -> str:
    return f"{d.day} {BULAN[d.month]} {d.year}"


def make_nik(rng: random.Random, kec: str, birth: date, female: bool, used: set) -> str:
    dd = birth.day + (40 if female else 0)
    while True:
        nik = f"3299{kec}{dd:02d}{birth.month:02d}{birth.year % 100:02d}{rng.randint(1, 9999):04d}"
        if nik not in used:
            used.add(nik)
            return nik


def asik_str(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def simpus_item(p: dict, id_kunjungan: int) -> dict:
    """Satu kunjungan CKG berbentuk item SIDAK-BE `ckgpull/kunjungan`."""
    r = p["rng"]
    age = years(p["birth"], p["tanggal"])
    female = p["jk"] == "P"
    vit = p["vital"]
    lab = [{"nama_parameter": "Gula Darah Sewaktu", "nilai": str(vit["gds"])}]
    if r.random() < 0.6:
        lab.append({"nama_parameter": "Hemoglobin", "nilai": f"{vit['hb']:.1f}"})
    if r.random() < 0.5:
        lab.append({"nama_parameter": "HIV", "nilai": "Negatif"})
        lab.append({"nama_parameter": "Sipilis", "nilai": "Negatif"})
    if age >= 40 and r.random() < 0.5:
        lab.append({"nama_parameter": "Kolesterol Total", "nilai": str(r.randint(150, 260))})
    skrining = {
        "hipertensi": {"riwayat_darah_tinggi": int(vit["sis"] >= 140), "olahraga_rutin": r.randint(0, 1)},
        "dm": {"riwayat_dm": int(vit["gds"] >= 200)},
        "puma": {"merokok": 0 if female else r.choice([0, 0, 1, 2]), "napas_pendek": 0,
                 "batuk": r.choice([0, 0, 1]), "berdahak": 0, "pernah_tes_spirometri": 0},
        "indera_penglihatan": {"hasil_pemeriksaan_tajam_penglihatan": r.choice([2, 2, 2, 1]),
                               "lensa_keruh": int(age >= 60 and r.random() < 0.3)},
        "indera_pendengaran": {"hasil_tes_berbisik_modifikasi": r.choice([1, 1, 1, 0]),
                               "hasil_pemeriksaan_telinga_luar": "Normal"},
        "tbc": {"batuk_2mgg_dahak_darah": 0, "kontak_erat_tbc": int(r.random() < 0.1),
                "sesak_napas": 0, "nyeri_dada": 0, "benjolan_leher_ketiak": 0,
                "riwayat_pengobatan_tbc": 0},
    }
    if p["jiwa"]:
        skrining["jiwa_phq_gad_ii"] = {f"q{i}": r.choice([0, 0, 0, 1]) for i in range(1, 5)}
    if age >= 60:
        skrining["lansia"] = {"penurunan_mobilisasi": int(r.random() < 0.3),
                              "penurunan_kognitif_ingatan": int(r.random() < 0.2),
                              "penurunan_kognitif_orientasi_waktu_tempat": 0,
                              "gejala_depresi_sedih": int(r.random() < 0.15), "lila_kecil": 0}
    return {
        "id_kunjungan": id_kunjungan,
        "tanggal": p["tanggal"].isoformat(),
        "kunjungan": {"umur": age, "umur_bulan": 0, "umur_hari": 0},
        "pasien": {
            "nik": p["nik"], "nama_lengkap": p["nama"], "tempat_lahir": p["tempat"],
            "tanggal_lahir": p["birth"].isoformat(), "jenis_kelamin": p["jk"],
            "status": p["kawin"], "alamat": p["alamat"],
        },
        "pemeriksaan": [{
            "berat": p.get("bb_simpus", f"{vit['bb']:.2f}"),
            "tinggi": f"{vit['tb']:.2f}", "lingkar_perut": f"{vit['lp']:.2f}",
            "systole": p.get("sis_simpus", f"{vit['sis']:.2f}"), "diastole": f"{vit['dia']:.2f}",
        }],
        "diagnosa": [{"kode_diagnosa": "Z00.0"}],
        "laborat": [{}],
        "laborat_detail": lab,
        "catatan_medis": [{"penyandang_cacat": 0}],
        "gigi": [],
        "skrining": skrining,
        "posyandu": [],
    }


def asik_blob(p: dict, item: dict, mode: str, overrides: dict | None = None) -> dict:
    """Keluaran scraper ASIK untuk satu pasien, diturunkan dari kunjungan yang sama
    (label form/pertanyaan persis), lalu diubah sesuai `mode`:
    sama | gap (ASIK belum punya sebagian form) | konflik | tanpa_gizi."""
    r = p["rng"]
    conv = simpus_to_asik(item)
    nakes, mandiri = [], []
    for form, fields in conv.items():
        if form == "identitas_pasien" or not isinstance(fields, dict):
            continue
        fd = {k: asik_str(v) for k, v in fields.items() if v is not None and v != ""}
        if not fd:
            continue
        (mandiri if form.startswith(MANDIRI_PREFIX) else nakes).append({"layanan": form, "form_data": fd})
    gizi = next((e for e in nakes if e["layanan"].startswith("Gizi")), None)
    if mode == "gap":
        labs = [e for e in nakes if e["layanan"].startswith(("Pemeriksaan HIV", "Pemeriksaan Sifilis",
                                                            "Pemeriksaan Fibrosis", "Skrining Telinga"))]
        for e in labs[: r.randint(1, 2)]:
            nakes.remove(e)
        td = next((e for e in nakes if e["layanan"].startswith("Tekanan Darah")), None)
        if td:
            td["form_data"]["Tekanan Darah Sistolik Ke-2"] = asik_str(float(p["vital"]["sis"] - r.randint(2, 6)))
            td["form_data"]["Tekanan darah diastolik ke-2"] = asik_str(float(p["vital"]["dia"] - r.randint(0, 4)))
    elif mode == "konflik":
        choice = p.get("konflik") or r.choice(["tb", "sis", "gds", "kawin"])
        if choice == "tb" and gizi:
            gizi["form_data"][GIZI_TB] = asik_str(float(p["vital"]["tb"] + r.choice([-4, -3, 3, 5])))
        elif choice == "sis":
            td = next((e for e in nakes if e["layanan"].startswith("Tekanan Darah")), None)
            if td:
                td["form_data"]["Tekanan Darah Sistolik"] = asik_str(float(p["vital"]["sis"] + r.choice([-10, 8, 12])))
        elif choice == "gds":
            g = next((e for e in nakes if e["layanan"].startswith("Pemeriksaan Gula Darah")), None)
            if g:
                g["form_data"]["Gula Darah Sewaktu (GDS) (mg/dl)"] = str(p["vital"]["gds"] + r.choice([-14, 11, 23]))
        else:
            demo = next((e for e in mandiri if e["layanan"].startswith("Demografi")), None)
            if demo:
                demo["form_data"]["Status Perkawinan"] = "Cerai Mati" if p["kawin"] == "menikah" else "Menikah"
    elif mode == "tanpa_gizi" and gizi:
        nakes.remove(gizi)
    for (form_prefix, field), value in (overrides or {}).items():
        e = next((e for e in nakes + mandiri if e["layanan"].startswith(form_prefix)), None)
        if e:
            e["form_data"][field] = value
    tiket = f"CKG{p['tanggal']:%y%m%d}{r.randint(100000, 999999)}"
    individu = {
        "NIK": p["nik"], "Tanggal Lahir": fmt_id(p["birth"]),
        "Umur": f"{years(p['birth'], p['tanggal'])} Tahun",
        "Jenis Kelamin": "Perempuan" if p["jk"] == "P" else "Laki-laki",
        "Nama Ibu/Wali": "-", "Nomor Tiket": tiket, "Nama": p["nama"].upper(),
        "No. HP/WA orang tua": f"+628{r.randint(1000000000, 9999999999)}",
        "Pekerjaan": p["pekerjaan"],
    }
    if p.get("tempat"):
        individu["Tempat Lahir"] = p["tempat"]
    return {
        "detail_data": {
            "data_individu": individu,
            "data_domisili": {"Alamat Domisili": p["alamat"], "Provinsi": "Jawa Barat",
                              "Kota": "Kab. Sukajaya", "Kecamatan": p["kecamatan"].title(),
                              "Kelurahan": p["kecamatan"].title()},
        },
        "pemeriksaan_mandiri": mandiri,
        "pelayanan_nakes": nakes,
        "mandiri_scraped": True,
        "mandiri_complete": True,
    }


def new_person(rng: random.Random, kec: str, kecamatan: str, d: date, used: set,
               *, female: bool | None = None, age: int | None = None) -> dict:
    female = rng.random() < 0.58 if female is None else female
    age = age if age is not None else rng.choice([rng.randint(19, 39), rng.randint(40, 59), rng.randint(60, 78)])
    birth = date(d.year - age, rng.randint(1, 12), rng.randint(1, 28))
    if years(birth, d) != age:
        birth = birth.replace(year=birth.year - 1) if years(birth, d) < age else birth
    first = rng.choice(NAMA_P if female else NAMA_L)
    nama = f"{first} {rng.choice(NAMA_B)}"
    bb = rng.randint(45, 82) if not female else rng.randint(42, 75)
    tb = rng.randint(158, 172) if not female else rng.randint(145, 160)
    return {
        "rng": rng, "nama": nama, "jk": "P" if female else "L", "birth": birth,
        "nik": make_nik(rng, kec, birth, female, used), "tanggal": d,
        "tempat": rng.choice(TEMPAT), "kecamatan": kecamatan,
        "alamat": f"{rng.choice(KAMPUNG)} RT 0{rng.randint(1, 9)}/RW 0{rng.randint(1, 6)}",
        "kawin": "menikah" if age >= 24 and rng.random() < 0.85 else "belum_menikah",
        "pekerjaan": rng.choice(PEKERJAAN), "jiwa": rng.random() < 0.7,
        "vital": {"bb": float(bb), "tb": float(tb), "lp": float(rng.randint(68, 98)),
                  "sis": rng.choice([110, 118, 120, 124, 128, 130, 136, 142, 150]),
                  "dia": rng.choice([70, 76, 80, 82, 84, 88, 90]),
                  "gds": rng.choice([88, 95, 102, 110, 118, 126, 145, 168, 212]),
                  "hb": rng.uniform(11.2, 15.4)},
    }


# ─────────────────────────── marker & akun ───────────────────────────────────


def load_json(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    os.chmod(path, 0o600)


def wipe_puskesmas(db, ids: list[str]) -> None:
    """Hapus keras semua baris milik puskesmas yang dibuat seeder ini."""
    if not ids:
        return
    p = {"ids": [uuid.UUID(i) for i in ids]}
    for sql in (
        "UPDATE cron_backfills SET current_cron_run_id = NULL WHERE puskesmas_id = ANY(:ids)",
        "UPDATE cron_runs SET asik_scrape_job_id = NULL, epus_scrape_job_id = NULL, merge_job_id = NULL,"
        " cron_backfill_id = NULL WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM sync_jobs WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM merge_jobs WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM scrape_jobs WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM cron_runs WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM cron_backfills WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM cron_configs WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM simpus_visits WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM patients WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM users WHERE puskesmas_id = ANY(:ids)",
        "DELETE FROM puskesmas WHERE id = ANY(:ids)",
    ):
        db.execute(text(sql), p)
    db.commit()


def drop_redis(keys: list[str]) -> None:
    if keys:
        RC.delete(*keys)


# ─────────────────────────── penulis riwayat job ─────────────────────────────


class History:
    """Menulis baris job yang sudah selesai + log Redis-nya, dengan waktu mundur."""

    def __init__(self, db, redis_keys: list[str]):
        self.db = db
        self.keys = redis_keys

    def log(self, key: str, lines: list[str]) -> None:
        RC.delete(key)
        if lines:
            RC.rpush(key, *lines)
        RC.persist(key)
        self.keys.append(key)

    @staticmethod
    def metrics(rng: random.Random, dur: float, heavy: bool) -> dict:
        return {
            "duration_seconds": round(dur, 1),
            "cpu_avg_pct": round(rng.uniform(28, 55) if heavy else rng.uniform(4, 12), 1),
            "cpu_peak_pct": round(rng.uniform(85, 160) if heavy else rng.uniform(15, 40), 1),
            "mem_avg_mb": round(rng.uniform(380, 540) if heavy else rng.uniform(140, 190), 1),
            "mem_peak_mb": round(rng.uniform(620, 860) if heavy else rng.uniform(200, 260), 1),
            "resource_samples": max(1, int(dur / 2)),
        }

    def scrape_job(self, pk_id, rng, d: date, start: datetime, asik_rows: list[dict], *,
                   cron_run_id=None, triggered_by=None, error: str | None = None,
                   log_lines: list[str] | None = None) -> ScrapeJob:
        n = len(asik_rows)
        dur = 40 + n * rng.uniform(35, 55) if not error else rng.uniform(60, 140)
        job = ScrapeJob(
            puskesmas_id=pk_id, kind=ScrapeKind.ASIK, date_filter=d.isoformat(),
            triggered_by_id=triggered_by or pk_id,
            triggered_by_type=TriggererType.CRON if cron_run_id or triggered_by is None else TriggererType.ADMIN,
            status=ScrapeStatus.FAILED if error else ScrapeStatus.SUCCESS,
            cron_run_id=cron_run_id, started_at=start, finished_at=start + timedelta(seconds=dur),
            created_at=start, updated_at=start + timedelta(seconds=dur), error_message=error,
            celery_task_id=str(uuid.UUID(int=rng.getrandbits(128))),
        )
        if not error:
            job.scraped_count = n
            job.inserted_count = sum(1 for a in asik_rows if a["kind"] == "asik_only")
            job.updated_count = n - job.inserted_count
            for k, v in self.metrics(rng, dur, True).items():
                setattr(job, k, v)
        else:
            job.duration_seconds = round(dur, 1)
        self.db.add(job)
        self.db.flush()
        if log_lines is None:
            log_lines = asik_scrape_log(d, asik_rows, rng)
        self.log(f"scrape:job:{job.id}:log", log_lines)
        return job

    def sync_job(self, pk_id, patient_id, rng, start: datetime, *, cron_run_id=None,
                 forms: list[tuple[str, str, str, int]], status=SyncStatus.SUCCESS,
                 error: str | None = None, log_lines: list[str], found_tab="selesai_pemeriksaan",
                 notes: bool = True) -> SyncJob:
        dur = 35 + len(forms) * rng.uniform(9, 16)
        ok = sum(1 for f in forms if f[2] == "submitted")
        failed = sum(1 for f in forms if f[2] in ("form_load_timeout", "validation_error"))
        skipped = sum(1 for f in forms if f[2] in ("incomplete_data", "skipped_unchanged", "skipped_no_real_data"))
        note_txt = None
        if notes and status == SyncStatus.SUCCESS:
            lines = [f"Patient found in tab: {found_tab}"]
            # Seperti app/tasks/sync.py: form yang ditahan (nilai di luar batas) diberi penanda
            # HELD_MARKER, yang dibaca sync_failure_reason untuk kolom Keterangan petugas.
            held = [lay for _, lay, st, _ in forms if st == "incomplete_data"]
            if held:
                lines.append(f"[HELD:out_of_range] {len(held)} form: {', '.join(held)}")
            lines += [f"  {kind}: {lay} → {st} (filled={n}, skipped=0)" for kind, lay, st, n in forms]
            note_txt = "\n".join(lines)[:4000]
        job = SyncJob(
            puskesmas_id=pk_id, patient_id=patient_id, cron_run_id=cron_run_id,
            triggered_by_id=pk_id, triggered_by_type=TriggererType.CRON, status=status,
            celery_task_id=str(uuid.UUID(int=rng.getrandbits(128))),
            forms_total=len(forms) or None,
            forms_succeeded=ok if status == SyncStatus.SUCCESS else 0,
            forms_failed=failed if status == SyncStatus.SUCCESS else 0,
            forms_skipped=skipped if status == SyncStatus.SUCCESS else 0,
            notes=note_txt, error_message=error, started_at=start,
            finished_at=start + timedelta(seconds=dur), created_at=start,
            updated_at=start + timedelta(seconds=dur),
        )
        for k, v in self.metrics(rng, dur, True).items():
            setattr(job, k, v)
        self.db.add(job)
        self.db.flush()
        self.log(f"sync:job:{job.id}:log", log_lines)
        return job


def asik_scrape_log(d: date, rows: list[dict], rng: random.Random) -> list[str]:
    sedang = [r for r in rows if r.get("tab") == "sedang"]
    selesai = [r for r in rows if r.get("tab") != "sedang"]
    out = ["Reusing saved session...", f"Date filter set: {d:%d-%m-%Y} s/d {d:%d-%m-%Y}"]
    for tab, items in (("Sedang Pemeriksaan", sedang), ("Selesai Pemeriksaan", selesai)):
        out += ["", f"Scraping tab: {tab}", f"  Clicked tab: '{tab}'",
                f"  Expected records (from badge): {len(items)}"]
        if not items:
            out.append("  No list-claim records captured — tab might be empty")
            continue
        out += ["  Detected total pages: 1", f"  Total rows for '{tab}': {len(items)}",
                f"  mitra token: {secrets.token_hex(12)}…",
                f"  API scraping page 1/1 ({len(items)} rows)"]
        for r in items:
            blob = r["blob"]
            out += [f"    Patient (API): {r['nama'].upper()}",
                    f"      Mandiri: {len(blob['pemeriksaan_mandiri'])} forms → batch tabs",
                    f"      Nakes:   {len(blob['pelayanan_nakes'])} forms → batch tabs"]
        out.append("  No more pages (finished at page 1)")
    out.append(f"Saved {len(rows)} records to output/ckg_pelayanan_{d.isoformat()}.json")
    return out


def sync_forms(merged_like: dict, *, held: set[str] = frozenset()) -> list[tuple[str, str, str, int]]:
    """(kind, layanan, status, filled) per form yang punya isi, seperti runner sync."""
    forms = []
    for form, fields in merged_like.items():
        if form == "identitas_pasien" or not isinstance(fields, dict):
            continue
        filled = sum(1 for v in fields.values() if v is not None and v != "")
        if not filled and not any(f in fields for f in held):
            continue
        kind = "mandiri" if form.startswith(MANDIRI_PREFIX) else "nakes"
        if any(f in fields for f in held):
            forms.append((kind, form, "incomplete_data", filled))
        else:
            forms.append((kind, form, "submitted", filled))
    return forms


def sync_log(p: dict, forms, defaults: list[dict], *, create: dict | None = None,
             tail: list[str] | None = None) -> list[str]:
    out = []
    if create:
        out += [f"[create] registering NIK {p['nik']} into ASIK (exam date {p['tanggal'].isoformat()})",
                "Reusing saved session...", "Step 2: Open Cari/Daftarkan Individu",
                "Step 3: Daftar Baru → Formulir Pendaftaran", "Step 4: Fill identitas",
                "Step 5: Tanggal Lahir (vue2-datepicker)", "Step 6: Tanggal Pemeriksaan",
                f"    picked exam day={p['tanggal'].day} quota=OK", "Step 7: Selanjutnya",
                "    · Status Pernikahan", "    · Penyandang disabilitas", "    · Pekerjaan",
                "    · Alamat Domisili (cascade)", "    · Detail Alamat Domisili",
                "Step 12: Daftarkan dengan NIK (COMMIT)", f"    committed — ticket = {create['ticket']}",
                f"[create] registered (ticket={create['ticket']} hadir=True) → filling exam via sync"]
        if create.get("implausible"):
            out.append("[create] di luar batas wajar, tidak dikirim: " + ", ".join(create["implausible"]))
    else:
        out += [f"sync NIK {p['nik']} · tanggal pemeriksaan {p['tanggal'].isoformat()}",
                "Reusing saved session...", "Patient found in tab: selesai_pemeriksaan"]
    for kind, lay, st, n in forms:
        out.append(f"  {kind}: {lay} → {st} (filled={n}, skipped=0)")
        for d in defaults:
            if d["layanan"] == lay:
                out.append(f"    default: {d['question']} = {d['value']}")
    out += tail or []
    ok = sum(1 for f in forms if f[2] == "submitted")
    sk = sum(1 for f in forms if f[2] in ("incomplete_data", "skipped_unchanged"))
    fl = sum(1 for f in forms if f[2] in ("form_load_timeout", "validation_error"))
    out.append(f"done: {ok} submitted, {sk} skipped, {fl} failed")
    return out


def jiwa_defaults(item: dict) -> list[dict]:
    if "jiwa_phq_gad_ii" in (item.get("skrining") or {}):
        return []
    return [{"layanan": "Kesehatan Jiwa", "question": q, "value": "Tidak sama sekali", "kind": "radio"}
            for q in JIWA_QS]


def run_real_merge(db, pk_id, d: date | None, *, cron_run_id=None, triggered_by=None,
                   patient_id=None, force=False) -> MergeJob:
    job = MergeJob(
        puskesmas_id=pk_id, patient_id=patient_id, date_filter=d.isoformat() if d else None,
        triggered_by_id=triggered_by or pk_id,
        triggered_by_type=TriggererType.CRON if cron_run_id or triggered_by is None else TriggererType.ADMIN,
        force_remerge=force, cron_run_id=cron_run_id, status=MergeStatus.PENDING,
    )
    db.add(job)
    db.commit()
    run_merge.run(str(job.id))  # merge ASLI, in-process, tanpa LLM
    # Log merge ditulis aplikasi dengan TTL 24 jam; simpan agar masih ada saat rekaman.
    RC.persist(f"merge:job:{job.id}:log")
    MERGE_LOG_KEYS.append(f"merge:job:{job.id}:log")
    db.expire_all()
    job = db.get(MergeJob, job.id)
    if job.status != MergeStatus.SUCCESS:
        raise RuntimeError(f"merge gagal ({d}): {job.error_message}")
    return job


def backdate_merge(db, job: MergeJob, start: datetime, rng: random.Random) -> datetime:
    dur = 2 + (job.total_count or 0) * rng.uniform(0.4, 0.9)
    end = start + timedelta(seconds=dur)
    vals = {"created_at": start, "started_at": start, "finished_at": end, "updated_at": end,
            "duration_seconds": round(dur, 1)}
    vals.update({k: v for k, v in History.metrics(rng, dur, False).items() if k != "duration_seconds"})
    db.execute(update(MergeJob).where(MergeJob.id == job.id).values(**vals))
    db.execute(update(Patient).where(Patient.puskesmas_id == job.puskesmas_id,
                                     Patient.merged_at.isnot(None),
                                     Patient.merged_at > end + timedelta(hours=1),
                                     Patient.filter_date == date.fromisoformat(job.date_filter)
                                     if job.date_filter else Patient.id == job.patient_id)
               .values(merged_at=end))
    return end


# ─────────────────────────── fase: latar ─────────────────────────────────────


def ensure_admins(db, marker: dict) -> None:
    akun = load_json(AKUN)
    wanted = [
        ("internal", "Tim CKG Bot", "tim.ckgbot@contoh.example"),
        ("prod", "dr. Agus Setiawan", "agus.setiawan@contoh.example"),
    ]
    old = marker.get("admins", {})
    for scope, full_name, email in wanted:
        entry = akun.get(scope) or {"email": email, "password": secrets.token_urlsafe(14)}
        aid = uuid.UUID(old.get(scope) or str(uuid.uuid4()))
        db.execute(text("DELETE FROM admins WHERE id = :id OR email = :email"),
                   {"id": aid, "email": entry["email"]})
        db.add(Admin(id=aid, email=entry["email"], full_name=full_name, scope=scope,
                     password_hash=hash_password(entry["password"])))
        akun[scope] = {"email": entry["email"], "password": entry["password"], "full_name": full_name,
                       "login_role": "Admin" if scope == "internal" else "Pemantau"}
        old[scope] = str(aid)
    marker["admins"] = old
    db.commit()
    save_json(AKUN, akun)


def create_puskesmas(db, key: str, pid: uuid.UUID, admin_email: str) -> tuple[Puskesmas, CronConfig | None, User | None]:
    cfg = PUSKESMAS[key]
    alamat = None
    if key != "sindangsari":
        alamat = {"provinsi": PROV, "kota": KAB,
                  "kecamatan": {"name": cfg["kecamatan"], "code": f"3299{cfg['kec']}"},
                  "kelurahan": {"name": cfg["kelurahan"], "code": f"3299{cfg['kec']}2001"}}
    pk = Puskesmas(id=pid, name=cfg["name"], simpus_puskesmas_id=cfg["simpus_id"],
                   asik_default_alamat=alamat, created_at=at(today_jkt() - timedelta(days=75), 9))
    if alamat:
        pk.asik_alamat_updated_at = at(today_jkt() - timedelta(days=40), 10, 12)
        pk.asik_alamat_updated_by = admin_email
    db.add(pk)
    db.flush()
    user = None
    if cfg["petugas"]:
        nama, simpus_uid, uname = cfg["petugas"]
        user = User(full_name=nama, simpus_user_id=simpus_uid, username=uname, puskesmas_id=pid)
        db.add(user)
    db.commit()
    # Kredensial ASIK fiktif lewat helper enkripsi aplikasi (UI: "ada kredensial" + audit).
    by = cfg["petugas"][0] if key == "mekarsari" else admin_email
    puskesmas_crud.set_cred(db, pk, "asik", CredIn(email=f"pkm.{key}@contoh.invalid",
                                                    password=secrets.token_urlsafe(10)), updated_by=by)
    db.execute(update(Puskesmas).where(Puskesmas.id == pid)
               .values(asik_cred_updated_at=at(today_jkt() - timedelta(days=38), 8, 41)))
    cron = CronConfig(
        puskesmas_id=pid, hour=1, minute=0, target_offset_days=-1, lookback_days=1,
        enabled=False,  # WAJIB mati selama produksi video
        merge_mode=CronMergeMode.NORMAL,
        sync_mode=CronSyncMode.OFF if key == "sindangsari" else CronSyncMode.NORMAL,
        create_new=key != "sindangsari",
        next_run_at=at(today_jkt() + timedelta(days=1), 1),
        last_fired_at=None if key == "sindangsari" else at(today_jkt(), 1),
    )
    db.add(cron)
    db.commit()
    return pk, cron, user


def plan_patients(key: str, start: date, end: date, used: set) -> list[dict]:
    """Daftar kunjungan/pasien per tanggal untuk satu puskesmas (deterministik)."""
    rng = random.Random(f"ckg-video-{key}")
    cfg = PUSKESMAS[key]
    people = []
    d = start
    while d <= end:
        if d.weekday() != 6:  # Minggu libur
            n = rng.choice([1, 2, 2, 3, 3, 4]) if key != "sindangsari" else rng.choice([0, 1, 1, 2, 2])
            for _ in range(n):
                p = new_person(rng, cfg["kec"], cfg["kecamatan"], d, used)
                if key == "sindangsari":
                    p["kind"] = "asik_only"
                else:
                    p["kind"] = rng.choices(
                        ["matched", "asik_only", "created", "create_failed"],
                        weights=[64, 13, 16, 7])[0]
                p["mode"] = rng.choices(["sama", "gap", "konflik"], weights=[40, 35, 25])[0]
                p["tab"] = "sedang" if rng.random() < 0.12 else "selesai"
                people.append(p)
        d += timedelta(days=1)
    return people


def pick(people, pred, k_from_end: int = 3):
    """Pasien ke-N dari belakang yang cocok, supaya kasus istimewa jatuh di tanggal baru."""
    c = [p for p in people if pred(p)]
    return c[-k_from_end] if len(c) >= k_from_end else c[-1]


def seed_puskesmas_history(db, key: str, pk: Puskesmas, cron: CronConfig, people: list[dict],
                           start: date, end: date, admin_id: uuid.UUID, hist: History) -> dict:
    rng = random.Random(f"ckg-video-hist-{key}")
    stats = {"merge_jobs": 0, "sync_jobs": 0, "create_jobs": 0, "cron_runs": 0}
    pid = pk.id
    paused_from = end - timedelta(days=6) if key == "cibening" else None  # 2 gagal login, lalu dijeda

    # Kasus istimewa (deterministik, di tanggal yang cukup baru).
    if key == "mekarsari":
        a = pick(people, lambda p: p["kind"] == "matched" and years(p["birth"], p["tanggal"]) >= 30, 4)
        a.update(mode="sama", bb_simpus="5.80")      # salah ketik 58 → ASIK punya 58: pakai nilai ASIK
        a["asik_over"] = {("Gizi", GIZI_BB): "58"}
        b = pick(people, lambda p: p["kind"] == "matched" and p is not a, 7)
        b.update(mode="tanpa_gizi", bb_simpus="6.20")  # ASIK belum ada Gizi → kosong, form Gizi ditahan
        b["vital"]["bb"] = 62.0
        pick(people, lambda p: p["kind"] == "matched" and p["mode"] == "konflik", 2)["konflik"] = "tb"
    if key == "cibening":
        c = pick(people, lambda p: p["kind"] == "created" and p["tanggal"] < paused_from, 2)
        c["sis_simpus"] = "1300.00"  # tekanan darah 1300 (maks 300) — tidak dikirim saat daftar

    # 1) SIMPUS: satu store_visits untuk seluruh jendela (puskesmas tertaut saja).
    id_k = 500000 + int(PUSKESMAS[key]["kec"]) * 10000
    for p in people:
        id_k += rng.randint(1, 4)
        p["item"] = simpus_item(p, id_k)
    if PUSKESMAS[key]["simpus_id"] is not None:
        items = [p["item"] for p in people if p["kind"] != "asik_only"]
        store_visits(db, pid, start, end, items)

    # 2) ASIK: hanya untuk tanggal yang Baca ASIK-nya berhasil.
    def asik_ok(d: date) -> bool:
        return paused_from is None or d < paused_from

    for p in people:
        if p["kind"] in ("matched", "asik_only") and asik_ok(p["tanggal"]):
            p["blob"] = asik_blob(p, p["item"], p["mode"] if p["kind"] == "matched" else "sama",
                                  p.get("asik_over"))
            patient_crud.upsert_from_scrape(db, pid, ScrapeKind.ASIK, p["nik"], p["nama"].upper(),
                                            p["blob"], p["tanggal"].isoformat())
    db.commit()
    ids = dict(db.execute(select(Patient.nik, Patient.id).where(Patient.puskesmas_id == pid)).all())
    for p in people:
        p["pid"] = ids.get(p["nik"])

    if key == "sindangsari":
        seed_sindangsari_jobs(db, pk, people, start, end, admin_id, hist, rng)
        return stats

    # 3) Jadwal harian per tanggal: SIMPUS → ASIK → MERGE → SYNC → CREATE.
    by_date: dict[date, list[dict]] = {}
    for p in people:
        by_date.setdefault(p["tanggal"], []).append(p)
    retry_day = end - timedelta(days=9) if key == "mekarsari" else None
    d = start
    while d <= end:
        todays = by_date.get(d, [])
        run_start = at(d + timedelta(days=1), 1, 0, rng.randint(3, 40))
        backfill = CronBackfill(
            puskesmas_id=pid, date_from=d, date_to=d, cursor_date=d, merge_mode=CronMergeMode.NORMAL,
            source_scope=CronSourceScope.BOTH, sync_mode=CronSyncMode.NORMAL, create_new=True,
            cron_config_id=cron.id, total_dates=1, completed_dates=0,
            status=CronBackfillStatus.SUCCESS, started_at=run_start, created_at=run_start,
        )
        db.add(backfill)
        db.flush()
        run = CronRun(puskesmas_id=pid, target_date=d, source_scope=CronSourceScope.BOTH,
                      cron_backfill_id=backfill.id, status=CronRunStatus.RUNNING,
                      current_step_attempt=1, started_at=run_start, created_at=run_start)
        db.add(run)
        db.flush()
        stats["cron_runs"] += 1
        t = run_start + timedelta(seconds=rng.randint(4, 12))  # SIMPUS pull (tanpa baris job)
        asik_rows = [p for p in todays if "blob" in p]
        for p in todays:  # baris pasien "muncul" saat jadwal malam itu
            if p.get("pid"):
                db.execute(update(Patient).where(Patient.id == p["pid"]).values(created_at=run_start))

        failure = None
        if paused_from is not None and d >= paused_from:
            if d < paused_from + timedelta(days=2):
                # Dua malam login ASIK habis percobaan → breaker menjeda.
                tail = ["Reusing saved session...", "Saved session expired — logging in",
                        "ASIK_LOGIN_MODAL: Email atau kata sandi Anda salah. Silakan coba lagi.",
                        "ASIK_LOGIN_EXHAUSTED",
                        "Error: Login failed: ASIK rejected the credentials"]
                sj = hist.scrape_job(pid, rng, d, t, [], cron_run_id=run.id,
                                     error="exit=1\n" + "\n".join(tail), log_lines=tail)
                run.asik_scrape_job_id = sj.id
                failure = (CronStep.ASIK, sj.error_message, sj.finished_at)
            else:
                failure = (CronStep.ASIK, breaker.paused_message(breaker.PAUSE_REASON), t)
        elif d == retry_day:
            tail = ["Reusing saved session...", "", "Scraping tab: Selesai Pemeriksaan",
                    "  API scraping page 1/1", "    Patient (API): …"]
            sj = hist.scrape_job(pid, rng, d, t, [], cron_run_id=run.id,
                                 error="scrape subprocess exceeded 3600s wall clock — killed\n" + "\n".join(tail),
                                 log_lines=tail)
            sj.finished_at = t + timedelta(seconds=3600)
            run.asik_scrape_job_id = sj.id
            failure = (CronStep.ASIK, sj.error_message, sj.finished_at)

        if failure:
            step, err, fin = failure
            run.status, run.failed_step, run.current_step = CronRunStatus.FAILED, step, step
            run.error_message, run.finished_at, run.updated_at = err, fin, fin
            backfill.status, backfill.failed_date = CronBackfillStatus.FAILED, d
            backfill.error_message, backfill.finished_at = err, fin
            db.commit()
            if d != retry_day:
                d += timedelta(days=1)
                continue
            # Admin menekan Retry pagi harinya: run baru yang berhasil.
            run_start = at(d + timedelta(days=1), 8, 47, 10)
            run = CronRun(puskesmas_id=pid, target_date=d, source_scope=CronSourceScope.BOTH,
                          cron_config_id=cron.id, triggered_by_id=admin_id, status=CronRunStatus.RUNNING,
                          current_step_attempt=1, started_at=run_start, created_at=run_start)
            db.add(run)
            db.flush()
            stats["cron_runs"] += 1
            t = run_start + timedelta(seconds=6)

        sj = hist.scrape_job(pid, rng, d, t, asik_rows, cron_run_id=run.id,
                             triggered_by=admin_id if run.triggered_by_id else None)
        run.asik_scrape_job_id = sj.id
        t = sj.finished_at + timedelta(seconds=3)
        db.commit()
        mj = run_real_merge(db, pid, d, cron_run_id=run.id,
                            triggered_by=admin_id if run.triggered_by_id else None)
        stats["merge_jobs"] += 1
        run = db.get(CronRun, run.id)
        backfill = db.get(CronBackfill, backfill.id)
        run.merge_job_id = mj.id
        t = backdate_merge(db, mj, t, rng) + timedelta(seconds=4)

        # SYNC: semua pasien Cocok yang ter-merge hari itu.
        matched = [p for p in todays if p["kind"] == "matched" and p.get("pid")]
        run.sync_total = len(matched)
        rows = {r.id: r for r in db.execute(
            select(Patient.id, Patient.merged_data, Patient.implausible_fields)
            .where(Patient.id.in_([p["pid"] for p in matched]))).all()} if matched else {}
        for i, p in enumerate(matched):
            row = rows[p["pid"]]
            merged = decrypt_json(row.merged_data) if row.merged_data else {}
            conv = simpus_to_asik(p["item"])
            held = {f["field"] for f in (row.implausible_fields or [])
                    if not merged_value_present(merged, f["field"])}
            forms = sync_forms(conv, held=held)
            defaults = jiwa_defaults(p["item"])
            status, err, tail = SyncStatus.SUCCESS, None, []
            if key == "mekarsari" and d == end - timedelta(days=3) and i == 0:
                forms[-1] = (forms[-1][0], forms[-1][1], "form_load_timeout", forms[-1][3])
                tail = [f"  [warn] form '{forms[-1][1]}' did not load within 45s"]
            if key == "mekarsari" and d == end - timedelta(days=13) and i == 0:
                status, err = SyncStatus.FAILED, "sync subprocess exceeded 900s wall clock — killed"
                tail = ["  [warn] ASIK detail page unresponsive — waiting"]
            j = hist.sync_job(pid, p["pid"], rng, t, cron_run_id=run.id, forms=forms, status=status,
                              error=err, log_lines=sync_log(p, forms, defaults, tail=tail))
            stats["sync_jobs"] += 1
            t = j.finished_at + timedelta(seconds=rng.randint(2, 6))
            ok = status == SyncStatus.SUCCESS and not any(f[2] == "form_load_timeout" for f in forms)
            db.execute(update(Patient).where(Patient.id == p["pid"]).values(
                asik_default_fills=defaults or None,
                asik_synced_at=j.finished_at if ok else None))

        # CREATE: pasien Hanya SIMPUS (ditandai CKG) didaftarkan ke ASIK.
        if asik_ok(d):
            to_create = [p for p in todays if p["kind"] in ("created", "create_failed") and p.get("pid")]
            # The app's create step adds its patients to sync_total (create_batch).
            run.sync_total = (run.sync_total or 0) + len(to_create)
            for p in to_create:
                if p["kind"] == "create_failed":
                    reason = rng.choice(["already_served: patient already registered in ASIK (sudah menerima layanan)",
                                         "dukcapil_invalid: Dukcapil validation failed (NIK / name / DOB mismatch)"])
                    lines = [f"[create] registering NIK {p['nik']} into ASIK (exam date {d.isoformat()})",
                             "Reusing saved session...", "Step 2: Open Cari/Daftarkan Individu",
                             "Step 8: Read outcome", f"    outcome = {reason.split(':')[0]}",
                             f"[create] not created — {reason.split(':')[0]}: {reason.split(': ', 1)[1]}"]
                    j = hist.sync_job(pid, p["pid"], rng, t, cron_run_id=run.id, forms=[],
                                      status=SyncStatus.FAILED, error=reason, log_lines=lines)
                else:
                    conv = simpus_to_asik(p["item"])
                    implausible = clear_out_of_range(conv, _age_years(p["birth"], d))
                    held = {f["field"] for f in implausible}
                    forms = sync_forms(conv, held=held)
                    defaults = jiwa_defaults(p["item"])
                    ticket = f"CKG{d:%y%m%d}{rng.randint(100000, 999999)}"
                    j = hist.sync_job(pid, p["pid"], rng, t, cron_run_id=run.id, forms=forms,
                                      found_tab="sedang_pemeriksaan",
                                      log_lines=sync_log(p, forms, defaults, create={
                                          "ticket": ticket, "implausible": sorted(held)}))
                    db.execute(update(Patient).where(Patient.id == p["pid"]).values(
                        asik_default_fills=defaults or None, asik_synced_at=j.finished_at,
                        implausible_fields=implausible or None))
                stats["create_jobs"] += 1
                t = j.finished_at + timedelta(seconds=rng.randint(2, 6))

        run.status, run.current_step = CronRunStatus.SUCCESS, None
        run.finished_at = run.updated_at = t
        backfill = db.get(CronBackfill, backfill.id)
        if backfill.status == CronBackfillStatus.SUCCESS:
            backfill.completed_dates, backfill.finished_at = 1, t
        db.commit()
        d += timedelta(days=1)

    # Penggabungan manual per NIK (force remerge) oleh admin, kemarin siang.
    conf = pick(people, lambda p: "blob" in p and p["kind"] == "matched" and p["mode"] == "konflik", 1)
    mj = run_real_merge(db, pid, None, triggered_by=admin_id, patient_id=conf["pid"], force=True)
    backdate_merge(db, mj, at(end, 13, 22, 5), rng)
    stats["merge_jobs"] += 1
    db.commit()

    if key == "cibening":
        # Dua login habis percobaan → dijeda (status persis seperti breaker menulisnya).
        breaker.record_login_exhausted(db, pid)
        breaker.record_login_exhausted(db, pid)
        db.execute(update(Puskesmas).where(Puskesmas.id == pid).values(
            asik_login_paused_at=at(paused_from + timedelta(days=2), 1, 9, 37)))
        db.commit()
    return stats


def merged_value_present(merged: dict, field: str) -> bool:
    """True bila merged_data punya nilai akhir untuk field ini (mis. memakai nilai ASIK)."""
    def walk(o):
        if isinstance(o, dict):
            if o.get("merged_key") == field:
                yield o.get("merged_value")
            for v in o.values():
                yield from walk(v)
        elif isinstance(o, list):
            for v in o:
                yield from walk(v)
    return any(v not in (None, "") for v in walk(merged))


def seed_sindangsari_jobs(db, pk, people, start, end, admin_id, hist: History, rng) -> None:
    """Belum tertaut SIMPUS: hanya Baca ASIK manual (admin) per tanggal + satu run gagal 'belum terhubung'."""
    by_date: dict[date, list[dict]] = {}
    for p in people:
        by_date.setdefault(p["tanggal"], []).append(p)
    for d in sorted(by_date):  # admin menekan Baca ASIK sore harinya
        t = at(d, 15, rng.randint(0, 50))
        hist.scrape_job(pk.id, rng, d, t, by_date[d], triggered_by=admin_id)
        for p in by_date[d]:
            db.execute(update(Patient).where(Patient.id == p["pid"]).values(created_at=t))
    t = at(end - timedelta(days=2), 9, 15)
    run = CronRun(puskesmas_id=pk.id, target_date=end - timedelta(days=3), source_scope=CronSourceScope.BOTH,
                  cron_config_id=db.scalar(select(CronConfig.id).where(CronConfig.puskesmas_id == pk.id)),
                  triggered_by_id=admin_id, status=CronRunStatus.FAILED, failed_step=CronStep.SIMPUS,
                  current_step=CronStep.SIMPUS, current_step_attempt=1,
                  error_message=NOT_LINKED_MSG, started_at=t, finished_at=t + timedelta(seconds=1),
                  created_at=t, updated_at=t + timedelta(seconds=1))
    db.add(run)
    db.commit()


def phase_latar() -> None:
    marker = load_json(MARKER)
    db = SessionLocal()
    try:
        latar = marker.setdefault("latar", {})
        # Hapus hasil run sebelumnya (hanya yang tercatat).
        wipe_puskesmas(db, list(latar.get("puskesmas", {}).values()))
        drop_redis(latar.get("redis_keys", []))
        latar["redis_keys"] = []
        ensure_admins(db, marker)
        admin_id = uuid.UUID(marker["admins"]["internal"])
        admin_email = load_json(AKUN)["internal"]["email"]
        clash = db.scalar(select(Puskesmas.name).where(Puskesmas.name.ilike("%Sukamaju%"))
                          .execution_options(include_deleted=True))
        if clash:
            print(f"(info) puskesmas '{clash}' sudah ada — tidak disentuh oleh fase latar")

        end = today_jkt() - timedelta(days=1)
        start = end - timedelta(days=29)
        ids = latar.setdefault("puskesmas", {})
        for key in PUSKESMAS:
            ids.setdefault(key, str(uuid.uuid4()))
        save_json(MARKER, marker)  # catat id sebelum menulis baris

        used: set[str] = set()
        hist = History(db, latar["redis_keys"])
        summary = {}
        for key in PUSKESMAS:
            pk, cron, _user = create_puskesmas(db, key, uuid.UUID(ids[key]), admin_email)
            people = plan_patients(key, start, end, used)
            summary[key] = seed_puskesmas_history(db, key, pk, cron, people, start, end, admin_id, hist)
            summary[key]["kunjungan"] = len(people)
            save_json(MARKER, marker)
        # Ringkasan Analisis Konflik di-cache 24 jam: buang cache agar dihitung dari data baru.
        RC.delete("merge:conflicts:summary:all",
                  *[f"merge:conflicts:summary:puskesmas:{i}" for i in ids.values()])
        latar["redis_keys"] += MERGE_LOG_KEYS
        latar["range"] = [start.isoformat(), end.isoformat()]
        save_json(MARKER, marker)
        print("latar selesai:", json.dumps(summary, indent=1))
        print(f"akun login tersimpan di {AKUN} (tidak dicetak)")
    finally:
        db.close()


# ─────────────────────────── fase: sukamaju-malam ────────────────────────────

CASE_KEYS = {"darmawan": "Darmawan", "sumarni": "Sumarni", "fajar": "Fajar",
             "lestari": "Lestari", "hendra": "Hendra"}


def read_simpus_file() -> tuple[dict[str, str], date | None]:
    """{kasus: nik} dari .dibuat-simpus.json (dibuat agen SIMPUS). Skema yang
    diterima longgar: objek apa pun yang punya `nik` + `nama`/`nama_lengkap`,
    di mana saja dalam JSON; `tanggal` (YYYY-MM-DD) di tingkat atas bila ada."""
    if not SIMPUS_FILE.exists():
        sys.exit(f"{SIMPUS_FILE} belum ada — jalankan dulu pencatatan 5 kunjungan di SIMPUS lokal.")
    data = json.loads(SIMPUS_FILE.read_text())
    found: dict[str, str] = {}

    def walk(o):
        if isinstance(o, dict):
            nama = o.get("nama") or o.get("nama_lengkap") or o.get("name") or ""
            if o.get("nik") and nama:
                for k, word in CASE_KEYS.items():
                    if word.lower() in str(nama).lower():
                        found[k] = str(o["nik"]).strip()
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    missing = [w for k, w in CASE_KEYS.items() if k not in found]
    if missing:
        sys.exit(f".dibuat-simpus.json tidak memuat NIK untuk: {', '.join(missing)}")
    tgl = data.get("tanggal") if isinstance(data, dict) else None
    return found, date.fromisoformat(tgl) if tgl else None


def phase_sukamaju_malam() -> None:
    from app.tasks.simpus import pull

    niks, tgl = read_simpus_file()
    d = tgl or today_jkt()
    marker = load_json(MARKER)
    db = SessionLocal()
    try:
        pk = db.scalar(select(Puskesmas).where(Puskesmas.name.ilike("%Sukamaju%")))
        if pk is None:
            sys.exit("Puskesmas Sukamaju belum ada — harus dibuat oleh SSO pertama (Ep. 1).")
        mine = marker.setdefault("sukamaju_malam", {})
        wipe_sukamaju_malam(db, mine)
        mine.update({"puskesmas_id": str(pk.id), "redis_keys": [], "cron_runs": [], "backfills": [],
                     "scrape_jobs": [], "merge_jobs": [], "sync_jobs": [], "patients_asik_only": [],
                     "patients_touched": []})
        save_json(MARKER, marker)

        # 1) Pull SIMPUS asli (in-process) untuk tanggal kunjungan.
        res = pull.run(str(pk.id), d.isoformat(), d.isoformat())
        print("pull SIMPUS:", {k: v for k, v in res.items() if k != "puskesmas_id"})
        visits = {}
        for nik, data in db.execute(select(SimpusVisit.nik, SimpusVisit.data).where(
                SimpusVisit.puskesmas_id == pk.id, SimpusVisit.tanggal == d)).all():
            visits[nik] = decrypt_json(data)
        lost = [k for k, n in niks.items() if n not in visits]
        if lost:
            sys.exit(f"Kunjungan {lost} tidak ada di hasil pull SIMPUS tanggal {d}.")

        # 2) Sisi ASIK fiktif, dibangun dari kunjungan yang ditarik (Darmawan identik).
        rng = random.Random("ckg-video-sukamaju")

        def person(key: str) -> dict:
            it = visits[niks[key]]
            ps = it.get("pasien") or {}
            return {"rng": rng, "nik": niks[key], "nama": ps.get("nama_lengkap") or CASE_KEYS[key],
                    "jk": "P" if str(ps.get("jenis_kelamin", "")).upper().startswith(("P", "W")) else "L",
                    "birth": date.fromisoformat(str(ps.get("tanggal_lahir"))[:10]), "tanggal": d,
                    "tempat": ps.get("tempat_lahir"), "alamat": ps.get("alamat") or "Kp. Sukamaju",
                    "kecamatan": "SUKAMAJU", "pekerjaan": rng.choice(PEKERJAAN), "item": it}

        cases = {k: person(k) for k in ("darmawan", "sumarni", "hendra")}
        blobs = {
            "darmawan": asik_blob(cases["darmawan"], cases["darmawan"]["item"], "sama"),
            "sumarni": asik_blob(cases["sumarni"], cases["sumarni"]["item"], "sama",
                                 {("Gizi", GIZI_TB): "150"}),
            "hendra": asik_blob(cases["hendra"], cases["hendra"]["item"], "sama",
                                {("Gizi", GIZI_BB): "72"}),
        }
        used: set[str] = set(niks.values())
        wati = new_person(rng, KEC_SUKAMAJU, "SUKAMAJU", d, used, female=True, age=35)
        wati["nama"] = "Wati Setiawati"
        wati["item"] = simpus_item(wati, 1)
        blobs["wati"] = asik_blob(wati, wati["item"], "sama")
        cases["wati"] = wati
        existing = set(db.scalars(select(Patient.nik).where(Patient.puskesmas_id == pk.id,
                                                            Patient.filter_date == d)))
        for k, blob in blobs.items():
            patient_crud.upsert_from_scrape(db, pk.id, ScrapeKind.ASIK, cases[k]["nik"],
                                            cases[k]["nama"].upper(), blob, d.isoformat())
        db.commit()
        rows = dict(db.execute(select(Patient.nik, Patient.id).where(
            Patient.puskesmas_id == pk.id, Patient.filter_date == d)).all())
        mine["patients_asik_only"] = [str(rows[wati["nik"]])] if wati["nik"] not in existing else []
        mine["patients_touched"] = [str(rows[n]) for n in niks.values()]
        save_json(MARKER, marker)

        # 3) "Jalan malam": cron run + Baca ASIK + merge asli + sync + daftarkan.
        cfg = db.scalar(select(CronConfig).where(CronConfig.puskesmas_id == pk.id))
        now = datetime.now(UTC)
        start = at(d, cfg.hour, cfg.minute) if cfg else at(d, 20)
        if start > now - timedelta(minutes=20):
            start = now - timedelta(minutes=35)
        hist = History(db, mine["redis_keys"])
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
        asik_rows = [{"kind": "asik_only" if k == "wati" else "matched", "nama": cases[k]["nama"],
                      "blob": b, "tab": "selesai"} for k, b in blobs.items()]
        sj = hist.scrape_job(pk.id, rng, d, start + timedelta(seconds=9), asik_rows, cron_run_id=run.id)
        run.asik_scrape_job_id = sj.id
        mine["scrape_jobs"].append(str(sj.id))
        save_json(MARKER, marker)
        db.commit()
        mj = run_real_merge(db, pk.id, d, cron_run_id=run.id)
        mine["merge_jobs"].append(str(mj.id))
        save_json(MARKER, marker)
        t = backdate_merge(db, mj, sj.finished_at + timedelta(seconds=3), rng) + timedelta(seconds=4)
        run = db.get(CronRun, run.id)
        run.merge_job_id = mj.id
        run.sync_total = 5  # 3 sync (Darmawan, Sumarni, Hendra) + 2 create (Fajar, Lestari)
        for k in ("darmawan", "sumarni", "hendra"):
            p = cases[k]
            pid = rows[p["nik"]]
            conv = simpus_to_asik(p["item"])
            forms = sync_forms(conv)
            defaults = jiwa_defaults(p["item"])
            j = hist.sync_job(pk.id, pid, rng, t, cron_run_id=run.id, forms=forms,
                              log_lines=sync_log(p, forms, defaults))
            mine["sync_jobs"].append(str(j.id))
            db.execute(update(Patient).where(Patient.id == pid).values(
                asik_default_fills=defaults or None, asik_synced_at=j.finished_at))
            t = j.finished_at + timedelta(seconds=3)
        for k in ("fajar", "lestari"):
            it = visits[niks[k]]
            ps = it.get("pasien") or {}
            p = {"nik": niks[k], "tanggal": d, "nama": ps.get("nama_lengkap")}
            pid = rows[p["nik"]]
            birth = date.fromisoformat(str(ps.get("tanggal_lahir"))[:10])
            conv = simpus_to_asik(it)
            implausible = clear_out_of_range(conv, _age_years(birth, d))
            held = {f["field"] for f in implausible}
            forms = sync_forms(conv, held=held)
            defaults = jiwa_defaults(it)
            ticket = f"CKG{d:%y%m%d}{rng.randint(100000, 999999)}"
            j = hist.sync_job(pk.id, pid, rng, t, cron_run_id=run.id, forms=forms,
                              found_tab="sedang_pemeriksaan",
                              log_lines=sync_log(p, forms, defaults, create={
                                  "ticket": ticket, "implausible": sorted(held)}))
            mine["sync_jobs"].append(str(j.id))
            db.execute(update(Patient).where(Patient.id == pid).values(
                asik_default_fills=defaults or None, asik_synced_at=j.finished_at,
                implausible_fields=implausible or None))
            t = j.finished_at + timedelta(seconds=3)
        run.status, run.current_step, run.finished_at, run.updated_at = CronRunStatus.SUCCESS, None, t, t
        bf = db.get(CronBackfill, bf.id)
        bf.finished_at = t
        db.commit()
        RC.delete("merge:conflicts:summary:all", f"merge:conflicts:summary:puskesmas:{pk.id}")
        mine["redis_keys"] += MERGE_LOG_KEYS
        save_json(MARKER, marker)
        print(f"sukamaju-malam selesai untuk {d}: 4 baris ASIK, merge {mj.total_count} pasien, "
              f"3 sync + 2 daftarkan")
    finally:
        db.close()


def wipe_sukamaju_malam(db, mine: dict) -> None:
    """Hapus hanya baris yang dibuat fase ini sebelumnya, lalu kembalikan pasien
    yang disentuhnya ke keadaan pasca-pull (tanpa data ASIK / merge / sync)."""
    if not mine:
        return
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
    if mine.get("patients_asik_only"):
        db.execute(Patient.__table__.delete().where(Patient.id.in_(ids("patients_asik_only"))))
    if mine.get("patients_touched"):
        db.execute(update(Patient).where(Patient.id.in_(ids("patients_touched"))).values(
            scraped_asik_data=None, merged_data=None, merged_at=None, implausible_fields=None,
            asik_synced_at=None, asik_default_fills=None, match_status=MatchStatus.EPUS_ONLY))
    db.commit()
    drop_redis(mine.get("redis_keys", []))


# ─────────────────────────── fase: cek ───────────────────────────────────────


def phase_cek() -> None:
    db = SessionLocal()
    try:
        print("Admin:", [(a.full_name, a.scope) for a in db.execute(
            select(Admin.full_name, Admin.scope)).all()])
        for pk in db.execute(select(Puskesmas.id, Puskesmas.name, Puskesmas.simpus_puskesmas_id,
                                    Puskesmas.asik_login_failures, Puskesmas.asik_login_paused_at,
                                    Puskesmas.asik_cred.isnot(None).label("cred"))
                             .order_by(Puskesmas.name)).all():
            print(f"\n{pk.name}  simpus_id={pk.simpus_puskesmas_id}  kredensial_asik={pk.cred}  "
                  f"gagal_login={pk.asik_login_failures}  dijeda={'ya' if pk.asik_login_paused_at else 'tidak'}")
            st = db.execute(select(Patient.match_status, func.count(),
                                   func.count(Patient.merged_at), func.count(Patient.asik_synced_at),
                                   func.count(Patient.implausible_fields))
                            .where(Patient.puskesmas_id == pk.id).group_by(Patient.match_status)).all()
            for s, n, merged, synced, impl in st:
                print(f"  {s.value:<10} {n:>3} pasien · merged {merged} · tersinkron {synced} · di luar batas {impl}")
            rng_ = db.execute(select(func.min(Patient.filter_date), func.max(Patient.filter_date))
                              .where(Patient.puskesmas_id == pk.id)).one()
            print(f"  tanggal: {rng_[0]} .. {rng_[1]} · kunjungan SIMPUS: "
                  f"{db.scalar(select(func.count()).select_from(SimpusVisit).where(SimpusVisit.puskesmas_id == pk.id))}")
            for label, model, col in (("cron run", CronRun, CronRun.status), ("Baca ASIK", ScrapeJob, ScrapeJob.status),
                                      ("merge", MergeJob, MergeJob.status), ("sync/daftar", SyncJob, SyncJob.status)):
                c = dict(db.execute(select(col, func.count()).where(model.puskesmas_id == pk.id).group_by(col)).all())
                print(f"  {label:<12} " + ", ".join(f"{k.value}={v}" for k, v in c.items()))
            cfg = db.execute(select(CronConfig.enabled, CronConfig.sync_mode, CronConfig.create_new)
                             .where(CronConfig.puskesmas_id == pk.id)).first()
            print(f"  jadwal: {'AKTIF' if cfg and cfg.enabled else 'mati'}" + (f" (sync={cfg.sync_mode.value}, daftarkan={cfg.create_new})" if cfg else " (tidak ada)"))
        enabled = db.scalar(select(func.count()).select_from(CronConfig).where(CronConfig.enabled.is_(True)))
        print(f"\nJadwal aktif di seluruh DB: {enabled}" + ("  <-- PERINGATAN" if enabled else ""))
    finally:
        db.close()


if __name__ == "__main__":
    phases = {"latar": phase_latar, "sukamaju-malam": phase_sukamaju_malam, "cek": phase_cek}
    if PHASE not in phases:
        sys.exit(f"pakai: seed_video.py {'|'.join(phases)}")
    phases[PHASE]()
