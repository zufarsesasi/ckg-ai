// Ep. 6 — Admin: Menjalankan dan Memantau Proses (rancangan §2, case 6.1–6.8).
// DRAF FASE A — BELUM PERNAH DIJALANKAN. Selektor diambil dari pembacaan kode frontend, belum diuji di browser.
// Pakai (fase B): npm run record:ep6   (butuh: narasi ep6 sudah dibuat, login ASIK Cibening sudah dilanjutkan di
// Ep. 5.4, dan tidak ada job/run aktif di ckg_video). Skenario replay butuh 3 tanggal yang run-nya gagal di Baca ASIK
// dan 3 pasien Hanya SIMPUS bertanda CKG di tanggal tengah: di data seed itu hanya Cibening.
//
// Empat klip:
//   ep6-masuk      login admin lewat form asli (/login → Admin → email + kata sandi → Masuk), simpan sesi.
//   ep6-jadwal     6.1 riwayat → 6.2 backfill (Start TIDAK diklik) → replay run berjalan → 6.3 Baca ASIK →
//                  6.5 sync (default, form ditahan) → 6.6 daftarkan (Dukcapil, sudah dilayani) → run Berhasil.
//   ep6-gabung     6.4 penggabungan LANGSUNG (lokal, tanpa LLM): job per tanggal + Gabungkan ulang per pasien.
//   ep6-dashboard  6.7 Dashboard (nilai di luar batas wajar, sumber daya) + 6.8 Kalkulator.
// Mark per blok narasi: "<id>" .. "<id>-akhir" (pola ep1); langkah di luar blok (goto, tutup dialog, replay
// disiapkan) terpotong dari video.
//
// Keamanan (rancangan §5.1):
//   - Tidak ada tombol aksi ASIK yang diklik. Start (backfill), Jalankan ulang, Mulai scrape, Daftarkan ke ASIK
//     hanya DISOROT. Progres "run berjalan" adalah replay (record/putar_job_ep6.py: baris job + log Redis, tanpa
//     Celery). Selain itu, SEMUA permintaan tulis dari browser diblokir kecuali login admin dan — hanya di klip
//     ep6-gabung — POST merge (merge lokal, tanpa panggilan luar bila MERGE_USE_LLM mati; dijamin koordinator, llm_logs dicek di akhir).
//   - Browser hanya boleh menghubungi sidak.test / localhost / 127.0.0.1; host lain diblokir dan dicatat.
//   - Kata sandi admin dibaca dari .akun-video.json, diketik lewat typeSecret, tidak pernah dicetak.
//   - Worker hanya boleh menerima tugas merge.*; jumlah llm_logs tidak boleh berubah.
//   - NIK disamarkan di halaman (8 digit terakhir diburamkan lewat overlay, DOM React tidak diubah).
import fs from "node:fs";
import path from "node:path";
import { execFileSync, spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CKG_URL, blockedExternal, closeBrowser, recordClip, statePath } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "../..");
const PY = path.join(REPO, "backend/.venv/bin/python");
const PUTAR = path.join(HERE, "putar_job_ep6.py");
const DB_URL = "postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video";
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-video.json"), "utf8")).internal;
const DURASI = path.join(HERE, "../public/narasi/ep6/durasi.json");
if (!fs.existsSync(DURASI)) {
  console.error("BERHENTI: narasi ep6 belum dibuat (npm run narasi -- ep6)");
  process.exit(1);
}
const durasi = JSON.parse(fs.readFileSync(DURASI, "utf8"));
const PUSKESMAS = process.env.EP6_PUSKESMAS ?? "Puskesmas Cibening";
const MERGE_PK = "Puskesmas Mekarsari";
const SIMPAN = process.env.EP6_SIMPAN === "1"; // 1 = baris replay dibiarkan di DB (bawaan: dihapus)
const STATE = statePath("ep6-admin");
// EP6_KLIP=gabung,dashboard → rekam ulang klip itu saja (sesi admin dari ep6-masuk sebelumnya dipakai ulang).
const KLIP = process.env.EP6_KLIP ? new Set(process.env.EP6_KLIP.split(",")) : null;
const rekam = (k) => !KLIP || KLIP.has(k);

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args) => execFileSync(cmd, args, { encoding: "utf8" }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };
const lit = (s) => `'${String(s).replaceAll("'", "''")}'`;

function workerPid() {
  return sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"]);
}
const workerLog = () => fs.readlinkSync(`/proc/${workerPid()}/fd/1`);

