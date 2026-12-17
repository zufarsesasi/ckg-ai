// Ep. 3 — Konflik dan Nilai di Luar Batas Wajar (rancangan §2, case 3.1–3.5).
// STATUS: DRAFT Phase A, belum pernah dijalankan. Locator SIMPUS untuk Edit Data Anamnesis belum diprobe (lihat TODO).
//
// Pakai (urutan wajib, lihat record/seed_ep3_design.md):
//   1. node record/ep3.mjs pagi      Rina via SSO: klip ep3-masuk + ep3-pagi       (keadaan: akhir Ep. 2 + seed_ep3.py warm)
//   2. node record/ep3.mjs simpus    Siti di SIMPUS: BB Lestari 6->60, Hendra 7->72 (TULIS SIMPUS LOKAL)
//   3. seed_ep3.py sukamaju-koreksi  "malam kedua" (tanpa ASIK)
//   4. node record/ep3.mjs sesudah   Rina via SSO: klip ep3-sesudah
// Mark per blok narasi: "<id>" di awal dan "<id>-akhir" di akhir; src/episodes/ep3.tsx memotong klip dengan mark ini.
// Tiap blok ditahan minimal sepanjang narasinya (public/narasi/ep3/durasi.json), jadi buat narasi dulu.
//
// Keamanan (rancangan §5.1): tidak ada permintaan ke ASIK. Tidak ada tombol aksi yang diklik (petugas memang
// tidak punya). Proksi SIMPUS ke SatuSehat/BPJS diblokir oleh lib.mjs; pasien dicari lewat Nomor RM saja,
// tidak pernah NIK / "Get IHS"; "Batal Antrian" tidak pernah diklik. Logo Demak dicatat sebagai region blur.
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
const RM = { lestari: simpus.pasien.lestari.nomor_rm, hendra: simpus.pasien.hendra.nomor_rm };
const NAMA = { lestari: simpus.pasien.lestari.nama, hendra: simpus.pasien.hendra.nama, sumarni: simpus.pasien.sumarni.nama };
const BB_BARU = { lestari: "60", hendra: "72" };

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const sh = (cmd, args) => execFileSync(cmd, args, { encoding: "utf8" }).trim();
const redis = (...a) => sh("docker", ["exec", "ckg-ai-redis-1", "redis-cli", ...a]);
const psql = (sql) => sh("docker", ["exec", "ckg-ai-postgres-1", "psql", "-U", "ckg", "-d", "ckg_video", "-Atc", sql]);
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };
const PK = "(SELECT id FROM puskesmas WHERE simpus_puskesmas_id = 30)";

function workerLog() {
  const pid = sh("pgrep", ["-o", "-f", "celery -A app.celery_app.celery_app worker"]);
  return fs.readlinkSync(`/proc/${pid}/fd/1`);
}

function preflight() {
  if (STAGE !== "simpus") {
    // SSO Rina bisa memicu asik_alamat.autofill (bila alamat default kosong); cache wilayah dingin = unduh dari ASIK.
    for (const lv of ["province", "city", "district", "subdistrict"]) {
      const ttl = Number(redis("ttl", `asik:teritorial:v1:${lv}`));
      if (!(ttl > 86400)) die(`cache wilayah ASIK ${lv} TTL=${ttl} (harus > 1 hari)`);
    }
    // Pasien CKG memakai tanggal hari ini sebagai filter bawaan di sesi baru (klip sesudah membuka daftar itu).
    const tgl = psql(`SELECT string_agg(DISTINCT filter_date::text, ',') FROM patients WHERE puskesmas_id = ${PK}`);
    const today = sh("date", ["+%F"]);
    if (STAGE === "sesudah" && tgl !== today) die(`tanggal kunjungan ${tgl} bukan hari ini (${today}): klip sesudah butuh filter tanggal lain`);
  }
  if (redis("llen", "celery") !== "0") die("antrean celery tidak kosong");
  if (psql("SELECT count(*) FROM cron_configs WHERE enabled") !== "0") die("ada jadwal aktif di ckg_video");
  const impl = Number(psql(`SELECT count(*) FROM patients WHERE puskesmas_id = ${PK} AND implausible_fields IS NOT NULL`));
  const pkId = psql(`SELECT id FROM puskesmas WHERE simpus_puskesmas_id = 30`);
  if (!pkId) die("Puskesmas Sukamaju belum ada di ckg_video (Ep. 1)");
  if (STAGE === "pagi") {
    if (impl !== 2) die(`harus 2 pasien di luar batas wajar (Lestari, Hendra), ada ${impl}: jalankan seed_video.py sukamaju-malam / seed_ep3.py hapus`);
    // Cache dingin = endpoint mengirim report.warm_one ke worker; harus sudah dihangatkan (seed_ep3.py warm).
    if (redis("exists", `merge:conflicts:summary:puskesmas:${pkId}`) !== "1") die("cache Analisis Konflik dingin: jalankan seed_ep3.py warm");
  }
  if (STAGE === "sesudah") {
    if (impl !== 0) die(`masih ${impl} pasien di luar batas wajar: jalankan seed_ep3.py sukamaju-koreksi`);
    if (redis("exists", `merge:conflicts:summary:puskesmas:${pkId}`) !== "1") die("cache Analisis Konflik dingin: seed_ep3.py warm");
  }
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
}

