// Ep. 4 — Memantau Seluruh Puskesmas (rancangan §2, case 4.1–4.4). Pemantau (akun prod, hanya baca).
// Pakai: npm run record:ep4   (BELUM PERNAH DIJALANKAN — Phase B: cek dulu selektornya dengan sekali jalan kering)
//
// Satu klip, ep4-pemantau: login lewat form asli (pilih "Pemantau"), Pasien CKG lintas puskesmas (hapus filter
// tanggal, banner batas wajar, filter Sukamaju → detail Darmawan, Mekarsari → Lihat pasien, Sindangsari, Cibening),
// Progress Sync (status Gagal, lalu Cibening), Analisis Konflik (semua, buka satu baris, lalu Mekarsari),
// buka /dashboard lewat alamat (dikembalikan ke Pasien CKG), lalu Keluar ke halaman login.
// Mark per blok narasi: "<id>" di awal dan "<id>-akhir" di akhir; src/episodes/ep4.tsx memotong klip dengan mark ini.
// Tiap blok ditahan minimal sepanjang narasinya (public/narasi/ep4/durasi.json), jadi buat narasi dulu.
//
// Kondisi DB yang dibutuhkan (dicek preflight, tidak ada yang ditulis ke DB): ckg_video setelah Ep. 1–3
// (Sukamaju punya pasien Cocok "Darmawan" yang tergabung) + data latar seed_video.py (Mekarsari normal dengan
// pasien di luar batas wajar, Sindangsari hanya Hanya ASIK, Cibening berhenti: Hanya SIMPUS sesudah Cocok terakhir
// dan tidak ada sync beberapa hari). Satu-satunya tulisan: cache Redis Analisis Konflik (dihitung dari ckg_video,
// sama seperti aplikasi menghitungnya) supaya halaman tidak menunggu worker.
//
// Keamanan (rancangan §5.1): tidak ada tombol aksi yang bisa diklik Pemantau, jadi tidak ada tugas ASIK.
// Password akun Pemantau dari .akun-video.json diketik dengan typeSecret (tidak pernah dicetak / masuk log klip).
// Semua permintaan ke host selain sidak.test / localhost diblokir dan membuat skrip gagal.
// NIK di layar disamarkan 8 digit terakhirnya (rancangan §3.4) lewat lapisan blur di luar root React.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CKG_URL, blockedExternal, closeBrowser, recordClip } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "../..");
const DB_URL = "postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video";
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-video.json"), "utf8")).prod;
const durasi = JSON.parse(fs.readFileSync(path.join(HERE, "../public/narasi/ep4/durasi.json"), "utf8"));
const PK = { sukamaju: "Puskesmas Sukamaju", mekarsari: "Puskesmas Mekarsari", sindangsari: "Puskesmas Sindangsari", cibening: "Puskesmas Cibening" };
const ALLOWED_HOSTS = new Set(["sidak.test", "localhost", "127.0.0.1"]);

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args, opts = {}) => execFileSync(cmd, args, { encoding: "utf8", ...opts }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };
const pkId = (name) => psql(`SELECT id FROM puskesmas WHERE name = '${name}' AND deleted_at IS NULL`);

function workerLog() {
  // Worker tidak wajib untuk Ep. 4 (cache konflik dihangatkan di sini). Bila hidup, lognya diperiksa.
  try {
    const pid = sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"]);
    return fs.readlinkSync(`/proc/${pid}/fd/1`);
  } catch {
    console.log("(info) Celery worker tidak berjalan: log tugas tidak diperiksa");
    return null;
  }
}

