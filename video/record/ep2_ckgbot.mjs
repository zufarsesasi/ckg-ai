// Ep. 2 — bagian CKG Bot (rancangan §2, case 2.3–2.7): esok paginya Rina membuka CKG Bot dari menu SIMPUS.
// Pakai: node record/ep2_ckgbot.mjs
// Prasyarat: ckg_video = akhir Ep. 1 + `seed_video.py sukamaju-malam` (5 kunjungan SIMPUS 2026-12-17 sudah
// ditarik, digabung, diisi/didaftarkan), dan narasi ep2 sudah dibuat (blok ditahan sepanjang narasinya).
//
// Dua klip:
//   ep2-rina    : login SIMPUS sebagai Rina (tidak dipakai di video sampai mark "dashboard"), lalu klik menu CKG Bot (e2-27).
//   ep2-ckgbot  : tab CKG Bot dari menu itu: Pasien CKG (filter, status, badge), detail Darmawan, Fajar (Hanya SIMPUS,
//                 sudah didaftarkan), Wati (Hanya ASIK), Progress Sync (e2-28 .. e2-64).
//
// Keamanan (rancangan §5.1): hanya membaca. Tidak ada tombol aksi yang diklik; "Cek kredensial" (login ASIK sungguhan)
// diblokir di browser dan rekaman gagal bila dicoba. Proksi SatuSehat/BPJS diblokir lib.mjs. Logo Demak dan NIK
// (16 digit) disamarkan DI HALAMAN lewat CSS. Tidak menulis ke DB; setelah rekaman dicek: antrean celery kosong,
// tidak ada tugas worker selain SSO (asik_alamat.autofill), dan tidak ada jadwal aktif.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { SIMPUS_URL, blockedExternal, closeBrowser, recordClip } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-simpus.json"), "utf8"));
const durasi = JSON.parse(fs.readFileSync(path.join(HERE, "../public/narasi/ep2/durasi.json"), "utf8"));
const TANGGAL = JSON.parse(fs.readFileSync(path.join(HERE, ".dibuat-simpus.json"), "utf8")).tanggal; // YYYY-MM-DD

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args) => execFileSync(cmd, args, { encoding: "utf8" }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };
const workerLog = () => fs.readlinkSync(`/proc/${sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"])}/fd/1`);

function preflight() {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(TANGGAL ?? "")) die(".dibuat-simpus.json tidak memuat tanggal");
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
  const st = psql(`SELECT string_agg(match_status::text || ':' || count, ',' ORDER BY match_status::text) FROM (SELECT p.match_status, count(*)
    FROM patients p JOIN puskesmas k ON k.id = p.puskesmas_id WHERE k.simpus_puskesmas_id = 30 AND p.filter_date = '${TANGGAL}'
    GROUP BY 1) x`);
  if (st !== "asik_only:1,epus_only:2,matched:3") die(`status pasien Sukamaju ${TANGGAL} tidak sesuai naskah: ${st}`);
}

const ALLOWED_TASKS = /^asik_alamat\.autofill$/;
function checkTasks(logFile, fromByte) {
  const buf = fs.readFileSync(logFile).subarray(fromByte).toString("utf8");
  const names = [...buf.matchAll(/Task ([\w.]+)\[[^\]]+\] received/g)].map((m) => m[1]);
  console.log(`tugas worker selama rekaman: ${names.join(", ") || "(tidak ada)"}`);
  const bad = names.filter((n) => !ALLOWED_TASKS.test(n));
  if (bad.length) die(`tugas tak terduga di worker: ${bad.join(", ")}`);
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong setelah rekaman");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif setelah rekaman");
}

