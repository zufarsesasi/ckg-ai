// Ep. 5 — Admin: Mendaftarkan dan Mengelola Puskesmas (rancangan §2, case 5.2–5.5; 5.1 dan pesan SSO = motion).
// Pakai: npm run record:ep5   (butuh narasi dulu: python3 record/buat_narasi.py ep5)
// Keadaan awal: ckg_video sesudah Ep. 4 (= latar untuk Sindangsari/Cibening); dikembalikan persis di akhir.
//
// Dua klip, akun admin "Tim CKG Bot" lewat form login asli:
//   ep5-admin     : login → Puskesmas → Sindangsari belum terhubung → tautkan ID SIMPUS (sekali ditolak karena
//                   nomornya dipakai Mekarsari, lalu nomor fiktif yang benar) → detail Mekarsari (kredensial, jadwal
//                   cron, form Edit dibuka lalu Batal) → Cibening dijeda → ganti kredensial (jeda ikut hilang).
//   ep5-lanjutkan : Cibening dijeda lagi (dipulihkan di DB di antara klip) → Lanjutkan login ASIK → kembali ke
//                   daftar, sorot ikon hapus (TIDAK diklik).
// Mark per blok narasi: "<id>" di awal dan "<id>-akhir" di akhir; src/episodes/ep5.tsx memotong klip dengan mark ini.
//
// Keamanan (rancangan §5.1, CLAUDE.md §13/§14):
// - Tombol yang diklik hanya: login, Simpan form puskesmas (PATCH /puskesmas/{id}), Simpan kredensial
//   (PUT .../credentials/asik), Lanjutkan login ASIK (POST .../asik-login/resume). Keempatnya hanya menulis DB
//   (+ rmtree folder sesi ASIK lokal yang memang tidak ada); tidak ada tugas Celery, tidak ada permintaan ke ASIK.
// - Penjaga permintaan di browser: host selain sidak.test/localhost diblokir; metode tulis (selain GET/HEAD/OPTIONS)
//   di luar empat endpoint di atas diblokir. Keduanya dicatat, dan skrip gagal bila daftarnya tidak kosong.
// - Form Edit Puskesmas memuat daftar provinsi ASIK lewat backend: harus dari cache Redis (cek TTL di preflight).
//   Permintaan backend → ASIK tidak bisa dicegat dari browser; satu-satunya pengaman untuk itu adalah cek TTL ini.
// - Tidak pernah diklik: Tampilkan (dekripsi kata sandi), Hapus (kredensial / cron / puskesmas), Aktifkan,
//   Jalankan sekarang, Mulai scrape. Kata sandi admin dan kredensial ASIK diketik dengan typeSecret (tidak dicetak).
// - Keadaan Sindangsari dan Cibening dipotret sebelum rekaman, lalu dipulihkan (di antara klip dan di finally),
//   sehingga ckg_video kembali persis ke keadaan `latar` untuk Ep. 6/4 dan untuk rekam ulang.
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CKG_URL, SCRATCH, blockedExternal, closeBrowser, recordClip, statePath } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-video.json"), "utf8")).internal;
const durasi = JSON.parse(fs.readFileSync(path.join(HERE, "../public/narasi/ep5/durasi.json"), "utf8"));
const STATE = statePath("admin-ep5");
const SNAP = path.join(SCRATCH, "ep5-keadaan-awal.json");

const ID_DIPAKAI = 990101; // milik Mekarsari (seed_video.py) → 409 "ID SIMPUS ini sudah dipakai puskesmas lain"
const ID_SINDANGSARI = 990103; // fiktif, belum dipakai siapa pun (cek di preflight)
const ASIK_EMAIL_CIBENING = "pkm.cibening@contoh.invalid";
const fakePassword = () => `Contoh-${crypto.randomBytes(6).toString("hex")}`;

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args) => execFileSync(cmd, args, { encoding: "utf8" }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const lit = (v) => (v === "" || v === null || v === undefined ? "NULL" : `'${String(v).replaceAll("'", "''")}'`);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };

const idOf = (name) => psql(`SELECT id FROM puskesmas WHERE name = ${lit(name)}`);
const CIBENING = idOf("Puskesmas Cibening");
const SINDANGSARI = idOf("Puskesmas Sindangsari");

