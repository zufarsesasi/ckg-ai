// Ep. 6 — Admin: Menjalankan dan Memantau Proses (rancangan §2, case 6.1–6.8). Admin internal, ±8–9 menit.
// Naskah: narasi/ep6.json (blok e6-00 .. e6-79 + e6-45b, e6-49b, e6-60b; 84 blok dengan `fiktif`, maks 15 kata).
// Label layar di bawah mengikuti UI yang sudah diterjemahkan (fase B, 2026-12-18).
// Rekaman: record/ep6.mjs → ep6-masuk, ep6-jadwal, ep6-gabung, ep6-dashboard. Mode R: record/putar_job_ep6.py.
// Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir" (pola ep1). Keputusan §7 no. 5: episode admin = sedikit
// motion; kartu + narasi "fiktif" (otomatis lewat buildTimeline) dan label "Data fiktif" (Episode) tetap wajib.
// NIK: perekam menyamarkan 8 digit terakhir di halaman (overlay blur, bukan ubah DOM React), jadi meta tidak perlu
// `blur` untuk NIK. Kode: L = langsung, R = replay putar_job_ep6.py, M = motion.
//
// ───────────────────────── RENCANA ADEGAN ─────────────────────────
// #  blok            kode  jenis / klip                isi layar
// 1  e6-00           M     motion Intro (TitleCard)    "Episode 6 · Admin: Menjalankan dan Memantau Proses",
//                                                     sub "Jadwal Harian, backfill, Baca ASIK, sync, daftarkan",
//                                                     audience "Admin (tim CKG Bot)".
//    fiktif          M     (otomatis, buildTimeline)
// 2  e6-01, e6-02    M     motion Alur                 FlowDiagram/FLOW_STEPS (komponen bersama) disorot berurutan;
//                                                     e6-02: di bawah tiap langkah muncul chip nama halaman:
//                                                     Jadwal Harian (semua) · Baca ASIK · Penggabungan Data ·
//                                                     Progress Sync (isi + daftarkan). Satu adegan, dua segmen.
// 3  e6-03 .. e6-05  L     klip ep6-masuk              /login: radio "Admin" (bawaan sudah Admin, tetap diklik agar
//                                                     terlihat), #email, #password (typeSecret), "Masuk" → /dashboard.
//                                                     meta: role "CKG Bot · Admin", url "simpus.app/ckg-bot/login",
//                                                     phase → "/dashboard" dari mark "penuh-dashboard".
// 4  e6-06 .. e6-14  L     klip ep6-jadwal             6.1 riwayat: menu "Jadwal Harian" → tabel (Puskesmas, Tanggal
//                                                     data, Status, Langkah, Mulai, Buka) · sorot badge "Gagal" +
//                                                     "ASIK (GAGAL)" · Buka run Cibening gagal → "Jadwal harian ·
//                                                     Puskesmas Cibening", Ringkasan "Gagal di langkah Baca ASIK",
//                                                     "Galat:" (pesan "Login ASIK dijeda: …") · "Langkah": 4 baris
//                                                     (Tarik SIMPUS, Baca ASIK, Penggabungan, Isi dan daftarkan ke
//                                                     ASIK) · e6-14 sorot (TIDAK klik) "Jalankan ulang".
//                                                     callout: "Mengulang dari awal — login ke ASIK" pada Jalankan ulang.
// 5  e6-15 .. e6-23  L     klip ep6-jadwal             6.2: "Kembali" → "Backfill rentang tanggal" (tab Aktif/Semua) ·
//                                                     "Jalankan untuk rentang tanggal" → dialog: Puskesmas, Dari/Sampai
//                                                     tanggal, Sumber "Keduanya (SIMPUS + ASIK)", Mode penggabungan
//                                                     "Normal (gabungkan pasien baru)", sakelar "Isi juga pemeriksaan
//                                                     ASIK…" + "Daftarkan juga pasien baru di ASIK".
//                                                     e6-23: kursor ke "Mulai" + sorotan; TIDAK diklik (§5.1 no. 2).
//                                                     Klip memotong di sini; perekam menutup dialog (Batal) di luar
//                                                     segmen, menjalankan `putar_job_ep6.py siapkan`, lalu reload.
// 6  e6-24 .. e6-26  R     klip ep6-jadwal             tab Aktif: baris Cibening, Rentang, Sumber, Kemajuan "1/3",
//                                                     Tanggal berjalan = tanggal-2, badge "Berjalan" · "Lihat
//                                                     run" → dialog "Backfill: Puskesmas Cibening" (tanggal-1
//                                                     Berhasil, tanggal-2 Berjalan) · Buka tanggal-2.
//                                                     callout: "Satu hari demi satu hari" pada Kemajuan.
// 7  e6-27 .. e6-33  R     klip ep6-jadwal             6.1 berjalan + 6.3: detail run (Tarik SIMPUS "Selesai", Baca
//                                                     ASIK badge "Berjalan") · "Buka" → "Detail baca ASIK" + "Log
//                                                     langsung" (badge "Berjalan"). Perekam menjalankan `baca-asik` di latar.
//                                                     e6-30 sorot baris "CAPTCHA_LOCAL: svm conf=0.9x" (callout
//                                                     "Model lokal, tanpa LLM" — bukti layar untuk 6.8) · e6-31
//                                                     baris "Patient (API): …" · e6-32 kartu Terbaca,
//                                                     Baru / Diperbarui · e6-33 kartu Durasi, CPU / RAM rata-rata.
// 8  e6-34 .. e6-36  L     klip ep6-jadwal             menu "Baca ASIK": daftar, filter Puskesmas (AsyncCombobox) ·
//                                                     e6-36: lompat (goto, cut) ke detail Puskesmas Cibening, sorot
//                                                     (TIDAK klik) "Mulai Baca ASIK".
// 9  e6-37, e6-38    R     klip ep6-jadwal             kembali ke run (goto, cut) → "Muat ulang" → Penggabungan
//                                                     "Berhasil", baris "Isi dan daftarkan ke ASIK" "0/1 pasien ·
//                                                     1 berjalan".
// 10 e6-39 .. e6-45  R     klip ep6-jadwal             6.5: menu "Progress Sync" ("Progress Sync ASIK") · baris pasien A
//                                                     "Berjalan" · Buka → "Sync ASIK" + Log langsung; perekam menjalankan
//                                                     `sync` di latar. e6-43 sorot "default-filled 4 required
//                                                     field(s)" · e6-44 kartu Terkirim / Gagal / Dilewati ·
//                                                     e6-45 "Hasil per form" · e6-45b kartu "Nilai default yang
//                                                     diisi CKG Bot" (replay menulis asik_default_fills pasien A,
//                                                     dipulihkan oleh `hapus`).
// 11 e6-46 .. e6-49  L     klip ep6-jadwal             6.5 form ditahan: goto (cut) job sync terbaru yang notes-nya
//                                                     memuat "[HELD:out_of_range]" (kini LESTARI, data Ep. 1/2) ·
//                                                     kartu Dilewati = 1 · baris "[HELD:out_of_range] 1 form: Gizi …"
//                                                     · baris "→ incomplete_data" · e6-49b tanpa sorotan.
// 12 e6-50 .. e6-57  R+L   klip ep6-jadwal             6.6: Progress Sync → "Muat ulang" → job daftarkan pasien B
//                                                     "Berjalan" (perekam menjalankan `daftarkan` di latar) · Open →
//                                                     log "[create] registering…", "Step 12: Daftarkan dengan NIK
//                                                     (COMMIT)", "[create] registered (ticket=…)" → isi pemeriksaan ·
//                                                     kembali, Status = "Gagal" · kolom Keterangan: pasien C "NIK, nama,
//                                                     atau tanggal lahir tidak cocok dengan Dukcapil…" (R) dan baris
//                                                     seeder "Pasien sudah tercatat menerima layanan di ASIK." (L).
// 13 e6-58, e6-59    M     motion Wali                 kartu peringatan (pola BelumTerhubung ep1): "Anak < 6 tahun ·
//                                                     butuh data wali" → "Dilewati otomatis, tanpa job" → "Daftarkan
//                                                     manual di ASIK". Teks layar memakai kalimat aplikasi untuk kasus
//                                                     satu pasien: "Pasien perlu didaftarkan dengan data wali.
//                                                     Daftarkan manual di ASIK." Portal ASIK tidak ditiru.
// 14 e6-60, e6-60b  L     klip ep6-jadwal             goto (cut) detail pasien Hanya SIMPUS bertanda CKG (Cibening
//                                                     tanggal-3): e6-60 kotak alasan (asik-status-notice: kalimat +
//                                                     "Tanda CKG / Perlu data wali / Terkirim ke ASIK"); e6-60b sorot
//                                                     (TIDAK klik) "Daftarkan ke ASIK".
// 15 e6-61           R     klip ep6-jadwal             goto (cut) run → perekam menjalankan `selesai` → "Muat ulang"
//                                                     → badge "Berhasil", "3/3 pasien · 1 gagal".
// 16 e6-62 .. e6-68  L     klip ep6-gabung             6.4 LANGSUNG (merge lokal, tanpa LLM): "Penggabungan Data" →
//                                                     "Mulai job merge": Puskesmas Mekarsari + Tanggal (tanggal dgn
//                                                     pasien Cocok terbanyak) → pratinjau "Semua N pasien yang cocok …
//                                                     sudah memiliki data gabungan" · sakelar "Paksa merge ulang" ·
//                                                     klik "Gabungkan" → "Detail penggabungan" + log ("start: …",
//                                                     "[run] …", "done: …") · e6-66 callout "MERGE_USE_LLM = false
//                                                     (bawaan)" · e6-67 goto detail pasien Cocok Mekarsari → klik
//                                                     "Gabungkan ulang" (BUKAN "Scrape ulang ASIK") → detail job,
//                                                     Meta "Gabung ulang paksa: ya".
// 17 e6-69 .. e6-73  L     klip ep6-dashboard          6.7: "Dashboard" → kartu "Nilai di luar batas wajar" (sorot
//                                                     baris + "Buka" / "Lihat semua (N)", tidak diklik) · "Rata-rata
//                                                     Sumber Daya" (Job Scrape, Job Merge) · klik "7d" lalu "30d" · kartu "Biaya LLM per kecocokan" kini
//                                                     berketerangan "Merge tanpa LLM (bawaan): tanpa biaya".
// 18 e6-74 .. e6-76  M     motion Lanjutan             tiga kartu: (1) captcha → "Model lokal (SVM)", "ragu → minta
//                                                     captcha baru", (2) "LLM opsional": MERGE_USE_LLM=false,
//                                                     ASIK_CAPTCHA_SOLVER=local (bawaan), (3) Kalkulator.
// 19 e6-77, e6-78    L     klip ep6-dashboard          6.8: grup "Referensi" → "Kalkulator" ("Kalkulator Kapasitas")
//                                                     · ketik di "Puskesmas" dan "Pasien harian per puskesmas" ·
//                                                     sorot "Core dibutuhkan", "RAM puncak", "Rekomendasi tier server".
// 20 e6-79           M     motion Outro (Recap)        langkah: Jadwal Harian & backfill · Baca ASIK · Progress Sync
//                                                     (default, ditahan, daftarkan) · Penggabungan tanpa LLM ·
//                                                     Dashboard & Kalkulator; next "FAQ dan Troubleshooting".
//
// meta (fase B): semua klip role "CKG Bot · Admin", url "simpus.app/ckg-bot/<path>", phases per navigasi
// (/cron-runs, /cron-runs/<id>, /scrape-jobs/<id>, /scrape-jobs, /puskesmas/<id>, /sync-jobs, /sync-jobs/<id>,
// /patients/<id>, /merge-with-ai, /merge-with-ai/<id>, /dashboard, /calculator) dari klik berlabel di ep6.mjs.
import { Baby, Bot, Calculator, ScanSearch, type LucideIcon } from "lucide-react";
import { AbsoluteFill } from "remotion";
import durasiJson from "../../public/narasi/ep6/durasi.json";
import naskah from "../../narasi/ep6.json";
import { Episode, type ClipMeta } from "../components/Episode";
import { useScene } from "../components/fade";
import { FLOW_STEPS, FlowDiagram } from "../components/FlowDiagram";
import { Recap } from "../components/Recap";
import { TitleCard } from "../components/TitleCard";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, fontFamily } from "../theme";

