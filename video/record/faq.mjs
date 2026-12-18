// Pelengkap — FAQ (rancangan §2). Satu klip, faq-petugas: CKG Bot sebagai petugas Puskesmas Cibening
// (login ASIK dijeda, jadwal terjadwal terakhir gagal), hanya MEMBACA halaman.
// Pakai: node record/faq.mjs   (BELUM PERNAH DIJALANKAN — tunggu "go" koordinator, sesudah Ep. 5 dan Ep. 6)
//
// Blok narasi (narasi/faq.json) yang direkam, mark "<id>" .. "<id>-akhir":
//   fq-16  Kredensial ASIK: banner merah "Login ASIK dijeda" (tombol Cek kredensial tidak tampil selama dijeda).
//   fq-23  Jadwal Otomatis: kartu Jadwal → "Proses terakhir: Gagal di langkah …" + kotak merah alasannya.
//   fq-57  Progress Sync: kotak merah "Proses otomatis terakhir gagal: …".
//   fq-30  Pasien CKG, Hanya SIMPUS yang sudah didaftarkan: label biru "Terdaftar di ASIK".
//   fq-31  Pasien CKG, Hanya SIMPUS yang belum: label kuning "Tidak didaftarkan otomatis".
//   fq-32  Detail pasien itu: kotak alasan di atas.
//   fq-33  Tautan "Buka Jadwal Otomatis" di kotak alasan (ditunjuk, tidak diklik).
// Tiap blok ditahan minimal sepanjang narasinya (public/narasi/faq/durasi.json).
//
// Masuk lewat SSO SIMPUS sungguhan (seperti Rina di Ep. 1-3): klip "faq-masuk" (tidak dipakai di video) login SIMPUS
// sebagai petugas fiktif Cibening (akun "asep" di .akun-simpus.json) lalu klik menu CKG Bot; tab baru (/sso)
// direkam sebagai faq-petugas. Syarat: record/seed_cibening_simpus.py sudah dijalankan (puskesmas + user SIMPUS
// dengan id biasa, satu baris allowlist, ckg_video ditautkan ulang ke id itu); sesudah rekaman: --hapus.
// Tombol Keluar TIDAK diklik (menulis denylist Redis).
//
// Keamanan (rancangan §5.1): halaman petugas hanya dibaca; tidak ada Simpan / switch / Cek kredensial yang
// diklik. Permintaan "Cek kredensial" (login ASIK sungguhan) dibatalkan di browser dan membuat skrip gagal;
// semua host selain sidak.test / localhost diblokir. NIK disamarkan 8 digit terakhirnya (rancangan §3.4).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CKG_URL, SIMPUS_URL, blockedExternal, closeBrowser, recordClip } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const durasi = JSON.parse(fs.readFileSync(path.join(HERE, "../public/narasi/faq/durasi.json"), "utf8"));
const CIBENING = "Puskesmas Cibening";
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-simpus.json"), "utf8")).asep;
if (!akun?.username || !akun?.password) throw new Error('akun SIMPUS "asep" belum ada di .akun-simpus.json (seeder Cibening)');
const ALLOWED_HOSTS = new Set(["sidak.test", "localhost", "127.0.0.1"]);

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args, opts = {}) => execFileSync(cmd, args, { encoding: "utf8", ...opts }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };

function workerLog() {
  try {
    const pid = sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"]);
    return fs.readlinkSync(`/proc/${pid}/fd/1`);
  } catch {
    console.log("(info) Celery worker tidak berjalan: log tugas tidak diperiksa");
    return null;
  }
}