function workerLog() {
  const pid = sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"]);
  return fs.readlinkSync(`/proc/${pid}/fd/1`);
}

function preflight() {
  for (const lv of ["province", "city", "district", "subdistrict"]) {
    const ttl = Number(redis("ttl", `asik:teritorial:v1:${lv}`));
    // Kunci dingin = backend mengunduh ulang daftar wilayah langsung dari ASIK saat form Edit dibuka. Jangan rekam.
    if (!(ttl > 86400)) die(`cache wilayah ASIK ${lv} TTL=${ttl} (harus > 1 hari)`);
  }
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (!CIBENING || !SINDANGSARI) die("Cibening/Sindangsari tidak ada: jalankan seed_video.py latar dulu");
  if (psql(`SELECT count(*) FROM puskesmas WHERE id = '${SINDANGSARI}' AND simpus_puskesmas_id IS NULL`) !== "1")
    die("Sindangsari sudah tertaut ke SIMPUS (harus belum)");
  if (psql(`SELECT count(*) FROM puskesmas WHERE id = '${CIBENING}' AND asik_login_paused_at IS NOT NULL AND asik_cred IS NOT NULL`) !== "1")
    die("Cibening tidak sedang dijeda / tanpa kredensial");
  if (psql(`SELECT name FROM puskesmas WHERE simpus_puskesmas_id = ${ID_DIPAKAI}`) !== "Puskesmas Mekarsari")
    die(`ID ${ID_DIPAKAI} bukan milik Mekarsari`);
  if (psql(`SELECT count(*) FROM puskesmas WHERE simpus_puskesmas_id = ${ID_SINDANGSARI}`).trim() !== "0")
    die(`ID ${ID_SINDANGSARI} sudah dipakai (termasuk puskesmas terhapus)`);
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
  if (psql("SELECT count(*) FROM cron_runs WHERE status IN ('pending','running')") !== "0") die("ada cron run berjalan");
  for (const n of ["Puskesmas Sindangsari", "Puskesmas Mekarsari", "Puskesmas Cibening"])
    if (psql(`SELECT count(*) FROM puskesmas WHERE name = ${lit(n)}`) !== "1") die(`nama ${n} tidak unik`);
}

/** Potret kolom yang diubah rekaman (Sindangsari: tautan SIMPUS; Cibening: kredensial + audit + jeda). */
function snapshot() {
  const row = psql(
    `SELECT encode(asik_cred,'hex'), asik_cred_updated_at, coalesce(asik_cred_updated_by,''), asik_login_failures,` +
      ` asik_login_paused_at, coalesce(asik_login_pause_reason,'') FROM puskesmas WHERE id = '${CIBENING}'`,
  ).split("|");
  const snap = { cibening: { cred: row[0], at: row[1], by: row[2], failures: row[3], paused: row[4], reason: row[5] } };
  fs.mkdirSync(SCRATCH, { recursive: true });
  // Cadangan bila proses mati di tengah (finally tidak sempat jalan): isinya cukup untuk memulihkan
  // Cibening dengan UPDATE yang sama seperti restore(); Sindangsari cukup simpus_puskesmas_id = NULL.
  fs.writeFileSync(SNAP, JSON.stringify(snap), { mode: 0o600 });
  return snap;
}

/** Kembalikan keadaan awal. Hanya DB ckg_video, hanya dua baris yang dikenal id-nya. */
function restore(snap) {
  const c = snap.cibening;
  psql(
    `UPDATE puskesmas SET asik_cred = decode('${c.cred}','hex'), asik_cred_updated_at = ${lit(c.at)},` +
      ` asik_cred_updated_by = ${lit(c.by)}, asik_login_failures = ${Number(c.failures)},` +
      ` asik_login_paused_at = ${lit(c.paused)}, asik_login_pause_reason = ${lit(c.reason)}` +
      ` WHERE id = '${CIBENING}' AND deleted_at IS NULL`,
  );
  psql(`UPDATE puskesmas SET simpus_puskesmas_id = NULL WHERE id = '${SINDANGSARI}' AND deleted_at IS NULL`);
  console.log("keadaan awal Sindangsari + Cibening dipulihkan");
}

