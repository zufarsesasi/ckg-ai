// Ep. 3 — Konflik dan Nilai di Luar Batas Wajar (rancangan §2, case 3.1–3.5).
//
// Pakai (urutan wajib, lihat record/seed_ep3_design.md):
//   0. seed_ep3.py warm              cache Analisis Konflik hangat (tanpa itu endpoint mengirim report.warm_one)
//   1. node record/ep3.mjs pagi      Rina via SSO: klip ep3-masuk + ep3-pagi       (keadaan: akhir Ep. 2)
//   2. node record/ep3.mjs simpus    Siti di SIMPUS: BB Lestari 6->60, Hendra 7->72 (TULIS SIMPUS LOKAL)
//   3. seed_ep3.py sukamaju-koreksi  "malam kedua": tarik SIMPUS asli + merge asli (tanpa ASIK)
//   4. node record/ep3.mjs sesudah   Rina via SSO: klip ep3-sesudah
// Mark per blok narasi: "<id>" di awal dan "<id>-akhir" di akhir; src/episodes/ep3.tsx memotong klip dengan mark ini.
// Tiap blok ditahan minimal sepanjang narasinya (public/narasi/ep3/durasi.json), jadi buat narasi dulu.
//
// Keamanan (rancangan §5.1, §5.4): tidak ada permintaan ke ASIK. Tidak ada tombol aksi CKG Bot yang diklik; rute
// "Cek kredensial" diblokir dan rekaman gagal bila ada percobaan. Proksi SIMPUS ke SatuSehat/BPJS diblokir oleh
// lib.mjs; host luar lain dicatat (kemkes/bpjs/satusehat = gagal). Pasien dicari lewat Nomor RM saja. Logo Demak,
// teks "Kabupaten Demak" dan setiap NIK 16 digit disamarkan DI HALAMAN lewat CSS (frame mentah sudah tersamar).
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { SIMPUS_URL, blockedExternal, closeBrowser, recordClip } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "../..");
const DB_URL = "postgresql+psycopg://ckg:ckg@localhost:5433/ckg_video";
const STAGE = process.argv[2];
if (!["pagi", "simpus", "sesudah"].includes(STAGE)) { console.error("pakai: node record/ep3.mjs pagi|simpus|sesudah"); process.exit(1); }
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-simpus.json"), "utf8"));
const simpus = JSON.parse(fs.readFileSync(path.join(HERE, ".dibuat-simpus.json"), "utf8"));
const durasi = JSON.parse(fs.readFileSync(path.join(HERE, "../public/narasi/ep3/durasi.json"), "utf8"));
const TANGGAL = simpus.tanggal; // tanggal kunjungan Ep. 2 (YYYY-MM-DD)
const RM = { lestari: simpus.pasien.lestari.nomor_rm, hendra: simpus.pasien.hendra.nomor_rm };
const NAMA = { lestari: simpus.pasien.lestari.nama, hendra: simpus.pasien.hendra.nama, sumarni: simpus.pasien.sumarni.nama };
const BB_BARU = { lestari: "60", hendra: "72" };

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args) => execFileSync(cmd, args, { encoding: "utf8" }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };
const PK = "(SELECT id FROM puskesmas WHERE simpus_puskesmas_id = 30)";
/** SQL baca ke SIMPUS lokal lewat helper seeder (password root tetap di dalam kontainer). */
const simpusSql = (q) => JSON.parse(execFileSync("python3", ["-c",
  "import json,sys; sys.path.insert(0, sys.argv[1]); from _simpus_db import sql; print(json.dumps(sql(sys.argv[2])))", HERE, q],
  { encoding: "utf8" }));
const SIMPUS_BB = () => simpusSql(`SELECT p.nomor_rm, km.berat, k.is_ckg, k.is_terlayani FROM transaksi_kunjungan k
  JOIN master_pasien p ON p.id = k.id_pasien LEFT JOIN transaksi_kunjungan_pemeriksaan km ON km.id_kunjungan = k.id
  WHERE k.id_puskesmas = 30 AND DATE(k.created_at) = '${TANGGAL}' AND p.nomor_rm IN ('${RM.lestari}', '${RM.hendra}') ORDER BY 1;`);

