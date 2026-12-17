#!/usr/bin/env python3
"""Remove exactly what seed_simpus.py created in the LOCAL SIMPUS (listed in .dibuat-simpus.json).

    python3 hapus_simpus.py                    # everything, and restore the allowlist
    python3 hapus_simpus.py --kunjungan-saja   # only the seeded CKG visits (+ their rows)
    python3 hapus_simpus.py --kunjungan-saja --tanggal 2026-12-17
                                               # + visits ENTERED in the SIMPUS UI that day

Deletes by id from the manifest, each guarded by the fictional puskesmas id / its
patients, so a stale manifest can never hit a real row. Rows SIMPUS itself created for
the fictional puskesmas during recording (visits entered in the UI, antrian, logs) are
NOT in the manifest: --tanggal deletes the ones of that day (transaksi_kunjungan +
antrian of Puskesmas Sukamaju, and the child rows the Pendaftaran -> Anamnesis ->
Detail Kunjungan flow writes, listed in UI_CHILD_TABLES); anything else is counted and
reported, not deleted.
"""

import argparse
import shutil
import sys
from datetime import date

from _simpus_db import (ALLOWLIST, ALLOWLIST_BAK, ALLOWLIST_MARK, MANIFEST, load_manifest,
                        save_manifest, scalar, sql)


def ids(xs) -> str:
    return ",".join(str(int(x)) for x in xs)


# Tables the role-21 UI flow writes per visit (measured 2026-12-17 by diffing every table's
# AUTO_INCREMENT around one full Pendaftaran -> Proses Antrian -> Anamnesis -> Kirim run).
# Only these are deleted by id_kunjungan: other tables' "id_kunjungan" may point at a
# different visit table (e.g. posyandu), so a generic sweep could hit a real row.
UI_CHILD_TABLES = [
    "transaksi_kunjungan_pemeriksaan",
    "transaksi_kunjungan_diagnosa",
    "transaksi_kunjungan_catatan_medis",
    "transaksi_kunjungan_status_pasien",
    "kunjungan_logs",
]


def hapus_kunjungan_ui(pid: int, pasien_ids: list[int], tanggal: str) -> None:
    """Visits of Puskesmas Sukamaju entered through the SIMPUS UI on `tanggal`."""
    tgl = f"'{date.fromisoformat(tanggal).isoformat()}'"
    rows = sql(f"SELECT id, id_transaksi_antrian FROM transaksi_kunjungan "
               f"WHERE id_puskesmas = {pid} AND DATE(created_at) = {tgl};")
    kj = [int(r[0]) for r in rows]
    # Antrian of that visit (also when Tanggal Periksa was backdated) + that day's queue.
    an = sorted({int(r[1]) for r in rows if r[1] not in ("NULL", "", "0")} | {int(r[0]) for r in sql(
        f"SELECT id FROM transaksi_antrian WHERE id_puskesmas = {pid} AND tanggal_periksa = {tgl};")})
    pas = ids(pasien_ids) or "0"
    stmts = []
    if kj:
        k = ids(kj)
        for t in UI_CHILD_TABLES:
            stmts.append(f"DELETE FROM `{t}` WHERE id_kunjungan IN ({k});")
        stmts.append(f"DELETE FROM transaksi_kunjungan_antrian_kasir WHERE id_kunjungan IN ({k}) AND id_puskesmas = {pid};")
        stmts.append(f"DELETE FROM transaksi_kunjungan WHERE id IN ({k}) AND id_puskesmas = {pid};")
    if an:
        stmts.append(f"DELETE FROM transaksi_antrian WHERE id IN ({ids(an)}) AND id_puskesmas = {pid};")
    # Pendaftaran writes one log row per attempt (also failed ones, without id_kunjungan).
    stmts.append(f"DELETE FROM pendaftaran_logs WHERE id_puskesmas = {pid} AND DATE(created_at) = {tgl};")
    # Skrining entered in the UI that day (keyed by patient, not visit).
    for t in ("transaksi_kunjungan_skrining_hipertensi", "transaksi_kunjungan_skrining_dm"):
        stmts.append(f"DELETE FROM {t} WHERE id_pasien IN ({pas}) AND DATE(created_at) = {tgl};")
    sql("\n".join(stmts))
    print(f"- UI {tanggal}: {len(kj)} kunjungan, {len(an)} antrian (+ baris anak, log pendaftaran)")
    if kj:
        lainnya = sisa_referensi_kunjungan(kj)
        for t, n in lainnya:
            print(f"! {n} baris {t} masih merujuk kunjungan UI yang dihapus — periksa manual (tidak dihapus)")