/** Setiap klaim di narasi yang direkam dicek di sini. Mengembalikan id puskesmas, id petugas, dan dua tanggal. */
function preflight() {
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
  const pk = psql(`SELECT id FROM puskesmas WHERE name = '${CIBENING}' AND deleted_at IS NULL`);
  if (!pk) die("Cibening tidak ada di ckg_video");
  // fq-16: dijeda, dengan kredensial.
  if (psql(`SELECT count(*) FROM puskesmas WHERE id = '${pk}' AND asik_login_paused_at IS NOT NULL AND asik_cred IS NOT NULL`) !== "1")
    die("Cibening tidak sedang dijeda / tanpa kredensial (fq-16)");
  // SSO harus menemukan baris yang ada (tanpa puskesmas / user kedua): ckg_video ditautkan ulang ke id SIMPUS
  // yang dibuat seed_cibening_simpus.py (Opsi B), dicatat di .dibuat-simpus-cibening.json.
  const man = path.join(HERE, ".dibuat-simpus-cibening.json");
  const link = fs.existsSync(man) ? JSON.parse(fs.readFileSync(man, "utf8")).ckg_video?.ditautkan : null;
  if (!link) die("jalankan dulu seed_cibening_simpus.py (sesudah go)");
  if (psql(`SELECT simpus_puskesmas_id FROM puskesmas WHERE id = '${pk}'`) !== String(link.simpus_puskesmas_id))
    die(`Cibening tidak tertaut ke SIMPUS ${link.simpus_puskesmas_id}`);
  const user = psql(`SELECT id FROM users WHERE puskesmas_id = '${pk}' AND simpus_user_id = ${Number(link.simpus_user_id)} AND deleted_at IS NULL`);
  if (!user) die(`petugas Cibening (simpus_user_id ${link.simpus_user_id}) tidak ada di ckg_video`);
  // fq-23 / fq-57: backfill terjadwal terakhir (milik cron_config Cibening) gagal.
  const last = psql(`SELECT b.status FROM cron_backfills b JOIN cron_configs c ON c.id = b.cron_config_id
                     WHERE c.puskesmas_id = '${pk}' AND b.deleted_at IS NULL ORDER BY b.created_at DESC LIMIT 1`);
  if (last !== "failed") die(`proses terjadwal terakhir Cibening bukan gagal (${last || "tidak ada"}) (fq-23)`);
  // fq-30: tanggal dengan Hanya SIMPUS yang sudah terdaftar (label biru); fq-31: tanggal dengan Hanya SIMPUS belum terdaftar.
  const biru = psql(`SELECT max(filter_date) FROM patients WHERE puskesmas_id = '${pk}' AND match_status = 'epus_only'
                     AND asik_synced_at IS NOT NULL AND deleted_at IS NULL`);
  const kuning = psql(`SELECT max(filter_date) FROM patients WHERE puskesmas_id = '${pk}' AND match_status = 'epus_only'
                       AND asik_synced_at IS NULL AND deleted_at IS NULL`);
  if (!biru || !kuning) die(`Cibening: tidak ada Hanya SIMPUS terdaftar (${biru}) / belum terdaftar (${kuning})`);
  return { pk, user, biru, kuning };
}


function checkTasks(logFile, fromByte) {
  if (logFile) {
    const buf = fs.readFileSync(logFile).subarray(fromByte).toString("utf8");
    const names = [...buf.matchAll(/Task ([\w.]+)\[[^\]]+\] received/g)].map((m) => m[1]);
    console.log(`tugas worker selama rekaman: ${names.join(", ") || "(tidak ada)"}`);
    if (names.length) die(`tugas tak terduga di worker: ${names.join(", ")}`);
  }
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong setelah rekaman");
}

// ───────────────────────── skrip halaman ─────────────────────────
/** Samarkan 8 digit terakhir setiap NIK (16 digit) yang tampil, di lapisan blur di luar root React (sama dengan ep4). */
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

/** Hook kanvas captcha SIMPUS (sama dengan ep3). */
const captchaHook = () => {
  const f = CanvasRenderingContext2D.prototype.fillText;
  window.__cap = [];
  CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { window.__cap.push(String(t)); return f.call(this, t, ...a); };
};
// Satu skrip init untuk konteks (juga tab /sso yang dibuka menu CKG Bot): captcha + samaran NIK.
const pageInit = `(${captchaHook})();(${nikMask})();`;

