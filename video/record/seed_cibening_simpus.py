#!/usr/bin/env python3
"""FAQ video: a FICTIONAL Cibening petugas in the LOCAL SIMPUS, so faq.mjs signs in through the real SSO.

    python3 seed_cibening_simpus.py           # seed + allowlist + re-link ckg_video (run only after the record go)
    python3 seed_cibening_simpus.py --hapus   # undo all of it, restore ckg_video

Option B (decided 2026-12-18): SIMPUS assigns its normal ids (no explicit ids, no schema operation);
ckg_video is re-linked to them with two single-row UPDATEs whose original values are recorded first:
- puskesmas "Puskesmas Cibening".simpus_puskesmas_id  990102 -> new master_puskesmas.id
- users simpus_user_id 990202 (asep.cibening)        990202 -> new users.id_user
Creates in SIMPUS: master_puskesmas "Puskesmas Cibening" (kode P9999002 = marker, wilayah empty so the
SSO token carries no wilayah), master_pegawai + users "Asep Saepudin, S.Kep." (id_role 3).
Password generated once, stored only under "asep" in .akun-simpus.json (gitignored), never printed.
Allowlist: one line marked ALLOWLIST_MARK below in SIDAK-BE ckg_pull_users.php.
Everything created is listed in .dibuat-simpus-cibening.json (no password).
"""

import argparse
import json
import secrets
import subprocess
import sys

from _simpus_db import ALLOWLIST, AKUN, HERE, PHP_CONTAINER, insert, q, scalar, sql

MANIFEST = HERE / ".dibuat-simpus-cibening.json"
ALLOWLIST_MARK = "// VIDEO-FIKTIF Puskesmas Cibening (FAQ)"
KODE = "P9999002"  # marker: obviously not a real kode
NAMA_PKM = "Puskesmas Cibening"
PUSKESMAS = {
    "kode_puskesmas": KODE, "nama_puskesmas": NAMA_PKM, "alamat_puskesmas": "Jl. Cibening No. 1 (fiktif)",
    "id_provinsi": "", "id_kabupaten": "", "id_kecamatan": "", "id_kelurahan": "",  # no wilayah claim
    "kode_pos": "", "phone": "", "email": "pkm.cibening@contoh.invalid", "is_rawat_inap": 0, "is_bridging": 0,
    "bpjs_kode_provider": "", "bpjs_kode_kancab": "", "bpjs_nama_kancab": "",
    "username_pcare": "", "password_pcare": "", "username_antrian": "", "password_antrian": "",
    "cons_id": "", "secret_key": "", "user_key_pcare": "", "user_key_antrol": "",
    "organization_id_ss": "", "client_id_ss": "", "client_secret_ss": "", "token_ss": "",
}
USERNAME = "asep.cibening"
NAMA = "Asep Saepudin, S.Kep."  # = users.full_name in ckg_video, so SSO updates nothing on the user row
OLD_PKM_ID, OLD_USER_ID = 990102, 990202


def pg(statement: str) -> str:
    res = subprocess.run(["docker", "exec", "-i", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video",
                          "-v", "ON_ERROR_STOP=1", "-At"], input=statement, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ckg_video gagal: {res.stderr.strip()}")
    return res.stdout.strip()


def load() -> dict:
    return json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}


def save(m: dict) -> None:
    MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")


def hash_password(pw: str) -> str:
    res = subprocess.run(["docker", "exec", "-i", PHP_CONTAINER, "php", "-r",
                          'echo password_hash(rtrim(fgets(STDIN), "\\n"), PASSWORD_DEFAULT);'],
                         input=pw + "\n", capture_output=True, text=True, check=True)
    h = res.stdout.strip()
    if not h.startswith("$2y$"):
        raise RuntimeError("password_hash gagal")
    return h