function workerLog() {
  const pid = sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"]);
  return fs.readlinkSync(`/proc/${pid}/fd/1`);
}

function preflight() {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(TANGGAL ?? "")) die(".dibuat-simpus.json tidak memuat tanggal");
  if (!Object.values(RM).every((x) => /^P9999001\.\d+$/.test(x))) die("Nomor RM bukan milik Puskesmas Sukamaju fiktif");
  if (STAGE !== "simpus") {
    // SSO Rina bisa memicu asik_alamat.autofill (bila alamat default kosong); cache wilayah dingin = unduh dari ASIK.
    for (const lv of ["province", "city", "district", "subdistrict"]) {
      const ttl = Number(redis("ttl", `asik:teritorial:v1:${lv}`));
      if (!(ttl > 86400)) die(`cache wilayah ASIK ${lv} TTL=${ttl} (harus > 1 hari)`);
    }
  }
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
  const impl = Number(psql(`SELECT count(*) FROM patients WHERE puskesmas_id = ${PK} AND implausible_fields IS NOT NULL`));
  const pkId = psql(`SELECT id FROM puskesmas WHERE simpus_puskesmas_id = 30`);
  if (!pkId) die("Puskesmas Sukamaju belum ada di ckg_video (Ep. 1)");
  const bb = Object.fromEntries(SIMPUS_BB().map(([rm, b]) => [rm, Number(b)]));
  if (STAGE === "pagi" || STAGE === "simpus") {
    if (bb[RM.lestari] !== 6 || bb[RM.hendra] !== 7) die(`BB di SIMPUS harus 6/7 sebelum koreksi, dapat ${JSON.stringify(bb)}`);
  }
  if (STAGE === "pagi") {
    if (impl !== 2) die(`harus 2 pasien di luar batas wajar (Lestari, Hendra), ada ${impl}`);
    if (redis("exists", `merge:conflicts:summary:puskesmas:${pkId}`) !== "1") die("cache Analisis Konflik dingin: jalankan seed_ep3.py warm");
  }
  if (STAGE === "sesudah") {
    if (impl !== 0) die(`masih ${impl} pasien di luar batas wajar: jalankan seed_ep3.py sukamaju-koreksi`);
    if (redis("exists", `merge:conflicts:summary:puskesmas:${pkId}`) !== "1") die("cache Analisis Konflik dingin: seed_ep3.py warm");
  }
}

function postflightSimpus() {
  const rows = SIMPUS_BB();
  console.table(rows.map(([rm, berat, ckg, lay]) => ({ rm, berat, ckg, lay })));
  const bb = Object.fromEntries(rows.map(([rm, b, ckg, lay]) => [rm, { b: Number(b), ok: ckg === "1" && lay === "1" }]));
  for (const k of ["lestari", "hendra"]) {
    const x = bb[RM[k]];
    if (!x || x.b !== Number(BB_BARU[k]) || !x.ok) die(`SIMPUS ${k}: ${JSON.stringify(x)} (harus BB ${BB_BARU[k]}, is_ckg=1, is_terlayani=1)`);
  }
  console.log("SIMPUS: BB Lestari 60, Hendra 72 tersimpan; kunjungan tetap CKG + terlayani");
}

// simpus.* boleh (SIDAK-BE lokal); report.warm_one TIDAK diharapkan karena cache sudah hangat.
const ALLOWED_TASKS = /^(asik_alamat\.autofill|simpus\.)/;
function checkTasks(logFile, fromByte) {
  const buf = fs.readFileSync(logFile).subarray(fromByte).toString("utf8");
  const names = [...buf.matchAll(/Task ([\w.]+)\[[^\]]+\] received/g)].map((m) => m[1]);
  const bad = names.filter((n) => !ALLOWED_TASKS.test(n));
  console.log(`tugas worker selama rekaman: ${names.join(", ") || "(tidak ada)"}`);
  if (bad.length) die(`tugas tak terduga di worker: ${bad.join(", ")}`);
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong setelah rekaman");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif setelah rekaman");
}

