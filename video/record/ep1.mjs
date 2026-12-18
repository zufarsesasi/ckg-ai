// Ep. 1 — Masuk dari SIMPUS dan Menyiapkan Puskesmas (rancangan §2, case 1.1–1.7).
// Pakai: npm run record:ep1   (ckg_video harus dalam keadaan SEBELUM Ep. 1: jalankan dulu reset_ep1.py --hapus)
//
// Dua klip:
//   ep1-simpus  : login SIMPUS sebagai Rina (role 3), klik menu CKG Bot.
//   ep1-ckgbot  : tab baru dari menu itu: SSO pertama (puskesmas dibuat otomatis), Kredensial ASIK (isi, ganti,
//                 hapus, isi lagi), Jadwal Otomatis (nyalakan, alamat default), lalu Keluar kembali ke SIMPUS.
// Mark per blok narasi: "<id>" di awal dan "<id>-akhir" di akhir; src/episodes/ep1.tsx memotong klip dengan mark ini.
// Tiap blok ditahan minimal sepanjang narasinya (public/narasi/ep1/durasi.json), jadi buat narasi dulu.
//
// Keamanan (rancangan §5.1): tidak ada permintaan ke ASIK. Kredensial ASIK yang diketik fiktif dan acak
// (tidak pernah dicetak, tidak masuk log klip). Pemilih alamat membaca cache Redis; skrip berhenti bila cache
// itu dingin. Jadwal yang dinyalakan di layar langsung dimatikan lagi di DB setelah rekaman, lalu dicek.
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { SIMPUS_URL, blockedExternal, closeBrowser, recordClip } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "../..");
const DB_URL = "postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video";
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-simpus.json"), "utf8"));
const durasi = JSON.parse(fs.readFileSync(path.join(HERE, "../public/narasi/ep1/durasi.json"), "utf8"));
const ASIK_EMAIL = "pkm.sukamaju@contoh.invalid";
const fakePassword = () => `Contoh-${crypto.randomBytes(6).toString("hex")}`;
const KELURAHAN = "Jayaraga";
const JAM = "21";

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args) => execFileSync(cmd, args, { encoding: "utf8" }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };

function workerLog() {
  const pid = sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"]);
  return fs.readlinkSync(`/proc/${pid}/fd/1`);
}

function preflight() {
  for (const lv of ["province", "city", "district", "subdistrict"]) {
    const ttl = Number(redis("ttl", `asik:teritorial:v1:${lv}`));
    // Kunci dingin = unduhan ulang langsung dari ASIK saat pemilih alamat dibuka. Jangan rekam.
    if (!(ttl > 86400)) die(`cache wilayah ASIK ${lv} TTL=${ttl} (harus > 1 hari)`);
  }
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (psql("SELECT count(*) FROM puskesmas WHERE simpus_puskesmas_id = 30") !== "0")
    die("Sukamaju sudah ada di ckg_video: jalankan reset_ep1.py --hapus dulu");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
}

const ALLOWED_TASKS = /^(asik_alamat\.autofill|simpus\.|merge\.)/;
function checkTasks(logFile, fromByte) {
  const buf = fs.readFileSync(logFile).subarray(fromByte).toString("utf8");
  const names = [...buf.matchAll(/Task ([\w.]+)\[[^\]]+\] received/g)].map((m) => m[1]);
  const bad = names.filter((n) => !ALLOWED_TASKS.test(n));
  console.log(`tugas worker selama rekaman: ${names.join(", ") || "(tidak ada)"}`);
  if (bad.length) die(`tugas tak terduga di worker: ${bad.join(", ")}`);
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong setelah rekaman");
}

function scheduleOff() {
  // Hanya DB ckg_video (nama DB tertulis di perintah psql). Celery beat mati, tapi jadwal tetap dimatikan (§5.1).
  psql("UPDATE cron_configs SET enabled = false WHERE enabled");
  const cek = execFileSync(path.join(REPO, "backend/.venv/bin/python"), [path.join(HERE, "seed_video.py"), "cek"],
    { encoding: "utf8", env: { ...process.env, DATABASE_URL: DB_URL } });
  if (!cek.includes("Jadwal aktif di seluruh DB: 0")) die("seed_video.py cek: masih ada jadwal aktif");
  console.log("Jadwal aktif di seluruh DB: 0");
}