function preflight() {
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
  if (psql("SELECT count(*) FROM cron_runs WHERE status IN ('pending','running')") !== "0") die("ada run aktif");
  if (psql("SELECT count(*) FROM cron_backfills WHERE status IN ('pending','running')") !== "0") die("ada backfill aktif");
  if (psql("SELECT count(*) FROM sync_jobs WHERE status IN ('pending','running')") !== "0") die("ada job sync aktif");
  if (psql("SELECT count(*) FROM merge_jobs WHERE status IN ('pending','running')") !== "0") die("ada job merge aktif");
  if (fs.existsSync(path.join(HERE, ".dibuat-ep6.json"))) die("sisa replay sebelumnya: jalankan putar_job_ep6.py hapus");
  // Konfigurasi layanan (ckg_video, MERGE_USE_LLM mati) dijamin koordinator; env proses / .env TIDAK dibaca
  // (bisa memuat rahasia). Pengaman sisi rekaman: llm_logs tidak boleh bertambah (dicek di akhir).
  if (!rekam("jadwal")) return; // syarat di bawah hanya untuk replay run berjalan
  if (psql(`SELECT count(*) FROM puskesmas WHERE name = ${lit(PUSKESMAS)} AND asik_login_paused_at IS NULL`) !== "1")
    die(`${PUSKESMAS} tidak ada atau login ASIK-nya masih dijeda: rekam Ep. 5.4 (Lanjutkan login) dulu`);
  // cron.advance menggagalkan langkah ASIK seketika bila kredensial kosong: cerita "backfill berjalan" butuh kredensial.
  if (psql(`SELECT count(*) FROM puskesmas WHERE name = ${lit(PUSKESMAS)} AND asik_cred IS NOT NULL`) !== "1")
    die(`${PUSKESMAS} belum punya kredensial ASIK`);
}

const ALLOWED_TASKS = /^merge\./;
function checkTasks(logFile, fromByte) {
  const buf = fs.readFileSync(logFile).subarray(fromByte).toString("utf8");
  const names = [...buf.matchAll(/Task ([\w.]+)\[[^\]]+\] received/g)].map((m) => m[1]);
  const bad = names.filter((n) => !ALLOWED_TASKS.test(n));
  console.log(`tugas worker selama rekaman: ${names.join(", ") || "(tidak ada)"}`);
  if (bad.length) die(`tugas tak terduga di worker: ${bad.join(", ")}`);
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong setelah rekaman");
}

// ───────────────────────── replay (mode R) ─────────────────────────
const pyEnv = { ...process.env, DATABASE_URL: DB_URL };
const lastJson = (s) => JSON.parse(s.trim().split("\n").at(-1));
/** Langkah replay yang cepat (ubah status): tunggu sampai selesai. */
const putar = (...args) => lastJson(execFileSync(PY, [PUTAR, ...args], { encoding: "utf8", env: pyEnv }));
/** Langkah replay yang memutar log: jalan di latar, sementara layar menampilkan log langsung. */
const anak = new Set(); // proses replay yang masih jalan: ditunggu/dimatikan di finally SEBELUM `hapus`
let gagalLatar = null;
function putarLatar(...args) {
  const p = spawn(PY, [PUTAR, ...args], { env: pyEnv, stdio: ["ignore", "pipe", "inherit"] });
  let out = "";
  p.stdout.on("data", (d) => (out += d));
  const done = new Promise((ok, no) => p.on("close", (code) => {
    anak.delete(p);
    return code === 0 ? ok(lastJson(out)) : no(new Error(`putar ${args[0]}: exit ${code}`));
  }));
  anak.add(p);
  // Penolakan sebelum di-await tidak boleh menjadi unhandled rejection (Node keluar tanpa finally).
  done.catch((e) => { gagalLatar ??= e; });
  return done;
}
async function hentikanAnak() {
  for (const p of anak) p.kill("SIGTERM");
  const t = Date.now();
  while (anak.size && Date.now() - t < 5000) await new Promise((ok) => setTimeout(ok, 100));
}

// ───────────────────────── pengaman browser ─────────────────────────
const LOCAL = new Set(["sidak.test", "localhost", "127.0.0.1"]);
const blockedWrites = [];
let allowMerge = false;
const READ = new Set(["GET", "HEAD", "OPTIONS"]);
// POST tanpa efek tulis: dekripsi data pasien untuk ditampilkan (hanya batas laju di Redis) dan pratinjau ASIK.
const WRITE_OK = [/\/api\/admin\/auth\/login$/, /\/api\/patients\/[^/]+\/(decrypt|asik-preview)$/];
const MERGE_POST = /\/api\/(puskesmas|patients)\/[^/]+\/merge$/;

// Rute yang memicu kerja ASIK (Celery) dan terlihat dari halaman yang direkam. Semuanya POST, jadi sudah
// tertolak oleh aturan "tulis" di bawah; daftar ini hanya memberi nama yang jelas di log kegagalan.
const ASIK_ENQUEUE = /\/api\/(puskesmas\/[^/]+\/scrape\/|patients\/[^/]+\/(scrape\/|sync-asik|create-asik)|admin\/puskesmas\/[^/]+\/cron-config\/run-now|admin\/cron-backfills|admin\/cron-runs\/[^/]+\/retry|llm-logs\/retry-merge|llm-configs\/test)/;

