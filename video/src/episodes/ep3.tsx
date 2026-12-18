// Ep. 3 — Konflik dan Nilai di Luar Batas Wajar (rancangan §2, case 3.1–3.5). Petugas.
// STATUS: Phase A (rancangan). Belum terdaftar di Root.tsx / render.mjs / clips.ts; baru bisa dikompilasi
// setelah `npm run narasi -- ep3` (durasi.json) dan `npm run record:ep3` (klip). Lihat record/seed_ep3_design.md.
//
// ───────────────────────────── DAFTAR ADEGAN ─────────────────────────────
// Kondisi awal = akhir Ep. 2 ("malam pertama", seed_video.py sukamaju-malam): Darmawan & Sumarni & Hendra
// Cocok+Tergabung (Sumarni konflik TB 150/158, Hendra BB SIMPUS 7 / ASIK 72 -> memakai ASIK), Fajar & Lestari
// didaftarkan (Hanya SIMPUS, tanpa merge; Lestari BB 6 -> implausible_fields, form Gizi ditahan), Wati Hanya ASIK.
//
//  #  blok            jenis / klip        isi layar
//  1  e3-00           M Intro             kartu judul
//     fiktif          (otomatis)          FictionNotice
//  2  e3-01..02       M pagiScene         Rina pagi hari; dua kartu: "Nilai berbeda" / "Di luar batas wajar"
//  3  e3-03           L ep3-masuk         SIMPUS sebagai Rina (login dipotong), klik menu CKG Bot -> tab baru
//  4  e3-04..06       L ep3-pagi          Pasien CKG: banner kuning (2 pasien) -> Lihat pasien -> badge "Di luar batas wajar"
//  5  e3-07..12       L ep3-pagi          detail Lestari: ImplausiblePatientNotice; tab "SIMPUS → ASIK" kartu Gizi (BB 6)
//  6  e3-13..17       L ep3-pagi          detail Hendra: baris Gizi BB merah "memakai nilai ASIK", buka baris (ASIK 72 / SIMPUS 7)
//  7  e3-18..22       M kenapaScene       mustahil vs tidak normal: GDS 450 (dikirim) vs BB 6 dewasa (batas 20–300, ditahan);
//                                          aturan: tidak dikirim, tidak diganti default; ASIK wajar -> ASIK, else form ditahan
//  8  e3-23..24       L ep3-pagi          Progress Sync: baris Lestari "Berhasil", Form terisi n-1/n
//  9  e3-25..30       L ep3-pagi          Analisis Konflik: tabel per pertanyaan (TB 1, BB 1), buka baris (bunyi pertanyaan)
// 10  e3-31..35       L ep3-pagi          Pasien CKG -> Tampilkan semua pasien -> Sumarni: baris TB Konflik (150/158), kartu Identitas
// 11  e3-36           M sitiScene         kartu Siti Rahmawati (SIMPUS role 21) + dua koreksi: Lestari 6 -> 60, Hendra 7 -> 72
// 12  e3-37..43       L ep3-simpus        SIMPUS sebagai Siti: Poli > Data Kunjungan, cari Nomor RM, Edit Data Anamnesis, BB 60;
//                                          Hendra dipotong cepat (hanya edit + simpan)
//     (di antara rekaman: record/seed_ep3.py sukamaju-koreksi = "malam kedua", tanpa ASIK)
// 13  e3-44..48       M koreksiScene      malam kedua: tarik SIMPUS (data berubah) -> baca ASIK -> gabung ulang -> isi ASIK;
//                                          kartu Lestari (Gizi terkirim) & Hendra (sama); catatan jendela ±3 hari / admin
// 14  e3-49..53       L ep3-sesudah       Pasien CKG tanpa banner; Lestari Cocok+Tergabung; detail BB 60; Progress Sync baru;
//                                          Analisis Konflik tinggal TB
// 15  e3-54           M Outro             rangkuman
//
// Klip dipotong per blok dengan mark "<id>" .. "<id>-akhir" (record/ep3.mjs), sama seperti Ep. 1.
// Logo Kabupaten Demak, teks instansinya dan NIK disamarkan DI HALAMAN saat merekam (CSS di record/ep3.mjs).
import { AlertTriangle, ArrowRight, Check, Database, GitMerge, RefreshCw, Upload, User, X, type LucideIcon } from "lucide-react";
import { AbsoluteFill } from "remotion";
import durasiJson from "../../public/narasi/ep3/durasi.json";
import naskah from "../../narasi/ep3.json";
import { Episode, type ClipMeta } from "../components/Episode";
import { useScene } from "../components/fade";
import { Recap } from "../components/Recap";
import { RoleBadge } from "../components/RoleBadge";
import { TitleCard } from "../components/TitleCard";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, fontFamily } from "../theme";