def sisa_referensi_kunjungan(kj: list[int]) -> list[tuple[str, str]]:
    tabs = [r[0] for r in sql(
        "SELECT c.TABLE_NAME FROM information_schema.COLUMNS c JOIN information_schema.TABLES t "
        "ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME "
        "WHERE c.TABLE_SCHEMA = 'db_simpus' AND c.COLUMN_NAME = 'id_kunjungan' AND t.TABLE_TYPE = 'BASE TABLE';")]
    if not tabs:
        return []
    k = ids(kj)
    rows = sql(" UNION ALL ".join(f"SELECT '{t}', COUNT(*) FROM `{t}` WHERE id_kunjungan IN ({k})" for t in tabs) + ";")
    return [(t, n) for t, n in rows if n != "0"]


def hapus_kunjungan(m: dict, pid: int, pasien_ids: list[int]) -> None:
    visits = m.get("kunjungan", [])
    if not visits:
        return
    kj = [v["id_kunjungan"] for v in visits if v.get("id_kunjungan")]
    pem = [v["id_pemeriksaan"] for v in visits if v.get("id_pemeriksaan")]
    ht = [v["id_skrining_hipertensi"] for v in visits if v.get("id_skrining_hipertensi")]
    dm = [v["id_skrining_dm"] for v in visits if v.get("id_skrining_dm")]
    pas = ids(pasien_ids) or "0"
    stmts = []
    if dm:
        stmts.append(f"DELETE FROM transaksi_kunjungan_skrining_dm WHERE id IN ({ids(dm)}) AND id_pasien IN ({pas});")
    if ht:
        stmts.append(f"DELETE FROM transaksi_kunjungan_skrining_hipertensi WHERE id IN ({ids(ht)}) AND id_pasien IN ({pas});")
    if pem:
        stmts.append(f"DELETE FROM transaksi_kunjungan_pemeriksaan WHERE id IN ({ids(pem)}) AND id_kunjungan IN ({ids(kj) or '0'});")
    if kj:
        stmts.append(f"DELETE FROM transaksi_kunjungan WHERE id IN ({ids(kj)}) AND id_puskesmas = {pid};")
    an = [v["id_antrian"] for v in visits if v.get("id_antrian")]
    if an:
        stmts.append(f"DELETE FROM transaksi_antrian WHERE id IN ({ids(an)}) AND id_puskesmas = {pid} AND keterangan = 'VIDEO-FIKTIF';")
    sql("\n".join(stmts))
    print(f"- {len(kj)} kunjungan (+ antrian {len(an)}, pemeriksaan {len(pem)}, skrining HT {len(ht)}, DM {len(dm)})")
    m["kunjungan"] = []
    save_manifest(m)


def laporkan_sisa(pid: int, pasien_ids: list[int]) -> int:
    pas = ids(pasien_ids) or "0"
    checks = {
        "transaksi_kunjungan": f"SELECT COUNT(*) FROM transaksi_kunjungan WHERE id_puskesmas = {pid} OR id_pasien IN ({pas});",
        "transaksi_antrian": f"SELECT COUNT(*) FROM transaksi_antrian WHERE id_puskesmas = {pid};",
        "skrining_hipertensi": f"SELECT COUNT(*) FROM transaksi_kunjungan_skrining_hipertensi WHERE id_pasien IN ({pas});",
        "skrining_dm": f"SELECT COUNT(*) FROM transaksi_kunjungan_skrining_dm WHERE id_pasien IN ({pas});",
        "pendaftaran_logs": f"SELECT COUNT(*) FROM pendaftaran_logs WHERE id_puskesmas = {pid};",
        "transaksi_kunjungan_antrian_kasir": f"SELECT COUNT(*) FROM transaksi_kunjungan_antrian_kasir WHERE id_puskesmas = {pid};",
        "master_pasien (dibuat lewat UI)": f"SELECT COUNT(*) FROM master_pasien WHERE id_puskesmas = {pid} AND id NOT IN ({pas});",
    }
    total = 0
    for name, stmt in checks.items():
        n = int(scalar(stmt) or 0)
        if n:
            print(f"! {n} baris {name} milik Puskesmas Sukamaju tidak ada di manifest (dibuat lewat UI?) — tidak dihapus")
            total += n
    return total