function scheduleCheck() {
  const cek = execFileSync(path.join(REPO, "backend/.venv/bin/python"), [path.join(HERE, "seed_video.py"), "cek"],
    { encoding: "utf8", env: { ...process.env, DATABASE_URL: DB_URL } });
  if (!cek.includes("Jadwal aktif di seluruh DB: 0")) die("seed_video.py cek: ada jadwal aktif");
}

// ───────────────────────── skrip halaman (sama dengan ep2_ckgbot.mjs) ─────────────────────────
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

// Pengaman: "Cek kredensial" tidak boleh terkirim; host luar dicatat.
const checkAttempts = [];
const hostsOut = new Set();
async function guards(page) {
  const ctx = page.context();
  await ctx.route("**/me/puskesmas/asik-credential/check**", (route) => {
    checkAttempts.push(route.request().url());
    return route.abort();
  });
  ctx.on("request", (req) => {
    const u = new URL(req.url());
    if (/^(https?|wss?):$/.test(u.protocol) && !/^(sidak\.test|localhost|127\.0\.0\.1)$/.test(u.hostname)) hostsOut.add(u.hostname);
  });
}

// ───────────────────────── bantuan per blok narasi ─────────────────────────
const block = (r, id) => {
  if (durasi[id] === undefined) throw new Error(`narasi ${id} belum dibuat: npm run narasi -- ep3`);
  r.mark(id);
  const t = Date.now();
  return async (extraMs = 700) => {
    const left = durasi[id] * 1000 + extraMs - (Date.now() - t);
    if (left > 0) await r.pause(left);
    r.mark(`${id}-akhir`);
  };
};
const ok = (page, text) => page.getByText(text, { exact: true }).first().waitFor();
const settle = async (page) => { await page.waitForLoadState("networkidle"); await page.waitForTimeout(600); };

/** Halaman diam tidak menghasilkan frame screencast: ulangi frame terakhir sampai event terakhir (+0,3 dtk). */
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

/** Login SIMPUS cepat (dipotong dari video): isi langsung, captcha dari hook kanvas. */
async function simpusLogin(page, cred) {
  await page.locator('input[name="username"]').fill(cred.username);
  await page.locator('input[name="password"]').fill(cred.password);
  await page.locator('input[name="captcha"]').fill((await page.evaluate(() => window.__cap)).slice(-6).join(""));
  await page.getByRole("button", { name: "Login" }).click();
  await page.locator('input[name="captcha"]').waitFor({ state: "detached", timeout: 20000 });
  await settle(page);
}

/** Klip SIMPUS sebagai Rina -> klik menu CKG Bot -> kembalikan tab baru (SSO). */
async function rinaSso(clipName, markId) {
  let popup;
  const a = await recordClip(clipName, { start: `${SIMPUS_URL}/`, init: pageInit, setup: guards, keepOpen: true, deferEncode: true }, async (r) => {
    const { page } = r;
    await page.context().route("**/ckgbot/launch", async (route) => {
      const res = await route.fetch();
      await new Promise((res2) => setTimeout(res2, 1500));
      await route.fulfill({ response: res });
    });
    await simpusLogin(page, akun);
    const menu = page.getByText("CKG Bot", { exact: true });
    await menu.waitFor({ timeout: 20000 });
    const tLogin = Date.now();
    await r.pause(Math.max(0, 11000 - (Date.now() - tLogin))); // nbf token SIMPUS (dipotong dari video)
    r.mark("dashboard");
    await r.pause(600);
    const end = markId ? block(r, markId) : null;
    await r.focus(menu, "menu CKG Bot", 1600);
    if (markId) await r.pause(Math.max(0, durasi[markId] * 1000 - 2600));
    const pp = page.waitForEvent("popup");
    await r.click(menu, "CKG Bot");
    popup = await pp;
    if (end) await end(0); else await r.pause(300);
  });
  await popup.waitForURL(/\/patients/, { timeout: 30000 });
  await settle(popup);
  return { popup, finalize: a.finalize };
}