// ───────────────────────── skrip halaman ─────────────────────────
const pageInit = () => {
  // Captcha SIMPUS digambar di canvas: catat hurufnya agar bisa diketik seperti aslinya.
  const f = CanvasRenderingContext2D.prototype.fillText;
  window.__cap = [];
  CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { window.__cap.push(String(t)); return f.call(this, t, ...a); };
  // Samarkan logo Kabupaten Demak, teks instansinya, dan setiap NIK 16 digit (rancangan §3.4, §5.4).
  const css = 'img[src*="logo_demak"]{filter:blur(9px) saturate(.4)!important}.__vblur{filter:blur(6px)!important}.__vnik{filter:blur(5px)!important}';
  const apply = () => {
    if (document.head && !document.getElementById("__vb")) {
      const s = document.createElement("style");
      s.id = "__vb";
      s.textContent = css;
      document.head.appendChild(s);
    }
    const it = document.evaluate("//text()[contains(., 'Kabupaten Demak') or contains(., 'KABUPATEN DEMAK')]", document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null);
    for (let i = 0; i < it.snapshotLength; i++) it.snapshotItem(i).parentElement?.classList.add("__vblur");
    if (!document.body) return;
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (/\d{16}/.test(n.nodeValue) && !n.parentElement?.classList.contains("__vnik")) n.parentElement?.classList.add("__vnik");
    }
  };
  new MutationObserver(apply).observe(document, { childList: true, subtree: true, characterData: true });
};

// ───────────────────────── bantuan ─────────────────────────
const block = (r, id) => {
  if (durasi[id] === undefined) throw new Error(`narasi ${id} belum dibuat: npm run narasi -- ep2`);
  r.mark(id);
  const t = Date.now();
  return async (extraMs = 700) => {
    const left = durasi[id] * 1000 + extraMs - (Date.now() - t);
    if (left > 0) await r.pause(left);
    r.mark(`${id}-akhir`);
  };
};
const settle = async (page) => { await page.waitForLoadState("networkidle"); await page.waitForTimeout(600); };

/**
 * lib.mjs mengakhiri video di frame screencast terakhir; halaman yang diam (Progress Sync) tidak menghasilkan frame,
 * sehingga mark sesudahnya jatuh di luar video. Ulangi frame terakhir sampai event terakhir (+0,3 dtk).
 */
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
preflight();
const LOG = workerLog();
const logStart = fs.statSync(LOG).size;
const checkAttempts = [];
const guardCheck = (ctx) => ctx.route("**/me/puskesmas/asik-credential/check**", (route) => {
  checkAttempts.push(route.request().url());
  return route.abort();
});

