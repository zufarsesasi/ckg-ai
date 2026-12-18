// Ep. 2 — bagian SIMPUS (rancangan §2, case 2.1): perawat Siti Rahmawati (role 21) mencatat kunjungan CKG.
// Pakai: node record/ep2_simpus.mjs   (buat narasi dulu: npm run narasi -- ep2; blok ditahan sepanjang narasinya)
//
// Dua klip, satu sesi browser:
//   ep2-simpus        : login Siti, lalu kunjungan Bapak Darmawan direkam penuh dengan tempo narasi (e2-02 .. e2-15).
//                       Pendaftaran (Nomor RM, Poli Umum, centang Cek Kesehatan Gratis) → Data Antrian → Proses
//                       Antrian → Skrining ILP → Anamnesis (tanda vital) → Detail Kunjungan (lingkar perut, Z00.0) → Kirim.
//   ep2-simpus-cepat  : empat pasien lain dengan alur yang sama tanpa jeda (Sumarni TB 158, Fajar, Lestari BB 6,
//                       Hendra BB 7). src/episodes/ep2.tsx memakai potongan pendeknya (mark "<pasien>-…"); Ep. 3 bisa
//                       memotong "lestari-berat" / "hendra-berat" dari klip yang sama.
//
// Keamanan (rancangan §5.1, §5.4):
// - Hanya SIMPUS lokal, hanya Puskesmas Sukamaju (fiktif, id 30). Tidak menulis apa pun ke ckg_video.
// - Pasien dicari lewat Nomor RM P9999001.N, tidak pernah lewat NIK, "Get IHS", atau "Batal Antrian".
// - Rute proksi SatuSehat/BPJS diblokir oleh lib.mjs; setiap permintaan ke host luar dicatat, dan rekaman
//   dinyatakan gagal bila ada yang diblokir atau ada host kemkes/bpjs/satusehat.
// - Logo Kabupaten Demak (header + login) dan teks "Kabupaten Demak" disamarkan DI HALAMAN lewat CSS (ikut
//   bergulir bersama halaman Anamnesis/Kunjungan yang panjang), jadi frame mentah pun sudah tersamar.
// - Password Siti diketik dengan typeSecret (tidak masuk log klip).
// Lima kunjungan yang dibuat DIBIARKAN di SIMPUS: fase B (seed_video.py sukamaju-malam) menariknya.
// Hapus dengan: python3 record/hapus_simpus.py --kunjungan-saja --tanggal <tanggal rekam>
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { SIMPUS_URL, blockedExternal, closeBrowser, recordClip } from "./lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const akun = JSON.parse(fs.readFileSync(path.join(HERE, ".akun-simpus.json"), "utf8")).siti;
const manifest = JSON.parse(fs.readFileSync(path.join(HERE, ".dibuat-simpus.json"), "utf8"));
const durasi = JSON.parse(fs.readFileSync(path.join(HERE, "../public/narasi/ep2/durasi.json"), "utf8"));
const PID = manifest.puskesmas.id;
const TODAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(new Date());

// Nilai dari seed_simpus.py PASIEN (Lestari BB 6 dan Hendra BB 7 sengaja salah ketik, rancangan §3.4).
const PASIEN = [
  { key: "darmawan", sys: "120", dia: "80", tb: "165", bb: "68", lp: "85" },
  { key: "sumarni", sys: "130", dia: "85", tb: "158", bb: "55", lp: "82" },
  { key: "fajar", sys: "118", dia: "76", tb: "170", bb: "62", lp: "76" },
  { key: "lestari", sys: "115", dia: "75", tb: "155", bb: "6", lp: "80" },
  { key: "hendra", sys: "135", dia: "85", tb: "168", bb: "7", lp: "90" },
].map((p) => ({ ...p, rm: manifest.pasien[p.key].nomor_rm, nama: manifest.pasien[p.key].nama }));
if (!PASIEN.every((p) => /^P9999001\.\d+$/.test(p.rm))) throw new Error("Nomor RM bukan milik Puskesmas Sukamaju fiktif");