async function guard(page) {
  // "Cek kredensial" (satu-satunya aksi ASIK yang bisa dipicu dari halaman petugas): blokir semua metode,
  // termasuk SSE GET .../check/stream. Halaman ep6 tidak membukanya; kalau sampai terpanggil, take gagal.
  await page.context().route("**/me/puskesmas/asik-credential/check**", (route) => {
    blockedWrites.push(`CEK KREDENSIAL ASIK ${new URL(route.request().url()).pathname}`);
    console.warn("[blokir] cek kredensial ASIK");
    return route.abort();
  });
  // Dipasang setelah rute lib.mjs dan rute di atas, jadi diperiksa paling dulu; yang lolos diteruskan (fallback).
  await page.context().route("**/*", (route) => {
    const req = route.request();
    const u = new URL(req.url());
    if (u.protocol !== "data:" && u.protocol !== "blob:" && !LOCAL.has(u.hostname)) {
      blockedExternal.push(u.host);
      console.warn(`[blokir host] ${u.host}`);
      return route.abort();
    }
    if (!READ.has(req.method())) {
      const ok = WRITE_OK.some((re) => re.test(u.pathname)) || (allowMerge && req.method() === "POST" && MERGE_POST.test(u.pathname));
      if (!ok) {
        blockedWrites.push(`${ASIK_ENQUEUE.test(u.pathname) ? "AKSI ASIK " : ""}${req.method()} ${u.pathname}`);
        console.warn(`[blokir tulis] ${req.method()} ${u.pathname}`);
        return route.abort();
      }
    }
    return route.fallback();
  });
}

/** Samarkan 8 digit terakhir setiap NIK (16 digit) — dan deret angka lain >= 11 digit (mis. No. BPJS) — di halaman:
 *  overlay blur di atas teks, DOM React tak disentuh. Dibuktikan sesudah rekaman oleh record/ep6_cek_nik.py. */
const nikMask = () => {
  const RE = /(?<!\d)\d{11,}(?!\d)/g;
  const paint = () => {
    let box = document.getElementById("__nikmask");
    if (!box) {
      if (!document.body) return;
      box = document.createElement("div");
      box.id = "__nikmask";
      box.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:2147483646";
      document.body.appendChild(box);
    }
    const rects = [];
    // Kotak potong per elemen: perpotongan semua leluhur yang overflow-nya tidak "visible" (kotak log h-96,
    // tabel bergulir). Tanpa ini, NIK yang sudah tergulir keluar kotak log tetap mendapat tambalan blur di luar.
    const clipOf = new Map();
    const clip = (el) => {
      if (!el || el === document.body || el === document.documentElement)
        return { left: 0, top: 0, right: innerWidth, bottom: innerHeight };
      if (clipOf.has(el)) return clipOf.get(el);
      let c = clip(el.parentElement);
      const cs = getComputedStyle(el);
      if (cs.overflowX !== "visible" || cs.overflowY !== "visible") {
        const b = el.getBoundingClientRect();
        c = { left: Math.max(c.left, b.left), top: Math.max(c.top, b.top), right: Math.min(c.right, b.right), bottom: Math.min(c.bottom, b.bottom) };
      }
      clipOf.set(el, c);
      return c;
    };
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (box.contains(n) || !n.nodeValue || n.nodeValue.length < 11) continue;
      for (const m of n.nodeValue.matchAll(RE)) {
        const r = document.createRange();
        r.setStart(n, m.index + m[0].length - 8);
        r.setEnd(n, m.index + m[0].length);
        const k = clip(n.parentElement);
        for (const c of r.getClientRects()) {
          const left = Math.max(c.left - 2, k.left), top = Math.max(c.top - 1, k.top);
          const right = Math.min(c.right + 2, k.right), bottom = Math.min(c.bottom + 1, k.bottom);
          if (right - left > 0 && bottom - top > 0) rects.push({ left, top, width: right - left, height: bottom - top });
        }
      }
    }
    box.replaceChildren(...rects.map((c) => {
      const d = document.createElement("div");
      d.style.cssText = `position:fixed;left:${c.left}px;top:${c.top}px;width:${c.width}px;height:${c.height}px;` +
        "backdrop-filter:blur(5px);-webkit-backdrop-filter:blur(5px);background:rgba(225,225,230,.85);border-radius:4px";
      return d;
    }));
  };
  const loop = () => { paint(); requestAnimationFrame(loop); };
  document.addEventListener("DOMContentLoaded", () => requestAnimationFrame(loop));
};

// ───────────────────────── bantuan per blok narasi ─────────────────────────
const block = (r, id) => {
  if (durasi[id] === undefined) throw new Error(`narasi ${id} belum dibuat: npm run narasi -- ep6`);
  r.mark(id);
  const t = Date.now();
  return async (extraMs = 700) => {
    const left = durasi[id] * 1000 + extraMs - (Date.now() - t);
    if (left > 0) await r.pause(left);
    r.mark(`${id}-akhir`);
  };
};
const ok = (page, text) => page.getByText(text, { exact: true }).first().waitFor({ timeout: 20000 });
const settle = (page) => page.waitForLoadState("networkidle").catch(() => {});
const nav = (page, name) => page.getByRole("link", { name, exact: true });
/** Klik menu di dalam grup sidebar; grup hanya dibuka bila tautannya belum terlihat (grup terbuka otomatis
 *  saat halaman aktif ada di dalamnya, dan klik kedua justru menutupnya). */