function scheduleCheck() {
  const cek = execFileSync(path.join(REPO, "backend/.venv/bin/python"), [path.join(HERE, "seed_video.py"), "cek"],
    { encoding: "utf8", env: { ...process.env, DATABASE_URL: DB_URL } });
  if (!cek.includes("Jadwal aktif di seluruh DB: 0")) die("seed_video.py cek: ada jadwal aktif");
}

// ───────────────────────── bantuan per blok narasi (sama dengan ep1.mjs) ─────────────────────────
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
const captchaHook = () => {
  const f = CanvasRenderingContext2D.prototype.fillText;
  window.__cap = [];
  CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { window.__cap.push(String(t)); return f.call(this, t, ...a); };
};

/** Login SIMPUS (captcha kanvas dibaca dari hook). Dipotong dari video kecuali di klip Siti. */
async function simpusLogin(r, cred) {
  const { page } = r;
  await r.region(page.locator('img[src*="logo_demak"]').locator("visible=true").first(), "logo-login");
  await r.region(page.getByText(/Kabupaten Demak/), "footer-login");
  await r.type(page.locator('input[name="username"]'), cred.username, "username");
  await r.typeSecret(page.locator('input[name="password"]'), cred.password, "password");
  const cap = (await page.evaluate(() => window.__cap)).slice(-6).join("");
  await r.type(page.locator('input[name="captcha"]'), cap, "captcha", 110);
  await r.click(page.getByRole("button", { name: "Login" }), "Login");
  r.mark("login-klik");
  await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 20000 });
  await page.waitForLoadState("networkidle");
  await r.region(page.locator('img[src*="logo_demak"]').locator("visible=true").first(), "logo-header");
  r.mark("dashboard");
}