/** Setiap klaim di narasi dicek di sini, supaya yang diucapkan sama dengan yang tampil. */
function preflight() {
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
  if (psql("SELECT count(*) FROM admins WHERE scope = 'prod' AND deleted_at IS NULL AND email = '" + akun.email + "'") !== "1")
    die("akun Pemantau dari .akun-video.json tidak ada di ckg_video (seed_video.py latar)");
  const ids = Object.fromEntries(Object.entries(PK).map(([k, n]) => [k, pkId(n)]));
  for (const [k, v] of Object.entries(ids)) if (!v) die(`${PK[k]} tidak ada di ckg_video`);

  // e4-11: banner lintas puskesmas tampil.
  if (psql("SELECT count(*) FROM patients WHERE implausible_fields IS NOT NULL AND deleted_at IS NULL") === "0")
    die("tidak ada pasien di luar batas wajar: banner e4-11 tidak akan tampil");
  // e4-13..18: Sukamaju punya Darmawan, Cocok + tergabung.
  if (psql(`SELECT count(*) FROM patients WHERE puskesmas_id = '${ids.sukamaju}' AND nama ILIKE '%darmawan%'
            AND match_status = 'matched' AND merged_data IS NOT NULL AND deleted_at IS NULL`) !== "1")
    die("Sukamaju belum punya Darmawan yang Cocok dan tergabung (Ep. 2 belum selesai?)");
  // e4-21: Mekarsari punya pasien Cocok + tergabung di tanggal terbarunya.  e4-22: banner Mekarsari tampil.
  if (psql(`SELECT count(*) FROM patients WHERE puskesmas_id = '${ids.mekarsari}' AND match_status = 'matched'
            AND merged_data IS NOT NULL AND filter_date = (SELECT max(filter_date) FROM patients WHERE puskesmas_id = '${ids.mekarsari}')`) === "0")
    die("Mekarsari tidak punya pasien Cocok tergabung di tanggal terbarunya (e4-21)");
  // e4-21: di tanggal terbaru Mekarsari, setiap pasien Cocok / Hanya SIMPUS sudah terkirim / terdaftar.
  const mk = psql(`SELECT count(*) FILTER (WHERE asik_synced_at IS NULL) || '/' || count(*) FROM patients
                   WHERE puskesmas_id = '${ids.mekarsari}' AND match_status IN ('matched', 'epus_only')
                   AND filter_date = (SELECT max(filter_date) FROM patients WHERE puskesmas_id = '${ids.mekarsari}')`).split("/");
  if (mk[0] !== "0" || mk[1] === "0") die(`Mekarsari: tanggal terbaru tidak semuanya Terkirim/Terdaftar (${mk.join("/")})`);
  // e4-21b..d: pasien Hanya SIMPUS "sudah menerima layanan" (badge Tidak didaftarkan otomatis) di halaman 1.
  if (psql(`SELECT count(*) FROM (SELECT id, match_status, asik_synced_at, row_number() OVER (ORDER BY created_at DESC) rn
              FROM patients WHERE puskesmas_id = '${ids.mekarsari}') p
            WHERE p.rn <= 20 AND p.match_status = 'epus_only' AND p.asik_synced_at IS NULL
              AND EXISTS (SELECT 1 FROM sync_jobs s WHERE s.patient_id = p.id AND s.error_message LIKE 'already_served:%')`) === "0")
    die("Mekarsari: tidak ada pasien 'sudah menerima layanan' di halaman 1 (e4-21b)");
  if (psql(`SELECT count(*) FROM patients WHERE puskesmas_id = '${ids.mekarsari}' AND implausible_fields IS NOT NULL`) === "0")
    die("Mekarsari tidak punya pasien di luar batas wajar (e4-22)");
  // e4-27: Sindangsari hanya Hanya ASIK, tanpa kunjungan SIMPUS.
  if (psql(`SELECT count(*) FILTER (WHERE match_status <> 'asik_only') || '/' || count(*) FROM patients WHERE puskesmas_id = '${ids.sindangsari}'`).split("/")[0] !== "0"
      || psql(`SELECT count(*) FROM simpus_visits WHERE puskesmas_id = '${ids.sindangsari}'`) !== "0")
    die("Sindangsari tidak lagi 'semua Hanya ASIK, tanpa kunjungan SIMPUS' (e4-27)");
  // e4-30/31: Cibening — sesudah Cocok terakhir hanya Hanya SIMPUS (≥ 3 tanggal), semuanya di halaman 1.
  const cib = psql(`WITH last AS (SELECT max(filter_date) d, max(created_at) c FROM patients
                      WHERE puskesmas_id = '${ids.cibening}' AND match_status = 'matched')
                    SELECT count(DISTINCT p.filter_date) || '/' || count(*) FILTER (WHERE p.match_status <> 'epus_only' OR p.merged_data IS NOT NULL OR p.asik_synced_at IS NOT NULL)
                           || '/' || (SELECT count(*) FROM patients q, last WHERE q.puskesmas_id = '${ids.cibening}' AND q.created_at > last.c)
                    FROM patients p, last WHERE p.puskesmas_id = '${ids.cibening}' AND p.filter_date > last.d`).split("/");
  if (Number(cib[0]) < 3 || cib[1] !== "0") die(`Cibening: pola 'Hanya SIMPUS sesudah Cocok terakhir' tidak ada (${cib.join("/")})`);
  if (Number(cib[2]) > 18) die(`Cibening: Cocok terakhir tidak di halaman 1 (${cib[2]} baris di atasnya)`);
  // e4-39: sync terakhir Cibening ≥ 3 hari lalu.
  if (psql(`SELECT coalesce(max(created_at) < now() - interval '3 days', true) FROM sync_jobs WHERE puskesmas_id = '${ids.cibening}'`) !== "t")
    die("Cibening punya sync dalam 3 hari terakhir (e4-39)");
  // e4-37: ada sync gagal karena Dukcapil.
  if (psql("SELECT count(*) FROM sync_jobs WHERE status = 'failed' AND error_message LIKE 'dukcapil_invalid:%'") === "0")
    die("tidak ada sync gagal karena Dukcapil (e4-37)");
  // e4-34b: ada catatan "form ditahan" di 20 sync terbaru (halaman 1 Progress Sync).
  if (psql(`SELECT count(*) FROM (SELECT notes FROM sync_jobs ORDER BY created_at DESC LIMIT 20) s
            WHERE s.notes LIKE '%[HELD:out_of_range]%'`) === "0")
    die("tidak ada sync dengan form ditahan di halaman 1 Progress Sync (e4-34b)");
  return ids;
}