// Ep. 5 memegang ckg_video sendirian selama rekaman dan tidak memicu tugas apa pun.
const ALLOWED_TASKS = /^$/;
function checkTasks(logFile, fromByte) {
  const buf = fs.readFileSync(logFile).subarray(fromByte).toString("utf8");
  const names = [...buf.matchAll(/Task ([\w.]+)\[[^\]]+\] received/g)].map((m) => m[1]);
  const bad = names.filter((n) => !ALLOWED_TASKS.test(n));
  console.log(`tugas worker selama rekaman: ${names.join(", ") || "(tidak ada)"}`);
  if (bad.length) die(`tugas tak terduga di worker: ${bad.join(", ")}`);
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong setelah rekaman");
}

// ───────────────────────── penjaga permintaan browser ─────────────────────────
const LOCAL_HOST = /^(sidak\.test|localhost|127\.0\.0\.1)$/;
const UUID = "[0-9a-f-]{36}";
// API di bawah VITE_API_URL (lokal: https://sidak.test/ckg-bot/api): cocokkan akhir path saja.
const ALLOWED_WRITES = [
  new RegExp(`^POST (/[\\w-]+)*/api/admin/auth/login$`),
  new RegExp(`^PATCH (/[\\w-]+)*/api/puskesmas/${UUID}$`),
  new RegExp(`^PUT (/[\\w-]+)*/api/puskesmas/${UUID}/credentials/asik$`),
  new RegExp(`^POST (/[\\w-]+)*/api/puskesmas/${UUID}/asik-login/resume$`),
];
const refused = [];
async function guard(page) {
  // "Cek kredensial" (halaman petugas) login ke ASIK asli: tidak pernah boleh terkirim dari rekaman admin.
  await page.context().route("**/me/puskesmas/asik-credential/check**", (route) => {
    refused.push(`cek kredensial ASIK: ${new URL(route.request().url()).pathname}`);
    return route.abort();
  });
  await page.context().route("**/*", (route) => {
    const req = route.request();
    const u = new URL(req.url());
    if (!LOCAL_HOST.test(u.hostname)) {
      refused.push(`${req.method()} ${u.host}${u.pathname}`);
      return route.abort();
    }
    if (["GET", "HEAD", "OPTIONS"].includes(req.method())) return route.fallback();
    const sig = `${req.method()} ${u.pathname}`;
    if (!ALLOWED_WRITES.some((re) => re.test(sig))) {
      refused.push(sig);
      return route.abort();
    }
    return route.fallback();
  });
}

// ───────────────────────── NIK disamarkan (rancangan §3.4) ─────────────────────────
/** 8 digit terakhir setiap NIK 16 digit ditutup blur di lapisan sendiri (sama dengan ep4.mjs). Dashboard admin
 *  menampilkan NIK di kartu "Nilai di luar batas wajar". */