/** Klip pendek SIMPUS sebagai Rina -> klik menu CKG Bot -> kembalikan tab baru (SSO). */
async function rinaSso(clipName, markId) {
  let popup;
  const a = await recordClip(clipName, { start: `${SIMPUS_URL}/`, init: captchaHook, keepOpen: true, deferEncode: true }, async (r) => {
    const { page } = r;
    await simpusLogin(r, akun);
    const menu = page.getByText("CKG Bot", { exact: true });
    await menu.waitFor();
    await r.pause(11000); // nbf token SIMPUS beberapa detik setelah login (dipotong dari video)
    const end = markId ? block(r, markId) : null;
    await r.focus(menu, "menu CKG Bot", 900);
    const pp = page.waitForEvent("popup");
    await r.click(menu, "CKG Bot");
    popup = await pp;
    if (end) await end(-400); else await r.pause(300);
  });
  await popup.waitForURL(/\/patients/, { timeout: 30000 });
  await popup.waitForLoadState("networkidle");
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
    const bbRow = page.getByText("Berat Badan (Kg)", { exact: true }).first(); // exact: bukan paragraf peringatan
    await r.focus(bbRow, "BB 6 Lestari", 2600);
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
    await r.click(page.getByRole("link", { name: "Kembali" }), "Kembali");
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
    await ok(page, "Konflik Data");
    await r.focus(page.getByText(/^Nilai sumber \(7(\.0)?\) di luar batas wajar/), "alasan Hendra", 2600);
    await end();
    end = block(r, "e3-17");
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
    await r.pause(700);
    await r.focus(page.getByText(/^Nilai SIMPUS di luar batas wajar:/), "peringatan Hendra", 2200);
    await end();

    // Progress Sync: create Lestari "Berhasil", form terisi kurang satu (Gizi ditahan, tanpa keterangan).
    end = block(r, "e3-23");
    await r.click(page.getByRole("button", { name: "Jobs" }), "Jobs");
    await r.click(nav(page, "Progress Sync"), "Progress Sync");
    await rowOf(page, NAMA.lestari).waitFor();
    await page.waitForLoadState("networkidle");
    await end(300);
    end = block(r, "e3-24");
    const lRow = rowOf(page, NAMA.lestari);
    const forms = lRow.getByText(/^\d+\/\d+/);
    const [done, total] = (await forms.innerText()).match(/(\d+)\/(\d+)/).slice(1).map(Number);
    if (total - done !== 1) throw new Error(`Form terisi Lestari ${done}/${total}: narasi "kurang satu" tidak benar`);
    await r.focus(lRow.getByText("Berhasil"), "Berhasil Lestari", 1300);
    await r.focus(forms, "form terisi Lestari", 2600);
    await end();

    // 3.1 Analisis Konflik: agregat per pertanyaan, tanpa nama pasien.
    end = block(r, "e3-25");
    await r.click(nav(page, "Analisis Konflik"), "Analisis Konflik");
    await page.getByRole("columnheader", { name: "Affected Patients" }).waitFor();
    await page.waitForLoadState("networkidle");
    if (await page.getByText("Loading conflict analysis…").count()) throw new Error("cache dingin (report.warm_one)");
    await end(300);
    const tb = rowOf(page, "Pengukuran Tinggi Badan (cm)");
    const bb = rowOf(page, "Berat Badan (Kg)");
    end = block(r, "e3-26");
    await r.focus(page.getByRole("table"), "tabel konflik", 2600);
    await end();
    end = block(r, "e3-27");
    await r.focus(page.getByRole("columnheader", { name: "Affected Patients" }), "kolom jumlah", 2200);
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
}

// ───────────────────────── tahap 2: Siti memperbaiki di SIMPUS (TULIS SIMPUS LOKAL) ─────────────────────────
// TODO(Phase B, probe dulu tanpa merekam): (a) menu Poli > Data Kunjungan tersedia untuk role 21;
// (b) Periode "Hari Ini" memuat kunjungan tanggal Ep. 2 (bila tidak, pilih periode lain); (c) letak tombol Edit
// di kartu Data Anamnesis dan apakah Simpan memunculkan dialog konfirmasi; (d) nama input berat = "berat"
// (dari tmp/ep2probe/full.mjs); (e) tidak ada permintaan ke proksi SatuSehat/PCare saat Simpan.
async function editBerat(r, key, ids) {
  const { page } = r;
  const search = page.getByPlaceholder("Cari Pasien...");
  let end = ids.search ? block(r, ids.search) : null;
  await search.fill("");
  await r.type(search, RM[key], `Nomor RM ${key}`, 70);
  const row = page.getByRole("row").filter({ hasText: RM[key] }).first();
  await row.waitFor();
  if (end) await end(300);

  end = ids.open ? block(r, ids.open) : null;
  await r.click(row.getByText(NAMA[key]).first(), `kunjungan ${key}`);
  const anam = page.locator("div").filter({ has: page.getByText("Data Anamnesis", { exact: true }) })
    .filter({ has: page.getByRole("button", { name: "Edit" }) }).last();
  await anam.waitFor();
  await page.waitForLoadState("networkidle");
  if (end) {
    await r.focus(page.getByText("Berat", { exact: true }).first(), `berat lama ${key}`, 2000);
    await end(300);
  }

  end = block(r, ids.edit);
  await r.click(anam.getByRole("button", { name: "Edit" }), `Edit ${key}`);
  const berat = page.locator('[name="berat"]');
  await berat.waitFor();
  if (ids.type) { await end(300); end = block(r, ids.type); }
  await berat.fill("");
  await r.type(berat, BB_BARU[key], `berat baru ${key}`, 140);
  await r.click(page.getByRole("button", { name: "Simpan", exact: true }), `Simpan ${key}`);
  // TODO(Phase B): dialog konfirmasi? (mis. tombol "Ya"/"OK") — tangani di sini bila muncul.
  await page.waitForFunction(() => ![...document.querySelectorAll("button")].some((b) => b.innerText.trim() === "Simpan"), null, { timeout: 15000 });
  await page.waitForLoadState("networkidle");
  if (ids.done) { await end(300); end = block(r, ids.done); }
  await r.focus(page.getByText("Berat", { exact: true }).first(), `berat ${key} tersimpan`, 2000);
  await end();
}