const nav = (page, name) => page.getByRole("link", { name, exact: true });
const rowOf = (page, nama) => page.getByRole("row").filter({ hasText: nama }).first();
/** Baris merged-data (tombol) berisi label field; `extra` mempersempit (mis. "memakai nilai ASIK"). */
const fieldRow = (page, label, extra) => {
  let l = page.locator("button").filter({ hasText: label });
  if (extra) l = l.filter({ hasText: extra });
  return l.first();
};
async function openSync(r) {
  const { page } = r;
  if ((await nav(page, "Progress Sync").count()) === 0) await r.click(page.getByRole("button", { name: "Jobs" }), "Jobs");
  await r.click(nav(page, "Progress Sync"), "Progress Sync");
  await page.getByText("Progress Sync ASIK", { exact: true }).first().waitFor();
  await settle(page);
}

// ───────────────────────── tahap 1: pagi (keadaan setelah malam pertama) ─────────────────────────
async function stagePagi() {
  const { popup, finalize } = await rinaSso("ep3-masuk", "e3-03");
  await recordClip("ep3-pagi", { page: popup }, async (r) => {
    const { page } = r;
    const banner = page.getByText(/pasien punya nilai SIMPUS di luar batas wajar/);
    await banner.waitFor();
    const bannerText = await banner.innerText();
    if (!bannerText.startsWith("2 pasien")) throw new Error(`banner: "${bannerText}" (harus 2 pasien)`);

    let end = block(r, "e3-04");
    await r.focus(banner, "banner batas wajar", 3000);
    await end();
    end = block(r, "e3-05");
    await r.click(page.getByRole("button", { name: "Lihat pasien" }), "Lihat pasien");
    await ok(page, "Menampilkan pasien dengan nilai SIMPUS di luar batas wajar (semua tanggal).");
    await end();
    end = block(r, "e3-06");
    await r.focus(rowOf(page, NAMA.lestari).getByText("Di luar batas wajar"), "badge Lestari", 1400);
    await r.focus(rowOf(page, NAMA.hendra).getByText("Di luar batas wajar"), "badge Hendra", 1400);
    await end();

    // 3.3 Lestari: didaftarkan semalam (Hanya SIMPUS, tanpa merge) -> hanya peringatan + tab SIMPUS → ASIK.
    end = block(r, "e3-07");
    await r.click(rowOf(page, NAMA.lestari).getByRole("link", { name: "Buka" }), "Lestari");
    const notice = page.getByText(/^Nilai SIMPUS di luar batas wajar:/);
    await notice.waitFor();
    await page.waitForLoadState("networkidle");
    await end(300);
    end = block(r, "e3-08");
    await r.focus(notice, "batas wajar Lestari", 3200);
    await end();
    end = block(r, "e3-09");
    // Tab "SIMPUS → ASIK" (bawaan untuk pasien tanpa data ASIK): baris BB menampilkan 6 apa adanya.
    // (Lihat laporan: pratinjau ini tidak menandai nilai di luar batas.)
    const bbNote = page.getByText(/^6: di luar batas wajar 20–300, tidak dikirim$/);
    await bbNote.scrollIntoViewIfNeeded();
    await r.focus(bbNote.locator(".."), "BB 6 Lestari", 2600);
    await end();
    end = block(r, "e3-10");
    await r.pause(600);
    await end();
    end = block(r, "e3-11");
    await r.focus(page.getByText(/^Gizi/).first(), "form Gizi Lestari", 2600);
    await end();
    end = block(r, "e3-12");
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
    await r.pause(700);
    await r.focus(notice, "perbaiki di SIMPUS", 2400);
    await end();

    // 3.4 Hendra: Cocok + tergabung, ASIK punya 72 -> merged memakai ASIK, baris merah.
    end = block(r, "e3-13");
    await r.click(page.getByText("Kembali", { exact: true }).first(), "Kembali");
    await rowOf(page, NAMA.hendra).waitFor();
    await r.click(rowOf(page, NAMA.hendra).getByRole("link", { name: "Buka" }), "Hendra");
    await page.getByText("Identitas Pasien").first().waitFor();
    await page.waitForLoadState("networkidle");
    await end(300);
    const hRow = fieldRow(page, "Berat Badan (Kg)", "memakai nilai ASIK");
    end = block(r, "e3-14");
    await hRow.scrollIntoViewIfNeeded();
    await r.focus(hRow, "baris BB Hendra", 2400);
    await end();
    end = block(r, "e3-15");
    await r.focus(hRow.getByText(/memakai nilai ASIK/), "memakai nilai ASIK", 2400);
    await end();
    end = block(r, "e3-16");
    await r.click(hRow, "buka baris BB Hendra");
    await ok(page, "Di Luar Batas Wajar");
    await r.focus(page.getByText(/^Nilai SIMPUS \(7(\.0)?\) di luar batas wajar/), "alasan Hendra", 2600);
    await end();
    end = block(r, "e3-17");
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
    await r.pause(700);
    await r.focus(page.getByText(/^Nilai SIMPUS di luar batas wajar:/), "peringatan Hendra", 2200);
    await end();

    // Progress Sync: create Lestari "Berhasil", form terisi kurang satu (Gizi ditahan, tanpa keterangan).
    end = block(r, "e3-23");
    await openSync(r);
    await end(300);
    end = block(r, "e3-24");
    const lRow = rowOf(page, NAMA.lestari);
    const forms = lRow.getByText(/^\d+\/\d+/);
    const [done, total] = (await forms.innerText()).match(/(\d+)\/(\d+)/).slice(1).map(Number);
    if (total - done !== 1) throw new Error(`Form terisi Lestari ${done}/${total}: harus kurang satu`);
    const held = lRow.getByText(/^1 form ditahan: nilai SIMPUS di luar batas wajar/);
    await r.focus(lRow.getByText("Berhasil"), "Berhasil Lestari", 1300);
    await r.focus(held, "form terisi Lestari", 3000);
    await end();

    // 3.1 Analisis Konflik: agregat per pertanyaan, tanpa nama pasien.
    end = block(r, "e3-25");
    await r.click(nav(page, "Analisis Konflik"), "Analisis Konflik");
    await page.getByRole("columnheader", { name: "Pasien terdampak" }).waitFor();
    await settle(page);
    if (await page.getByText(/Perhitungan pertama/).count()) throw new Error("cache dingin (report.warm_one)");
    await end(300);
    const tb = rowOf(page, "Pengukuran Tinggi Badan (cm)");
    const bb = rowOf(page, "Berat Badan (Kg)");
    end = block(r, "e3-26");
    await r.focus(page.getByRole("table"), "tabel konflik", 2600);
    await end();
    end = block(r, "e3-27");
    await r.focus(page.getByRole("columnheader", { name: "Pasien terdampak" }), "kolom jumlah", 2200);
    await end();
    end = block(r, "e3-28");
    await r.focus(tb, "baris TB", 1600);
    await r.focus(bb, "baris BB", 1600);
    await end();
    end = block(r, "e3-29");
    await r.click(tb, "buka baris TB");
    await r.pause(500);
    await r.focus(page.getByText("SIMPUS", { exact: true }).first(), "pertanyaan SIMPUS", 2000);
    await end();
    end = block(r, "e3-30");
    await r.pause(900);
    await end();

    // Sumarni: konflik TB (ASIK 150 / SIMPUS 158), identitas dari ASIK.
    end = block(r, "e3-31");
    await r.click(nav(page, "Pasien CKG"), "Pasien CKG");
    await r.click(page.getByRole("button", { name: "Tampilkan semua pasien" }), "Tampilkan semua pasien");
    await rowOf(page, NAMA.sumarni).waitFor();
    await r.click(rowOf(page, NAMA.sumarni).getByRole("link", { name: "Buka" }), "Sumarni");
    await page.getByText("Identitas Pasien").first().waitFor();
    await page.waitForLoadState("networkidle");
    await end(300);
    const sRow = fieldRow(page, "Pengukuran Tinggi Badan (cm)");
    end = block(r, "e3-32");
    await sRow.scrollIntoViewIfNeeded();
    await r.click(sRow, "buka baris TB Sumarni");
    await ok(page, "Konflik Data");
    await r.focus(page.getByText("Konflik Data", { exact: true }).first(), "Konflik Data", 2400);
    await end();
    end = block(r, "e3-33");
    await r.focus(sRow, "nilai akhir 158", 2400);
    await end();
    end = block(r, "e3-34");
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
    await r.pause(700);
    await r.focus(page.getByText("Identitas Pasien", { exact: true }).first(), "kartu Identitas", 2600);
    await end();
    end = block(r, "e3-35");
    await r.pause(900);
    await end();
  });
  finalize();
  padToLastEvent("ep3-pagi");
}

