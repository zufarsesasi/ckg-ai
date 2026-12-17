// Perekam klip CKG Bot: Playwright + CDP screencast + log posisi klik/ketik (rancangan §5.4).
// Tiap klip menghasilkan public/rekaman/<nama>.mp4 dan public/rekaman/<nama>.json; format log dibaca src/lib/camera.ts.
// Desktop 1440×810 saja (petugas memakai PC). Frame sementara dan sesi login ditulis ke drive SESASI.
// Aturan §5.1: jangan pernah membuka ASIK asli dari skenario rekam.
import { chromium } from "playwright-core";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const SCRATCH = "/media/zufar/SESASI/project/sidak/ckg-bot/video/tmp";
/** Frontend CKG Bot lokal, satu origin dengan SIMPUS lokal (seperti simpus.app/ckg-bot); SSO SIMPUS membuka alamat ini. */
export const CKG_URL = process.env.CKG_URL ?? "https://sidak.test/ckg-bot";
/** SIMPUS lokal (sertifikat sidak.test kedaluwarsa, makanya ignoreHTTPSErrors). */
export const SIMPUS_URL = process.env.SIMPUS_URL ?? "https://sidak.test";
const OUT = path.join(ROOT, "public/rekaman");

const DESKTOP = { viewport: { width: 1440, height: 810 }, deviceScaleFactor: 2 };

/** Proksi SIMPUS ke layanan luar yang tidak boleh tersentuh dari rekaman. */
const EXTERNAL_PROXY = /\/api\/(satusehat|pcare|fktp|icare|antrol|databpjs|flow\/call_antrian_bpjs)\b/i;
/** Permintaan yang diblokir selama proses ini (harus tetap kosong). */
export const blockedExternal = [];

/** File storageState per peran (berisi token login, jadi disimpan di luar repo). */
export const statePath = (role) => path.join(SCRATCH, "auth", `${role}.json`);

let browser;
async function getBrowser() {
  // --lang: input tanggal bawaan Chrome ikut format Indonesia (dd/mm/yyyy), bukan format AS.
  browser ??= await chromium.launch({ channel: "chrome", headless: true, args: ["--lang=id-ID"] });
  return browser;
}
export async function closeBrowser() {
  await browser?.close();
  browser = undefined;
}

/**
 * Rekam satu klip.
 * @param {string} name nama file klip
 * @param {{start?: string, state?: string, saveState?: string, setup?: (page: import("playwright-core").Page) => Promise<void>}} opts
 *   start: URL yang dibuka sebelum rekaman dimulai.
 *   state: file storageState yang dipakai ulang (mis. statePath("petugas")); diabaikan bila belum ada.
 *   saveState: simpan storageState ke file ini setelah klip selesai (mis. setelah klip login SSO).
 *   setup: langkah sebelum rekaman (mis. login), tidak ikut terekam.
 *   page: rekam halaman yang sudah terbuka (mis. tab baru yang dibuka klip sebelumnya); konteksnya tidak ditutup.
 *   keepOpen: jangan tutup konteks setelah klip selesai (halaman berikutnya direkam lewat `page`).
 *   init: skrip tambahan untuk setiap halaman di konteks baru (context.addInitScript).
 * @param {(r: Recorder) => Promise<void>} actions
 *   deferEncode: kembalikan `finalize()` alih-alih langsung meng-encode video (encode lama, sementara tab baru menunggu).
 * @returns {Promise<{context: import("playwright-core").BrowserContext, page: import("playwright-core").Page, extra: any, finalize?: () => void}>}
 */