// ───────────────────────── pemeriksaan sebelum/sesudah ─────────────────────────
const die = (m) => { console.error(`BERHENTI: ${m}`); process.exit(1); };
/** SQL baca ke SIMPUS lokal lewat helper seeder (password root tetap di dalam kontainer). */
const simpusSql = (q) => JSON.parse(execFileSync("python3", ["-c",
  "import json,sys; sys.path.insert(0, sys.argv[1]); from _simpus_db import sql; print(json.dumps(sql(sys.argv[2])))", HERE, q],
  { encoding: "utf8" }));

function preflight() {
  // Seeder idempoten: menegaskan lagi telepon/id_desa/id_pegawai pasien yang diubah formulir Pendaftaran.
  execFileSync("python3", [path.join(HERE, "seed_simpus.py")], { stdio: ["ignore", "ignore", "inherit"] });
  const n = simpusSql(`SELECT COUNT(*) FROM transaksi_kunjungan WHERE id_puskesmas = ${PID} AND DATE(created_at) = '${TODAY}';`)[0][0];
  const a = simpusSql(`SELECT COUNT(*) FROM transaksi_antrian WHERE id_puskesmas = ${PID} AND tanggal_periksa = '${TODAY}';`)[0][0];
  if (n !== "0" || a !== "0")
    die(`sudah ada ${n} kunjungan / ${a} antrian Sukamaju tanggal ${TODAY}: python3 record/hapus_simpus.py --kunjungan-saja --tanggal ${TODAY}`);
  for (const id of ["e2-02", "e2-15"]) if (durasi[id] === undefined) die(`narasi ${id} belum dibuat: npm run narasi -- ep2`);
}

function postflight() {
  const rows = simpusSql(`SELECT p.nomor_rm, k.is_ckg, k.is_terlayani, km.berat, km.tinggi, km.lingkar_perut, km.systole, km.diastole
    FROM transaksi_kunjungan k JOIN master_pasien p ON p.id = k.id_pasien
    LEFT JOIN transaksi_kunjungan_pemeriksaan km ON km.id_kunjungan = k.id
    WHERE k.id_puskesmas = ${PID} AND DATE(k.created_at) = '${TODAY}' ORDER BY p.nomor_rm;`);
  console.table(rows.map(([rm, ckg, lay, bb, tb, lp, sys, dia]) => ({ rm, ckg, lay, bb, tb, lp, sys, dia })));
  const bad = [];
  if (rows.length !== 5) bad.push(`${rows.length} kunjungan (harus 5)`);
  for (const p of PASIEN) {
    const r = rows.find((x) => x[0] === p.rm);
    if (!r) { bad.push(`${p.nama}: tidak ada`); continue; }
    const [, ckg, lay, bb, tb, lp, sys, dia] = r;
    if (ckg !== "1" || lay !== "1") bad.push(`${p.nama}: is_ckg=${ckg} is_terlayani=${lay}`);
    for (const [k, got, want] of [["BB", bb, p.bb], ["TB", tb, p.tb], ["LP", lp, p.lp], ["sistol", sys, p.sys], ["diastol", dia, p.dia]])
      if (Number(got) !== Number(want)) bad.push(`${p.nama}: ${k} ${got} (harus ${want})`);
  }
  if (bad.length) die(`hasil di SIMPUS tidak sesuai: ${bad.join("; ")}`);
  console.log(`SIMPUS: 5 kunjungan CKG terlayani tanggal ${TODAY} (dibaca ckgpull: is_ckg=1, is_terlayani=1)`);
}

// ───────────────────────── skrip halaman (sebelum skrip SIMPUS) ─────────────────────────
const pageInit = () => {
  // Captcha SIMPUS digambar di canvas: catat hurufnya agar bisa diketik seperti aslinya.
  const f = CanvasRenderingContext2D.prototype.fillText;
  window.__cap = [];
  CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { window.__cap.push(String(t)); return f.call(this, t, ...a); };
  // Samarkan logo Kabupaten Demak dan teks instansinya di halaman (rancangan §5.4).
  const css = 'img[src*="logo_demak"]{filter:blur(9px) saturate(.4)!important}.__vblur{filter:blur(6px)!important}';
  const apply = () => {
    if (document.head && !document.getElementById("__vb")) {
      const s = document.createElement("style");
      s.id = "__vb";
      s.textContent = css;
      document.head.appendChild(s);
    }
    const it = document.evaluate("//text()[contains(., 'Kabupaten Demak') or contains(., 'KABUPATEN DEMAK')]", document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null);
    for (let i = 0; i < it.snapshotLength; i++) it.snapshotItem(i).parentElement?.classList.add("__vblur");
  };
  new MutationObserver(apply).observe(document, { childList: true, subtree: true, characterData: true });
};