// ───────────────────────── tahap 2: Siti memperbaiki di SIMPUS (TULIS SIMPUS LOKAL) ─────────────────────────
// Diprobe 2026-12-18 (tanpa menulis): menu "Data Kunjungan" langsung di sidebar; Periode bawaan "Hari Ini" dan
// Status bawaan "Belum" -> pilih "Bulan Ini" dan "Semua". "Lihat Detail" membuka /kunjungan/<id>; tombol "Edit" di
// bawah halaman membuat seluruh detail bisa diubah; "Kirim" langsung memanggil kunjungandetail/submit (tanpa dialog)
// dengan isian lama yang sama + berat baru.
const li = (page, text) => page.locator("ul li:visible, [role=option]:visible").filter({ hasText: new RegExp(`^${text}$`) }).last();

async function filterKunjungan(r) {
  const { page } = r;
  await r.click(page.getByText("Hari Ini", { exact: true }).first(), "Periode");
  await r.click(page.getByText("Bulan Ini", { exact: true }).first(), "Bulan Ini");
  const terapkan = page.getByRole("button", { name: "Terapkan" });
  if (await terapkan.isVisible().catch(() => false)) await r.click(terapkan, "Terapkan");
  await settle(page);
  await r.click(page.getByText("Belum", { exact: true }).first(), "Status");
  await r.click(li(page, "Semua"), "Semua");
  await settle(page);
}