async function menu(r, group, name) {
  const link = nav(r.page, name);
  if (!(await link.isVisible())) await r.click(r.page.getByRole("button", { name: group, exact: true }), group);
  await r.click(link, name);
}
const row = (scope, ...texts) => texts.reduce((l, t) => l.filter({ hasText: t }), scope.getByRole("row"));
const liveDone = (page, timeout = 120000) =>
  page.getByRole("heading", { name: "Log langsung" }).waitFor({ state: "detached", timeout });
/** Merge lokal sering selesai sebelum halaman berlangganan SSE: event akhir terlewat dan halaman tertahan di
 *  "Menunggu 0/0" walau lognya sudah "done:". Tunggu baris done, lalu muat ulang bila status belum berganti. */
async function mergeSelesai(page) {
  await page.getByText(/done: succeeded=/).first().waitFor({ timeout: 60000 });
  await page.waitForTimeout(2500);
  if (await page.getByRole("heading", { name: "Log langsung" }).count()) {
    await page.reload();
    await page.getByRole("heading", { name: "Log", exact: true }).waitFor({ timeout: 20000 });
  }
  await settle(page);
}
/** Isi ulang input angka (Kalkulator): pilih semua lalu ketik, kursor tetap terekam lewat r.click. */
async function retype(r, loc, text, label) {
  await r.click(loc, label);
  await loc.press("Control+A");
  await loc.pressSequentially(text, { delay: 110 });
  await r.pause(400);
}

// Data dinamis (baca saja).
const pkId = psql(`SELECT id FROM puskesmas WHERE name = ${lit(PUSKESMAS)}`);
const mergePkId = psql(`SELECT id FROM puskesmas WHERE name = ${lit(MERGE_PK)}`);
const mergeDate = psql(`SELECT filter_date FROM patients WHERE puskesmas_id = ${lit(mergePkId)} AND match_status = 'matched'
  GROUP BY filter_date ORDER BY count(*) DESC, filter_date DESC LIMIT 1`);
const mergePatient = psql(`SELECT id FROM patients WHERE puskesmas_id = ${lit(mergePkId)} AND match_status = 'matched'
  AND filter_date = ${lit(mergeDate)} AND merged_at IS NOT NULL ORDER BY nama LIMIT 1`);
// Job dengan form ditahan (penanda [HELD:out_of_range] dari app/tasks/sync.py) — saat ini milik data Ep. 1/2.
const heldSyncJob = psql(`SELECT id FROM sync_jobs WHERE status = 'success' AND forms_skipped > 0
  AND notes LIKE '%[HELD:out_of_range]%' ORDER BY finished_at DESC LIMIT 1`);
if (!mergeDate || !mergePatient) die("data Mekarsari untuk penggabungan tidak ditemukan");
if (!heldSyncJob) die("tidak ada job sync dengan form ditahan ([HELD:out_of_range]) untuk adegan 6.5");

// ───────────────────────── rekaman ─────────────────────────
preflight();
const LOG = workerLog();
const logStart = fs.statSync(LOG).size;
const llmBefore = psql("SELECT count(*) FROM llm_logs");
const tugasDB = () => psql("SELECT count(*) FROM merge_jobs");
let replay = false;