def seed() -> None:
    m = load()
    m["catatan"] = "Data FIKTIF video FAQ. Hapus dengan seed_cibening_simpus.py --hapus."
    # ckg_video before anything: the rows to re-link must be exactly the ones expected.
    pk = pg(f"SELECT id, simpus_puskesmas_id FROM puskesmas WHERE name = {q(NAMA_PKM)} AND deleted_at IS NULL;")
    us = pg(f"SELECT id, simpus_user_id FROM users WHERE username = {q(USERNAME)} AND deleted_at IS NULL;")
    if len(pk.splitlines()) != 1 or len(us.splitlines()) != 1:
        sys.exit("ckg_video: Cibening / asep.cibening tidak tunggal — berhenti")
    pk_uuid, pk_sid = pk.split("|")
    us_uuid, us_sid = us.split("|")
    if "ckg_video" not in m:
        if (int(pk_sid or 0), int(us_sid or 0)) != (OLD_PKM_ID, OLD_USER_ID):
            sys.exit(f"ckg_video: id SIMPUS bukan {OLD_PKM_ID}/{OLD_USER_ID} ({pk_sid}/{us_sid}) — berhenti")
        m["ckg_video"] = {"puskesmas_id": pk_uuid, "simpus_puskesmas_id_asal": OLD_PKM_ID,
                          "user_id": us_uuid, "simpus_user_id_asal": OLD_USER_ID}
        save(m)

    pid = scalar(f"SELECT id FROM master_puskesmas WHERE kode_puskesmas = {q(KODE)};")
    if pid is None:
        pid = insert("master_puskesmas", PUSKESMAS)
        print(f"+ master_puskesmas id={pid}")
    pid = int(pid)
    m["puskesmas"] = {"id": pid, "kode": KODE}
    save(m)

    peg = scalar(f"SELECT id FROM master_pegawai WHERE id_puskesmas = {pid} AND nama_pegawai = {q(NAMA)} LIMIT 1;")
    if peg is None:
        peg = insert("master_pegawai", {
            "practitioner_id": "", "id_jenis_pegawai": 1, "kode_dokter_bpjs": "", "nama_pegawai": NAMA,
            "jabatan": "Perawat", "jenis_kelamin": "L", "gelar_belakang": "S.Kep.", "alamat": "Cibening (fiktif)",
            "id_puskesmas": pid, "is_aktif": 1})
        print(f"+ master_pegawai id={peg}")
    peg = int(peg)
    m["pegawai"] = {"id": peg}
    save(m)

    akun = json.loads(AKUN.read_text()) if AKUN.exists() else {}
    row = sql(f"SELECT id_user, id_puskesmas FROM users WHERE username = {q(USERNAME)};")
    if row and int(row[0][1] or 0) != pid:
        sys.exit(f"username {USERNAME} sudah dipakai akun lain — berhenti")
    if not row:
        pw = secrets.token_urlsafe(12)
        uid = insert("users", {"username": USERNAME, "name": NAMA, "password": hash_password(pw),
                               "id_role": 3, "id_puskesmas": pid, "id_pegawai": peg})
        akun["asep"] = {"username": USERNAME, "password": pw, "nama": NAMA, "id_role": 3,
                        "puskesmas": NAMA_PKM, "login_url": "https://sidak.test/"}
        print(f"+ users id_user={uid} {USERNAME} (password di {AKUN.name}, tidak dicetak)")
    else:
        uid = int(row[0][0])
        if not (akun.get("asep") or {}).get("password"):
            pw = secrets.token_urlsafe(12)
            sql(f"UPDATE users SET password = {q(hash_password(pw))} WHERE id_user = {uid} AND id_puskesmas = {pid};")
            akun["asep"] = {"username": USERNAME, "password": pw, "nama": NAMA, "id_role": 3,
                            "puskesmas": NAMA_PKM, "login_url": "https://sidak.test/"}
            print(f"~ users id_user={uid}: password diganti (entri akun hilang)")
    AKUN.write_text(json.dumps(akun, indent=2) + "\n")
    AKUN.chmod(0o600)
    m["user"] = {"id_user": uid, "username": USERNAME}
    save(m)

    text = ALLOWLIST.read_text()
    if ALLOWLIST_MARK not in text:
        head, sep, tail = text.partition("'puskesmas' => [")
        if not sep:
            sys.exit("allowlist: array 'puskesmas' tidak ditemukan — berhenti")
        close = tail.index("\n    ],")
        ALLOWLIST.write_text(head + sep + tail[:close] + f"\n        {pid}, {ALLOWLIST_MARK}" + tail[close:])
        print(f"+ allowlist: id_puskesmas {pid}")
    m["allowlist"] = {"file": str(ALLOWLIST), "id_puskesmas": pid}
    save(m)

    # Re-link ckg_video (one row each, guarded by the recorded original value).
    c = m["ckg_video"]
    pg(f"UPDATE puskesmas SET simpus_puskesmas_id = {pid} WHERE id = '{c['puskesmas_id']}' "
       f"AND simpus_puskesmas_id IN ({OLD_PKM_ID}, {pid});")
    pg(f"UPDATE users SET simpus_user_id = {uid} WHERE id = '{c['user_id']}' "
       f"AND simpus_user_id IN ({OLD_USER_ID}, {uid});")
    m["ckg_video"]["ditautkan"] = {"simpus_puskesmas_id": pid, "simpus_user_id": uid}
    save(m)
    print(f"~ ckg_video: Cibening -> SIMPUS {pid}, asep.cibening -> SIMPUS user {uid} (asal {OLD_PKM_ID}/{OLD_USER_ID})")


