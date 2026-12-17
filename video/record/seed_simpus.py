#!/usr/bin/env python3
"""Seed FICTIONAL data into the LOCAL SIMPUS (SIDAK) for the CKG Bot tutorial video.

Idempotent: re-running finds what it already created (by marker / manifest) instead of
inserting twice. Never updates or deletes a row it did not create.

    python3 seed_simpus.py                          # puskesmas, petugas, 5 pasien, allowlist
    python3 seed_simpus.py --kunjungan 2026-12-15   # + kunjungan CKG 5 pasien di tanggal itu
    python3 seed_simpus.py --perbaiki-lestari       # BB Lestari 6 -> 60 (adegan koreksi)

Creates (all fictional, see design doc video/rancangan-series-tutorial-ckg-bot.md §3):
- master_puskesmas "Puskesmas Sukamaju", kode P9999001 (marker), wilayah Jawa Barat /
  Kab. Garut / Kec. Tarogong Kidul (BPS 3205181); kelurahan empty — SIMPUS has no
  Jawa Barat kelurahan names, so ckg-ai gets a 3-level `saran`, never a full auto-fill.
- master_kesadaran (4) + master_poli_puskesmas (Poli Umum) for that puskesmas, so the
  SIMPUS visit screens have their per-puskesmas options.
- master_pegawai + users "Rina Marlina, A.Md.Keb." (id_role 3). Password generated once,
  stored only in .akun-simpus.json (gitignored).
- master_pasien: Darmawan, Sumarni, Fajar, Lestari, Hendra (Wati is ASIK-only: NIK printed).
- For Ep. 2 (visits ENTERED in the SIMPUS UI): master_pegawai + users "Siti Rahmawati,
  A.Md.Kep." (id_role 21 "All Role pelayanan": Pendaftaran, Data Antrian, Data Kunjungan;
  password under "siti" in .akun-simpus.json), a fictional doctor "dr. Hana Pratiwi" with a
  Poli Umum jadwal praktek every day 00:00-23:59 (Pendaftaran requires one), and one fictional
  desa master_kelurahan_kemendagri 3205181999 "SUKAMAJU (FIKTIF)" set as the patients'
  id_desa (Pendaftaran requires an integer id_desa + nomor_telepon). No kecamatan row: its
  trigger would update the real master_kabupaten Garut row, so Kecamatan shows blank.
- Allowlist entry in SIDAK-BE application/config/ckg_pull_users.php (backup *.bak-video).
Everything created is listed in .dibuat-simpus.json (no passwords) for hapus_simpus.py.
"""

import argparse
import json
import re
import secrets
import shutil
import subprocess
import sys
from datetime import date

from _simpus_db import (AKUN, ALLOWLIST, ALLOWLIST_BAK, ALLOWLIST_MARK, PHP_CONTAINER,
                        insert, load_manifest, q, save_manifest, scalar, sql)

KODE_PUSKESMAS = "P9999001"  # marker: obviously not a real kode
PUSKESMAS = {
    "kode_puskesmas": KODE_PUSKESMAS,
    "nama_puskesmas": "Puskesmas Sukamaju",
    "alamat_puskesmas": "Jl. Raya Sukamaju No. 1 (fiktif)",
    "id_provinsi": "32",        # JAWA BARAT
    "id_kabupaten": "3205",     # KABUPATEN GARUT
    "id_kecamatan": "3205181",  # TAROGONG KIDUL (BPS 7-digit, like the existing rows)
    "id_kelurahan": "",
    "kode_pos": "44151",
    "phone": "",
    "email": "pkm.sukamaju@contoh.invalid",
    "is_rawat_inap": 0,
    "is_bridging": 0,  # no PCare / SatuSehat / iCare: those fields stay empty
    "bpjs_kode_provider": "", "bpjs_kode_kancab": "", "bpjs_nama_kancab": "",
    "username_pcare": "", "password_pcare": "", "username_antrian": "", "password_antrian": "",
    "cons_id": "", "secret_key": "", "user_key_pcare": "", "user_key_antrol": "",
    "organization_id_ss": "", "client_id_ss": "", "client_secret_ss": "", "token_ss": "",
}
KESADARAN = [("01", "Compos mentis"), ("02", "Somnolence"), ("03", "Sopor"), ("04", "Coma")]
ID_POLI_UMUM = 1