// ───────────────────────── bantuan ─────────────────────────
/** Mulai blok narasi `id`; kembalikan penutup yang menahan layar sampai narasinya selesai. */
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
const li = (page, text) => page.locator("ul li:visible", { hasText: text }).first();
const settle = async (page) => { await page.waitForLoadState("networkidle"); await page.waitForTimeout(700); };

/**
 * Satu kunjungan, Pendaftaran sampai Kirim. `r` = perekam; `b(id)` membuka blok narasi (atau no-op di bagian cepat);
 * `slow` = gerakan kursor dan ketikan terlihat (pasien pertama); kalau tidak, isian sekunder diisi langsung.
 */
async function kunjungan(r, p, b, slow) {
  const { page } = r;
  const type = (loc, text, label) => r.type(loc, text, label, slow ? 65 : 25);
  const pick = async (field, option, label) => {
    await r.click(page.locator(`[name="${field}"]`), label);
    await r.click(li(page, option), option);
  };
  const m = (n) => r.mark(`${p.key}-${n}`);

  // Pendaftaran
  let end = b("e2-03");
  m("daftar");
  await r.click(page.getByText("Pendaftaran", { exact: true }).first(), "menu Pendaftaran");
  await page.waitForURL(/\/pendaftaran/);
  await settle(page);
  r.mark(`penuh-daftar-${p.key}`);
  await type(page.locator('[name="nomor_rm"]'), p.rm, "Nomor RM");
  await page.waitForFunction(() => document.querySelector('[name="nama_lengkap"]')?.value, null, { timeout: 15000 });
  await end();

  end = b("e2-04");
  if (slow) await r.focus(page.getByText(`${p.nama} (NIK`, { exact: false }).first(), "data pasien", 1600);
  await pick("jenis_kunjungan", "Kunjungan Sakit", "Jenis Kunjungan");
  await pick("id_poli", "Poli Umum", "Poli Tujuan");
  await page.waitForFunction(() => document.querySelector('[name="jadwal_praktek"]'), null, { timeout: 10000 });
  await page.waitForTimeout(800);
  if (slow) await r.focus(page.getByText(/dr\. Hana Pratiwi/).first(), "Jadwal Praktek", 1300);
  await end();

  end = b("e2-05");
  const ckg = page.locator('[name="is_ckg"]');
  if (!(await ckg.isChecked())) await r.click(ckg, "Cek Kesehatan Gratis");
  if (!(await ckg.isChecked())) throw new Error("centang Cek Kesehatan Gratis tidak aktif");
  m("ckg");
  if (slow) await r.focus(page.getByText("Kunjungan CKG", { exact: true }).locator(".."), "kotak Kunjungan CKG", 2200);
  await end();

  end = b("e2-06");
  await r.click(page.getByRole("button", { name: "Simpan", exact: true }), "Simpan pendaftaran");
  await page.getByText("Nomor RM Anda").waitFor({ timeout: 15000 });
  await r.pause(slow ? 1500 : 1200);
  await r.click(page.getByRole("button", { name: "OK", exact: true }), "OK");
  // Sekali terlihat halaman SIMPUS kosong setelah OK di bagian cepat: muat ulang bila menu samping hilang.
  const menuAntrian = page.getByText("Data Antrian", { exact: true }).first();
  if (!(await menuAntrian.waitFor({ timeout: 8000 }).then(() => true, () => false))) {
    console.warn(`${p.nama}: halaman kosong setelah OK pendaftaran, dimuat ulang`);
    r.mark(`${p.key}-muat-ulang`);
    await page.reload();
    await settle(page);
    await menuAntrian.waitFor({ timeout: 20000 });
  }
  await end();

  // Data Antrian → Proses
  end = b("e2-07");
  await r.click(page.getByText("Data Antrian", { exact: true }).first(), "menu Data Antrian");
  await settle(page);
  r.mark(`penuh-antrian-${p.key}`);
  await r.click(page.getByRole("cell", { name: p.nama }).first(), `antrian ${p.nama}`);
  await r.click(page.getByRole("button", { name: "Proses Antrian" }), "Proses Antrian");
  await r.click(page.getByRole("button", { name: "Proses", exact: true }), "konfirmasi Proses");
  await page.waitForURL(/\/skrining_ilp\/\d+/, { timeout: 15000 });
  await settle(page);
  r.mark(`penuh-skrining-${p.key}`);
  await end(300);

  end = b("e2-08");
  if (slow) await r.focus(page.getByText(/skrining hipertensi/i).locator("visible=true").first(), "daftar skrining", 2000).catch(() => console.warn("sorotan skrining dilewati"));
  await r.click(page.getByRole("button", { name: "Ke Anamnesis" }), "Ke Anamnesis");
  await page.waitForURL(/\/anamnesis\/\d+/);
  await settle(page);
  r.mark(`penuh-anamnesis-${p.key}`);
  await end(300);

  // Anamnesis
  end = b("e2-09");
  m("anamnesis");
  await pick("id_petugas_anamnesis", "Siti Rahmawati", "Petugas Anamnesis");
  await pick("kesadaran", "Compos mentis", "Kesadaran");
  await r.click(page.getByPlaceholder("Pilih Keluhan Utama"), "Keluhan");
  await page.keyboard.type("Lelah", { delay: slow ? 70 : 20 });
  await r.click(page.getByText("Lelah", { exact: true }).last(), "Lelah");
  if (slow) await type(page.locator('[name="anamnesa"]'), "Cek Kesehatan Gratis, pasien merasa sehat", "Anamnesa");
  else await page.fill('[name="anamnesa"]', "Cek Kesehatan Gratis, pasien merasa sehat");
  await end(300);

  end = b("e2-10");
  m("vital");
  await type(page.locator('[name="systole"]'), p.sys, "Systole");
  await type(page.locator('[name="diastole"]'), p.dia, "Diastole");
  for (const [k, v] of [["denyut_jantung", "80"], ["suhu_badan", "36.5"], ["respiration_rate", "20"]]) {
    if (slow) await type(page.locator(`[name="${k}"]`), v, k);
    else await page.fill(`[name="${k}"]`, v);
  }
  m("tinggi");
  await type(page.locator('[name="tinggi"]'), p.tb, "Tinggi");
  m("tinggi-akhir");
  m("berat");
  await type(page.locator('[name="berat"]'), p.bb, "Berat");
  await r.focus(page.locator('[name="berat"]'), "nilai Berat", slow ? 1000 : 1400);
  m("berat-akhir");
  await end();

  end = b("e2-11");
  await r.click(page.getByRole("button", { name: "Simpan", exact: true }), "Simpan anamnesis");
  await page.getByText("Ke Kunjungan").waitFor();
  await page.waitForFunction(() => ![...document.querySelectorAll("button")].some((x) => x.innerText.trim() === "Simpan"), null, { timeout: 15000 });
  if (slow) await r.pause(900);
  await r.click(page.getByRole("button", { name: "Ke Kunjungan" }), "Ke Kunjungan");
  await page.waitForURL(/\/kunjungan\/\d+/);
  await settle(page);
  r.mark(`penuh-kunjungan-${p.key}`);
  await end(300);

  // Detail Kunjungan
  end = b("e2-12");
  m("lingkar");
  await type(page.locator('[name="lingkar_perut"]'), p.lp, "Lingkar Perut");
  await end();

  end = b("e2-13");
  await r.click(page.getByPlaceholder("Cari Kode Diagnosa / Nama Diagnosa"), "Cari Diagnosa");
  await page.keyboard.type("Z00.0", { delay: slow ? 90 : 25 });
  await r.click(page.getByText("General medical examination", { exact: true }).first(), "Z00.0");
  if (slow) await r.focus(page.getByRole("cell", { name: "Z00.0", exact: true }).first(), "diagnosis ditambahkan", 1300);
  await end();

  end = b("e2-14");
  await r.click(page.getByText("Tidak ada BMHP yang digunakan", { exact: true }).last(), "BMHP");
  await r.click(page.getByText("Komunikasi, Informasi & Edukasi (KIE)", { exact: true }).last(), "Asuhan KIE");
  // Select Jenis Perawatan / Status Pulang: input-nya tertutup komponen, jadi kursor ke label lalu klik paksa.
  for (const [label, option] of [["Jenis Perawatan", "Rawat Jalan"], ["Status Pulang", "Berobat Jalan"]]) {
    const lab = page.getByText(label, { exact: true }).last();
    await r.moveTo(lab, label);
    await lab.locator("xpath=following::input[1]").click({ force: true });
    await r.click(li(page, option), option);
  }
  if (slow) await r.focus(page.getByText("dr. Hana Pratiwi", { exact: true }).last(), "Pemeriksa", 1000);
  m("kirim");
  const resp = page.waitForResponse((x) => x.url().includes("kunjungandetail/submit"));
  await r.click(page.getByRole("button", { name: "Kirim", exact: true }), "Kirim");
  const body = await (await resp).text();
  if (!/berhasil|success|true/i.test(body)) throw new Error(`Kirim ${p.nama}: ${body.slice(0, 160)}`);
  await page.getByText(/berhasil disimpan/i).first().waitFor({ timeout: 10000 }).catch(() => {});
  await end(300);

  end = b("e2-15");
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
  r.mark(`penuh-selesai-${p.key}`);
  await r.pause(slow ? 1200 : 600);
  if (slow) await r.focus(page.getByText("Kunjungan CKG", { exact: true }).first().locator(".."), "tanda Kunjungan CKG", 2600);
  m("akhir");
  await end(900);
}