// ───────────────────────── bantuan per blok narasi ─────────────────────────
/** Mulai blok narasi `id`; kembalikan fungsi penutup yang menahan layar sampai narasinya selesai. */
const block = (r, id) => {
  if (durasi[id] === undefined) throw new Error(`narasi ${id} belum dibuat: npm run narasi -- ep1`);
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

// ───────────────────────── rekaman ─────────────────────────
preflight();
const LOG = workerLog();
const logStart = fs.statSync(LOG).size;

// Captcha SIMPUS digambar di canvas (react-simple-captcha): rekam hurufnya agar bisa diketik seperti aslinya.
const captchaHook = () => {
  const f = CanvasRenderingContext2D.prototype.fillText;
  window.__cap = [];
  CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { window.__cap.push(String(t)); return f.call(this, t, ...a); };
};

let popup, a;
// "Cek kredensial" login ke ASIK SUNGGUHAN lewat worker: jangan pernah sampai ke backend.
const checkAttempts = [];
const guardCheck = (ctx) => ctx.route("**/me/puskesmas/asik-credential/check**", (route) => {
  checkAttempts.push(route.request().url());
  return route.abort();
});
try {
a = await recordClip("ep1-simpus", { start: `${SIMPUS_URL}/`, init: captchaHook, keepOpen: true, deferEncode: true }, async (r) => {
  const { page } = r;
  await guardCheck(page.context());
  // Token peluncuran ditahan sebentar agar tab baru sempat direkam sebelum SSO selesai.
  await page.context().route("**/ckgbot/launch", async (route) => {
    const res = await route.fetch();
    await new Promise((ok) => setTimeout(ok, 2200));
    await route.fulfill({ response: res });
  });
  await r.region(page.locator('img[src*="logo_demak"]').locator("visible=true").first(), "logo-login");
  await r.region(page.getByText(/Kabupaten Demak/), "footer-login");
  await r.pause(800);

  let end = block(r, "e1-05");
  await r.type(page.locator('input[name="username"]'), akun.username, "username");
  await r.typeSecret(page.locator('input[name="password"]'), akun.password, "password");
  const cap = (await page.evaluate(() => window.__cap)).slice(-6).join("");
  await r.type(page.locator('input[name="captcha"]'), cap, "captcha", 110);
  await end(200);

  end = block(r, "e1-06");
  await r.click(page.getByRole("button", { name: "Login" }), "Login");
  r.mark("login-klik");
  const menu = page.getByText("CKG Bot", { exact: true });
  await menu.waitFor();
  await page.waitForLoadState("networkidle");
  await r.region(page.locator('img[src*="logo_demak"]').locator("visible=true").first(), "logo-header");
  r.mark("dashboard");
  const tLogin = Date.now();
  await end(1200);

  // Token SIMPUS punya nbf beberapa detik setelah login; tunggu (dipotong dari video).
  await r.pause(Math.max(0, 11000 - (Date.now() - tLogin)));
  end = block(r, "e1-07");
  await r.focus(menu, "menu CKG Bot", 1800);
  await end(300);

  // Tidak ada jeda sesudah klik: begitu diklik, tab baru langsung menjalankan SSO.
  r.mark("e1-08");
  const pp = page.waitForEvent("popup");
  await r.click(menu, "CKG Bot");
  popup = await pp;
  r.mark("e1-08-akhir");
  await r.pause(300);
});

await recordClip("ep1-ckgbot", { page: popup }, async (r) => {
  const { page } = r;
  const nav = (name) => page.getByRole("link", { name, exact: true });
  let end = block(r, "e1-09");
  await page.waitForURL(/\/patients/, { timeout: 30000 });
  await ok(page, "Tidak ada pasien ditemukan");
  await page.waitForLoadState("networkidle");
  r.mark("penuh-masuk");
  await end();

  end = block(r, "e1-10");
  await r.pause(800);
  await end();

  end = block(r, "e1-11");
  await r.focus(page.getByText("Puskesmas Sukamaju").last(), "Puskesmas Sukamaju", 2500);
  await end();

  end = block(r, "e1-12");
  await r.focus(page.getByText("Tidak ada pasien ditemukan"), "daftar kosong", 2000);
  r.mark("penuh-12");
  await end();

  // Tur menu petugas.
  end = block(r, "e1-14");
  await r.focus(nav("Pasien CKG"), "Pasien CKG", 1200);
  await end(300);
  end = block(r, "e1-15");
  await r.click(page.getByRole("button", { name: "Jobs" }), "Jobs");
  await r.focus(nav("Progress Sync"), "Progress Sync", 1200);
  await end(300);
  end = block(r, "e1-16");
  await r.focus(nav("Analisis Konflik"), "Analisis Konflik", 1500);
  await r.focus(nav("Kredensial ASIK"), "Kredensial ASIK", 1100);
  await r.focus(nav("Jadwal Otomatis"), "Jadwal Otomatis", 1000);
  await end(300);
  end = block(r, "e1-17");
  await r.click(nav("Kredensial ASIK"), "buka Kredensial ASIK");
  await ok(page, "Perlu diperhatikan");
  r.mark("penuh-kred");
  await end(300);

  // 1.3 isi kredensial
  end = block(r, "e1-18");
  await r.pause(600);
  await r.focus(page.getByText("Belum diisi"), "Belum diisi", 1800);
  await end(300);
  end = block(r, "e1-19");
  await r.focus(page.getByText("Perlu diperhatikan", { exact: true }), "Perlu diperhatikan", 1500);
  await r.focus(page.getByText(/^Tombol “Cek kredensial”/), "catatan cek", 2500);
  await end(300);
  end = block(r, "e1-20");
  await r.focus(page.getByText(/^Login gagal berulang/), "catatan jeda", 3000);
  r.mark("penuh-catatan");
  await end(300);

  end = block(r, "e1-21");
  await r.click(page.getByRole("button", { name: "Isi kredensial" }), "Isi kredensial");
  await page.getByRole("dialog").waitFor();
  r.mark("form-isi");
  await end(300);
  end = block(r, "e1-22");
  await r.type(page.locator("#asik-email"), ASIK_EMAIL, "email ASIK", 45);
  await r.typeSecret(page.locator("#asik-password"), fakePassword(), "password ASIK", 55);
  await r.click(page.getByRole("dialog").getByRole("button", { name: "Simpan" }), "Simpan kredensial");
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await ok(page, "Tersimpan");
  r.mark("penuh-tersimpan");
  await end(300);

  end = block(r, "e1-23");
  await r.pause(400);
  await r.focus(page.getByText("Tersimpan", { exact: true }), "Tersimpan", 1500);
  await r.focus(page.getByText(/^Password tidak dapat dilihat lagi/), "catatan password", 2800);
  await end();
  end = block(r, "e1-24");
  await r.focus(page.getByText(/^Terakhir diubah/), "jejak audit", 2500);
  await end();
  // Tombol Cek kredensial hanya ditunjuk (hover), TIDAK diklik.
  end = block(r, "e1-24b");
  await r.focus(page.getByRole("button", { name: "Cek kredensial" }), "tombol Cek kredensial", 3000);
  await end();

  // 1.4 ganti, lalu hapus
  end = block(r, "e1-25");
  await toastGone(page);
  await r.click(page.getByRole("button", { name: "Ganti kredensial" }), "Ganti kredensial");
  await page.getByRole("dialog").waitFor();
  r.mark("form-ganti");
  await end(300);
  end = block(r, "e1-26");
  await r.type(page.locator("#asik-email"), ASIK_EMAIL, "email ASIK baru", 40);
  await r.typeSecret(page.locator("#asik-password"), fakePassword(), "password ASIK baru", 50);
  await r.click(page.getByRole("dialog").getByRole("button", { name: "Simpan" }), "Simpan ganti");
  await page.getByRole("dialog").waitFor({ state: "detached" });
  r.mark("penuh-ganti");
  await r.pause(600);
  await r.focus(page.getByText(/^Terakhir diubah/), "audit baru", 1300);
  await end();

  end = block(r, "e1-27");
  await toastGone(page);
  await r.click(page.getByRole("button", { name: "Hapus" }), "Hapus");
  const confirm = page.locator('[role="alertdialog"], [role="dialog"]').first();
  await confirm.waitFor();
  await r.focus(confirm.getByText(/akan berhenti sampai kredensial diisi lagi/), "konfirmasi hapus", 1200);
  await end(200);
  end = block(r, "e1-28");
  await r.click(confirm.getByRole("button", { name: "Hapus" }), "konfirmasi Hapus");
  await confirm.waitFor({ state: "detached" });
  await ok(page, "Belum diisi");
  r.mark("penuh-dihapus");
  await r.pause(500);
  await r.focus(page.getByText("Belum diisi"), "Belum diisi lagi", 1500);
  await end();

  // 1.6 prasyarat: jadwal tanpa kredensial
  end = block(r, "e1-29");
  await r.click(nav("Jadwal Otomatis"), "buka Jadwal Otomatis");
  await ok(page, "Kredensial ASIK belum diisi");
  await page.waitForLoadState("networkidle");
  r.mark("penuh-jadwal");
  await r.pause(500);
  await r.focus(page.getByText("Nonaktif", { exact: true }), "Nonaktif", 1500);
  await end(300);
  end = block(r, "e1-30");
  await r.focus(page.getByRole("alert").filter({ hasText: "Kredensial ASIK belum diisi" }), "banner kredensial", 3000);
  await end(300);
  end = block(r, "e1-31");
  await r.click(page.getByRole("link", { name: "Isi kredensial ASIK" }), "tautan Isi kredensial ASIK");
  await ok(page, "Perlu diperhatikan");
  r.mark("penuh-kred2");
  await end(300);

  end = block(r, "e1-32");
  await r.click(page.getByRole("button", { name: "Isi kredensial" }), "Isi kredensial lagi");
  await page.getByRole("dialog").waitFor();
  r.mark("form-isi2");
  await r.type(page.locator("#asik-email"), ASIK_EMAIL, "email ASIK lagi", 30);
  await r.typeSecret(page.locator("#asik-password"), fakePassword(), "password ASIK lagi", 40);
  await r.click(page.getByRole("dialog").getByRole("button", { name: "Simpan" }), "Simpan lagi");
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await ok(page, "Tersimpan");
  r.mark("penuh-kred3");
  await end(300);

  end = block(r, "e1-33");
  await r.click(nav("Jadwal Otomatis"), "kembali ke Jadwal Otomatis");
  await ok(page, "Pengisian otomatis aktif");
  await page.waitForLoadState("networkidle");
  r.mark("penuh-jadwal2");
  await r.pause(600);
  if (await page.getByText("Kredensial ASIK belum diisi").count()) throw new Error("peringatan kredensial masih tampil setelah kredensial disimpan");
  await r.focus(page.getByText("Jadwal Otomatis", { exact: true }).last(), "judul Jadwal (tanpa peringatan)", 1500);
  await end();

  // 1.6 nyalakan jadwal
  end = block(r, "e1-34");
  await r.click(page.locator("#jadwal-aktif"), "Pengisian otomatis aktif");
  await end(300);
  end = block(r, "e1-35");
  await r.select(page.getByRole("combobox", { name: "Jam" }), JAM, "Jam");
  await end(300);
  end = block(r, "e1-36");
  await r.focus(page.getByRole("combobox", { name: "Jam" }), "jam terpilih", 1500);
  await end(300);
  end = block(r, "e1-37");
  await r.click(page.locator("#jadwal-isi-asik"), "Isi formulir ASIK otomatis");
  await end(300);
  end = block(r, "e1-38");
  await r.click(page.locator("#jadwal-daftarkan"), "Daftarkan pasien baru");
  await r.focus(page.getByText(/Hanya bisa dinyalakan bila pengisian formulir ASIK aktif/), "catatan daftarkan", 2000);
  await end(300);

  end = block(r, "e1-39");
  const alamatBanner = page.getByRole("alert").filter({ hasText: "Pendaftaran pasien baru akan dilewati" });
  await r.focus(alamatBanner, "banner alamat", 3000);
  await end(300);
  end = block(r, "e1-40");
  await r.click(page.getByRole("button", { name: "Simpan", exact: true }), "Simpan jadwal");
  await ok(page, "Aktif");
  await r.focus(page.getByText("Aktif", { exact: true }), "Aktif", 1500);
  await end();

  // 1.5 alamat default
  end = block(r, "e1-41");
  await toastGone(page);
  await page.getByText("Alamat default pasien baru", { exact: true }).scrollIntoViewIfNeeded();
  r.mark("penuh-alamat");
  await r.pause(900);
  await end(300);
  end = block(r, "e1-42");
  await r.focus(page.getByText(/^Isian di bawah adalah saran/), "keterangan saran", 2500);
  await end(300);
  end = block(r, "e1-43");
  const combo = (t) => page.locator('button[aria-haspopup="listbox"]').filter({ hasText: t });
  await r.focus(combo("Jawa Barat"), "Provinsi", 900);
  await r.focus(combo("Garut"), "Kabupaten", 900);
  await r.focus(combo("Tarogong Kidul"), "Kecamatan", 900);
  await end(300);
  end = block(r, "e1-44");
  await r.click(combo("Kelurahan/Desa"), "Kelurahan/Desa");
  const opt = page.getByRole("option", { name: KELURAHAN, exact: true });
  await opt.waitFor();
  await r.pause(900);
  await r.click(opt, KELURAHAN);
  await end(300);
  end = block(r, "e1-45");
  await r.click(page.getByRole("button", { name: "Simpan alamat" }), "Simpan alamat");
  await ok(page, "Alamat default disimpan");
  await end(300);
  end = block(r, "e1-46");
  await r.focus(page.getByText(/^Terakhir diubah/).last(), "audit alamat", 1500);
  await end();

  end = block(r, "e1-47");
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.waitForFunction(() => window.scrollY === 0);
  r.mark("penuh-atas");
  await r.pause(700);
  if (await alamatBanner.count()) throw new Error("banner alamat masih tampil setelah alamat disimpan");
  await r.focus(page.getByRole("heading", { name: "Jadwal Otomatis" }), "judul tanpa peringatan", 1500);
  await end();
  end = block(r, "e1-48");
  await r.focus(page.getByText(/^Atur kapan CKG Bot mengisi ASIK/), "area peringatan", 2000);
  await end();

  end = block(r, "e1-49");
  await page.getByText("Cara kerja", { exact: true }).scrollIntoViewIfNeeded();
  r.mark("penuh-cara");
  await r.pause(800);
  await r.focus(page.getByText(/^Setiap hari pada jam yang dipilih/), "cara 1", 3000);
  await end(300);
  end = block(r, "e1-50");
  await r.focus(page.getByText(/^Data tersebut diisikan ke ASIK/), "cara 2", 2500);
  await r.focus(page.getByText(/^Hasilnya dapat dilihat/), "cara 3", 2000);
  await end();

  // Tangkapan layar penuh untuk verifikasi UI (tab lain, tidak terekam).
  {
    const dir = path.join(HERE, "../tmp/cek-ui");
    fs.mkdirSync(dir, { recursive: true });
    const p2 = await page.context().newPage();
    const base = new URL(page.url()).origin + "/ckg-bot";
    for (const [slug, url, text] of [
      ["kredensial-asik", "/kredensial-asik", "Perlu diperhatikan"],
      ["jadwal-otomatis", "/jadwal-otomatis", "Cara kerja"],
      ["pasien-ckg", "/patients", "Pasien CKG"],
      ["progress-sync", "/sync-jobs", "Progress Sync"],
    ]) {
      await p2.goto(base + url);
      await p2.getByText(text, { exact: true }).first().waitFor();
      await p2.waitForLoadState("networkidle");
      await p2.screenshot({ path: path.join(dir, `${slug}.png`), fullPage: true });
    }
    await p2.close();
    await page.bringToFront();
  }

  // 1.7 keluar
  end = block(r, "e1-51");
  const keluar = page.getByRole("button", { name: "Keluar" }).locator("visible=true").first();
  await r.focus(page.getByText("Rina Marlina, A.Md.Keb.").last(), "nama Rina", 1200);
  await r.focus(keluar, "tombol Keluar", 1000);
  // Klik di akhir blok: halaman SIMPUS butuh beberapa detik untuk tampil, dan itu jatuh di blok berikutnya.
  await end(-900);
  r.mark("e1-52");
  const t52 = Date.now();
  await r.click(keluar, "Keluar");
  r.mark("keluar");
  await page.waitForURL((u) => !u.pathname.startsWith("/ckg-bot"), { timeout: 20000 });
  const logo = page.locator('img[src*="logo_demak"]').locator("visible=true").first();
  await logo.waitFor({ timeout: 20000 });
  await page.waitForLoadState("networkidle");
  await r.region(logo, "logo-akhir");
  const footer = page.getByText(/Kabupaten Demak/);
  if (await footer.count()) await r.region(footer.first(), "footer-akhir");
  r.mark("penuh-simpus");
  console.log(`setelah Keluar: ${page.url()}`);
  await r.pause(Math.max(1500, durasi["e1-52"] * 1000 + 1200 - (Date.now() - t52)));
  r.mark("e1-52-akhir");
});
} finally {
  // Juga saat rekaman gagal: tutup browser, matikan jadwal, periksa antrean.
  await closeBrowser();
  scheduleOff();
  checkTasks(LOG, logStart);
  if (checkAttempts.length) die(`percobaan "Cek kredensial" diblokir: ${checkAttempts.join(", ")}`);
  if (blockedExternal.length) die(`permintaan ke layanan luar diblokir: ${blockedExternal.join(", ")}`);
  console.log("permintaan layanan luar yang diblokir: 0");
}
a.finalize();
console.log("selesai: ep1-simpus, ep1-ckgbot");