const nikMask = () => {
  const RE = /(?<!\d)\d{16}(?!\d)/g;
  let layer;
  const tick = () => {
    if (document.body) {
      if (!layer || !layer.isConnected) {
        layer = document.createElement("div");
        layer.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:2147483646";
        document.body.appendChild(layer);
      }
      const boxes = [];
      const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n = w.nextNode(); n; n = w.nextNode()) {
        if (n.data.length < 16 || layer.contains(n)) continue;
        RE.lastIndex = 0;
        for (let m = RE.exec(n.data); m; m = RE.exec(n.data)) {
          const r = document.createRange();
          r.setStart(n, m.index + 8);
          r.setEnd(n, m.index + 16);
          for (const b of r.getClientRects()) if (b.width && b.height) boxes.push(b);
        }
      }
      while (layer.childElementCount < boxes.length) {
        const d = document.createElement("div");
        d.style.cssText = "position:fixed;border-radius:4px;backdrop-filter:blur(5px);background:rgba(225,225,230,.85)";
        layer.appendChild(d);
      }
      [...layer.children].forEach((d, i) => {
        const b = boxes[i];
        if (!b) { d.style.display = "none"; return; }
        Object.assign(d.style, { display: "block", left: `${b.left - 2}px`, top: `${b.top - 1}px`, width: `${b.width + 4}px`, height: `${b.height + 2}px` });
      });
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
};

// ───────────────────────── bantuan per blok narasi ─────────────────────────
const block = (r, id) => {
  if (durasi[id] === undefined) throw new Error(`narasi ${id} belum dibuat: npm run narasi -- ep5`);
  r.mark(id);
  const t = Date.now();
  return async (extraMs = 700) => {
    const left = durasi[id] * 1000 + extraMs - (Date.now() - t);
    if (left > 0) await r.pause(left);
    r.mark(`${id}-akhir`);
  };
};
const ok = (page, text) => page.getByText(text, { exact: true }).first().waitFor();
const toastGone = (page) => page.locator("[data-sonner-toast]").first().waitFor({ state: "detached", timeout: 10000 }).catch(() => {});
const link = (page, name) => page.getByRole("link", { name, exact: true });
const rowOf = (page, name) => page.getByRole("row").filter({ has: link(page, name) });
const banner = (page) => page.getByRole("alert").filter({ hasText: "Login ASIK dijeda sejak" });

// ───────────────────────── rekaman ─────────────────────────
preflight();
const snap = snapshot();
const LOG = workerLog();
const logStart = fs.statSync(LOG).size;

try {
await recordClip("ep5-admin", { start: `${CKG_URL}/login`, init: nikMask, setup: guard, saveState: STATE }, async (r) => {
  const { page } = r;
  const dlg = page.getByRole("dialog");

  // login
  let end = block(r, "e5-05");
  await r.click(page.getByRole("radio", { name: "Admin" }), "Admin");
  await end(300);
  end = block(r, "e5-06");
  await r.type(page.locator("#email"), akun.email, "email", 45);
  await r.typeSecret(page.locator("#password"), akun.password, "kata sandi", 55);
  await r.click(page.getByRole("button", { name: "Masuk" }), "Masuk");
  await page.waitForURL(/\/dashboard/, { timeout: 20000 });
  await page.waitForLoadState("networkidle");
  r.mark("penuh-dashboard");
  await end();

  end = block(r, "e5-07");
  await r.click(link(page, "Puskesmas"), "menu Puskesmas");
  await ok(page, "Puskesmas Sindangsari");
  r.mark("penuh-daftar");
  await r.pause(600);
  await end();

  // 5.2 tautkan dulu
  end = block(r, "e5-08");
  await r.focus(rowOf(page, "Puskesmas Sindangsari"), "baris Sindangsari", 2200);
  await end(300);
  end = block(r, "e5-09");
  await r.click(link(page, "Puskesmas Sindangsari"), "buka Sindangsari");
  await ok(page, "Belum terhubung ke SIMPUS");
  r.mark("penuh-sindangsari");
  await r.focus(page.getByText("Belum terhubung ke SIMPUS", { exact: true }), "Belum terhubung ke SIMPUS", 2200);
  await end();
  // e5-10, e5-11: motion (puskesmas kedua yang kosong), di ep5.tsx

  end = block(r, "e5-12");
  await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
  await ok(page, "Puskesmas Sindangsari");
  await r.click(page.getByRole("button", { name: "Ubah Puskesmas Sindangsari", exact: true }), "pensil Sindangsari");
  await dlg.getByText("Edit Puskesmas", { exact: true }).waitFor();
  r.mark("form-edit");
  await end(300);

  end = block(r, "e5-13");
  const idInput = page.locator("#simpus_puskesmas_id");
  await r.type(idInput, String(ID_DIPAKAI), "ID Puskesmas SIMPUS", 110);
  await end(300);
  end = block(r, "e5-14");
  await r.focus(dlg.getByText("Alamat Default (ASIK buat pasien)", { exact: true }), "alamat default", 2500);
  await end(300);
  end = block(r, "e5-15");
  await r.click(dlg.getByRole("button", { name: "Simpan", exact: true }), "Simpan (nomor dipakai)");
  const dup = page.locator("[data-sonner-toast]").filter({ hasText: "ID SIMPUS ini sudah dipakai puskesmas lain" });
  await dup.waitFor();
  await r.focus(dup, "toast nomor dipakai", 2200);
  await end();
  end = block(r, "e5-16");
  await idInput.fill("");
  await r.type(idInput, String(ID_SINDANGSARI), "ID Puskesmas SIMPUS benar", 110);
  await r.click(dlg.getByRole("button", { name: "Simpan", exact: true }), "Simpan");
  await dlg.waitFor({ state: "detached" });
  await ok(page, "Puskesmas diperbarui");
  await end(300);
  end = block(r, "e5-17");
  // Tanpa menunggu toast hilang: kamera langsung pindah ke baris (kalau menunggu, layar zoom ke area kosong).
  await r.click(link(page, "Puskesmas Sindangsari"), "buka Sindangsari lagi");
  await ok(page, String(ID_SINDANGSARI));
  r.mark("penuh-tertaut");
  await r.focus(page.getByText(String(ID_SINDANGSARI), { exact: true }), "ID SIMPUS", 2200);
  await end();

  // 5.3 detail puskesmas: kredensial ASIK sisi admin + jadwal cron
  end = block(r, "e5-18");
  await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
  await r.click(link(page, "Puskesmas Mekarsari"), "buka Mekarsari");
  await page.getByRole("button", { name: "Kredensial", exact: true }).waitFor();
  await page.getByText("Jadwal Cron", { exact: true }).waitFor();
  await page.waitForLoadState("networkidle");
  r.mark("penuh-mekarsari");
  await end();
  end = block(r, "e5-19");
  await r.focus(page.getByText("Terisi", { exact: true }).first(), "Terisi", 1400);
  await r.focus(page.getByText(/^Terakhir diubah/).first(), "audit kredensial", 2400);
  await end(300);
  end = block(r, "e5-20");
  await r.click(page.getByRole("button", { name: "Kredensial", exact: true }), "Kredensial");
  await dlg.getByText("Kredensial ASIK", { exact: true }).waitFor();
  r.mark("form-kred");
  await end(300);
  end = block(r, "e5-21");
  // TIDAK diklik: Tampilkan mendekripsi dan menampilkan kata sandi tersimpan.
  await r.focus(dlg.getByRole("button", { name: "Tampilkan" }), "Tampilkan (tidak diklik)", 2400);
  await end(300);
  end = block(r, "e5-22");
  await page.keyboard.press("Escape");
  await dlg.waitFor({ state: "detached" });
  await r.focus(page.getByText("Jadwal Cron", { exact: true }), "kartu Jadwal Cron", 1800);
  await end(300);
  end = block(r, "e5-23");
  // TIDAK diklik: Jalankan sekarang mengirim cron.advance (tarik SIMPUS + Baca ASIK).
  await r.focus(page.getByRole("button", { name: "Jalankan sekarang" }), "Jalankan sekarang (tidak diklik)", 2400);
  await end(300);
  end = block(r, "e5-24");
  await r.click(page.getByRole("button", { name: "Edit", exact: true }), "Edit jadwal");
  await dlg.getByText("Edit jadwal cron", { exact: true }).waitFor();
  r.mark("form-cron");
  await end(300);
  end = block(r, "e5-25");
  await r.focus(page.locator("#cron-hour"), "Jam", 1000);
  await r.focus(dlg.getByText("Tanggal target", { exact: true }), "Tanggal target", 1800);
  await end(300);
  end = block(r, "e5-26");
  await r.focus(page.locator("#cron-lookback"), "Jendela lookback", 2500);
  await end(300);
  end = block(r, "e5-27");
  await r.focus(dlg.getByText(/^Tiap run memproses ulang/), "keterangan lookback", 2500);
  await end(300);
  end = block(r, "e5-28");
  await r.focus(dlg.getByText("Mode merge", { exact: true }), "Mode merge", 2500);
  await end(300);
  end = block(r, "e5-29");
  await r.focus(dlg.getByText("Sekaligus isi pemeriksaan pasien yang sudah ada di ASIK", { exact: true }), "isi pemeriksaan", 1500);
  await r.focus(dlg.getByText("Sekaligus buat pasien baru di ASIK", { exact: true }), "buat pasien baru", 1500);
  await end(300);
  end = block(r, "e5-30");
  await r.pause(1000);
  await end(300);
  end = block(r, "e5-31");
  // Batal, bukan Simpan: form ini tidak disimpan di rekaman (kotak "Aktif" tidak disentuh).
  await r.click(dlg.getByRole("button", { name: "Batal" }), "Batal");
  await dlg.waitFor({ state: "detached" });
  await end(300);

  // 5.4 login ASIK dijeda → ganti kredensial
  end = block(r, "e5-32");
  await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
  await r.click(link(page, "Puskesmas Cibening"), "buka Cibening");
  await banner(page).waitFor();
  await page.waitForLoadState("networkidle");
  r.mark("penuh-cibening");
  await end();
  end = block(r, "e5-33");
  await r.focus(banner(page), "banner dijeda", 3000);
  await end(300);
  end = block(r, "e5-34");
  await r.focus(page.getByText("Login ASIK gagal berulang — periksa kredensial", { exact: true }), "alasan jeda", 2500);
  await end(300);
  end = block(r, "e5-35");
  await r.pause(1200);
  await end(300);
  end = block(r, "e5-36");
  await r.focus(page.getByRole("button", { name: "Kredensial", exact: true }), "tombol Kredensial", 1800);
  await end(300);
  end = block(r, "e5-37");
  await r.click(page.getByRole("button", { name: "Kredensial", exact: true }), "Kredensial Cibening");
  await dlg.getByText("Kredensial ASIK", { exact: true }).waitFor();
  r.mark("form-kred-cibening");
  await r.type(page.locator("#cred-email"), ASIK_EMAIL_CIBENING, "email ASIK", 40);
  await r.typeSecret(page.locator("#cred-password"), fakePassword(), "kata sandi ASIK", 50);
  await r.click(dlg.getByRole("button", { name: "Simpan", exact: true }), "Simpan kredensial");
  await dlg.waitFor({ state: "detached" });
  await ok(page, "Kredensial ASIK disimpan");
  await end(300);
  end = block(r, "e5-38");
  await banner(page).waitFor({ state: "detached", timeout: 10000 });
  r.mark("penuh-tanpa-jeda");
  await r.focus(page.getByText(/^Terakhir diubah/).first(), "audit baru", 2400);
  await end();
});

// Cibening dijeda lagi (dan Sindangsari dilepas lagi) untuk contoh kedua: keadaan awal yang sama.
restore(snap);
if (!fs.existsSync(STATE)) throw new Error("storageState admin dari klip ep5-admin tidak ada");

await recordClip("ep5-lanjutkan", { start: `${CKG_URL}/puskesmas/${CIBENING}`, state: STATE, init: nikMask, setup: guard }, async (r) => {
  const { page } = r;
  await banner(page).waitFor();
  r.mark("penuh-cibening2");

  let end = block(r, "e5-39");
  await r.focus(banner(page), "banner dijeda lagi", 2600);
  await end(300);
  end = block(r, "e5-40");
  await r.click(page.getByRole("button", { name: "Lanjutkan login ASIK" }), "Lanjutkan login ASIK");
  await ok(page, "Login ASIK dilanjutkan");
  await banner(page).waitFor({ state: "detached", timeout: 10000 });
  r.mark("penuh-dilanjutkan");
  await end();
  end = block(r, "e5-41");
  await r.pause(1200);
  await end(300);

  // 5.5 cabut akses: hanya disorot, TIDAK diklik.
  end = block(r, "e5-42");
  await toastGone(page);
  await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
  await ok(page, "Puskesmas Sindangsari");
  r.mark("penuh-daftar2");
  await r.focus(page.getByRole("button", { name: "Hapus Puskesmas Sindangsari", exact: true }), "ikon hapus (tidak diklik)", 2400);
  await end();
});
} finally {
  await closeBrowser();
  restore(snap);
  fs.rmSync(STATE, { force: true }); // token admin hanya untuk sesi ini
  fs.rmSync(SNAP, { force: true }); // cadangan potret tidak diperlukan lagi setelah pemulihan
  checkTasks(LOG, logStart);
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif setelah rekaman");
  if (blockedExternal.length) die(`permintaan ke layanan luar diblokir (lib): ${blockedExternal.join(", ")}`);
  if (refused.length) die(`permintaan diblokir penjaga ep5: ${refused.join(", ")}`);
  console.log("permintaan yang diblokir: 0");
}
console.log("selesai: ep5-admin, ep5-lanjutkan");