PETUGAS = {
    "username": "rina.sukamaju",
    "nama": "Rina Marlina, A.Md.Keb.",
    "gelar_belakang": "A.Md.Keb.",
    "jabatan": "Bidan",
    "email": "rina.marlina@contoh.invalid",
}

# NIK = 320518 (Garut region prefix) + DDMMYY (female: DD+40) + 9xxx (fake sequence).
# Birthdays early in the year so the age holds for any December 2026 recording date.
PASIEN = [
    dict(key="darmawan", nama="Darmawan", jk="L", lahir="1974-03-12", nik="3205181203749001",
         vit=dict(berat=68, tinggi=165, lingkar_perut=85, systole=120, diastole=80, gds=105)),
    dict(key="sumarni", nama="Sumarni", jk="P", lahir="1959-02-08", nik="3205184802599002",
         vit=dict(berat=55, tinggi=158, lingkar_perut=82, systole=130, diastole=85, gds=110)),
    dict(key="fajar", nama="Fajar Nugraha", jk="L", lahir="2002-04-21", nik="3205182104029003",
         vit=dict(berat=62, tinggi=170, lingkar_perut=76, systole=118, diastole=76, gds=95)),
    dict(key="lestari", nama="Lestari", jk="P", lahir="1985-05-17", nik="3205185705859004",
         vit=dict(berat=6, tinggi=155, lingkar_perut=80, systole=115, diastole=75, gds=100)),
    dict(key="hendra", nama="Hendra Gunawan", jk="L", lahir="1968-01-25", nik="3205182501689005",
         vit=dict(berat=7, tinggi=168, lingkar_perut=90, systole=135, diastole=85, gds=115)),
]
PERAWAT = {
    "key": "siti",
    "username": "siti.sukamaju",
    "nama": "Siti Rahmawati, A.Md.Kep.",
    "gelar_belakang": "A.Md.Kep.",
    "jabatan": "Perawat",
    "id_role": 21,
}
DOKTER = {"nama": "dr. Hana Pratiwi", "jabatan": "Dokter Umum"}
# Desa for the patients' address. 999 is not a real Tarogong Kidul village sequence.
KELURAHAN = {"id_kelurahan": "3205181999", "id_kecamatan": "3205181", "nama_kelurahan": "SUKAMAJU (FIKTIF)"}
# master_pegawai.nik: Anamnesis' "Petugas Anamnesis" list GROUPs pegawai BY nik, so two
# pegawai with an empty nik collapse into one. Date part 000000 = never a real NIK.
NIK_PEGAWAI = {"rina": "3205180000000101", "siti": "3205180000000102", "dokter": "3205180000000103"}
TELEPON = "0000-0000-{}"  # obviously not a phone number; SIMPUS requires 2..20 chars
# FE maps dayjs().day() to hari: Sunday=1 ... Saturday=7. All days, so any recording day works.
JADWAL_HARI = range(1, 8)
WATI = dict(key="wati", nama="Wati", jk="P", lahir="1991-06-03", nik="3205184306919006")
LESTARI_BB_BENAR = 60