/** Pengaman: Cek kredensial dibatalkan dan dicatat (skrip gagal), host luar diblokir. */
const setup = async (page) => {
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
};

const block = (r, id) => {
  if (durasi[id] === undefined) throw new Error(`narasi ${id} belum dibuat: npm run narasi -- faq ${id}`);
  r.mark(id);
  const t = Date.now();
  return async (extraMs = 700) => {
    const left = durasi[id] * 1000 + extraMs - (Date.now() - t);
    if (left > 0) await r.pause(left);
    r.mark(`${id}-akhir`);
  };
};
const ok = (page, text) => page.getByText(text, { exact: true }).first().waitFor({ timeout: 20000 });
const settle = async (page) => { await page.waitForLoadState("networkidle"); await page.waitForTimeout(400); };

/** Halaman diam tidak menghasilkan frame screencast: ulangi frame terakhir sampai event terakhir (+0,3 dtk), seperti ep3. */
function padToLastEvent(name) {
  const json = path.join(HERE, `../public/rekaman/${name}.json`), mp4 = json.replace(/\.json$/, ".mp4");
  const c = JSON.parse(fs.readFileSync(json, "utf8"));
  const end = Math.max(...c.events.map((e) => e.t)) + 300;
  if (end <= c.durationMs) return;
  const tmp = mp4.replace(/\.mp4$/, ".pad.mp4");
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-i", mp4, "-vf", `tpad=stop_mode=clone:stop_duration=${((end - c.durationMs) / 1000 + 0.2).toFixed(2)}`,
    "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuvj420p", "-an", tmp]);
  fs.renameSync(tmp, mp4);
  c.durationMs = end;
  fs.writeFileSync(json, JSON.stringify(c, null, 2));
  console.log(`[${name}] diperpanjang sampai ${(end / 1000).toFixed(1)} dtk (frame terakhir diulang)`);
}

// ───────────────────────── rekaman ─────────────────────────
const S = preflight();
const LOG = workerLog();
const logStart = LOG ? fs.statSync(LOG).size : 0;