const EP = "ep6";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Intro = () => (
  <TitleCard episode="Episode 6" title={["Admin: Menjalankan", "dan Memantau Proses"]} sub="Jadwal Harian, backfill, Baca ASIK, pengisian, dan pendaftaran." audience="Admin" />
);

const Heading: React.FC<{ children: React.ReactNode; p: number }> = ({ children, p }) => (
  <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, color: C.foreground, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{children}</div>
);

// ---------- alur dan halaman pantauannya (e6-01, e6-02) ----------
const HALAMAN = ["Jadwal Harian", "Baca ASIK", "Penggabungan Data", "Progress Sync", "Progress Sync"];
const alurScene = (seg: number, last: boolean) => () => {
  const { frame, s, out } = useScene();
  const p = seg === 0 ? s(0) : 1;
  const active = seg === 0 ? Math.min(FLOW_STEPS.length, Math.floor(Math.max(0, frame - at("e6-01", "lima langkah")) / 12)) : FLOW_STEPS.length;
  const chip = (i: number) => (seg === 1 ? s(at("e6-02", "halaman") - 4 + i * 6) : 0);
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: last ? out : 1 }}>
      <Heading p={p}>Setiap malam, untuk setiap puskesmas</Heading>
      <div style={{ marginTop: 60, opacity: p }}><FlowDiagram active={active} /></div>
      <div style={{ display: "flex", gap: 0, marginTop: 26 }}>
        {HALAMAN.map((h, i) => (
          <div key={i} style={{ width: 280, margin: i ? "0 0 0 56px" : 0, textAlign: "center", opacity: chip(i), transform: `translateY(${(1 - chip(i)) * 12}px)` }}>
            <span style={{ display: "inline-block", fontSize: 22, fontWeight: 600, color: C.primary, background: C.primarySoft, padding: "8px 16px", borderRadius: 12 }}>{h}</span>
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};

// ---------- pasien yang butuh data wali (e6-58, e6-59) ----------
const waliScene = (seg: number, last: boolean) => () => {
  const { s, out } = useScene();
  const p = seg === 0 ? s(0) : 1;
  const lewat = seg === 0 ? s(at("e6-58", "melewatinya") - 4) : 1;
  const manual = seg === 1 ? s(at("e6-59", "manual") - 6) : 0;
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: last ? out : 1 }}>
      <Heading p={p}>Anak di bawah 6 tahun</Heading>
      <div style={{ ...card, width: 1100, padding: "36px 42px", marginTop: 60, opacity: p }}>
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <div style={{ width: 64, height: 64, borderRadius: 18, background: C.warningSoft, display: "grid", placeItems: "center" }}><Baby size={34} color={C.warning} /></div>
          <div style={{ fontSize: 34, fontWeight: 700 }}>Perlu data wali</div>
        </div>
        <div style={{ marginTop: 26, fontSize: 28, color: C.mutedForeground, opacity: lewat }}>Dilewati otomatis, tanpa job pendaftaran.</div>
        <div style={{ marginTop: 22, fontSize: 28, borderRadius: 14, background: C.warningSoft, padding: "16px 20px", opacity: manual }}>
          Pasien perlu didaftarkan dengan data wali. Daftarkan manual di ASIK.
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ---------- tiga catatan lanjutan (e6-74 .. e6-76) ----------
const CATATAN: { t: string; s: string; icon: LucideIcon; id: string; word: string }[] = [
  { t: "Captcha", s: "Dijawab model lokal. Ragu? Minta captcha baru.", icon: ScanSearch, id: "e6-75", word: "Pertama" },
  { t: "LLM opsional", s: "Penggabungan tanpa LLM: tanpa biaya.", icon: Bot, id: "e6-76", word: "Kedua" },
  { t: "Kalkulator", s: "Perkiraan kebutuhan server.", icon: Calculator, id: "e6-76", word: "biaya" },
];
const lanjutScene = (seg: number, last: boolean) => () => {
  const { s, out } = useScene();
  const p = seg === 0 ? s(0) : 1;
  const q = (i: number) => {
    const c = CATATAN[i];
    const segOf = c.id === "e6-75" ? 1 : 2;
    if (seg > segOf) return 1;
    if (seg < segOf) return 0;
    return s(at(c.id, c.word) - 4 + (i === 2 ? 20 : 0));
  };
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: last ? out : 1 }}>
      <Heading p={p}>Tiga catatan lanjutan</Heading>
      <div style={{ display: "flex", gap: 32, marginTop: 70 }}>
        {CATATAN.map((c, i) => {
          const Icon = c.icon;
          return (
            <div key={c.t} style={{ ...card, width: 470, padding: "34px 36px", opacity: q(i), transform: `translateY(${(1 - q(i)) * 24}px)` }}>
              <div style={{ width: 64, height: 64, borderRadius: 18, background: C.primarySoft, display: "grid", placeItems: "center" }}><Icon size={34} color={C.primary} /></div>
              <div style={{ fontSize: 36, fontWeight: 700, marginTop: 20 }}>{c.t}</div>
              <div style={{ fontSize: 26, color: C.mutedForeground, marginTop: 10 }}>{c.s}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

const Outro = () => (
  <Recap
    steps={[
      "Jadwal Harian: riwayat run dan backfill rentang tanggal",
      "Baca ASIK: log langsung, captcha dijawab model lokal",
      "Progress Sync: nilai default dan form yang ditahan",
      "Pendaftaran: alasan gagal tertulis di Keterangan",
      "Penggabungan tanpa LLM, Dashboard, dan Kalkulator",
    ]}
    nextTitle="Tanya Jawab dan Pemecahan Masalah" nextSub="FAQ" />
);

const BOT = "simpus.app/ckg-bot";
const ROLE = "CKG Bot · Admin";
const meta: ClipMeta = {
  "ep6-masuk": {
    role: ROLE, url: `${BOT}/login`,
    phases: [{ from: { mark: "penuh-dashboard" }, url: `${BOT}/dashboard` }],
  },
  "ep6-jadwal": {
    role: ROLE, url: `${BOT}/dashboard`,
    phases: [
      { from: { ev: "click", label: "Jadwal Harian" }, url: `${BOT}/cron-runs` },
      { from: { ev: "click", label: "Buka" }, url: `${BOT}/cron-runs/…` },
      { from: { ev: "click", label: "Kembali" }, url: `${BOT}/cron-runs` },
      { from: { ev: "click", label: "Buka", nth: 1 }, url: `${BOT}/cron-runs/…` },
      { from: { ev: "click", label: "Buka", nth: 2 }, url: `${BOT}/scrape-jobs/…` },
      { from: { ev: "click", label: "Baca ASIK" }, url: `${BOT}/scrape-jobs` },
      { from: { mark: "e6-36" }, url: `${BOT}/puskesmas/…` },
      { from: { mark: "e6-37" }, url: `${BOT}/cron-runs/…` },
      { from: { ev: "click", label: "Progress Sync" }, url: `${BOT}/sync-jobs` },
      { from: { ev: "click", label: "Buka", nth: 3 }, url: `${BOT}/sync-jobs/…` },
      { from: { mark: "e6-46" }, url: `${BOT}/sync-jobs/…` },
      { from: { mark: "e6-50" }, url: `${BOT}/sync-jobs` },
      { from: { ev: "click", label: "Buka", nth: 4 }, url: `${BOT}/sync-jobs/…` },
      { from: { mark: "e6-54" }, url: `${BOT}/sync-jobs` },
      { from: { mark: "e6-60" }, url: `${BOT}/patients/…` },
      { from: { mark: "e6-61" }, url: `${BOT}/cron-runs/…` },
    ],
    callouts: [
      { at: { ev: "focus", label: "Jalankan ulang (tidak diklik)" }, text: "Mengulang satu tanggal", ms: 2200 },
      { at: { ev: "focus", label: "Mulai (tidak diklik — replay)" }, text: "Berjalan di latar belakang", ms: 2200 },
      { at: { ev: "focus", label: "Kemajuan" }, text: "Satu hari demi satu hari", ms: 2400 },
      { at: { ev: "focus", label: "captcha model lokal" }, text: "Model lokal, tanpa LLM", ms: 2400 },
      { at: { ev: "focus", label: "Nilai default" }, text: "Tercatat per pertanyaan", ms: 2400 },
      { at: { ev: "focus", label: "form ditahan" }, text: "Tidak dikirim, tidak diisi default", ms: 2800 },
      { at: { ev: "focus", label: "Dukcapil" }, text: "Perbaiki identitas di SIMPUS", ms: 2400 },
    ],
  },
  "ep6-gabung": {
    role: ROLE, url: `${BOT}/dashboard`,
    phases: [
      { from: { ev: "click", label: "Penggabungan Data" }, url: `${BOT}/merge-with-ai` },
      { from: { ev: "click", label: "Gabungkan" }, url: `${BOT}/merge-with-ai/…` },
      { from: { mark: "e6-67" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Gabungkan ulang" }, url: `${BOT}/merge-with-ai/…` },
    ],
    callouts: [{ at: { mark: "e6-66" }, text: "Tanpa LLM (bawaan)", ms: 2600 }],
  },
  "ep6-dashboard": {
    role: ROLE, url: `${BOT}/merge-with-ai`,
    phases: [
      { from: { ev: "click", label: "Dashboard" }, url: `${BOT}/dashboard` },
      { from: { ev: "click", label: "Kalkulator" }, url: `${BOT}/calculator` },
    ],
  },
};

const clipSeg = (clip: string) => (id: string): SegSpec => ({ id, clip, from: { mark: id }, to: { mark: `${id}-akhir` } });
const ids = (from: string, to: string) => {
  const all = naskah.map((n) => n.id);
  return all.slice(all.indexOf(from), all.indexOf(to) + 1);
};

const specs: SegSpec[] = [
  { id: "e6-00", motion: Intro },
  // (kartu + narasi "fiktif" disisipkan otomatis oleh buildTimeline)
  { id: "e6-01", motion: alurScene(0, false), pad: 0.3 },
  { id: "e6-02", motion: alurScene(1, true), pad: 0.8 },
  ...ids("e6-03", "e6-05").map(clipSeg("ep6-masuk")),
  ...ids("e6-06", "e6-52").map(clipSeg("ep6-jadwal")),
  // e6-53: log pendaftaran (replay) butuh ±12 dtk sampai "Step 12"; potong penantian itu, mulai dari sorotan pertama.
  { id: "e6-53", clip: "ep6-jadwal", from: { ev: "move", label: "alamat default", shift: -600 }, to: { mark: "e6-53-akhir" } },
  ...ids("e6-54", "e6-57").map(clipSeg("ep6-jadwal")),
  { id: "e6-58", motion: waliScene(0, false), pad: 0.3 },
  { id: "e6-59", motion: waliScene(1, true), pad: 0.8 },
  ...ids("e6-60", "e6-61").map(clipSeg("ep6-jadwal")),
  ...ids("e6-62", "e6-68").map(clipSeg("ep6-gabung")),
  ...ids("e6-69", "e6-73").map(clipSeg("ep6-dashboard")),
  { id: "e6-74", motion: lanjutScene(0, false), pad: 0.3 },
  { id: "e6-75", motion: lanjutScene(1, false), pad: 0.3 },
  { id: "e6-76", motion: lanjutScene(2, true), pad: 0.8 },
  ...ids("e6-77", "e6-78").map(clipSeg("ep6-dashboard")),
  { id: "e6-79", motion: Outro, pad: 1.5 },
];

export const ep6 = buildTimeline(specs, D, narration);
export const Ep6: React.FC = () => <Episode episode={EP} segs={ep6.segs} narration={narration} durasi={D} meta={meta} />;