let popup, a;
try {
  a = await recordClip("ep2-rina", { start: `${SIMPUS_URL}/`, init: pageInit, keepOpen: true, deferEncode: true }, async (r) => {
    const { page } = r;
    await guardCheck(page.context());
    await page.context().route("**/ckgbot/launch", async (route) => {
      const res = await route.fetch();
      await new Promise((ok) => setTimeout(ok, 1500));
      await route.fulfill({ response: res });
    });
    await page.locator('input[name="username"]').fill(akun.username);
    await page.locator('input[name="password"]').fill(akun.password);
    await page.locator('input[name="captcha"]').fill((await page.evaluate(() => window.__cap)).slice(-6).join(""));
    await page.getByRole("button", { name: "Login" }).click();
    const menu = page.getByText("CKG Bot", { exact: true });
    await menu.waitFor({ timeout: 20000 });
    await settle(page);
    const tLogin = Date.now();
    // Token SIMPUS punya nbf beberapa detik setelah login (dipotong dari video).
    await r.pause(Math.max(0, 11000 - (Date.now() - tLogin)));
    r.mark("dashboard");
    await r.pause(600);

    const end = block(r, "e2-27");
    await r.focus(menu, "menu CKG Bot", 1600);
    await r.pause(Math.max(0, durasi["e2-27"] * 1000 - 2600));
    const pp = page.waitForEvent("popup");
    await r.click(menu, "CKG Bot");
    popup = await pp;
    await end(0);
  });

  await recordClip("ep2-ckgbot", { page: popup }, async (r) => {
    const { page } = r;
    const nav = (name) => page.getByRole("link", { name, exact: true });
    const rowOf = (re) => page.getByRole("row").filter({ hasText: re });
    const combo = (i) => page.getByRole("combobox").nth(i); // 0 = Status, 1 = Penggabungan (petugas: tanpa Puskesmas)

    // 2.3 Pasien CKG
    let end = block(r, "e2-28");
    await page.waitForURL(/\/patients/, { timeout: 30000 });
    await settle(page);
    r.mark("penuh-masuk");
    await end();

    end = block(r, "e2-29");
    const tgl = page.locator('input[type="date"]');
    await r.click(tgl, "filter Tanggal");
    await tgl.fill(TANGGAL);
    await page.getByRole("row").filter({ hasText: /DARMAWAN/ }).waitFor({ timeout: 15000 });
    await settle(page);
    await end();

    end = block(r, "e2-30");
    const nRows = await page.locator("tbody tr").count();
    if (nRows !== 6) throw new Error(`daftar ${TANGGAL}: ${nRows} baris (harus 6)`);
    r.mark("penuh-daftar");
    await r.focus(page.locator("table"), "tabel pasien", 2500);
    await end();

    end = block(r, "e2-31");
    await r.focus(page.getByRole("columnheader", { name: "Status" }), "kolom Status", 1800);
    await end(300);
    end = block(r, "e2-31b");
    await r.focus(rowOf(/DARMAWAN/).getByText("Cocok", { exact: true }), "badge Cocok", 1800);
    await end(300);
    end = block(r, "e2-31c");
    await r.focus(rowOf(/Fajar/i).getByText("Hanya SIMPUS", { exact: true }), "badge Hanya SIMPUS", 1800);
    await end(300);
    end = block(r, "e2-31d");
    await r.focus(rowOf(/WATI/i).getByText("Hanya ASIK", { exact: true }), "badge Hanya ASIK", 1800);
    await end(300);
    end = block(r, "e2-32");
    await r.focus(rowOf(/DARMAWAN/).getByText("Tergabung", { exact: true }), "badge Tergabung", 1800);
    await end(300);
    end = block(r, "e2-32b");
    await r.focus(rowOf(/DARMAWAN/).getByText("Terkirim ke ASIK", { exact: true }), "badge Terkirim", 1800);
    await end(300);
    end = block(r, "e2-33");
    await r.focus(rowOf(/Lestari/i).getByText("Di luar batas wajar", { exact: true }), "badge batas wajar", 1600);
    await r.focus(page.getByText(/pasien punya nilai SIMPUS di luar batas wajar/), "banner batas wajar", 2200);
    r.mark("penuh-33");
    await end(300);

    end = block(r, "e2-34");
    await r.select(combo(0), "Cocok", "filter Status");
    await page.waitForFunction(() => document.querySelectorAll("tbody tr").length === 3, null, { timeout: 15000 });
    await settle(page);
    r.mark("penuh-cocok");
    await end();

    end = block(r, "e2-35");
    await r.focus(combo(1), "filter Penggabungan", 1600);
    await r.focus(page.getByPlaceholder("min"), "filter Umur", 1600);
    await end(300);

    end = block(r, "e2-36");
    await r.click(rowOf(/DARMAWAN/).getByRole("link", { name: "Buka" }), "Buka Darmawan");
    await page.getByText("ASIK + SIMPUS", { exact: true }).waitFor({ timeout: 15000 });
    await settle(page);
    r.mark("penuh-detail");
    await end();

    // 2.4 detail Cocok
    end = block(r, "e2-37");
    await r.focus(page.getByText("ASIK + SIMPUS", { exact: true }).locator("xpath=ancestor::div[contains(@class,'rounded')][1]"), "kartu kepala", 2600);
    await end();
    end = block(r, "e2-38");
    for (const l of ["Sesuai", "Terisi Salah Satu", "Perlu Dicek"]) {
      await r.focus(page.getByText(l, { exact: true }).first().locator(".."), `pill ${l}`, 1200);
    }
    await end(300);
    end = block(r, "e2-39");
    const identitas = page.getByRole("heading", { name: "Identitas Pasien" });
    await identitas.scrollIntoViewIfNeeded();
    r.mark("penuh-identitas");
    await r.focus(identitas.locator("xpath=ancestor::div[contains(@class,'rounded')][1]"), "bagian Identitas", 3000);
    await end();
    end = block(r, "e2-40");
    await r.focus(page.getByRole("button", { name: /^Tekanan Darah Sistolik\s*:/ }), "baris Sistolik", 1800);
    await r.focus(page.getByRole("button", { name: /^Berat Badan \(Kg\)/ }), "baris Berat Badan", 1800);
    await end(300);
    end = block(r, "e2-41");
    await r.focus(page.getByRole("button", { name: /^Berat Badan \(Kg\)/ }), "garis hijau", 2200);
    await end(300);
    end = block(r, "e2-42");
    await r.focus(page.getByRole("button", { name: /^Tekanan Darah Sistolik Ke-2/ }), "baris kosong", 2200);
    await end(300);
    end = block(r, "e2-43");
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
    r.mark("penuh-atas");
    await r.pause(900);
    await r.focus(page.getByText("Terisi Salah Satu", { exact: true }).first().locator(".."), "pill kuning", 1600);
    await r.focus(page.getByText("Perlu Dicek", { exact: true }).first().locator(".."), "pill merah", 1600);
    await end(300);
    end = block(r, "e2-43b");
    await r.focus(page.getByText("Sesuai", { exact: true }).first().locator(".."), "pill Sesuai", 2000);
    await end(300);
    end = block(r, "e2-44");
    await r.click(page.getByRole("button", { name: /^Nama\s*:/ }), "baris Nama");
    await page.getByText("SIMPUS", { exact: true }).last().waitFor();
    await end();
    end = block(r, "e2-45");
    const panel = page.getByRole("button", { name: /^Nama\s*:/ }).locator("xpath=following-sibling::div[1]");
    await r.focus(panel, "ASIK | SIMPUS", 3500);
    await end();

    end = block(r, "e2-46");
    await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
    await page.waitForURL(/\/patients$/);
    await settle(page);
    r.mark("penuh-kembali");
    if ((await page.locator("tbody tr").count()) !== 3) throw new Error("filter tidak tersimpan setelah Kembali");
    await r.focus(combo(0), "filter masih Cocok", 1500);
    await r.focus(page.locator('input[type="date"]'), "tanggal masih", 1300);
    await end();

    // 2.5 Hanya SIMPUS
    end = block(r, "e2-47");
    await r.select(combo(0), "Hanya SIMPUS", "filter Status");
    await page.waitForFunction(() => document.querySelectorAll("tbody tr").length === 2, null, { timeout: 15000 });
    await settle(page);
    r.mark("penuh-simpus");
    await end();
    end = block(r, "e2-48");
    await r.focus(page.locator("tbody"), "Fajar dan Lestari", 2200);
    await end(300);
    end = block(r, "e2-49");
    await r.focus(rowOf(/Fajar/i).getByText("Hanya SIMPUS", { exact: true }), "Fajar Hanya SIMPUS", 2000);
    await end(300);
    end = block(r, "e2-49b");
    await r.focus(rowOf(/Fajar/i).getByText("Terdaftar di ASIK", { exact: true }), "badge Terdaftar", 2200);
    await end(300);
    end = block(r, "e2-50");
    await r.pause(1500);
    await end(300);
    end = block(r, "e2-51");
    await r.click(rowOf(/Fajar/i).getByRole("link", { name: "Buka" }), "Buka Fajar");
    const notice = page.getByText(/Sudah didaftarkan ke ASIK pada/);
    await notice.waitFor({ timeout: 15000 });
    await settle(page);
    r.mark("penuh-fajar");
    await r.focus(notice.locator("xpath=ancestor::div[contains(@class,'rounded-xl')][1]"), "keterangan biru", 2000);
    await end();
    end = block(r, "e2-52");
    await r.focus(page.getByText(/Status berubah menjadi Cocok/).first(), "kalimat Cocok", 2500);
    await end(300);
    end = block(r, "e2-52b");
    await r.focus(page.getByRole("button", { name: "SIMPUS → ASIK" }), "tab SIMPUS ke ASIK", 1600);
    await page.evaluate(() => window.scrollBy({ top: 420, behavior: "smooth" }));
    r.mark("penuh-preview");
    await r.pause(1600);
    await end();

    // 2.6 Hanya ASIK
    end = block(r, "e2-53");
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
    await r.pause(500);
    await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali lagi");
    await page.waitForURL(/\/patients$/);
    await settle(page);
    await r.select(combo(0), "Hanya ASIK", "filter Status");
    await page.waitForFunction(() => document.querySelectorAll("tbody tr").length === 1, null, { timeout: 15000 });
    await settle(page);
    r.mark("penuh-asik");
    await r.focus(rowOf(/WATI/i), "baris Wati", 1500);
    await end();
    end = block(r, "e2-54");
    await r.focus(rowOf(/WATI/i).getByText("Hanya ASIK", { exact: true }), "Wati Hanya ASIK", 2500);
    await end(300);
    end = block(r, "e2-55");
    await r.focus(rowOf(/WATI/i), "baris Wati lagi", 2000);
    await end(300);
    for (const id of ["e2-56", "e2-57"]) {
      end = block(r, id);
      await r.pause(1000);
      await end(300);
    }

    // 2.7 Progress Sync
    end = block(r, "e2-58");
    const jobs = page.getByRole("button", { name: "Jobs" });
    if ((await nav("Progress Sync").count()) === 0) await r.click(jobs, "Jobs");
    await r.click(nav("Progress Sync"), "Progress Sync");
    await page.getByText("Progress Sync ASIK", { exact: true }).first().waitFor();
    await settle(page);
    r.mark("penuh-sync");
    await end();
    end = block(r, "e2-59");
    await r.focus(page.locator("table"), "riwayat sync", 2500);
    await end();
    end = block(r, "e2-60");
    await r.focus(page.getByRole("columnheader", { name: "Pasien" }), "kolom Pasien", 2500);
    await end(300);
    end = block(r, "e2-61");
    await r.focus(page.getByRole("columnheader", { name: "Status" }), "kolom Status sync", 1500);
    await r.focus(page.getByRole("columnheader", { name: "Pemicu" }), "kolom Pemicu", 1500);
    await end(300);
    end = block(r, "e2-62");
    await r.focus(page.getByRole("columnheader", { name: "Form terisi" }), "kolom Form terisi", 2200);
    await end(300);
    end = block(r, "e2-63");
    const lestari = rowOf(/Lestari/i);
    await r.focus(lestari.getByText(/form ditahan/), "Keterangan Lestari", 3500);
    await end(300);
    end = block(r, "e2-64");
    await r.focus(page.getByRole("columnheader", { name: "Keterangan" }), "kolom Keterangan", 2200);
    r.mark("penuh-akhir");
    await end(1200);
  });
} finally {
  await closeBrowser();
  checkTasks(LOG, logStart);
  if (checkAttempts.length) die(`percobaan "Cek kredensial" diblokir: ${checkAttempts.join(", ")}`);
  if (blockedExternal.length) die(`permintaan ke layanan luar diblokir: ${blockedExternal.join(", ")}`);
  console.log("permintaan layanan luar yang diblokir: 0");
}
a.finalize();
padToLastEvent("ep2-ckgbot");
console.log("selesai: ep2-rina, ep2-ckgbot");