def pulihkan_allowlist() -> None:
    text = ALLOWLIST.read_text()
    lines = [l for l in text.splitlines(keepends=True) if ALLOWLIST_MARK not in l]
    cleaned = "".join(lines)
    if ALLOWLIST_BAK.exists() and cleaned == ALLOWLIST_BAK.read_text():
        shutil.copy2(ALLOWLIST_BAK, ALLOWLIST)
        ALLOWLIST_BAK.unlink()
        print("- allowlist dipulihkan dari backup (backup dihapus)")
    else:
        if cleaned != text:
            ALLOWLIST.write_text(cleaned)
        print("- allowlist: baris video dihapus; file berubah sejak backup, backup dibiarkan: "
              f"{ALLOWLIST_BAK}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kunjungan-saja", action="store_true", help="hapus hanya kunjungan seed")
    ap.add_argument("--tanggal", metavar="YYYY-MM-DD",
                    help="juga hapus kunjungan yang diinput lewat UI SIMPUS di tanggal ini")
    a = ap.parse_args()
    if a.tanggal:
        date.fromisoformat(a.tanggal)

    m = load_manifest()
    if not m.get("puskesmas"):
        sys.exit(f"Manifest {MANIFEST.name} kosong / tidak ada — tidak ada yang dihapus")
    pid = int(m["puskesmas"]["id"])
    kode = scalar(f"SELECT kode_puskesmas FROM master_puskesmas WHERE id = {pid};")
    if kode not in (None, m["puskesmas"]["kode"]):
        sys.exit(f"id_puskesmas {pid} bukan puskesmas video (kode {kode}) — berhenti")
    pasien_ids = [int(p["id"]) for p in m.get("pasien", {}).values()]

    hapus_kunjungan(m, pid, pasien_ids)
    if a.tanggal:
        hapus_kunjungan_ui(pid, pasien_ids, a.tanggal)
    if a.kunjungan_saja:
        laporkan_sisa(pid, pasien_ids)
        return

    if laporkan_sisa(pid, pasien_ids):
        sys.exit("Ada data lain yang merujuk puskesmas/pasien video. Master data tidak dihapus; "
                 "periksa dulu baris di atas.")

    stmts = []
    if pasien_ids:
        stmts.append(f"DELETE FROM master_pasien WHERE id IN ({ids(pasien_ids)}) AND id_puskesmas = {pid};")
    if m.get("user"):
        stmts.append(f"DELETE FROM users WHERE id_user = {int(m['user']['id_user'])} AND id_puskesmas = {pid};")
    if m.get("perawat", {}).get("id_user"):
        stmts.append(f"DELETE FROM users WHERE id_user = {int(m['perawat']['id_user'])} AND id_puskesmas = {pid};")
    if m.get("jadwal_dokter"):
        stmts.append(f"DELETE FROM transaksi_jadwal_dokter WHERE id IN ({ids(m['jadwal_dokter'])}) AND id_puskesmas = {pid};")
    peg_ids = [m[k]["id"] for k in ("pegawai", "dokter") if m.get(k)]
    if m.get("perawat", {}).get("pegawai_id"):
        peg_ids.append(m["perawat"]["pegawai_id"])
    if peg_ids:
        stmts.append(f"DELETE FROM master_pegawai WHERE id IN ({ids(peg_ids)}) AND id_puskesmas = {pid};")
    if m.get("kelurahan"):
        kel = m["kelurahan"]
        # Its delete trigger touches master_kecamatan_kemendagri id 3205181 only (no such row).
        stmts.append(f"DELETE FROM master_kelurahan_kemendagri WHERE id_kelurahan = '{int(kel['id_kelurahan'])}' "
                     f"AND id_kecamatan = '{int(kel['id_kecamatan'])}' AND nama_kelurahan LIKE '%(FIKTIF)';")
    if m.get("master_poli_puskesmas"):
        stmts.append(f"DELETE FROM master_poli_puskesmas WHERE id IN ({ids(m['master_poli_puskesmas'])}) AND id_puskesmas = {pid};")
    if m.get("master_kesadaran"):
        stmts.append(f"DELETE FROM master_kesadaran WHERE id IN ({ids(m['master_kesadaran'])}) AND id_puskesmas = {pid};")
    stmts.append(f"DELETE FROM master_puskesmas WHERE id = {pid} AND kode_puskesmas = '{m['puskesmas']['kode']}';")
    sql("\n".join(stmts))
    print(f"- master: {len(pasien_ids)} pasien, user Rina + Siti, pegawai, jadwal dokter, desa fiktif, "
          f"poli/kesadaran, puskesmas id={pid}")

    if m.get("allowlist"):
        pulihkan_allowlist()
    MANIFEST.unlink()
    print(f"- {MANIFEST.name} dihapus (.akun-simpus.json dibiarkan; hapus manual bila perlu)")


if __name__ == "__main__":
    main()