/**
 * Hitung cache Analisis Konflik dari ckg_video sekarang (semua + Mekarsari), lewat fungsi aplikasi sendiri.
 * Kunci cache tidak memuat nama DB: tanpa ini, cache lama dari DB dev bisa tampil, atau halaman menunggu worker.
 */
function warmConflicts(ids) {
  const code = [
    "import sys, uuid",
    "from app.database import SessionLocal",
    "from app.core.rate_limit import redis_client",
    "from app.api.routes.merge_conflicts import warm_conflict_summary, CACHE_TTL_SECONDS",
    "db = SessionLocal()",
    "for a in sys.argv[1:]:",
    "    p = warm_conflict_summary(db, redis_client(), None if a == 'all' else uuid.UUID(a), CACHE_TTL_SECONDS)",
    "    print(a, p['total_patients'], len(p['conflicts']))",
    "db.rollback(); db.close()",
  ].join("\n");
  const out = sh(path.join(REPO, "backend/.venv/bin/python"), ["-c", code, "all", ids.mekarsari],
    { cwd: path.join(REPO, "backend"), env: { ...process.env, DATABASE_URL: DB_URL } });
  console.log(`cache Analisis Konflik dihangatkan (id, pasien, baris):\n${out}`);
  for (const line of out.split("\n")) if (Number(line.split(" ")[2]) === 0) die(`Analisis Konflik kosong untuk ${line.split(" ")[0]}`);
}

function checkTasks(logFile, fromByte) {
  if (logFile) {
    const buf = fs.readFileSync(logFile).subarray(fromByte).toString("utf8");
    const names = [...buf.matchAll(/Task ([\w.]+)\[[^\]]+\] received/g)].map((m) => m[1]);
    console.log(`tugas worker selama rekaman: ${names.join(", ") || "(tidak ada)"}`);
    // Pemantau tidak punya tombol aksi; satu-satunya tugas yang wajar adalah hitung ulang cache konflik.
    const bad = names.filter((n) => n !== "report.warm_one");
    if (bad.length) die(`tugas tak terduga di worker: ${bad.join(", ")}`);
  }
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong setelah rekaman");
}

// ───────────────────────── skrip halaman ─────────────────────────
/**
 * Samarkan 8 digit terakhir setiap NIK (16 digit) yang tampil (rancangan §3.4). Tidak menyentuh node React:
 * kotak blur digambar di lapisan tersendiri di <body>, dihitung ulang tiap frame dari posisi teksnya.
 */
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