export async function recordClip(name, opts, actions) {
  let context, page;
  if (opts.page) {
    page = opts.page;
    context = page.context();
  } else {
    const b = await getBrowser();
    const storageState = opts.state && fs.existsSync(opts.state) ? opts.state : undefined;
    context = await b.newContext({ ...DESKTOP, ignoreHTTPSErrors: true, locale: "id-ID", timezoneId: "Asia/Jakarta", colorScheme: "light", storageState });
    // Matikan garis merah spell-check di input agar rekaman bersih.
    await context.addInitScript(() => {
      new MutationObserver(() => document.querySelectorAll("input,textarea").forEach((el) => (el.spellcheck = false)))
        .observe(document, { childList: true, subtree: true });
    });
    if (opts.init) await context.addInitScript(opts.init);
    // SIDAK-BE meneruskan sebagian permintaan ke layanan luar (SatuSehat/Kemenkes, BPJS PCare/fktp) tanpa
    // pengaman kredensial kosong: blokir di browser, catat, dan skenario memeriksa daftarnya kosong.
    await context.route(EXTERNAL_PROXY, (route) => {
      const u = route.request().url().replace(/^https?:\/\/[^/]+/, "");
      blockedExternal.push(u);
      console.warn(`[blokir] ${u}`);
      return route.abort();
    });
    page = await context.newPage();
  }

  if (opts.setup) await opts.setup(page);
  if (opts.start) await page.goto(opts.start);
  if (!opts.page) {
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1200);
  }

  const frameDir = path.join(SCRATCH, "frames", name);
  fs.rmSync(frameDir, { recursive: true, force: true });
  fs.mkdirSync(frameDir, { recursive: true });
  fs.mkdirSync(OUT, { recursive: true });

  const cdp = await context.newCDPSession(page);
  const frames = [];
  let t0 = null;
  let extra;
  cdp.on("Page.screencastFrame", async ({ data, metadata, sessionId }) => {
    const ts = metadata.timestamp * 1000;
    if (t0 === null) t0 = ts;
    const file = path.join(frameDir, `${String(frames.length).padStart(5, "0")}.jpg`);
    fs.writeFileSync(file, Buffer.from(data, "base64"));
    frames.push({ file, t: ts - t0 });
    await cdp.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
  });
  const { width, height } = DESKTOP.viewport;
  const S = DESKTOP.deviceScaleFactor;
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: width * S, maxHeight: height * S });
  while (t0 === null) await page.waitForTimeout(50);
  // repaint berkala supaya frame terus mengalir walau halaman diam
  const keepAlive = () =>
    page.evaluate(() => {
      if (window.__ka) return;
      window.__ka = true;
      const d = document.createElement("div");
      d.style.cssText = "position:fixed;left:0;top:0;width:1px;height:1px;pointer-events:none;z-index:99999";
      document.body.appendChild(d);
      let on = false;
      setInterval(() => { on = !on; d.style.opacity = on ? "0.01" : "0.02"; }, 40);
    }).catch(() => {});
  await keepAlive();
  page.on("load", keepAlive);

  const tStart = Date.now();
  const events = [];
  const log = (type, box, extra = {}) =>
    events.push({ t: Date.now() - tStart, type, x: box?.x ?? 0, y: box?.y ?? 0, w: box?.width ?? 0, h: box?.height ?? 0, ...extra });

  const r = {
    page,
    pause: (ms) => page.waitForTimeout(ms),
    mark: (n) => events.push({ t: Date.now() - tStart, type: "mark", name: n }),
    async moveTo(loc, label) {
      await loc.waitFor({ state: "visible" });
      await loc.scrollIntoViewIfNeeded();
      const box = await loc.boundingBox();
      log("move", box, { label });
      await page.waitForTimeout(800);
      return box;
    },
    async click(loc, label) {
      await r.moveTo(loc, label);
      log("click", await loc.boundingBox(), { label });
      await loc.click();
    },
    /** Ketik rahasia (password): teksnya tidak pernah ditulis ke log klip (.json ikut dibundel Remotion). */
    async typeSecret(loc, text, label, delay = 65) {
      await r.click(loc, label);
      const box = await loc.boundingBox();
      log("type", box, { label });
      await loc.pressSequentially(text, { delay });
      log("typed", box, { label });
      await page.waitForTimeout(400);
    },
    /** Catat letak area yang harus disamarkan (mis. logo instansi asli); dibaca `blur` di meta episode. */
    async region(loc, label) {
      const box = await loc.boundingBox();
      if (!box) throw new Error(`region ${label}: elemen tidak terlihat`);
      log("region", box, { label });
    },
    async type(loc, text, label, delay = 65) {
      await r.click(loc, label);
      const box = await loc.boundingBox();
      log("type", box, { label, text });
      await loc.pressSequentially(text, { delay });
      log("typed", box, { label });
      await page.waitForTimeout(400);
    },
    async focus(loc, label, ms = 1500) {
      await r.moveTo(loc, label);
      log("focus", await loc.boundingBox(), { label });
      await page.waitForTimeout(ms);
    },
    /** Pilih opsi dari Select shadcn/Radix. */
    async select(trigger, optionText, label) {
      await r.click(trigger, label);
      await r.click(page.getByRole("option", { name: optionText }), optionText);
    },
  };

  try {
    extra = await actions(r);
  } catch (e) {
    const shot = path.join(SCRATCH, `gagal-${name}.png`);
    await page.screenshot({ path: shot }).catch(() => {});
    console.error(`[${name}] gagal, lihat ${shot}`);
    throw e;
  }
  r.mark("selesai");
  await page.waitForTimeout(200);
  await cdp.send("Page.stopScreencast");
  await page.waitForTimeout(300);
  if (opts.saveState) {
    fs.mkdirSync(path.dirname(opts.saveState), { recursive: true });
    await context.storageState({ path: opts.saveState });
  }
  await cdp.detach().catch(() => {});
  if (!opts.page && !opts.keepOpen) await context.close();

  const offset = tStart - t0; // jam node -> jam browser
  for (const e of events) e.t += offset;
  const finalize = () => encode(name, frameDir, frames, events);
  // deferEncode: klip berikutnya (mis. tab baru) harus segera direkam; encode dipanggil sesudahnya.
  if (opts.deferEncode) return { context, page, extra, finalize };
  finalize();
  return { context, page, extra };
}

function encode(name, frameDir, frames, events) {
  const { width, height } = DESKTOP.viewport;

  const list = [];
  for (let i = 0; i < frames.length; i++) {
    const dur = ((frames[i + 1]?.t ?? frames[i].t + 100) - frames[i].t) / 1000;
    list.push(`file '${frames[i].file}'`, `duration ${Math.max(dur, 0.001).toFixed(4)}`);
  }
  list.push(`file '${frames.at(-1).file}'`);
  fs.writeFileSync(path.join(frameDir, "list.txt"), list.join("\n"));
  execFileSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", path.join(frameDir, "list.txt"),
    "-vf", `fps=30,scale=${width * 2}:${height * 2}:flags=lanczos,format=yuv420p`, "-c:v", "libx264", "-crf", "14", "-preset", "slow", path.join(OUT, `${name}.mp4`)]);
  fs.rmSync(frameDir, { recursive: true, force: true });

  const durationMs = frames.at(-1).t;
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify({ viewport: DESKTOP.viewport, mobile: false, durationMs, events }, null, 2));
  console.log(`[${name}] ${(durationMs / 1000).toFixed(1)} dtk, ${events.length} event`);
}
