// Render satu episode: remotion -> normalisasi audio (loudnorm) -> out/ckgbot-epNN-<slug>.mp4.
// Pakai: npm run render -- ep0
import fs from "node:fs";
import path from "node:path";
import { execFileSync, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

/** id episode -> slug nama file. Komposisi di src/Root.tsx memakai id yang sama. */
const SLUGS = { ep0: "pengantar", ep1: "masuk-dan-persiapan", ep2: "catat-sekali", ep3: "konflik-dan-batas-wajar", ep4: "memantau", ep5: "mengelola-puskesmas", ep6: "menjalankan-dan-memantau", faq: "tanya-jawab" };
const SCRATCH = "/media/zufar/SESASI/project/sidak/ckg-bot/video/tmp";
const MIN_ROOT_FREE_GB = 1.5;

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
process.chdir(ROOT);
const ep = process.argv[2];
const die = (msg) => { console.error(msg); process.exit(1); };
if (!ep || !fs.existsSync(`narasi/${ep}.json`)) die(`pakai: npm run render -- <episode>  (narasi/<episode>.json harus ada)`);

// Rancangan §3: setiap episode wajib memuat narasi pernyataan data fiktif.
const naskah = JSON.parse(fs.readFileSync(`narasi/${ep}.json`, "utf8"));
if (!naskah.some((b) => b.id === "fiktif")) die(`narasi/${ep}.json tidak memuat blok "fiktif" (rancangan §3): render ditolak`);
if (!SLUGS[ep]) die(`slug untuk ${ep} belum ada di SLUGS (record/render.mjs)`);

const freeGb = Number(execFileSync("df", ["--output=avail", "-B1", "/"]).toString().split("\n")[1]) / 1e9;
if (freeGb < MIN_ROOT_FREE_GB) die(`disk root tinggal ${freeGb.toFixed(2)} GB (< ${MIN_ROOT_FREE_GB} GB): render dibatalkan`);

const num = ep.match(/^ep(\d+)$/);
// ep0 adalah "Video Pengantar", bukan episode bernomor: ckgbot-pengantar.mp4.
const name = ep === "ep0" ? "ckgbot-pengantar.mp4" : `ckgbot-${num ? `ep${num[1].padStart(2, "0")}` : ep}-${SLUGS[ep]}.mp4`;
fs.mkdirSync(SCRATCH, { recursive: true });
const raw = path.join(SCRATCH, `mentah-${ep}.mp4`);
const env = { ...process.env, TMPDIR: SCRATCH }; // bundel + frame Remotion jangan ke /tmp di disk root

const run = (cmd, args) => {
  const r = spawnSync(cmd, args, { stdio: "inherit", env });
  if (r.status !== 0) { fs.rmSync(raw, { force: true }); die(`${cmd} gagal (${r.status})`); }
};
run("node_modules/.bin/remotion", ["render", "src/index.ts", ep, raw, "--concurrency=4", "--log=error"]);
run("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-i", raw, "-c:v", "copy",
  "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", `out/${name}`]);
fs.rmSync(raw, { force: true });
console.log(`selesai: out/${name}`);
