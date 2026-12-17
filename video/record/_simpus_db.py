"""Shared helpers for seed_simpus.py / hapus_simpus.py (video data, LOCAL SIMPUS only).

SQL goes through `docker exec db_simpus_mariadb mysql` (stdin, never argv) so the root
password stays inside the container. Every session runs with time_zone +07:00, the
same as SIDAK-BE's PDO (database.php 'timezone' => 'Asia/Jakarta'), so TIMESTAMP
columns such as transaksi_kunjungan.created_at land on the intended local day.
"""

import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / ".dibuat-simpus.json"
AKUN = HERE / ".akun-simpus.json"

SIDAK_BE = Path("/home/zufar/Documents/sidak/puskesmas/simpus-app/SIDAK-BE")
ALLOWLIST = SIDAK_BE / "application/config/ckg_pull_users.php"
ALLOWLIST_BAK = ALLOWLIST.with_name("ckg_pull_users.php.bak-video")
ALLOWLIST_MARK = "// VIDEO-FIKTIF Puskesmas Sukamaju"

DB_CONTAINER = "db_simpus_mariadb"
PHP_CONTAINER = "simpus_dev"


def q(v) -> str:
    """SQL literal for a value we control (None → NULL, numbers bare, text quoted)."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{s}'"


def sql(statements: str) -> list[list[str]]:
    """Run SQL in db_simpus; returns rows of the last result set(s) as string lists."""
    script = "SET time_zone = '+07:00';\n" + statements
    res = subprocess.run(
        ["docker", "exec", "-i", DB_CONTAINER, "sh", "-c",
         'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -N -B --default-character-set=utf8mb4 db_simpus'],
        input=script, capture_output=True, text=True,
    )
    err = "\n".join(l for l in res.stderr.splitlines() if "Using a password" not in l)
    if res.returncode != 0:
        raise RuntimeError(f"SQL gagal: {err}")
    return [line.split("\t") for line in res.stdout.splitlines() if line != ""]


def scalar(statements: str):
    rows = sql(statements)
    return rows[-1][0] if rows else None


def insert(table: str, data: dict) -> int:
    cols = ", ".join(f"`{k}`" for k in data)
    vals = ", ".join(q(v) for v in data.values())
    return int(scalar(f"INSERT INTO `{table}` ({cols}) VALUES ({vals});\nSELECT LAST_INSERT_ID();"))


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text())
    return {}


def save_manifest(m: dict) -> None:
    MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")