def age(lahir: str, on: date) -> tuple[int, int, int]:
    """(years, months, days) like SIMPUS get_age; birthdays here are all on day <= 28."""
    b = date.fromisoformat(lahir)
    months = (on.year - b.year) * 12 + on.month - b.month - (on.day < b.day)
    total = b.month - 1 + months
    anniversary = date(b.year + total // 12, total % 12 + 1, b.day)
    return months // 12, months % 12, (on - anniversary).days


def hash_password(pw: str) -> str:
    res = subprocess.run(
        ["docker", "exec", "-i", PHP_CONTAINER, "php", "-r",
         'echo password_hash(rtrim(fgets(STDIN), "\\n"), PASSWORD_DEFAULT);'],
        input=pw + "\n", capture_output=True, text=True, check=True)
    h = res.stdout.strip()
    if not h.startswith("$2y$"):
        raise RuntimeError("password_hash gagal")
    return h


def baca_akun() -> dict:
    return json.loads(AKUN.read_text()) if AKUN.exists() else {}


def tulis_akun(akun: dict) -> None:
    AKUN.write_text(json.dumps(akun, indent=2) + "\n")
    AKUN.chmod(0o600)


def seed_puskesmas(m: dict) -> int:
    pid = scalar(f"SELECT id FROM master_puskesmas WHERE kode_puskesmas = {q(KODE_PUSKESMAS)};")
    if pid is None:
        pid = insert("master_puskesmas", PUSKESMAS)
        print(f"+ master_puskesmas id={pid}")
    m["puskesmas"] = {"id": int(pid), "kode": KODE_PUSKESMAS, "nama": PUSKESMAS["nama_puskesmas"],
                      "wilayah": {k: PUSKESMAS[k] for k in
                                  ("id_provinsi", "id_kabupaten", "id_kecamatan", "id_kelurahan")}}
    save_manifest(m)
    return int(pid)


def seed_masters(m: dict, pid: int) -> int:
    ids = m.setdefault("master_kesadaran", [])
    compos = None
    for kode, nama in KESADARAN:
        kid = scalar(f"SELECT id FROM master_kesadaran WHERE id_puskesmas = {pid} "
                     f"AND kode_sadar_bpjs = {q(kode)} ORDER BY id LIMIT 1;")
        if kid is None:
            kid = insert("master_kesadaran", {"id_puskesmas": pid, "kode_sadar_bpjs": kode,
                                              "nama_sadar": nama})
            print(f"+ master_kesadaran id={kid}")
        kid = int(kid)
        if kid not in ids:
            ids.append(kid)
        if kode == "01":
            compos = kid
    save_manifest(m)
    ppid = scalar(f"SELECT id FROM master_poli_puskesmas WHERE id_puskesmas = {pid} "
                  f"AND id_poli = {ID_POLI_UMUM} ORDER BY id LIMIT 1;")
    if ppid is None:
        ppid = insert("master_poli_puskesmas", {"id_puskesmas": pid, "id_poli": ID_POLI_UMUM,
                                                "kode_poli_bpjs": "", "is_aktif": 1})
        print(f"+ master_poli_puskesmas id={ppid}")
    m["master_poli_puskesmas"] = [int(ppid)]
    save_manifest(m)
    return compos


def seed_petugas(m: dict, pid: int) -> int:
    peg = scalar(f"SELECT id FROM master_pegawai WHERE id_puskesmas = {pid} "
                 f"AND nama_pegawai = {q(PETUGAS['nama'])} ORDER BY id LIMIT 1;")
    if peg is None:
        peg = insert("master_pegawai", {
            "practitioner_id": "", "id_jenis_pegawai": 1, "kode_dokter_bpjs": "",
            "nama_pegawai": PETUGAS["nama"], "jabatan": PETUGAS["jabatan"], "jenis_kelamin": "P",
            "gelar_belakang": PETUGAS["gelar_belakang"], "alamat": "Sukamaju (fiktif)",
            "id_puskesmas": pid, "is_aktif": 1})
        print(f"+ master_pegawai id={peg}")
    peg = int(peg)
    set_nik_pegawai(pid, peg, NIK_PEGAWAI["rina"])
    m["pegawai"] = {"id": peg, "nama": PETUGAS["nama"]}
    save_manifest(m)

    akun = baca_akun()
    # Rina stays flat at the top level of .akun-simpus.json (other entries are nested).
    entry = {k: akun[k] for k in ("username", "password") if k in akun}
    uid = seed_user(PETUGAS["username"], PETUGAS["nama"], 3, pid, peg, entry)
    akun.update(entry)
    akun.update({"nama": PETUGAS["nama"], "id_role": 3, "puskesmas": PUSKESMAS["nama_puskesmas"],
                 "login_url": "https://sidak.test/"})
    tulis_akun(akun)
    m["user"] = {"id_user": uid, "username": PETUGAS["username"], "email": PETUGAS["email"],
                 "id_role": 3}
    save_manifest(m)
    return peg


def seed_user(username: str, nama: str, role: int, pid: int, peg: int, entry: dict) -> int:
    """users row for one of our pegawai; `entry` ({username, password}) is filled in place."""
    row = sql(f"SELECT id_user, id_puskesmas FROM users WHERE username = {q(username)};")
    if row and int(row[0][1] or 0) != pid:
        sys.exit(f"username {username} sudah dipakai akun lain — berhenti, tidak diubah")
    if not row:
        pw = secrets.token_urlsafe(12)
        uid = insert("users", {"username": username, "name": nama, "password": hash_password(pw),
                               "id_role": role, "id_puskesmas": pid, "id_pegawai": peg})
        print(f"+ users id_user={uid} {username} (password baru di {AKUN.name})")
        entry.update({"username": username, "password": pw})
    else:
        uid = int(row[0][0])
        if entry.get("username") != username or not entry.get("password"):
            # Our own row, but the password file entry is gone: rotate it (our row only).
            pw = secrets.token_urlsafe(12)
            sql(f"UPDATE users SET password = {q(hash_password(pw))} WHERE id_user = {uid} "
                f"AND id_puskesmas = {pid};")
            entry.update({"username": username, "password": pw})
            print(f"~ users id_user={uid} {username}: password diganti (entri akun hilang)")
    return uid


def set_nik_pegawai(pid: int, peg: int, nik: str) -> None:
    sql(f"UPDATE master_pegawai SET nik = {q(nik)} WHERE id = {peg} AND id_puskesmas = {pid} "
        f"AND (nik IS NULL OR nik <> {q(nik)});")


def seed_pegawai(pid: int, nama: str, jabatan: str, jk: str, gelar: str, jenis: int, nik: str) -> int:
    peg = scalar(f"SELECT id FROM master_pegawai WHERE id_puskesmas = {pid} "
                 f"AND nama_pegawai = {q(nama)} ORDER BY id LIMIT 1;")
    if peg is None:
        peg = insert("master_pegawai", {
            "practitioner_id": "", "id_jenis_pegawai": jenis, "kode_dokter_bpjs": "",
            "nama_pegawai": nama, "jabatan": jabatan, "jenis_kelamin": jk, "gelar_belakang": gelar,
            "alamat": "Sukamaju (fiktif)", "id_puskesmas": pid, "is_aktif": 1})
        print(f"+ master_pegawai id={peg} {nama}")
    set_nik_pegawai(pid, int(peg), nik)
    return int(peg)


def seed_perawat(m: dict, pid: int) -> int:
    """Siti (role 21): the account that ENTERS visits in the SIMPUS UI for Ep. 2."""
    peg = seed_pegawai(pid, PERAWAT["nama"], PERAWAT["jabatan"], "P", PERAWAT["gelar_belakang"], 1,
                       NIK_PEGAWAI["siti"])
    m["perawat"] = {"pegawai_id": peg, "nama": PERAWAT["nama"]}
    save_manifest(m)
    akun = baca_akun()
    entry = dict(akun.get(PERAWAT["key"]) or {})
    uid = seed_user(PERAWAT["username"], PERAWAT["nama"], PERAWAT["id_role"], pid, peg, entry)
    entry.update({"nama": PERAWAT["nama"], "id_role": PERAWAT["id_role"],
                  "puskesmas": PUSKESMAS["nama_puskesmas"], "login_url": "https://sidak.test/"})
    akun[PERAWAT["key"]] = entry
    tulis_akun(akun)
    m["perawat"].update({"id_user": uid, "username": PERAWAT["username"], "id_role": PERAWAT["id_role"]})
    save_manifest(m)
    return peg


def seed_jadwal(m: dict, pid: int) -> None:
    """A fictional doctor + Poli Umum jadwal praktek every day (Pendaftaran requires one)."""
    dok = seed_pegawai(pid, DOKTER["nama"], DOKTER["jabatan"], "P", "", 2, NIK_PEGAWAI["dokter"])
    m["dokter"] = {"id": dok, "nama": DOKTER["nama"]}
    save_manifest(m)
    ids = m.setdefault("jadwal_dokter", [])
    for hari in JADWAL_HARI:
        jid = scalar(f"SELECT id FROM transaksi_jadwal_dokter WHERE id_puskesmas = {pid} "
                     f"AND id_pegawai = {dok} AND id_poli = {ID_POLI_UMUM} AND hari = {hari} "
                     f"ORDER BY id LIMIT 1;")
        if jid is None:
            jid = insert("transaksi_jadwal_dokter", {
                "id_pegawai": dok, "id_puskesmas": pid, "id_poli": ID_POLI_UMUM, "hari": hari,
                "jam_mulai": "00:00:00", "jam_selesai": "23:59:59"})
            print(f"+ transaksi_jadwal_dokter id={jid} hari={hari}")
        if int(jid) not in ids:
            ids.append(int(jid))
        save_manifest(m)


def seed_kelurahan(m: dict) -> str:
    """One fictional desa under the (absent) kecamatan 3205181. Its insert trigger updates
    master_kecamatan_kemendagri WHERE id_kecamatan = 3205181, which matches no row."""
    kid = KELURAHAN["id_kelurahan"]
    row = sql(f"SELECT id_kecamatan, nama_kelurahan FROM master_kelurahan_kemendagri "
              f"WHERE id_kelurahan = {q(kid)};")
    if row and (row[0][0], row[0][1]) != (KELURAHAN["id_kecamatan"], KELURAHAN["nama_kelurahan"]):
        sys.exit(f"master_kelurahan_kemendagri {kid} sudah ada dan bukan milik video — berhenti")
    if int(scalar(f"SELECT COUNT(*) FROM master_kecamatan_kemendagri "
                  f"WHERE id_kecamatan = {int(KELURAHAN['id_kecamatan'])};")):
        sys.exit("master_kecamatan_kemendagri 3205181 ada: trigger kelurahan akan mengubah baris itu — berhenti")
    if not row:
        sql(f"INSERT INTO master_kelurahan_kemendagri (id_kelurahan, id_kecamatan, nama_kelurahan) "
            f"VALUES ({q(kid)}, {q(KELURAHAN['id_kecamatan'])}, {q(KELURAHAN['nama_kelurahan'])});")
        print(f"+ master_kelurahan_kemendagri {kid} {KELURAHAN['nama_kelurahan']}")
    m["kelurahan"] = dict(KELURAHAN)
    save_manifest(m)
    return kid


def seed_pasien(m: dict, pid: int, peg: int, desa: str) -> dict:
    out = m.setdefault("pasien", {})
    for n, p in enumerate(PASIEN, start=1):
        telp = TELEPON.format(f"{9000 + n}")
        row = sql(f"SELECT id, nomor_rm FROM master_pasien WHERE id_puskesmas = {pid} "
                  f"AND nik = {q(p['nik'])} ORDER BY id LIMIT 1;")
        if row:
            pas_id, rm = int(row[0][0]), row[0][1]
        else:
            idx = int(scalar(f"SELECT COALESCE(MAX(CAST(nomor_rm_index AS UNSIGNED)), 0) + 1 "
                             f"FROM master_pasien WHERE id_puskesmas = {pid};"))
            rm = f"{KODE_PUSKESMAS}.{idx}"
            pas_id = insert("master_pasien", {
                "nik": p["nik"], "nomor_rm": rm, "nomor_rm_index": idx, "nomor_index": "",
                "nomor_bpjs": "", "nama_lengkap": p["nama"], "jenis_kelamin": p["jk"],
                "tempat_lahir": "Garut", "tanggal_lahir": p["lahir"], "nomor_kk": "",
                "nama_kk": p["nama"], "alamat": "Kp. Sukamaju (fiktif)", "rt": "01", "rw": "02",
                "id_provinsi": PUSKESMAS["id_provinsi"], "id_kabupaten": PUSKESMAS["id_kabupaten"],
                "id_kecamatan": PUSKESMAS["id_kecamatan"], "id_desa": desa, "nomor_telepon": telp,
                "id_pegawai": peg, "id_puskesmas": pid})
            print(f"+ master_pasien id={pas_id} {p['nama']}")
        # Re-assert on our own row: Pendaftaran needs id_desa + telepon, and saving the form
        # rewrites them (telepon loses its dashes, id_pegawai becomes the registering user).
        sql(f"UPDATE master_pasien SET id_desa = {q(desa)}, nomor_telepon = {q(telp)}, "
            f"id_pegawai = {peg} WHERE id = {int(pas_id)} AND id_puskesmas = {pid} "
            f"AND nik = {q(p['nik'])} AND (id_desa <> {q(desa)} OR id_desa IS NULL "
            f"OR nomor_telepon <> {q(telp)} OR nomor_telepon IS NULL OR id_pegawai <> {peg});")
        out[p["key"]] = {"id": pas_id, "nama": p["nama"], "nik": p["nik"], "nomor_rm": rm,
                         "jenis_kelamin": p["jk"], "tanggal_lahir": p["lahir"]}
        save_manifest(m)
    m["wati_hanya_asik"] = {k: WATI[k] for k in ("nama", "nik", "jk", "lahir")}
    save_manifest(m)
    return out


def seed_allowlist(m: dict, pid: int) -> None:
    text = ALLOWLIST.read_text()
    if not ALLOWLIST_BAK.exists():
        shutil.copy2(ALLOWLIST, ALLOWLIST_BAK)
        print(f"+ backup {ALLOWLIST_BAK.name}")
    block = re.search(r"('puskesmas'\s*=>\s*\[)(.*?)(\n(\s*)\],)", text, re.S)
    if not block:
        sys.exit("allowlist: array 'puskesmas' tidak ditemukan — berhenti")
    ids = [int(x) for x in re.findall(r"^\s*(\d+)\s*,", block.group(2), re.M)]
    if pid not in ids:
        line = f"\n        {pid}, {ALLOWLIST_MARK}"
        text = text[:block.end(2)] + line + text[block.end(2):]
        ALLOWLIST.write_text(text)
        print(f"+ allowlist: id_puskesmas {pid}")
    m["allowlist"] = {"file": str(ALLOWLIST), "backup": str(ALLOWLIST_BAK), "id_puskesmas": pid}
    save_manifest(m)


def seed_kunjungan(m: dict, pid: int, peg: int, compos: int, tanggal: str) -> None:
    on = date.fromisoformat(tanggal)
    visits = m.setdefault("kunjungan", [])
    for i, p in enumerate(PASIEN):
        pas = m["pasien"][p["key"]]
        existing = [v for v in visits if v["tanggal"] == tanggal and v["pasien"] == p["key"]]
        if existing:
            continue
        ts = f"{tanggal} {9 + (i * 15) // 60:02d}:{(i * 15) % 60:02d}:00"
        done = f"{tanggal} {9 + (i * 15 + 10) // 60:02d}:{(i * 15 + 10) % 60:02d}:00"
        y, mo, d = age(p["lahir"], on)
        v = p["vit"]
        rec = {"tanggal": tanggal, "pasien": p["key"]}
        # SIMPUS' Data Kunjungan list filters on transaksi_antrian.tanggal_periksa, so a
        # visit without an antrian row never shows there. Marked via keterangan.
        rec["id_antrian"] = insert("transaksi_antrian", {
            "nomor_kartu": "", "nik": pas["nik"], "kode_poli": "", "tanggal_periksa": tanggal,
            "keluhan": "-", "no_antrian": f"A{i + 1}", "type": "OFFLINE", "status": "DONE",
            "id_puskesmas": pid, "id_poli": ID_POLI_UMUM, "no_rm": pas["nomor_rm"],
            "keterangan": "VIDEO-FIKTIF", "created_at": ts})
        visits.append(rec)
        save_manifest(m)
        rec["id_kunjungan"] = insert("transaksi_kunjungan", {
            "id_puskesmas": pid, "id_pasien": pas["id"], "id_transaksi_antrian": rec["id_antrian"],
            "umur": y, "umur_bulan": mo, "umur_hari": d, "nomor_rm": pas["nomor_rm"],
            "id_poli": ID_POLI_UMUM, "id_pegawai": peg, "id_jenis_pasien": 1,
            "id_jenis_kunjungan": 1, "is_checkedByPerawat": 1, "is_terlayani": 1,
            "waktu_terlayani": done, "selesai_pemeriksaan": done, "lp_mode": 0, "is_sehat": 0,
            "created_at": ts, "is_ckg": 1, "ckg_updated_by": peg, "ckg_updated_at": ts})
        save_manifest(m)
        rec["id_pemeriksaan"] = insert("transaksi_kunjungan_pemeriksaan", {
            "id_kunjungan": rec["id_kunjungan"], "id_petugas_anamnesis": peg, "kesadaran": compos,
            "keluhan": "Cek Kesehatan Gratis", "pemeriksaan_fisik": "", "rencana_tindak_lanjut": "",
            "asuhan_keperawatan": "", "systole": v["systole"], "diastole": v["diastole"],
            "denyut_jantung": 80, "suhu_badan": 36.5, "respiration_rate": 20,
            "tinggi": v["tinggi"], "berat": v["berat"], "lingkar_perut": v["lingkar_perut"],
            "id_pegawai": peg, "created_at": ts})
        save_manifest(m)
        rec["id_skrining_hipertensi"] = insert("transaksi_kunjungan_skrining_hipertensi", {
            "id_pasien": pas["id"], "id_pegawai": peg, "sistole": v["systole"],
            "diastole": v["diastole"], "klasifikasi_tekanan_darah": 1, "riwayat_darah_tinggi": 0,
            "kebiasaan_makan_asin_berminyak": 0, "perokok_berat": 0, "konsumsi_kopi": 0,
            "riwayat_darah_tinggi_keluarga": 0, "olahraga_rutin": 1, "bb_berlebih": 0,
            "riwayat_kolesterol_tinggi": 0, "riwayat_konsumsi_alkohol": 0,
            "jarang_konsumsi_sayur": 0, "keluhan": 0, "created_at": ts})
        save_manifest(m)
        rec["id_skrining_dm"] = insert("transaksi_kunjungan_skrining_dm", {
            "id_pasien": pas["id"], "id_pegawai": peg, "nilai_gula_darah": v["gds"],
            "hasil_klasifikasi_gula_darah": "Normal", "riwayat_dm": 0, "sering_haus": 0,
            "frekuensi_bak_meningkat": 0, "cepat_lapar": 0, "mudah_mengantuk_lelah": 0,
            "sering_kesemutan": 0, "penurunan_bb_peningkatan_nafsu_makan": 0,
            "luka_sulit_sembuh": 0, "riwayat_dm_keluarga": 0, "created_at": ts})
        save_manifest(m)
        print(f"+ kunjungan {tanggal} {p['nama']}: id_kunjungan={rec['id_kunjungan']} "
              f"BB {v['berat']} TB {v['tinggi']}")


def perbaiki_lestari(m: dict) -> None:
    ids = [v["id_pemeriksaan"] for v in m.get("kunjungan", [])
           if v["pasien"] == "lestari" and v.get("id_pemeriksaan")]
    if not ids:
        sys.exit("Belum ada kunjungan Lestari — jalankan dulu dengan --kunjungan YYYY-MM-DD")
    vid = [v["id_kunjungan"] for v in m["kunjungan"] if v["pasien"] == "lestari"]
    sql(f"UPDATE transaksi_kunjungan_pemeriksaan SET berat = {LESTARI_BB_BENAR} "
        f"WHERE id IN ({','.join(map(str, ids))}) AND id_kunjungan IN ({','.join(map(str, vid))});")
    print(f"~ Lestari: berat = {LESTARI_BB_BENAR} (pemeriksaan id {ids})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kunjungan", metavar="YYYY-MM-DD", help="buat kunjungan CKG 5 pasien di tanggal ini")
    ap.add_argument("--perbaiki-lestari", action="store_true", help="BB Lestari 6 -> 60")
    a = ap.parse_args()
    if a.kunjungan:
        date.fromisoformat(a.kunjungan)

    m = load_manifest()
    m["catatan"] = "Data FIKTIF untuk video CKG Bot. Hapus dengan hapus_simpus.py."
    pid = seed_puskesmas(m)
    compos = seed_masters(m, pid)
    peg = seed_petugas(m, pid)
    seed_perawat(m, pid)
    seed_jadwal(m, pid)
    desa = seed_kelurahan(m)
    seed_pasien(m, pid, peg, desa)
    seed_allowlist(m, pid)
    if a.kunjungan:
        seed_kunjungan(m, pid, peg, compos, a.kunjungan)
    if a.perbaiki_lestari:
        perbaiki_lestari(m)

    print(f"\nPuskesmas Sukamaju id_puskesmas={pid}; petugas {PETUGAS['username']} "
          f"(password di {AKUN.name}); perawat {PERAWAT['username']} (role 21, entri "
          f"\"{PERAWAT['key']}\" di {AKUN.name}); daftar yang dibuat di .dibuat-simpus.json")
    print(f"Wati (hanya ASIK, untuk seeder ckg-ai): NIK {WATI['nik']}, lahir {WATI['lahir']}, P")


if __name__ == "__main__":
    main()