try {
// SSO: login SIMPUS + menu CKG Bot (klip pembuka tidak dipakai di video).
let popup;
const masuk = await recordClip("faq-masuk", { start: `${SIMPUS_URL}/`, init: pageInit, setup, keepOpen: true, deferEncode: true }, async (r) => {
  const { page } = r;
  await page.locator('input[name="username"]').fill(akun.username);
  await page.locator('input[name="password"]').fill(akun.password);
  await page.locator('input[name="captcha"]').fill((await page.evaluate(() => window.__cap)).slice(-6).join(""));
  await page.getByRole("button", { name: "Login" }).click();
  await page.locator('input[name="captcha"]').waitFor({ state: "detached", timeout: 20000 });
  const menu = page.getByText("CKG Bot", { exact: true });
  await menu.waitFor({ timeout: 20000 });
  await r.pause(11000); // nbf token SIMPUS (sama dengan ep3)
  const pp = page.waitForEvent("popup");
  await r.click(menu, "CKG Bot");
  popup = await pp;
  await r.pause(300);
});
await popup.waitForURL(/\/patients/, { timeout: 30000 });
masuk.finalize();

await recordClip("faq-petugas", { page: popup, start: `${CKG_URL}/kredensial-asik` }, async (r) => {
  const { page } = r;
  const nav = (name) => page.getByRole("link", { name, exact: true });
  const rowOf = (re) => page.getByRole("row").filter({ hasText: re });
  const combo = (i) => page.getByRole("combobox").nth(i); // 0 = Status (petugas: tanpa Puskesmas)

  // fq-16 Kredensial ASIK, dijeda
  await ok(page, "Kredensial ASIK");
  await settle(page);
  if (await page.getByRole("button", { name: "Cek kredensial" }).count()) throw new Error("tombol Cek kredensial tampil saat dijeda");
  let end = block(r, "fq-16");
  r.mark("penuh-kred");
  await r.focus(page.getByText("Login ASIK dijeda", { exact: true }).locator("../.."), "banner Login ASIK dijeda", 3000);
  await end();

  // fq-23 Jadwal Otomatis: Proses terakhir gagal (jadwal di DB video mati, §5.1: kamera tidak ke lencana Nonaktif)
  await r.click(nav("Jadwal Otomatis"), "Jadwal Otomatis");
  await ok(page, "Proses terakhir");
  await settle(page);
  end = block(r, "fq-23");
  r.mark("penuh-jadwal");
  await r.focus(page.getByText("Proses terakhir", { exact: true }).locator(".."), "Proses terakhir", 2200);
  await r.focus(page.locator('[role="alert"]').filter({ hasText: /Perbarui Kredensial ASIK|Dicoba lagi|Hubungi admin/ }).last(), "alasan gagal", 2400);
  await end();

  // fq-57 Progress Sync: kotak merah yang sama
  await r.click(page.getByRole("button", { name: "Jobs" }), "Jobs");
  await r.click(nav("Progress Sync"), "Progress Sync");
  await ok(page, "Progress Sync ASIK");
  await settle(page);
  end = block(r, "fq-57");
  r.mark("penuh-sync");
  await r.focus(page.getByText(/^Proses otomatis terakhir gagal:/), "kotak merah Progress Sync", 3000);
  await end();

  // fq-30..33 Pasien CKG, status Hanya SIMPUS
  await r.click(nav("Pasien CKG"), "Pasien CKG");
  await ok(page, "Pasien CKG");
  await settle(page);
  const tgl = page.locator('input[type="date"]');
  await r.select(combo(0), "Hanya SIMPUS", "filter Status");
  await r.click(tgl, "filter Tanggal");
  await tgl.fill(S.biru);
  await settle(page);
  end = block(r, "fq-30");
  r.mark("penuh-biru");
  await r.focus(page.getByText("Terdaftar di ASIK", { exact: true }).first(), "label Terdaftar di ASIK", 2500);
  await end();

  await tgl.fill(S.kuning);
  await settle(page);
  end = block(r, "fq-31");
  const kuning = rowOf(/Tidak didaftarkan otomatis/).first();
  await r.focus(kuning.getByText("Tidak didaftarkan otomatis"), "label Tidak didaftarkan otomatis", 1800);
  await r.click(kuning.getByRole("link", { name: "Buka" }), "Buka pasien");
  await page.waitForURL(/\/patients\/[0-9a-f-]+$/);
  await ok(page, "Buka Jadwal Otomatis");
  await settle(page);
  await end(300);

  end = block(r, "fq-32");
  r.mark("penuh-detail");
  await r.focus(page.getByRole("link", { name: "Buka Jadwal Otomatis" }).locator("../../.."), "kotak alasan", 3000);
  await end(300);

  end = block(r, "fq-33");
  await r.focus(page.getByRole("link", { name: "Buka Jadwal Otomatis" }), "tautan Buka Jadwal Otomatis", 2200);
  await end(1000);
});
} finally {
  await closeBrowser();
  checkTasks(LOG, logStart);
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video setelah rekaman");
  // Google Fonts (CSS halaman login SIMPUS) diblokir tapi bukan pelanggaran; selain itu: gagal.
  const bad = blockedExternal.filter((u) => !/^https:\/\/fonts\.(googleapis|gstatic)\.com\//.test(u));
  if (bad.length) die(`permintaan diblokir: ${bad.join(", ")}`);
  console.log("permintaan diblokir: 0");
}
padToLastEvent("faq-petugas");
console.log("selesai: faq-petugas");