async function editBerat(r, key, ids) {
  const { page } = r;
  const b = (id) => (id ? block(r, id) : async () => {});
  const search = page.getByPlaceholder("Cari Pasien...");
  let end = b(ids.search);
  if (ids.filter) await filterKunjungan(r);
  await search.fill("");
  await r.type(search, RM[key], `Nomor RM ${key}`, 70);
  await page.keyboard.press("Enter");
  const row = page.getByRole("row").filter({ hasText: RM[key] }).first();
  await row.waitFor();
  await settle(page);
  if ((await page.getByRole("row").filter({ hasText: /P9999001/ }).count()) !== 1) throw new Error(`pencarian ${RM[key]}: bukan satu baris`);
  await end(300);

  end = b(ids.open);
  await r.click(row.getByText("Lihat Detail"), `Lihat Detail ${key}`);
  const beratLbl = page.getByText("Berat", { exact: true }).first();
  await beratLbl.waitFor({ timeout: 30000 });
  await settle(page);
  if (!(await page.getByText(RM[key], { exact: true }).count())) throw new Error(`detail bukan kunjungan ${RM[key]}`);
  const beratRow = beratLbl.locator("xpath=ancestor::*[contains(., 'kg')][1]");
  await r.focus(beratRow, `berat lama ${key}`, 2000);
  await end(300);

  const detailUrl = page.url();
  end = b(ids.edit);
  const edit = page.getByRole("button", { name: "Edit", exact: true });
  await edit.scrollIntoViewIfNeeded();
  await r.click(edit, `Edit ${key}`);
  const berat = page.locator('[name="berat"]');
  await berat.waitFor();
  await end(300);

  end = b(ids.type);
  await berat.scrollIntoViewIfNeeded();
  await r.click(berat, `kolom berat ${key}`);
  await berat.selectText();
  await page.keyboard.press("Backspace");
  await page.waitForTimeout(300);
  if ((await berat.inputValue()) !== "") { await berat.fill(""); console.warn(`${key}: kolom berat dikosongkan dengan fill`); }
  await r.type(berat, BB_BARU[key], `berat baru ${key}`, 140);
  if ((await berat.inputValue()) !== BB_BARU[key]) throw new Error(`berat ${key} terisi "${await berat.inputValue()}"`);
  const resp = page.waitForResponse((x) => x.url().includes("kunjungandetail/submit"));
  await r.click(page.getByRole("button", { name: "Kirim", exact: true }), `Kirim ${key}`);
  const body = await (await resp).text();
  if (!/berhasil|success|true/i.test(body)) throw new Error(`Kirim ${key}: ${body.slice(0, 160)}`);
  await page.waitForFunction(() => ![...document.querySelectorAll("button")].some((x) => x.innerText.trim() === "Kirim"), null, { timeout: 15000 })
    .catch(() => console.warn(`${key}: tombol Kirim masih tampil setelah simpan`));
  await settle(page);
  await end(300);

  end = b(ids.done);
  const baru = page.getByText("Berat", { exact: true }).first();
  if (!(await baru.waitFor({ timeout: 8000 }).then(() => true, () => false))) {
    console.warn(`${key}: halaman detail tidak tampil setelah Kirim, dibuka lagi`);
    r.mark(`${key}-muat-ulang`);
    await page.goto(detailUrl);
    await baru.waitFor({ timeout: 30000 });
    await settle(page);
  }
  await baru.scrollIntoViewIfNeeded();
  await r.focus(baru.locator("xpath=ancestor::*[contains(., 'kg')][1]"), `berat ${key} tersimpan`, 2000);
  await end();
}