const EP = "ep3";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Intro = () => (
  <TitleCard episode="Episode 3" title={["Konflik dan", "Nilai di Luar Batas Wajar"]} sub="Membaca peringatan, lalu memperbaiki di SIMPUS." audience="Petugas Puskesmas" />
);

/** Sama dengan ep1: adegan motion yang berlanjut melintasi beberapa blok pendek (`seg` = bagian yang tampil). */
const useCue = (seg: number, last: boolean) => {
  const { frame, s, out } = useScene();
  const cue = (k: number, id: string, word: string, lead = 4) => (k < seg ? 1 : k > seg ? 0 : s(at(id, word) - lead));
  const enter = (delay = 0) => (seg === 0 ? s(delay) : 1);
  return { frame, s, cue, enter, out: last ? out : 1 };
};

const Heading: React.FC<{ children: React.ReactNode; p: number }> = ({ children, p }) => (
  <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, color: C.foreground, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{children}</div>
);

type Tone = "success" | "warning" | "destructive" | "primary" | "secondary";
const TONE: Record<Tone, [string, string]> = {
  success: [C.successSoft, C.success], warning: [C.warningSoft, C.warning], destructive: [C.destructiveSoft, C.destructive],
  primary: [C.primarySoft, C.primary], secondary: [C.secondary, C.foreground],
};
const Pill: React.FC<{ text: string; tone: Tone; size?: number }> = ({ text, tone, size = 24 }) => (
  <div style={{ fontSize: size, fontWeight: 600, color: TONE[tone][1], background: TONE[tone][0], padding: `${size * 0.25}px ${size * 0.65}px`, borderRadius: 999, whiteSpace: "nowrap" }}>{text}</div>
);