async function stageSimpus() {
  await recordClip("ep3-simpus", { start: `${SIMPUS_URL}/`, init: captchaHook }, async (r) => {
    const { page } = r;
    await simpusLogin(r, akun.siti); // dipotong dari video: e3-37 mulai dari dasbor SIMPUS
    await r.pause(800);
    let end = block(r, "e3-37");
    await r.click(page.getByText("Poli", { exact: true }).first(), "Poli");
    await r.click(page.getByText("Data Kunjungan", { exact: true }).first(), "Data Kunjungan");
    await page.getByPlaceholder("Cari Pasien...").waitFor();
    await page.waitForLoadState("networkidle");
    await end(300);
    await editBerat(r, "lestari", { search: "e3-38", open: "e3-39", edit: "e3-40", type: "e3-41", done: "e3-42" });
    // Hendra: satu blok, cuplikan cepat (cari + buka dipotong; hanya Edit -> ketik -> simpan yang tampil).
    await page.goBack();
    await page.getByPlaceholder("Cari Pasien...").waitFor();
    await editBerat(r, "hendra", { edit: "e3-43" });
  });
}

// ───────────────────────── tahap 4: sesudah malam kedua ─────────────────────────
async function stageSesudah() {
  const { popup, finalize } = await rinaSso("ep3-masuk2", null); // klip pembuka tidak dipakai di video
  await recordClip("ep3-sesudah", { page: popup }, async (r) => {
    const { page } = r;
    await rowOf(page, NAMA.lestari).waitFor();
    let end = block(r, "e3-49");
    if (await page.getByText(/di luar batas wajar/).count()) throw new Error("banner masih tampil");
    await r.focus(page.getByText("Pasien CKG", { exact: true }).last(), "tanpa banner", 2400);
    await end();
    end = block(r, "e3-50");
    const lRow = rowOf(page, NAMA.lestari);
    await r.focus(lRow.getByText("Cocok", { exact: true }), "Cocok Lestari", 1400);
    await r.focus(lRow.getByText("Tergabung", { exact: true }), "Tergabung Lestari", 1400);
    await end();
    end = block(r, "e3-51");
    await r.click(lRow.getByRole("link", { name: "Buka" }), "Lestari");
    const bbRow = fieldRow(page, "Berat Badan (Kg)");
    await bbRow.waitFor();
    if (await page.getByText(/^Nilai SIMPUS di luar batas wajar:/).count()) throw new Error("peringatan Lestari masih ada");
    await bbRow.scrollIntoViewIfNeeded();
    await r.focus(bbRow, "BB 60 Lestari", 2400);
    await end();
    end = block(r, "e3-52");
    await r.click(page.getByRole("button", { name: "Jobs" }), "Jobs");
    await r.click(nav(page, "Progress Sync"), "Progress Sync");
    const top = page.getByRole("row").nth(1);
    await top.waitFor();
    await r.focus(top, "sync baru", 2400);
    await end();
    end = block(r, "e3-53");
    await r.click(nav(page, "Analisis Konflik"), "Analisis Konflik");
    await page.getByRole("columnheader", { name: "Affected Patients" }).waitFor();
    if (await rowOf(page, "Berat Badan (Kg)").count()) throw new Error("baris BB masih ada di Analisis Konflik");
    await r.focus(rowOf(page, "Pengukuran Tinggi Badan (cm)"), "tinggal TB", 2400);
    await end();
  });
  finalize();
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
  if (blockedExternal.length) die(`permintaan ke layanan luar diblokir: ${blockedExternal.join(", ")}`);
  console.log("permintaan layanan luar yang diblokir: 0");
}
console.log(`selesai: tahap ${STAGE}`);