/** Hanya host lokal. Permintaan lain dicatat, dibatalkan, dan membuat skrip gagal di akhir. */
async function guardHosts(page) {
  await page.context().route("**/me/puskesmas/asik-credential/check**", (route) => {
    blockedExternal.push(`cek kredensial ASIK: ${new URL(route.request().url()).pathname}`);
    console.warn("[blokir] Cek kredensial ASIK");
    return route.abort();
  });
  await page.context().route("**/*", (route) => {
    const u = new URL(route.request().url());
    if (ALLOWED_HOSTS.has(u.hostname)) return route.fallback();
    blockedExternal.push(u.origin + u.pathname);
    console.warn(`[blokir] ${u.origin}${u.pathname}`);
    return route.abort();
  });
}

// ───────────────────────── bantuan per blok narasi ─────────────────────────
/** Mulai blok narasi `id`; kembalikan fungsi penutup yang menahan layar sampai narasinya selesai. */
const block = (r, id) => {
  if (durasi[id] === undefined) throw new Error(`narasi ${id} belum dibuat: npm run narasi -- ep4`);
  r.mark(id);
  const t = Date.now();
  return async (extraMs = 700) => {
    const left = durasi[id] * 1000 + extraMs - (Date.now() - t);
    if (left > 0) await r.pause(left);
    r.mark(`${id}-akhir`);
  };
};
const ok = (page, text) => page.getByText(text, { exact: true }).first().waitFor({ timeout: 20000 });
/** Tunggu daftar selesai dimuat ulang setelah filter berubah (TanStack Query, keepPreviousData). */
const settle = async (page) => { await page.waitForLoadState("networkidle"); await page.waitForTimeout(400); };

/** Ganti puskesmas di AsyncCombobox (components/ui/async-combobox.tsx): klik, ketik untuk mencari, pilih. */
async function pickPuskesmas(r, current, target, label) {
  const { page } = r;
  await r.click(page.locator('button[aria-haspopup="listbox"]').filter({ hasText: current }).first(), `kotak Puskesmas ${label}`);
  await r.type(page.getByPlaceholder("Cari…"), target.replace("Puskesmas ", ""), `cari ${label}`, 70);
  const opt = page.getByRole("option", { name: target, exact: true });
  await opt.waitFor();
  await r.click(opt, target);
  await settle(page);
}

// ───────────────────────── rekaman ─────────────────────────
const ids = preflight();
warmConflicts(ids);
const LOG = workerLog();
const logStart = LOG ? fs.statSync(LOG).size : 0;