try {
// ── ep6-masuk ──
if (rekam("masuk")) await recordClip("ep6-masuk", { start: `${CKG_URL}/login`, init: nikMask, setup: guard, saveState: STATE }, async (r) => {
  const { page } = r;
  let end = block(r, "e6-03");
  await r.click(page.getByRole("radio", { name: "Admin" }), "peran Admin");
  await end(300);
  end = block(r, "e6-04");
  await r.type(page.locator("#email"), akun.email, "email");
  await r.typeSecret(page.locator("#password"), akun.password, "kata sandi");
  await r.click(page.getByRole("button", { name: "Masuk" }), "Masuk");
  await end(200);
  end = block(r, "e6-05");
  await page.waitForURL(/\/dashboard/, { timeout: 20000 });
  await ok(page, "Dashboard");
  await settle(page);
  r.mark("penuh-dashboard");
  await end();
});

// ── ep6-jadwal ──
if (rekam("jadwal")) await recordClip("ep6-jadwal", { start: `${CKG_URL}/dashboard`, state: STATE, init: nikMask, setup: guard }, async (r) => {
  const { page } = r;
  // 6.1 riwayat
  let end = block(r, "e6-06");
  await r.click(nav(page, "Jadwal Harian"), "Jadwal Harian");
  await ok(page, "Riwayat proses harian terjadwal dan yang dijalankan manual.");
  await settle(page);
  r.mark("penuh-jadwal");
  await end();
  const runs = page.getByRole("table").last();
  end = block(r, "e6-07");
  await r.focus(runs.getByRole("row").nth(1), "satu run", 2200);
  await end();
  end = block(r, "e6-08");
  const gagal = row(runs, PUSKESMAS, "Gagal").first();
  await r.focus(gagal.getByText("Gagal", { exact: true }), "Status", 1500);
  await r.focus(gagal.getByText(/\(gagal\)/i), "Langkah", 1500);
  await end();
  end = block(r, "e6-09");
  await r.click(gagal.getByRole("link", { name: "Buka" }), "Buka");
  await ok(page, "Ringkasan");
  await settle(page);
  await end();
  end = block(r, "e6-10");
  await r.focus(page.getByText(/^Gagal di langkah/), "langkah gagal", 1500);
  await r.focus(page.getByText(/Login ASIK dijeda/).first(), "galat", 2000);
  await end();
  end = block(r, "e6-11");
  await r.pause(1200);
  await end();
  end = block(r, "e6-12");
  await r.focus(page.getByText("Langkah", { exact: true }), "Langkah", 1500);
  await end(300);
  end = block(r, "e6-13");
  for (const s of ["Tarik SIMPUS", "Baca ASIK", "Penggabungan", "Isi dan daftarkan ke ASIK"])
    await r.focus(page.getByText(s, { exact: true }).last(), s, 900);
  await end(300);
  end = block(r, "e6-14");
  await r.focus(page.getByRole("button", { name: "Jalankan ulang" }), "Jalankan ulang (tidak diklik)", 2200);
  await end();

  // 6.2 backfill
  end = block(r, "e6-15");
  await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
  await ok(page, "Backfill rentang tanggal");
  await r.focus(page.getByText("Backfill rentang tanggal"), "Backfill rentang tanggal", 1500);
  await end();
  end = block(r, "e6-16");
  await r.focus(page.getByText(/^Jalankan alur jadwal/), "penjelasan", 2000);
  await end();
  end = block(r, "e6-17");
  await r.pause(1500);
  await end();
  end = block(r, "e6-18");
  await r.click(page.getByRole("button", { name: "Jalankan untuk rentang tanggal" }), "Jalankan untuk rentang tanggal");
  const dlg = page.getByRole("dialog");
  await dlg.waitFor();
  await end(300);
  const dates = psql(`SELECT string_agg(target_date::text, ',' ORDER BY target_date) FROM (SELECT target_date FROM cron_runs
    WHERE puskesmas_id = ${lit(pkId)} AND status = 'failed' AND failed_step = 'asik' ORDER BY target_date DESC LIMIT 3) t`).split(",");
  end = block(r, "e6-19");
  await r.click(dlg.locator('button[aria-haspopup="listbox"]').first(), "Puskesmas");
  await r.type(page.getByPlaceholder("Cari…"), PUSKESMAS.replace("Puskesmas ", "").slice(0, 5), "cari puskesmas", 90);
  await r.click(page.getByRole("option", { name: PUSKESMAS }), PUSKESMAS);
  await r.click(dlg.locator("#bf-from"), "Dari tanggal");
  await dlg.locator("#bf-from").fill(dates[0]);
  await r.click(dlg.locator("#bf-to"), "Sampai tanggal");
  await dlg.locator("#bf-to").fill(dates[2]);
  await end(300);
  end = block(r, "e6-20");
  await r.focus(dlg.getByText("Keduanya (SIMPUS + ASIK)").first(), "Sumber", 2000);
  await end();
  end = block(r, "e6-21");
  await r.focus(dlg.getByText("Normal (gabungkan pasien baru)").first(), "Mode penggabungan", 2000);
  await end();
  end = block(r, "e6-22");
  await r.click(dlg.locator("#bf-create-missing"), "isi pemeriksaan ASIK"); // hanya state form; dialog dibatalkan
  await r.click(dlg.locator("#bf-create-new"), "daftarkan pasien baru");
  await end();
  end = block(r, "e6-23");
  await r.focus(dlg.getByRole("button", { name: "Mulai", exact: true }), "Mulai (tidak diklik — replay)", 2200);
  await end(200);
  // Di luar segmen: batalkan dialog, siapkan replay backfill yang "baru dimulai", muat ulang halaman.
  await dlg.getByRole("button", { name: "Batal", exact: true }).click();
  const s = putar("siapkan", "--puskesmas", PUSKESMAS);
  replay = true;
  await page.reload();
  await ok(page, "Backfill rentang tanggal");
  await settle(page);

  end = block(r, "e6-24");
  const bf = row(page.getByRole("table").first(), PUSKESMAS);
  await r.focus(bf.getByText("1/3", { exact: true }), "Kemajuan", 1500);
  await r.focus(bf.getByText(s.dates[1], { exact: true }), "Tanggal berjalan", 1500);
  await end();
  end = block(r, "e6-25");
  await r.click(bf.getByRole("button", { name: "Lihat run" }), "Lihat run");
  const runsDlg = page.getByRole("dialog");
  await runsDlg.waitFor();
  await end();
  end = block(r, "e6-26");
  await r.focus(row(runsDlg, s.dates[0]), "tanggal pertama", 1200);
  await r.click(row(runsDlg, s.dates[1]).getByRole("link", { name: "Buka" }), "Buka");
  await page.waitForURL(new RegExp(`/cron-runs/${s.run_id}`));
  await ok(page, "Ringkasan");
  await settle(page);
  await end();

  // Run berjalan + 6.3 Baca ASIK (replay)
  end = block(r, "e6-27");
  await r.focus(page.getByText("Selesai", { exact: true }).first(), "Tarik SIMPUS selesai", 1200);
  await r.focus(page.getByText("Berjalan").first(), "Baca ASIK berjalan", 1200);
  await end();
  end = block(r, "e6-28");
  await r.click(page.getByRole("link", { name: "Buka" }).first(), "Buka");
  await page.waitForURL(/\/scrape-jobs\//);
  await page.getByRole("heading", { name: "Log langsung" }).waitFor();
  await page.getByText(s.backlog_last).first().waitFor();
  const bacaAsik = putarLatar("baca-asik"); // menunggu 1,5 dtk agar SSE sudah berlangganan, lalu memutar log
  await end(300);
  end = block(r, "e6-29");
  await r.focus(page.getByRole("heading", { name: "Log langsung" }), "Log langsung", 1500);
  await end();
  end = block(r, "e6-30");
  const cap = page.getByText(/CAPTCHA_LOCAL: svm conf=/).first();
  await cap.waitFor({ timeout: 30000 });
  await r.focus(cap, "captcha model lokal", 2000);
  await end();
  end = block(r, "e6-31");
  await page.getByText(/Patient \(API\):/).first().waitFor({ timeout: 60000 });
  await r.focus(page.getByText(/Patient \(API\):/).first(), "pasien dibaca", 1500);
  await end();
  await liveDone(page);
  await settle(page);
  end = block(r, "e6-32");
  await r.focus(page.getByText("Terbaca", { exact: true }), "Terbaca", 1200);
  await r.focus(page.getByText("Baru / Diperbarui", { exact: true }), "Baru / Diperbarui", 1200);
  await end();
  end = block(r, "e6-33");
  await r.focus(page.getByText("Durasi", { exact: true }).first(), "Durasi", 1000);
  await r.focus(page.getByText(/^CPU rata-rata/).first(), "CPU", 1000);
  await r.focus(page.getByText(/^RAM rata-rata/).first(), "RAM", 1000);
  await end();
  const bc = await bacaAsik; // merge replay selesai, job sync pasien A berjalan

  end = block(r, "e6-34");
  await menu(r, "Jobs", "Baca ASIK");
  await ok(page, "Riwayat pembacaan data pasien dari ASIK di semua puskesmas.");
  await settle(page);
  await end();
  end = block(r, "e6-35");
  await r.focus(page.getByText("Puskesmas", { exact: true }).first(), "filter Puskesmas", 1500);
  await r.focus(page.getByRole("row").nth(1), "satu baris", 1500);
  await end();
  await page.goto(`${CKG_URL}/puskesmas/${pkId}`);
  await settle(page);
  end = block(r, "e6-36");
  await r.focus(page.getByRole("button", { name: "Mulai Baca ASIK" }), "Mulai Baca ASIK (tidak diklik)", 2500);
  await end();

  await page.goto(`${CKG_URL}/cron-runs/${s.run_id}`);
  await ok(page, "Ringkasan");
  end = block(r, "e6-37");
  await r.click(page.getByRole("button", { name: "Muat ulang" }), "Muat ulang");
  await settle(page);
  await end();
  end = block(r, "e6-38");
  await r.focus(page.getByText("Penggabungan", { exact: true }).last(), "Penggabungan berhasil", 1500);
  await r.focus(page.getByText(/\d+\/\d+ pasien/).first(), "isi ASIK berjalan", 1500);
  await end();

  // 6.5 sync (replay)
  end = block(r, "e6-39");
  await menu(r, "Jobs", "Progress Sync");
  await ok(page, "Riwayat pengisian otomatis form ASIK dari data SIMPUS.");
  await settle(page);
  await end();
  end = block(r, "e6-40");
  await r.focus(page.getByRole("row").nth(1), "satu pasien", 2000);
  await end();
  end = block(r, "e6-41");
  await r.click(row(page, "Berjalan").first().getByRole("link", { name: "Buka" }), "Buka");
  await page.waitForURL(new RegExp(`/sync-jobs/${bc.sync_job_id}`));
  await page.getByRole("heading", { name: "Log langsung" }).waitFor();
  const sync = putarLatar("sync");
  await end();
  end = block(r, "e6-42");
  await page.getByText(/Searching NIK=/).first().waitFor({ timeout: 30000 });
  await r.focus(page.getByText(/Searching NIK=/).first(), "cari NIK", 1500);
  await end();
  end = block(r, "e6-43");
  const dflt = page.getByText(/default-filled \d+ required field/).first();
  await dflt.waitFor({ timeout: 60000 });
  await r.focus(dflt, "default-filled", 2200);
  await end();
  await liveDone(page);
  const sy = await sync;
  await settle(page);
  end = block(r, "e6-44");
  for (const k of ["Terkirim", "Gagal", "Dilewati"]) await r.focus(page.getByText(k, { exact: true }).first(), k, 900);
  await end();
  end = block(r, "e6-45");
  await r.focus(page.getByText("Hasil per form", { exact: true }), "Hasil per form", 2000);
  await end();
  end = block(r, "e6-45b");
  await r.focus(page.getByText("Nilai default yang diisi CKG Bot"), "Nilai default", 1500);
  await r.focus(page.getByText("Tidak sama sekali").first(), "jawaban default", 1800);
  await end();

  // 6.5 form ditahan (data seeder, langsung)
  await page.goto(`${CKG_URL}/sync-jobs/${heldSyncJob}`);
  await ok(page, "Hasil per form");
  await settle(page);
  end = block(r, "e6-46");
  await r.pause(1000);
  await end();
  end = block(r, "e6-47");
  await r.focus(page.getByText("Dilewati", { exact: true }).first(), "Dilewati 1", 2000);
  await end();
  end = block(r, "e6-48");
  await r.focus(page.getByText(/\[HELD:out_of_range\]/).first(), "form ditahan", 3000);
  await end();
  end = block(r, "e6-49");
  await r.focus(page.getByText(/→ incomplete_data/).first(), "incomplete_data", 2000);
  await end();
  end = block(r, "e6-49b");
  await r.pause(1200);
  await end();

  // 6.6 daftarkan (replay + data seeder)
  await page.goto(`${CKG_URL}/sync-jobs`);
  await ok(page, "Riwayat pengisian otomatis form ASIK dari data SIMPUS.");
  end = block(r, "e6-50");
  await r.pause(1200);
  await end();
  end = block(r, "e6-51");
  await r.click(page.getByRole("button", { name: "Muat ulang" }), "Muat ulang");
  await settle(page);
  await r.focus(row(page, "Berjalan").first(), "job daftarkan", 1500);
  await end();
  end = block(r, "e6-52");
  await r.click(row(page, "Berjalan").first().getByRole("link", { name: "Buka" }), "Buka");
  await page.waitForURL(new RegExp(`/sync-jobs/${sy.create_b}`));
  await page.getByRole("heading", { name: "Log langsung" }).waitFor();
  const daftar = putarLatar("daftarkan");
  await end();
  end = block(r, "e6-53");
  await page.getByText(/Step 12: Daftarkan dengan NIK/).first().waitFor({ timeout: 60000 });
  await r.focus(page.getByText(/Alamat Domisili/).first(), "alamat default", 1500);
  await r.focus(page.getByText(/\[create\] registered/).first(), "terdaftar", 1800);
  await end();
  await daftar; // pasien B berhasil, pasien C gagal (Dukcapil)
  await page.goto(`${CKG_URL}/sync-jobs`);
  await ok(page, "Riwayat pengisian otomatis form ASIK dari data SIMPUS.");
  await settle(page);
  end = block(r, "e6-54");
  await r.select(page.getByRole("combobox").filter({ hasText: "Semua status" }), "Gagal", "Status");
  await settle(page);
  await end();
  end = block(r, "e6-55");
  await r.focus(page.getByText("Keterangan", { exact: true }), "Keterangan", 1500);
  await end(300);
  end = block(r, "e6-56");
  await r.focus(page.getByText(/tidak cocok dengan Dukcapil/).first(), "Dukcapil", 2500);
  await end();
  end = block(r, "e6-57");
  await r.focus(page.getByText(/sudah tercatat menerima layanan di ASIK/).first(), "sudah dilayani", 2500);
  await end();
  // e6-58, e6-59: motion (wali). e6-60: tombol Daftarkan ke ASIK pada pasien tanggal ketiga (hanya disorot).
  const calon = putar("status").dates?.[2] ?? null;
  const pasienBaru = psql(`SELECT id FROM patients WHERE puskesmas_id = ${lit(pkId)} AND filter_date = ${lit(calon)}
    AND match_status = 'epus_only' AND epus_tandai_ckg AND merged_at IS NULL AND asik_synced_at IS NULL ORDER BY nama LIMIT 1`);
  await page.goto(`${CKG_URL}/patients/${pasienBaru}`);
  await settle(page);
  end = block(r, "e6-60");
  // Kotak alasan "Hanya SIMPUS" (features/patients/components/asik-status-notice.tsx).
  const alasan = page.getByText("Perlu data wali:").locator("xpath=ancestor::div[contains(@class,'rounded-xl')][1]");
  await r.focus(alasan, "alasan belum didaftarkan", 2500);
  await end();
  end = block(r, "e6-60b");
  await r.focus(page.getByRole("button", { name: "Daftarkan ke ASIK" }), "Daftarkan ke ASIK (tidak diklik)", 2500);
  await end();
  putar("selesai");
  await page.goto(`${CKG_URL}/cron-runs/${s.run_id}`);
  await ok(page, "Ringkasan");
  end = block(r, "e6-61");
  await r.click(page.getByRole("button", { name: "Muat ulang" }), "Muat ulang");
  await settle(page);
  await r.focus(page.getByText("Berhasil").first(), "run Berhasil", 1500);
  await r.focus(page.getByText(/\d+\/\d+ pasien/).first(), "3/3 pasien", 1500);
  await end();
});

// ── ep6-gabung (6.4, langsung) ──
const mergeBefore = Number(tugasDB());
if (rekam("gabung")) await recordClip("ep6-gabung", { start: `${CKG_URL}/dashboard`, state: STATE, init: nikMask, setup: guard }, async (r) => {
  const { page } = r;
  allowMerge = true;
  let end = block(r, "e6-62");
  await menu(r, "Jobs", "Penggabungan Data");
  await ok(page, "Mulai job merge");
  await settle(page);
  await end();
  end = block(r, "e6-63");
  await r.click(page.locator('button[aria-haspopup="listbox"]').first(), "Puskesmas");
  await r.type(page.getByPlaceholder("Cari…"), "Mekar", "cari puskesmas", 90);
  await r.click(page.getByRole("option", { name: MERGE_PK }), MERGE_PK);
  const tgl = page.locator('input[type="date"]').first();
  await r.click(tgl, "Tanggal");
  await tgl.fill(mergeDate);
  await end();
  end = block(r, "e6-64");
  await r.focus(page.getByText(/sudah memiliki data gabungan/).first(), "semua sudah tergabung", 1800);
  await r.click(page.locator("#merge-force"), "Paksa merge ulang");
  await r.click(page.getByRole("button", { name: "Gabungkan" }), "Gabungkan");
  await page.waitForURL(/\/merge-with-ai\/[0-9a-f-]{36}/);
  await end();
  await mergeSelesai(page); // di luar blok: terpotong dari video
  end = block(r, "e6-65");
  await r.focus(page.getByText("Kemajuan", { exact: true }).first(), "Kemajuan", 1500);
  await r.focus(page.getByText(/done: succeeded=/).first(), "log selesai", 1500);
  await end();
  end = block(r, "e6-66");
  await r.pause(1500);
  await end();
  await page.goto(`${CKG_URL}/patients/${mergePatient}`);
  await settle(page);
  end = block(r, "e6-67");
  await r.click(page.getByRole("button", { name: "Gabungkan ulang" }), "Gabungkan ulang");
  await page.waitForURL(/\/merge-with-ai\/[0-9a-f-]{36}/);
  await end();
  await mergeSelesai(page);
  end = block(r, "e6-68");
  await r.focus(page.getByText("Gabung ulang paksa").first(), "Gabung ulang paksa: ya", 2000);
  await end();
  allowMerge = false;
});
if (rekam("gabung") && Number(tugasDB()) - mergeBefore !== 2) console.warn(`peringatan: ${Number(tugasDB()) - mergeBefore} job merge baru (harap 2)`);

// ── ep6-dashboard (6.7 + 6.8) ──
if (rekam("dashboard")) await recordClip("ep6-dashboard", { start: `${CKG_URL}/merge-with-ai`, state: STATE, init: nikMask, setup: guard }, async (r) => {
  const { page } = r;
  let end = block(r, "e6-69");
  await r.click(nav(page, "Dashboard"), "Dashboard");
  await ok(page, "Nilai di luar batas wajar");
  await settle(page);
  await end();
  end = block(r, "e6-70");
  await r.focus(page.getByText("Nilai di luar batas wajar", { exact: true }).first(), "kartu", 1500);
  await end();
  end = block(r, "e6-71");
  await r.focus(page.getByRole("link", { name: "Buka" }).first(), "Buka (tidak diklik)", 1200);
  await r.focus(page.getByText(/^Lihat semua/), "Lihat semua (tidak diklik)", 1200);
  await end();
  end = block(r, "e6-72");
  await r.focus(page.getByText("Rata-rata Sumber Daya"), "Rata-rata Sumber Daya", 1500);
  await end();
  end = block(r, "e6-73");
  await r.click(page.getByRole("button", { name: "7d" }), "7 hari");
  await r.pause(900);
  await r.click(page.getByRole("button", { name: "30d" }), "30 hari");
  await end();
  // e6-74..e6-76: motion
  end = block(r, "e6-77");
  await menu(r, "Referensi", "Kalkulator");
  await ok(page, "Kalkulator Kapasitas");
  await end();
  end = block(r, "e6-78");
  const input = (label) => page.getByText(label, { exact: true }).locator("xpath=following-sibling::input[1]");
  await retype(r, input("Puskesmas"), "25", "Puskesmas");
  await retype(r, input("Pasien harian per puskesmas"), "40", "Pasien harian");
  await r.focus(page.getByText("Core dibutuhkan").first(), "Core", 900);
  await r.focus(page.getByText("RAM puncak").first(), "RAM", 900);
  await r.focus(page.getByText(/Rekomendasi tier server/).first(), "rekomendasi", 1200);
  await end();
});
} finally {
  await hentikanAnak();
  await closeBrowser();
  if (replay && !SIMPAN) console.log(`replay dihapus: ${JSON.stringify(putar("hapus"))}`);
  checkTasks(LOG, logStart);
  if (psql("SELECT count(*) FROM llm_logs") !== llmBefore) die("llm_logs bertambah: penggabungan memanggil LLM");
  if (blockedExternal.length) die(`permintaan ke host luar diblokir: ${[...new Set(blockedExternal)].join(", ")}`);
  if (blockedWrites.length) die(`permintaan tulis diblokir (tombol yang tak boleh diklik?): ${blockedWrites.join(", ")}`);
  if (gagalLatar) die(`replay gagal: ${gagalLatar.message}`);
  console.log("host luar diblokir: 0 · tulis diblokir: 0 · tugas worker: hanya merge.*");
}
console.log("selesai: ep6-masuk, ep6-jadwal, ep6-gabung, ep6-dashboard");