async function stageSimpus() {
  const a = await recordClip("ep3-simpus", { start: `${SIMPUS_URL}/`, init: pageInit, setup: guards, deferEncode: true }, async (r) => {
    const { page } = r;
    await simpusLogin(page, akun.siti); // dipotong dari video: e3-37 mulai dari dasbor SIMPUS
    await page.getByText("Data Kunjungan", { exact: true }).first().waitFor({ timeout: 20000 });
    r.mark("dashboard");
    await r.pause(800);
    let end = block(r, "e3-37");
    await r.click(page.getByText("Data Kunjungan", { exact: true }).first(), "Data Kunjungan");
    await page.getByPlaceholder("Cari Pasien...").waitFor();
    await settle(page);
    r.mark("penuh-kunjungan");
    await end(300);
    await editBerat(r, "lestari", { search: "e3-38", filter: true, open: "e3-39", edit: "e3-40", type: "e3-41", done: "e3-42" });
    // Hendra: satu blok narasi untuk seluruh alurnya.
    r.mark("hendra");
    const end43 = block(r, "e3-43");
    await r.click(page.getByRole("button", { name: "Kembali" }).first(), "Kembali");
    await page.getByPlaceholder("Cari Pasien...").waitFor();
    await settle(page);
    const needFilter = !(await page.getByText("Bulan Ini", { exact: true }).first().isVisible().catch(() => false));
    await editBerat(r, "hendra", { filter: needFilter });
    await end43();
    r.mark("hendra-akhir");
  });
  a.finalize();
  padToLastEvent("ep3-simpus");
  postflightSimpus();
}