// ───────────────────────── rekaman ─────────────────────────
preflight();
const hostsOut = new Set();
const watchHosts = (page) =>
  page.context().on("request", (req) => {
    const u = new URL(req.url());
    if (!/^(https?|wss?):$/.test(u.protocol)) return;
    if (!/^(sidak\.test|localhost|127\.0\.0\.1)$/.test(u.hostname)) hostsOut.add(u.hostname);
  });

let a;
try {
  a = await recordClip("ep2-simpus", { start: `${SIMPUS_URL}/`, init: pageInit, setup: watchHosts, keepOpen: true, deferEncode: true }, async (r) => {
    const { page } = r;
    await page.locator('input[name="username"]').waitFor();
    await r.pause(600);
    r.mark("awal");

    let end = block(r, "e2-02");
    await r.type(page.locator('input[name="username"]'), akun.username, "username");
    await r.typeSecret(page.locator('input[name="password"]'), akun.password, "password");
    const cap = (await page.evaluate(() => window.__cap)).slice(-6).join("");
    await r.type(page.locator('input[name="captcha"]'), cap, "captcha", 110);
    await r.click(page.getByRole("button", { name: "Login" }), "Login");
    await page.waitForURL((u) => !/\/login\/?$/.test(u.pathname) && u.pathname !== "/", { timeout: 20000 }).catch(() => {});
    await page.getByText("Data Antrian", { exact: true }).first().waitFor({ timeout: 20000 });
    await settle(page);
    r.mark("dashboard");
    await end(1000);

    await kunjungan(r, PASIEN[0], (id) => block(r, id), true);
  });

  // Empat pasien lainnya, tanpa jeda narasi (dipotong pendek di ep2.tsx).
  await recordClip("ep2-simpus-cepat", { page: a.page }, async (r) => {
    for (const p of PASIEN.slice(1)) {
      r.mark(p.key);
      await kunjungan(r, p, () => async () => {}, false);
      r.mark(`${p.key}-selesai`);
    }
  });
} finally {
  await closeBrowser();
  if (hostsOut.size) console.log(`host luar yang diminta halaman: ${[...hostsOut].join(", ")}`);
  const forbidden = [...hostsOut].filter((h) => /kemkes|bpjs|satusehat|pcare|dukcapil/i.test(h));
  if (blockedExternal.length) die(`permintaan ke layanan luar diblokir: ${blockedExternal.join(", ")}`);
  if (forbidden.length) die(`permintaan ke host terlarang: ${forbidden.join(", ")}`);
  console.log("permintaan layanan luar yang diblokir: 0");
}
a.finalize();
postflight();
console.log("selesai: ep2-simpus, ep2-simpus-cepat");