// ---------- 2. pagi hari (e3-01, e3-02) ----------
const TOPICS: { title: string; sub: string; tone: Tone; word: string }[] = [
  { title: "Nilai berbeda", sub: "SIMPUS dan ASIK tidak sama", tone: "destructive", word: "nilai yang berbeda" },
  { title: "Di luar batas wajar", sub: "Nilai yang tidak mungkin benar", tone: "warning", word: "batas wajar" },
];
const pagiScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const p = enter();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ ...card, display: "flex", alignItems: "center", gap: 32, padding: "36px 52px", opacity: p, transform: `translateY(${(1 - p) * 24}px)` }}>
        <div style={{ width: 120, height: 120, borderRadius: 60, background: C.muted, display: "grid", placeItems: "center" }}>
          <User size={62} color={C.mutedForeground} strokeWidth={1.8} />
        </div>
        <div>
          <div style={{ fontSize: 46, fontWeight: 700, letterSpacing: -1 }}>Pagi hari, Puskesmas Sukamaju</div>
          <div style={{ fontSize: 28, color: C.mutedForeground, marginTop: 8 }}>Jadwal semalam sudah berjalan</div>
          <div style={{ display: "flex", marginTop: 16 }}><RoleBadge label="Petugas Puskesmas" size={22} /></div>
        </div>
      </div>
      <div style={{ display: "flex", gap: 36, marginTop: 56 }}>
        {TOPICS.map((t) => {
          const q = cue(1, "e3-02", t.word);
          return (
            <div key={t.title} style={{ ...card, width: 520, padding: "34px 38px", opacity: q, transform: `translateY(${(1 - q) * 28}px)` }}>
              <div style={{ display: "flex" }}><Pill text={t.title} tone={t.tone} size={30} /></div>
              <div style={{ fontSize: 30, fontWeight: 600, marginTop: 24 }}>{t.sub}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- 7. kenapa ditahan (e3-18 .. e3-22) ----------
// Angka dari app/services/plausibility.py: GDS 10–2000 (450 lolos), BB dewasa 20–300 (6 ditahan).
const CASES: { label: string; value: string; range: string; ok: boolean; k: number; id: string; word: string }[] = [
  { label: "Gula darah sewaktu", value: "450 mg/dl", range: "batas 10–2000", ok: true, k: 1, id: "e3-19", word: "Gula darah" },
  { label: "Berat badan, dewasa", value: "6 kg", range: "batas 20–300", ok: false, k: 2, id: "e3-20", word: "Berat enam" },
];
const RULES: { text: string; k: number; id: string; word: string }[] = [
  { text: "Tidak dikirim ke ASIK", k: 3, id: "e3-21", word: "tidak pernah dikirim" },
  { text: "Tidak diganti nilai default", k: 3, id: "e3-21", word: "diganti" },
  { text: "ASIK punya nilai wajar: nilai ASIK dipakai", k: 4, id: "e3-22", word: "nilai ASIK dipakai" },
  { text: "Tidak ada: form ditahan sampai SIMPUS diperbaiki", k: 4, id: "e3-22", word: "formnya ditahan" },
];
const kenapaScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={enter()}>Mustahil, bukan sekadar tidak normal</Heading>
      <div style={{ display: "flex", gap: 36, marginTop: 56 }}>
        {CASES.map((c) => {
          const q = cue(c.k, c.id, c.word);
          return (
            <div key={c.label} style={{ ...card, width: 520, padding: "32px 38px", opacity: q, transform: `translateY(${(1 - q) * 28}px)` }}>
              <div style={{ fontSize: 26, color: C.mutedForeground }}>{c.label}</div>
              <div style={{ fontSize: 64, fontWeight: 700, letterSpacing: -1.5, marginTop: 6, fontVariantNumeric: "tabular-nums" }}>{c.value}</div>
              <div style={{ display: "flex", alignItems: "center", gap: 14, marginTop: 16 }}>
                <Pill text={c.ok ? "Dikirim" : "Ditahan"} tone={c.ok ? "success" : "destructive"} />
                <span style={{ fontSize: 24, color: C.mutedForeground }}>{c.range}</span>
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ ...card, marginTop: 40, padding: "18px 40px", width: 1076, opacity: seg >= 3 ? 1 : 0 }}>
        {RULES.map((r, i) => {
          const q = cue(r.k, r.id, r.word);
          const Icon: LucideIcon = i < 2 ? X : i === 2 ? Check : AlertTriangle;
          const tone: Tone = i < 2 ? "destructive" : i === 2 ? "success" : "warning";
          return (
            <div key={r.text} style={{ display: "flex", alignItems: "center", gap: 20, height: 64, opacity: q, transform: `translateX(${(1 - q) * -16}px)` }}>
              <div style={{ width: 40, height: 40, borderRadius: 20, background: TONE[tone][0], display: "grid", placeItems: "center" }}><Icon size={24} color={TONE[tone][1]} strokeWidth={2.6} /></div>
              <div style={{ fontSize: 30, fontWeight: 600 }}>{r.text}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- 11. Siti memperbaiki (e3-36) ----------
const FIXES = [{ nama: "Lestari", from: "6", to: "60" }, { nama: "Hendra", from: "7", to: "72" }];
const SitiScene = () => {
  const { s, out } = useScene();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ ...card, display: "flex", alignItems: "center", gap: 32, padding: "36px 52px", opacity: s(0) }}>
        <div style={{ width: 120, height: 120, borderRadius: 60, background: C.muted, display: "grid", placeItems: "center" }}>
          <User size={62} color={C.mutedForeground} strokeWidth={1.8} />
        </div>
        <div>
          <div style={{ fontSize: 46, fontWeight: 700, letterSpacing: -1 }}>Siti Rahmawati, A.Md.Kep.</div>
          <div style={{ fontSize: 28, color: C.mutedForeground, marginTop: 8 }}>Perawat · mencatat kunjungan di SIMPUS</div>
          <div style={{ display: "flex", marginTop: 16 }}><RoleBadge label="SIMPUS · Perawat" size={22} /></div>
        </div>
      </div>
      <div style={{ display: "flex", gap: 36, marginTop: 56 }}>
        {FIXES.map((f) => {
          const q = s(at("e3-36", f.nama) - 4);
          return (
            <div key={f.nama} style={{ ...card, width: 460, padding: "30px 38px", opacity: q, transform: `translateY(${(1 - q) * 28}px)` }}>
              <div style={{ fontSize: 30, fontWeight: 700 }}>{f.nama} · Berat badan</div>
              <div style={{ display: "flex", alignItems: "center", gap: 22, marginTop: 18, fontSize: 52, fontWeight: 700 }}>
                <span style={{ color: C.destructive, textDecoration: "line-through" }}>{f.from} kg</span>
                <ArrowRight size={40} color={C.mutedForeground} />
                <span style={{ color: C.success }}>{f.to} kg</span>
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- 13. malam berikutnya (e3-44 .. e3-48) ----------
// Benar menurut kode (CLAUDE.md §9): pull -> content_hash berubah; Hendra (Cocok) di-reset oleh _reset_corrected;
// Lestari (didaftarkan semalam) jadi Cocok setelah Baca ASIK, lalu merge melepas tahanan (_released_hold).
const NIGHT: { icon: LucideIcon; title: string; sub: string; k: number; id: string; word: string }[] = [
  { icon: Database, title: "Tarik SIMPUS", sub: "Ada data yang berubah", k: 1, id: "e3-45", word: "menarik" },
  { icon: RefreshCw, title: "Baca ASIK", sub: "Lestari sudah terdaftar", k: 2, id: "e3-46", word: "terdaftar" },
  { icon: GitMerge, title: "Gabung ulang", sub: "Lestari dan Hendra", k: 2, id: "e3-46", word: "digabung ulang" },
  { icon: Upload, title: "Isi ASIK", sub: "Form Gizi terkirim", k: 2, id: "e3-46", word: "dikirim" },
];
const koreksiScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const hendra = cue(3, "e3-47", "Hendra");
  const lookback = cue(4, "e3-48", "tiga hari");
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={enter()}>Jadwal berikutnya</Heading>
      <div style={{ fontSize: 30, color: C.mutedForeground, marginTop: 14, opacity: cue(0, "e3-44", "jadwal berikutnya") }}>
        Perbaiki di SIMPUS · CKG Bot menggabungkan ulang dan mengirim ke ASIK
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 20, marginTop: 56 }}>
        {NIGHT.map((n, i) => {
          const q = cue(n.k, n.id, n.word);
          const Icon = n.icon;
          return (
            <div key={n.title} style={{ display: "flex", alignItems: "center", gap: 20 }}>
              {i > 0 && <div style={{ opacity: q }}><ArrowRight size={36} color={C.mutedForeground} /></div>}
              <div style={{ ...card, width: 300, padding: "30px 24px", textAlign: "center", opacity: q, transform: `translateY(${(1 - q) * 24}px)` }}>
                <div style={{ width: 76, height: 76, margin: "0 auto", borderRadius: 22, background: C.primarySoft, display: "grid", placeItems: "center" }}><Icon size={40} color={C.primary} /></div>
                <div style={{ fontSize: 30, fontWeight: 700, marginTop: 18 }}>{n.title}</div>
                <div style={{ fontSize: 23, color: C.mutedForeground, marginTop: 6 }}>{n.sub}</div>
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ display: "flex", gap: 28, marginTop: 44 }}>
        <div style={{ ...card, padding: "20px 30px", display: "flex", gap: 16, alignItems: "center", opacity: hendra }}>
          <span style={{ fontSize: 28, fontWeight: 600 }}>Hendra · berat 72 = 72</span><Pill text="Sesuai" tone="success" />
        </div>
        <div style={{ borderRadius: 18, background: C.warningSoft, padding: "20px 30px", fontSize: 28, fontWeight: 600, color: C.warning, opacity: lookback }}>
          Otomatis untuk ±3 hari terakhir · lebih lama: hubungi admin
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Outro = () => (
  <Recap
    steps={[
      "Analisis Konflik: pertanyaan yang jawabannya berbeda",
      "Pemeriksaan mengikuti SIMPUS, identitas mengikuti ASIK",
      "Nilai mustahil tidak pernah dikirim ke ASIK",
      "Perbaiki di SIMPUS: jadwal berikutnya mengirim ulang",
    ]}
    nextTitle="Memantau Seluruh Puskesmas" nextSub="Episode 4" />
);

const BOT = "simpus.app/ckg-bot";
const meta: ClipMeta = {
  "ep3-masuk": { role: "SIMPUS · Petugas", url: "simpus.app" },
  "ep3-pagi": {
    role: "CKG Bot · Petugas", url: `${BOT}/patients`,
    phases: [
      { from: { ev: "click", label: "Lestari" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Kembali" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Hendra" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Progress Sync" }, url: `${BOT}/sync-jobs` },
      { from: { ev: "click", label: "Analisis Konflik" }, url: `${BOT}/merge-conflicts` },
      { from: { ev: "click", label: "Pasien CKG" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Sumarni" }, url: `${BOT}/patients/…` },
    ],
    callouts: [
      { at: { ev: "focus", label: "batas wajar Lestari" }, text: "Berat Badan (Kg): wajar 20–300", ms: 2800 },
      { at: { ev: "focus", label: "form terisi Lestari" }, text: "Form Gizi ditahan", ms: 2600 },
    ],
  },
  "ep3-simpus": {
    role: "SIMPUS · Perawat", url: "simpus.app",
    phases: [
      { from: { mark: "penuh-kunjungan" }, url: "simpus.app/kunjungan" },
      { from: { ev: "click", label: "Lihat Detail lestari" }, url: "simpus.app/kunjungan/…" },
      { from: { ev: "click", label: "Kembali" }, url: "simpus.app/kunjungan" },
      { from: { ev: "click", label: "Lihat Detail hendra" }, url: "simpus.app/kunjungan/…" },
    ],
  },
  "ep3-sesudah": {
    role: "CKG Bot · Petugas", url: `${BOT}/patients`,
    phases: [
      { from: { ev: "click", label: "Lestari" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Progress Sync" }, url: `${BOT}/sync-jobs` },
      { from: { ev: "click", label: "Analisis Konflik" }, url: `${BOT}/merge-conflicts` },
    ],
  },
};

const clipSeg = (clip: string, id: string): SegSpec => ({ id, clip, from: { mark: id }, to: { mark: `${id}-akhir` } });
const ids = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => `e3-${String(from + i).padStart(2, "0")}`);

const specs: SegSpec[] = [
  { id: "e3-00", motion: Intro },
  // (kartu + narasi "fiktif" disisipkan otomatis oleh buildTimeline)
  { id: "e3-01", motion: pagiScene(0, false), pad: 0.3 },
  { id: "e3-02", motion: pagiScene(1, true), pad: 0.8 },
  clipSeg("ep3-masuk", "e3-03"),
  ...ids(4, 17).map((id) => clipSeg("ep3-pagi", id)),
  { id: "e3-18", motion: kenapaScene(0, false), pad: 0.3 },
  { id: "e3-19", motion: kenapaScene(1, false), pad: 0.3 },
  { id: "e3-20", motion: kenapaScene(2, false), pad: 0.3 },
  { id: "e3-21", motion: kenapaScene(3, false), pad: 0.3 },
  { id: "e3-22", motion: kenapaScene(4, true), pad: 0.8 },
  ...ids(23, 35).map((id) => clipSeg("ep3-pagi", id)),
  { id: "e3-36", motion: SitiScene, pad: 0.8 },
  ...ids(37, 43).map((id) => clipSeg("ep3-simpus", id)),
  { id: "e3-44", motion: koreksiScene(0, false), pad: 0.3 },
  { id: "e3-45", motion: koreksiScene(1, false), pad: 0.3 },
  { id: "e3-46", motion: koreksiScene(2, false), pad: 0.3 },
  { id: "e3-47", motion: koreksiScene(3, false), pad: 0.3 },
  { id: "e3-48", motion: koreksiScene(4, true), pad: 1 },
  ...ids(49, 53).map((id) => clipSeg("ep3-sesudah", id)),
  { id: "e3-54", motion: Outro, pad: 1.5 },
];

export const ep3 = buildTimeline(specs, D, narration);
export const Ep3: React.FC = () => <Episode episode={EP} segs={ep3.segs} narration={narration} durasi={D} meta={meta} />;