// ───────────────────────── tahap 4: sesudah malam kedua ─────────────────────────
async function stageSesudah() {
  const { popup, finalize } = await rinaSso("ep3-masuk2", null); // klip pembuka tidak dipakai di video
  await recordClip("ep3-sesudah", { page: popup }, async (r) => {
    const { page } = r;
    await page.getByText("Pasien CKG", { exact: true }).last().waitFor();
    await settle(page);
    let end = block(r, "e3-49");
    if (await page.getByText(/di luar batas wajar/).count()) throw new Error("banner masih tampil");
    await r.focus(page.getByRole("heading", { name: "Pasien CKG" }), "tanpa banner", 2400);
    await end();
    end = block(r, "e3-50");
    await r.click(page.getByTitle("Hapus filter tanggal"), "Hapus filter tanggal");
    const lRow = rowOf(page, NAMA.lestari);
    await lRow.waitFor();
    await settle(page);
    for (const t of ["Cocok", "Tergabung", "Terkirim ke ASIK"]) if (!(await lRow.getByText(t, { exact: true }).count())) throw new Error(`Lestari tanpa "${t}"`);
    if (await lRow.getByText(/batas wajar|Terdaftar di ASIK/).count()) throw new Error("Lestari masih bertanda lama");
    await r.focus(lRow.getByText("Cocok", { exact: true }), "Cocok Lestari", 1200);
    await r.focus(lRow.getByText("Tergabung", { exact: true }), "Tergabung Lestari", 1200);
    await r.focus(lRow.getByText("Terkirim ke ASIK", { exact: true }), "Terkirim Lestari", 1400);
    await end();
    end = block(r, "e3-51");
    await r.click(lRow.getByRole("link", { name: "Buka" }), "Lestari");
    const bbRow = fieldRow(page, "Berat Badan (Kg)");
    await bbRow.waitFor();
    await settle(page);
    if (await page.getByText(/^Nilai SIMPUS di luar batas wajar:/).count()) throw new Error("peringatan Lestari masih ada");
    if (!/:\s*60(\.0)?\b/.test(await bbRow.innerText())) throw new Error(`BB Lestari: ${await bbRow.innerText()}`);
    await bbRow.scrollIntoViewIfNeeded();
    await r.focus(bbRow, "BB 60 Lestari", 2400);
    await end();
    end = block(r, "e3-52");
    await openSync(r);
    const rows = page.getByRole("row");
    await rows.nth(2).waitFor();
    const top2 = `${await rows.nth(1).innerText()}\n${await rows.nth(2).innerText()}`;
    if (!new RegExp(NAMA.lestari, "i").test(top2) || !new RegExp(NAMA.hendra, "i").test(top2) || /ditahan/.test(top2))
      throw new Error(`dua sync teratas tidak sesuai naskah: ${top2.replace(/\s+/g, " ")}`);
    await r.focus(rows.nth(1), "sync baru 1", 1500);
    await r.focus(rows.nth(2), "sync baru 2", 1500);
    await end();
    end = block(r, "e3-53");
    await r.click(nav(page, "Analisis Konflik"), "Analisis Konflik");
    await page.getByRole("columnheader", { name: "Pasien terdampak" }).waitFor();
    await settle(page);
    if (await page.getByText(/Perhitungan pertama/).count()) throw new Error("cache dingin (report.warm_one)");
    if (await rowOf(page, "Berat Badan (Kg)").count()) throw new Error("baris BB masih ada di Analisis Konflik");
    await r.focus(rowOf(page, "Pengukuran Tinggi Badan (cm)"), "tinggal TB", 2400);
    r.mark("penuh-akhir");
    await end(1200);
  });
  finalize();
  padToLastEvent("ep3-sesudah");
}

// ───────────────────────── jalankan ─────────────────────────
preflight();
const LOG = workerLog();
const logStart = fs.statSync(LOG).size;
try {
  if (STAGE === "pagi") await stagePagi();
  if (STAGE === "simpus") await stageSimpus();
  if (STAGE === "sesudah") await stageSesudah();
} finally {
  await closeBrowser();
  scheduleCheck();
  checkTasks(LOG, logStart);
  if (checkAttempts.length) die(`percobaan "Cek kredensial" diblokir: ${checkAttempts.join(", ")}`);
  if (hostsOut.size) console.log(`host luar yang diminta halaman: ${[...hostsOut].join(", ")}`);
  const forbidden = [...hostsOut].filter((h) => /kemkes|bpjs|satusehat|pcare|dukcapil/i.test(h));
  if (forbidden.length) die(`permintaan ke host terlarang: ${forbidden.join(", ")}`);
  if (blockedExternal.length) die(`permintaan ke layanan luar diblokir: ${blockedExternal.join(", ")}`);
  console.log("permintaan layanan luar yang diblokir: 0; percobaan Cek kredensial: 0");
}
console.log(`selesai: tahap ${STAGE}`);