def hapus() -> None:
    m = load()
    if not m:
        sys.exit(f"{MANIFEST.name} tidak ada — tidak ada yang dihapus")
    c = m.get("ckg_video", {})
    if c.get("ditautkan"):
        t = c["ditautkan"]
        pg(f"UPDATE puskesmas SET simpus_puskesmas_id = {c['simpus_puskesmas_id_asal']} "
           f"WHERE id = '{c['puskesmas_id']}' AND simpus_puskesmas_id = {t['simpus_puskesmas_id']};")
        pg(f"UPDATE users SET simpus_user_id = {c['simpus_user_id_asal']} "
           f"WHERE id = '{c['user_id']}' AND simpus_user_id = {t['simpus_user_id']};")
        print("- ckg_video: tautan asal dipulihkan")
        del c["ditautkan"]
        save(m)
    text = ALLOWLIST.read_text()
    if ALLOWLIST_MARK in text:
        ALLOWLIST.write_text("".join(l for l in text.splitlines(keepends=True) if ALLOWLIST_MARK not in l))
        print("- allowlist: baris Cibening dihapus")
    pid = m.get("puskesmas", {}).get("id")
    if m.get("user"):
        sql(f"DELETE FROM users WHERE id_user = {int(m['user']['id_user'])} AND id_puskesmas = {int(pid)} "
            f"AND username = {q(USERNAME)};")
        print(f"- users id_user={m['user']['id_user']}")
    if m.get("pegawai"):
        sql(f"DELETE FROM master_pegawai WHERE id = {int(m['pegawai']['id'])} AND id_puskesmas = {int(pid)};")
        print(f"- master_pegawai id={m['pegawai']['id']}")
    if pid:
        sql(f"DELETE FROM master_puskesmas WHERE id = {int(pid)} AND kode_puskesmas = {q(KODE)};")
        print(f"- master_puskesmas id={pid}")
    if AKUN.exists():
        akun = json.loads(AKUN.read_text())
        if akun.pop("asep", None) is not None:
            AKUN.write_text(json.dumps(akun, indent=2) + "\n")
            print(f"- {AKUN.name}: entri asep")
    MANIFEST.unlink()
    print(f"- {MANIFEST.name}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hapus", action="store_true", help="hapus semua yang dibuat dan pulihkan ckg_video")
    hapus() if ap.parse_args().hapus else seed()