try {
await recordClip("ep4-pemantau", { start: `${CKG_URL}/login`, init: nikMask, setup: guardHosts }, async (r) => {
  const { page } = r;
  const nav = (name) => page.getByRole("link", { name, exact: true });
  const rows = () => page.getByRole("row");
  await ok(page, "Masuk untuk memantau pengisian CKG ke ASIK.");
  r.mark("penuh-login");

  // 4.1 login sebagai Pemantau
  let end = block(r, "e4-04");
  await r.focus(page.getByText("CKG Bot", { exact: true }).first(), "judul login", 1200);
  await r.focus(page.getByText("Petugas puskesmas masuk dari SIMPUS lewat menu CKG Bot."), "catatan petugas", 1800);
  await end(300);
  end = block(r, "e4-05");
  await r.click(page.getByRole("radio", { name: "Pemantau" }), "Pemantau");
  if ((await page.getByRole("radio", { name: "Pemantau" }).getAttribute("aria-checked")) !== "true") throw new Error("radio Pemantau tidak aktif");
  await r.focus(page.getByText("Melihat data semua puskesmas (hanya baca)."), "keterangan Pemantau", 1500);
  await end(300);
  end = block(r, "e4-06");
  await r.type(page.locator("#email"), akun.email, "email", 45);
  await r.typeSecret(page.locator("#password"), akun.password, "kata sandi", 55);
  await r.click(page.getByRole("button", { name: "Masuk" }), "Masuk");
  r.mark("masuk-klik");
  await page.waitForURL(/\/patients$/, { timeout: 20000 });
  await ok(page, "Pasien CKG");
  await settle(page);
  r.mark("penuh-pasien");
  await end(300);

  end = block(r, "e4-07");
  await r.focus(page.getByRole("heading", { name: "Pasien CKG" }), "judul Pasien CKG", 1200);
  await r.focus(page.locator("aside").getByText("Pemantau", { exact: true }), "label Pemantau", 1300);
  await r.focus(page.locator("aside").getByText(akun.full_name, { exact: true }), "nama Pemantau", 1300);
  await end(300);
  end = block(r, "e4-08");
  await r.focus(nav("Pasien CKG"), "menu Pasien CKG", 900);
  await r.click(page.getByRole("button", { name: "Jobs" }), "Jobs");
  await r.focus(nav("Progress Sync"), "menu Progress Sync", 900);
  await r.focus(nav("Analisis Konflik"), "menu Analisis Konflik", 900);
  if (await page.locator("aside a").count() !== 3) throw new Error("sidebar Pemantau tidak berisi tepat 3 tautan");
  await end(300);

  // 4.2 Pasien CKG lintas puskesmas
  end = block(r, "e4-09");
  await r.focus(page.locator('input[type="date"]'), "filter tanggal", 1500);
  await r.click(page.getByTitle("Hapus filter tanggal"), "Hapus filter tanggal");
  await settle(page);
  await end(300);
  end = block(r, "e4-10");
  await r.focus(rows().nth(1), "baris teratas", 1200);
  await r.focus(page.getByRole("columnheader", { name: "Puskesmas" }), "kolom Puskesmas pasien", 1300);
  await r.focus(page.getByText(/ data$/).first(), "jumlah data", 1200);
  await end(300);
  end = block(r, "e4-11");
  const banner = page.getByText(/pasien punya nilai SIMPUS di luar batas wajar/);
  await r.focus(banner, "banner batas wajar", 2500);
  await end(300);

  end = block(r, "e4-12");
  await r.click(page.locator('button[aria-haspopup="listbox"]').filter({ hasText: "Semua puskesmas" }), "kotak Puskesmas");
  await r.type(page.getByPlaceholder("Cari…"), "Sukamaju", "cari Sukamaju", 70);
  await end(200);
  end = block(r, "e4-13");
  const optS = page.getByRole("option", { name: PK.sukamaju, exact: true });
  await optS.waitFor();
  await r.click(optS, PK.sukamaju);
  await settle(page);
  await end(300);
  end = block(r, "e4-14");
  const darmawan = rows().filter({ hasText: /darmawan/i }).first();
  await darmawan.waitFor();
  await r.focus(page.getByRole("table"), "daftar Sukamaju", 1800);
  await end(300);

  end = block(r, "e4-15");
  await r.focus(darmawan, "baris Darmawan", 1000);
  await r.click(darmawan.getByRole("link", { name: "Buka" }), "Buka Darmawan");
  await page.waitForURL(/\/patients\/[0-9a-f-]+$/);
  await ok(page, PK.sukamaju);
  await page.getByRole("button", { name: "Tergabung", exact: true }).waitFor({ timeout: 20000 });
  await settle(page);
  r.mark("penuh-detail");
  await end(300);
  end = block(r, "e4-16");
  await r.focus(page.getByText(PK.sukamaju, { exact: true }).locator(".."), "puskesmas dan tanggal", 2200);
  await end(300);
  end = block(r, "e4-17");
  for (const t of ["Sync data ASIK", "Daftarkan ke ASIK"]) if (await page.getByRole("button", { name: t }).count()) throw new Error(`tombol aksi "${t}" tampil untuk Pemantau`);
  await r.focus(page.getByRole("link", { name: "Kembali" }).locator(".."), "bilah atas tanpa aksi", 2500);
  await end(300);
  end = block(r, "e4-18");
  await r.focus(page.getByRole("button", { name: "Tergabung", exact: true }), "tab Tergabung", 1200);
  await page.mouse.wheel(0, 420);
  await r.pause(1400);
  await end(300);
  end = block(r, "e4-19");
  await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
  await page.waitForURL(/\/patients$/);
  await settle(page);
  r.mark("penuh-kembali");
  await r.focus(page.locator('button[aria-haspopup="listbox"]').filter({ hasText: PK.sukamaju }), "filter tetap Sukamaju", 1500);
  await end(300);

  // Mekarsari: normal, tapi ada nilai di luar batas wajar
  end = block(r, "e4-20");
  await pickPuskesmas(r, PK.sukamaju, PK.mekarsari, "Mekarsari");
  await end(300);
  end = block(r, "e4-21");
  await r.focus(rows().filter({ hasText: "Terkirim ke ASIK" }).first().getByText("Terkirim ke ASIK"), "Terkirim ke ASIK", 1600);
  await r.focus(rows().filter({ hasText: "Terdaftar di ASIK" }).first().getByText("Terdaftar di ASIK"), "Terdaftar di ASIK", 1600);
  await end(300);
  // Pasien Hanya SIMPUS yang tidak didaftarkan karena sudah menerima layanan di ASIK (alasan di title lencana).
  end = block(r, "e4-21b");
  const served = rows().filter({ has: page.locator('[title="Pasien sudah tercatat menerima layanan di ASIK."]') }).first();
  await r.focus(served.getByText("Tidak didaftarkan otomatis"), "Tidak didaftarkan otomatis", 1800);
  await r.click(served.getByRole("link", { name: "Buka" }), "Buka pasien belum terdaftar");
  await page.waitForURL(/\/patients\/[0-9a-f-]+$/);
  await ok(page, PK.mekarsari);
  await settle(page);
  r.mark("penuh-detail-belum");
  await end(300);
  end = block(r, "e4-21c");
  await r.focus(page.getByText("Pasien sudah tercatat menerima layanan di ASIK.", { exact: true }).locator(".."), "alasan belum terdaftar", 3000);
  await end(300);
  end = block(r, "e4-21d");
  await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali dari belum terdaftar");
  await page.waitForURL(/\/patients$/);
  await settle(page);
  r.mark("penuh-kembali-2");
  await end(300);
  end = block(r, "e4-22");
  await r.focus(banner, "banner Mekarsari", 1800);
  await r.click(page.getByRole("button", { name: "Lihat pasien" }), "Lihat pasien");
  await ok(page, "Menampilkan pasien dengan nilai SIMPUS di luar batas wajar (semua tanggal).");
  await settle(page);
  await end(300);
  end = block(r, "e4-23");
  await r.focus(rows().filter({ hasText: "Di luar batas wajar" }).first().getByText("Di luar batas wajar"), "lencana Di luar batas wajar", 2200);
  await end(300);
  end = block(r, "e4-24");
  await r.focus(page.getByRole("table"), "daftar batas wajar", 2500);
  await end(300);
  end = block(r, "e4-25");
  await r.click(page.getByRole("button", { name: "Tampilkan semua pasien" }), "Tampilkan semua pasien");
  await settle(page);
  await end(300);

  // Sindangsari: hanya ASIK
  end = block(r, "e4-26");
  await pickPuskesmas(r, PK.mekarsari, PK.sindangsari, "Sindangsari");
  await end(300);
  end = block(r, "e4-27");
  if (await rows().filter({ hasText: /Cocok|Hanya SIMPUS/ }).count()) throw new Error("Sindangsari menampilkan status selain Hanya ASIK");
  await r.focus(page.getByRole("table"), "semua Hanya ASIK", 2500);
  await end(300);
  end = block(r, "e4-28");
  await r.pause(1200);
  await end(300);

  // Cibening: berhenti
  end = block(r, "e4-29");
  await pickPuskesmas(r, PK.sindangsari, PK.cibening, "Cibening");
  await end(300);
  end = block(r, "e4-30");
  await r.focus(rows().nth(1), "baris teratas Cibening", 1200);
  await r.focus(rows().nth(3).getByText("Tidak didaftarkan otomatis"), "Tidak didaftarkan otomatis Cibening", 1500);
  await end(300);
  end = block(r, "e4-31");
  const lastCocok = rows().filter({ hasText: "Cocok" }).first();
  await lastCocok.scrollIntoViewIfNeeded();
  r.mark("penuh-cocok-terakhir");
  await r.focus(lastCocok, "Cocok terakhir", 2500);
  await end(300);
  end = block(r, "e4-32");
  await r.pause(1500);
  await end(300);

  // 4.3 Progress Sync
  end = block(r, "e4-33");
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
  await r.pause(600);
  await r.click(nav("Progress Sync"), "buka Progress Sync");
  await ok(page, "Progress Sync ASIK");
  await settle(page);
  r.mark("penuh-sync");
  await end(300);
  end = block(r, "e4-34");
  await r.focus(page.getByRole("columnheader", { name: "Puskesmas" }), "kolom Puskesmas", 1800);
  await end(300);
  end = block(r, "e4-34b");
  await r.focus(page.getByRole("cell").filter({ hasText: /form ditahan/ }).first(), "form ditahan", 2800);
  await end(300);
  end = block(r, "e4-35");
  await r.select(page.getByRole("combobox").last(), "Gagal", "Status");
  await settle(page);
  await end(300);
  end = block(r, "e4-36");
  await r.focus(page.getByRole("columnheader", { name: "Keterangan" }), "kolom Keterangan", 1800);
  await end(300);
  end = block(r, "e4-37");
  await r.focus(page.getByRole("cell").filter({ hasText: /Dukcapil/ }).first(), "keterangan Dukcapil", 2800);
  await end(300);
  end = block(r, "e4-38");
  await r.select(page.getByRole("combobox").last(), "Semua status", "Semua status");
  await settle(page);
  await pickPuskesmas(r, "Semua puskesmas", PK.cibening, "Cibening (sync)");
  await end(300);
  end = block(r, "e4-39");
  await r.focus(rows().nth(1).getByRole("cell").nth(6), "sync terakhir Cibening", 2800);
  await end(300);
  end = block(r, "e4-40");
  if (await page.getByRole("link", { name: "Open" }).count()) throw new Error("tautan detail job tampil untuk Pemantau");
  await r.focus(rows().nth(1), "baris tanpa tautan detail", 2000);
  await end(300);

  // Analisis Konflik
  end = block(r, "e4-41");
  await r.click(nav("Analisis Konflik"), "buka Analisis Konflik");
  await page.getByRole("columnheader", { name: "Pasien terdampak" }).waitFor({ timeout: 90000 });
  await settle(page);
  r.mark("penuh-konflik");
  await end(300);
  end = block(r, "e4-42");
  await r.focus(page.getByText(/^Pertanyaan yang jawabannya berbeda antara SIMPUS dan ASIK/), "keterangan Analisis Konflik", 2500);
  await end(300);
  end = block(r, "e4-43");
  await r.focus(rows().nth(1), "konflik teratas", 2200);
  await end(300);
  end = block(r, "e4-44");
  await r.click(rows().nth(1), "buka baris konflik");
  const panel = page.locator("div.grid.grid-cols-2").first();
  await panel.waitFor();
  await r.focus(panel, "ASIK vs SIMPUS", 2500);
  await end(300);
  end = block(r, "e4-45");
  await r.pause(1500);
  await end(300);
  end = block(r, "e4-46");
  await pickPuskesmas(r, "Semua puskesmas", PK.mekarsari, "Mekarsari (konflik)");
  await page.getByRole("columnheader", { name: "Pasien terdampak" }).waitFor({ timeout: 90000 });
  await r.focus(page.getByRole("table"), "konflik Mekarsari", 1800);
  await end(300);

  // 4.4 halaman admin lewat alamat
  end = block(r, "e4-47");
  await r.pause(800);
  await end(-300);
  end = block(r, "e4-48");
  r.mark("ke-dashboard");
  await page.goto(`${CKG_URL}/dashboard`);
  await page.waitForURL(/\/patients$/, { timeout: 20000 });
  await ok(page, "Pasien CKG");
  r.mark("dikembalikan");
  await settle(page);
  await r.focus(page.getByRole("heading", { name: "Pasien CKG" }), "kembali ke Pasien CKG", 1800);
  await end(300);

  // keluar (e4-49..52 adalah adegan motion di antaranya)
  end = block(r, "e4-53");
  const keluar = page.getByRole("button", { name: "Keluar" }).locator("visible=true").first();
  await r.focus(page.locator("aside").getByText(akun.full_name, { exact: true }), "nama Pemantau (keluar)", 1000);
  await r.focus(keluar, "tombol Keluar", 900);
  await end(-600);
  end = block(r, "e4-54");
  await r.click(keluar, "Keluar");
  r.mark("keluar");
  await page.waitForURL(/\/login$/, { timeout: 20000 });
  await page.getByRole("radio", { name: "Pemantau" }).waitFor();
  r.mark("penuh-login-akhir");
  await end(1200);
});
} finally {
  await closeBrowser();
  checkTasks(LOG, logStart);
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video setelah rekaman");
  if (blockedExternal.length) die(`permintaan ke luar diblokir: ${blockedExternal.join(", ")}`);
  console.log("permintaan ke luar yang diblokir: 0");
}
console.log("selesai: ep4-pemantau");
