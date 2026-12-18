// Ep. 2 — Satu Kali Catat di SIMPUS, Terisi di ASIK (rancangan §2, case 2.1–2.7). Petugas.
// Rekaman:
//   record/ep2_simpus.mjs  → ep2-simpus (Siti, Darmawan penuh), ep2-simpus-cepat (Sumarni, Fajar, Lestari, Hendra)
//   record/ep2_ckgbot.mjs  → ep2-rina (Rina klik menu CKG Bot di SIMPUS), ep2-ckgbot (tab CKG Bot dari menu itu)
// Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir" (pola ep1). Logo Demak di semua klip SIMPUS disamarkan di
// halaman oleh perekam (CSS). NIK: di ep2-ckgbot disamarkan di halaman (CSS); di klip SIMPUS lewat region "nik-<n>"
// yang ditulis record/ep2_blur_nik.py (OCR) — kunjungan 17/12 tidak bisa direkam ulang.
// Malam hari (2.2) = motion graphic: petugas tidak bisa membuka Jadwal Harian / detail sync, jadi mode R tidak dipakai.
import { ClipboardCheck, MapPin, Moon, Stethoscope, User, UserX, type LucideIcon } from "lucide-react";
import { AbsoluteFill, Freeze, OffthreadVideo, staticFile, useVideoConfig } from "remotion";
import durasiJson from "../../public/narasi/ep2/durasi.json";
import naskah from "../../narasi/ep2.json";
import { BrowserFrame } from "../components/BrowserFrame";
import { type Blur } from "../components/ClipScene";
import { Episode, type ClipMeta } from "../components/Episode";
import { FlowDiagram, FLOW_STEPS } from "../components/FlowDiagram";
import { useScene } from "../components/fade";
import { Recap } from "../components/Recap";
import { RoleBadge } from "../components/RoleBadge";
import { TitleCard } from "../components/TitleCard";
import { clip, timeOf, type Clip } from "../lib/clips";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, FPS, fontFamily } from "../theme";

const EP = "ep2";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Intro = () => (
  <TitleCard episode="Episode 2" title={["Satu Kali Catat di SIMPUS,", "Terisi di ASIK"]} sub="Kunjungan CKG dicatat sekali, CKG Bot yang mengisi ASIK." audience="Petugas Puskesmas" />
);

const useCue = (seg: number, last: boolean) => {
  const { frame, s, out } = useScene();
  const cue = (k: number, id: string, word: string, lead = 4) => (k < seg ? 1 : k > seg ? 0 : s(at(id, word) - lead));
  const enter = (delay = 0) => (seg === 0 ? s(delay) : 1);
  return { frame, s, cue, enter, out: last ? out : 1 };
};

const Heading: React.FC<{ children: React.ReactNode; p: number }> = ({ children, p }) => (
  <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, color: C.foreground, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{children}</div>
);

const IconTile: React.FC<{ icon: LucideIcon; tone?: string; soft?: string; size?: number }> = ({ icon: Icon, tone = C.primary, soft = C.primarySoft, size = 64 }) => (
  <div style={{ width: size, height: size, flex: "none", borderRadius: size * 0.28, background: soft, display: "grid", placeItems: "center" }}>
    <Icon size={size * 0.53} color={tone} />
  </div>
);

// ---------- Siti dan lima warga (e2-01, e2-01b) ----------
const WARGA = ["Bapak Darmawan", "Ibu Sumarni", "Fajar", "Ibu Lestari", "Bapak Hendra"];
const sitiScene = (seg: number, last: boolean) => () => {
  const { s, enter, out } = useCue(seg, last);
  const p = enter();
  const lima = seg === 1 ? at("e2-01b", "lima") - 6 : 1e6;
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ ...card, display: "flex", alignItems: "center", gap: 36, padding: "40px 56px", opacity: p, transform: `translateY(${(1 - p) * 24}px)` }}>
        <div style={{ width: 132, height: 132, borderRadius: 66, background: C.muted, display: "grid", placeItems: "center" }}>
          <User size={68} color={C.mutedForeground} strokeWidth={1.8} />
        </div>
        <div>
          <div style={{ fontSize: 50, fontWeight: 700, letterSpacing: -1 }}>Siti Rahmawati, A.Md.Kep.</div>
          <div style={{ fontSize: 30, color: C.mutedForeground, marginTop: 8 }}>Perawat · Puskesmas Sukamaju</div>
          <div style={{ display: "flex", marginTop: 18 }}><RoleBadge label="SIMPUS · Perawat" size={22} /></div>
        </div>
      </div>
      <div style={{ display: "flex", gap: 22, marginTop: 60 }}>
        {WARGA.map((w, i) => {
          const q = s(lima + i * 5);
          return (
            <div key={w} style={{ ...card, width: 270, padding: "26px 24px", display: "flex", flexDirection: "column", alignItems: "center", gap: 14, opacity: q, transform: `translateY(${(1 - q) * 26}px)` }}>
              <IconTile icon={Stethoscope} size={60} />
              <div style={{ fontSize: 27, fontWeight: 600, textAlign: "center" }}>{w}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- montase empat pasien, dari ep2-simpus-cepat (e2-16 .. e2-18) ----------
// Komponen lokal: memutar potongan rekaman lebih cepat (ClipScene memetakan waktu 1:1). NIK tetap disamarkan
// dengan region "nik-<n>" yang sama seperti di ClipScene.
const VW = 1440, VH = 810;
let cepatClip: Clip | null = null;
const cepat = () => (cepatClip ??= clip("ep2-simpus-cepat"));
const T = (mark: string) => timeOf(cepat(), { mark });
const nikAt = (c: Clip, t: number) =>
  c.events.filter((e) => e.type === "region" && e.label?.startsWith("nik-") && e.t <= t && t < timeOf(c, { mark: `${e.label!.replace(/x$/, "")}-akhir` }));

const Screen: React.FC<{ t: number; width: number; hl?: { x: number; y: number; w: number; h: number; tone: string; p: number } }> = ({ t, width, hl }) => {
  const c = cepat();
  const k = width / VW;
  return (
    <div style={{ position: "relative", width, height: VH * k, overflow: "hidden", background: "white" }}>
      <div style={{ position: "absolute", left: 0, top: 0, width: VW, height: VH, transformOrigin: "0 0", transform: `scale(${k})` }}>
        <Freeze frame={Math.round((t / 1000) * FPS)}>
          <OffthreadVideo src={staticFile("rekaman/ep2-simpus-cepat.mp4")} muted style={{ width: VW, height: VH, display: "block" }} />
        </Freeze>
        {nikAt(c, t).map((b) => (
          <div key={b.label} style={{ position: "absolute", left: b.x - 6, top: b.y - 6, width: b.w + 12, height: b.h + 12, borderRadius: 10, backdropFilter: "blur(12px) saturate(.6)", background: "rgba(235,235,240,.55)" }} />
        ))}
        {hl && (
          <div style={{ position: "absolute", left: hl.x - 8, top: hl.y - 8, width: hl.w + 16, height: hl.h + 16, borderRadius: 12, border: `4px solid ${hl.tone}`, opacity: hl.p }} />
        )}
      </div>
    </div>
  );
};

const Chip: React.FC<{ children: React.ReactNode; tone?: string; soft?: string }> = ({ children, tone = C.foreground, soft = C.card }) => (
  <div style={{ fontSize: 26, fontWeight: 600, color: tone, background: soft, padding: "10px 20px", borderRadius: 14, boxShadow: "0 1px 2px rgba(0,0,0,.06)" }}>{children}</div>
);

/** e2-16: keempat kunjungan diputar bersamaan, sangat cepat. */
const MontaseEmpat = () => {
  const { frame, s, out } = useScene();
  // Mulai saat halaman sudah dimuat (tanpa layar kosong). Sumarni dari antrean: sesudah Simpan pendaftarannya
  // SIMPUS sempat menampilkan halaman kosong (dimuat ulang).
  const pasien = [["sumarni", "Ibu Sumarni", "penuh-antrian-sumarni"], ["fajar", "Fajar", "penuh-daftar-fajar"], ["lestari", "Ibu Lestari", "penuh-daftar-lestari"], ["hendra", "Bapak Hendra", "penuh-daftar-hendra"]];
  return (
    <AbsoluteFill style={{ fontFamily, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 26 }}>
        {pasien.map(([key, nama, mulai], i) => {
          const a = T(mulai), b = T(`${key}-selesai`);
          const p = s(i * 3);
          const t = a + Math.min(1, frame / 130) * (b - a);
          return (
            <div key={key} style={{ position: "relative", opacity: p, transform: `scale(${0.96 + 0.04 * p})` }}>
              <BrowserFrame url="simpus.app" role="SIMPUS · Perawat" width={720} scale={0.6}>
                <Screen t={t} width={720} />
              </BrowserFrame>
              <div style={{ position: "absolute", left: 18, bottom: 18 }}><Chip>{nama}</Chip></div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

type Piece = { from: string; to: string; nama: string; hl?: { label: string; tone: string; text: string } };
/** Satu atau beberapa potongan berurutan; tiap potongan mendapat bagian waktu yang sama. */
const montase = (pieces: Piece[]) => () => {
  const { frame, s, out } = useScene();
  const per = useVideoConfig().durationInFrames / pieces.length;
  const i = Math.min(pieces.length - 1, Math.floor(frame / per));
  const pc = pieces[i];
  const local = frame - i * per;
  const a = T(pc.from), b = T(pc.to);
  const t = a + Math.min(1, local / (per - 8)) * (b - a);
  const ev = pc.hl ? cepat().events.find((e) => e.type === "typed" && e.label === pc.hl!.label && e.t >= a && e.t <= b) : undefined;
  const hp = ev && t >= ev.t ? s(i * per + ((ev.t - a) / (b - a)) * (per - 8)) : 0;
  return (
    <AbsoluteFill style={{ fontFamily, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ position: "relative" }}>
        <BrowserFrame url="simpus.app" role="SIMPUS · Perawat" width={1520}>
          <Screen t={t} width={1520} hl={ev && pc.hl ? { x: ev.x, y: ev.y, w: ev.w, h: ev.h, tone: pc.hl.tone, p: hp } : undefined} />
        </BrowserFrame>
        <div style={{ position: "absolute", left: 24, top: 74, display: "flex", gap: 14 }}>
          <Chip>{pc.nama}</Chip>
          {pc.hl && <div style={{ opacity: hp }}><Chip tone={pc.hl.tone} soft={pc.hl.tone === C.destructive ? C.destructiveSoft : C.primarySoft}>{pc.hl.text}</Chip></div>}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ---------- SIMPUS menerima tanpa peringatan (e2-19) ----------
const TanpaPeringatan = () => {
  const { s, out } = useScene();
  const q = s(at("e2-19", "Akibatnya") - 4);
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={s(0)}>SIMPUS menerima tanpa peringatan</Heading>
      <div style={{ display: "flex", gap: 30, marginTop: 64 }}>
        {[["Ibu Lestari", "6 kg"], ["Bapak Hendra", "7 kg"]].map(([n, v], i) => {
          const p = s(6 + i * 5);
          return (
            <div key={n} style={{ ...card, width: 420, padding: "30px 36px", opacity: p, transform: `translateY(${(1 - p) * 24}px)` }}>
              <div style={{ fontSize: 28, color: C.mutedForeground }}>{n} · Berat badan</div>
              <div style={{ fontSize: 64, fontWeight: 700, color: C.destructive, marginTop: 6 }}>{v}</div>
            </div>
          );
        })}
      </div>
      <div style={{ ...card, marginTop: 50, padding: "22px 36px", fontSize: 30, fontWeight: 500, opacity: q }}>
        Dibahas di <span style={{ fontWeight: 700, color: C.primary }}>Episode 3</span>
      </div>
    </AbsoluteFill>
  );
};

// ---------- malam harinya (e2-20 .. e2-26) ----------
const HITUNG = [
  "5 kunjungan CKG dari SIMPUS",
  "4 pasien sudah ada di ASIK",
  "3 cocok · 2 hanya SIMPUS · 1 hanya ASIK",
  "3 pasien diisi pemeriksaannya",
  "2 pasien baru didaftarkan",
];
const malamScene = (seg: number, last: boolean) => () => {
  const { s, enter, out } = useCue(seg, last);
  const active = seg === 0 ? -1 : seg <= 5 ? seg - 1 : FLOW_STEPS.length;
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
        <Moon size={52} color={C.primary} style={{ opacity: enter() }} />
        <Heading p={enter()}>Malam harinya</Heading>
      </div>
      <div style={{ marginTop: 70 }}>
        <FlowDiagram active={active} hl={seg >= 1 && seg <= 5 ? s(2, 14) : 1} enter={(i) => enter(6 + i * 5)} />
      </div>
      <div style={{ height: 90, marginTop: 50, display: "grid", placeItems: "center" }}>
        {seg >= 1 && seg <= 5 && <div style={{ opacity: s(6) }}><Chip tone={C.primary} soft={C.primarySoft}>{HITUNG[seg - 1]}</Chip></div>}
        {seg === 6 && (
          <div style={{ fontSize: 30, fontWeight: 600, color: C.success, background: C.successSoft, padding: "16px 30px", borderRadius: 18, opacity: s(4) }}>
            Otomatis, tanpa perlu membuka komputer
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

// ---------- alamat default (e2-50) ----------
const ALAMAT = [["Provinsi", "Jawa Barat"], ["Kabupaten/Kota", "Garut"], ["Kecamatan", "Tarogong Kidul"], ["Kelurahan", "Jayaraga"]];
const AlamatDefault = () => {
  const { s, out } = useScene();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
        <IconTile icon={MapPin} size={72} />
        <Heading p={s(0)}>Alamat default pasien baru</Heading>
      </div>
      <div style={{ ...card, marginTop: 56, padding: "18px 44px", width: 900, opacity: s(4) }}>
        {ALAMAT.map(([k, v], i) => {
          const q = s(8 + i * 4);
          return (
            <div key={k} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", height: 84, borderBottom: i < 3 ? `1px solid ${C.border}` : undefined, opacity: q }}>
              <div style={{ fontSize: 28, color: C.mutedForeground }}>{k}</div>
              <div style={{ fontSize: 34, fontWeight: 600 }}>{v}</div>
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 34, fontSize: 26, color: C.mutedForeground, opacity: s(26) }}>Disiapkan Rina di Episode 1</div>
    </AbsoluteFill>
  );
};

// ---------- Wati: dua kemungkinan (e2-56, e2-57) ----------
const watiScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const a = enter(4), b = cue(1, "e2-57", "belum datang");
  const box = (p: number, icon: LucideIcon, tone: string, soft: string, judul: string, isi: string) => (
    <div style={{ ...card, width: 640, padding: "34px 38px", display: "flex", gap: 24, opacity: p, transform: `translateY(${(1 - p) * 26}px)` }}>
      <IconTile icon={icon} tone={tone} soft={soft} size={72} />
      <div>
        <div style={{ fontSize: 34, fontWeight: 700, letterSpacing: -0.5 }}>{judul}</div>
        <div style={{ fontSize: 27, color: C.mutedForeground, marginTop: 10, lineHeight: 1.35 }}>{isi}</div>
      </div>
    </div>
  );
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={enter()}>Ibu Wati: Hanya ASIK</Heading>
      <div style={{ display: "flex", gap: 34, marginTop: 64 }}>
        {box(a, ClipboardCheck, C.primary, C.primarySoft, "Sudah diperiksa", "Buka kunjungannya di SIMPUS, nyalakan tanda Kunjungan CKG. Jadwal berikutnya mencocokkannya.")}
        {box(b, UserX, C.mutedForeground, C.muted, "Belum datang", "Tidak perlu tindakan apa pun.")}
      </div>
    </AbsoluteFill>
  );
};

const Outro = () => (
  <Recap
    steps={[
      "Catat kunjungan sekali di SIMPUS, centang Cek Kesehatan Gratis",
      "Malam harinya CKG Bot mengisi dan mendaftarkan pasien ke ASIK",
      "Pasien CKG: status Cocok, Hanya SIMPUS, Hanya ASIK",
      "Detail pasien: bandingkan nilai ASIK dan SIMPUS",
      "Progress Sync: hasil pengisian ASIK per pasien",
    ]}
    nextTitle="Konflik dan Nilai di Luar Batas Wajar" nextSub="Episode 3" />
);

// ---------- klip ----------
const nikBlur = (name: string): Blur[] =>
  clip(name).events.filter((e) => e.type === "region" && e.label?.startsWith("nik-")).map((e) => ({ region: e.label!, to: { mark: `${e.label!.replace(/x$/, "")}-akhir` }, pad: 6 }));

const BOT = "simpus.app/ckg-bot";
const meta: ClipMeta = {
  "ep2-simpus": {
    role: "SIMPUS · Perawat", url: "simpus.app",
    phases: [
      { from: { mark: "penuh-daftar-darmawan" }, url: "simpus.app/pendaftaran" },
      { from: { mark: "penuh-antrian-darmawan" }, url: "simpus.app/antrian" },
      { from: { mark: "penuh-skrining-darmawan" }, url: "simpus.app/skrining-ilp" },
      { from: { mark: "penuh-anamnesis-darmawan" }, url: "simpus.app/anamnesis" },
      { from: { mark: "penuh-kunjungan-darmawan" }, url: "simpus.app/kunjungan" },
    ],
    blur: nikBlur("ep2-simpus"),
    callouts: [{ at: { ev: "focus", label: "kotak Kunjungan CKG" }, text: "Wajib untuk CKG Bot", ms: 3000 }],
  },
  "ep2-rina": { role: "SIMPUS · Petugas", url: "simpus.app" },
  "ep2-ckgbot": {
    role: "CKG Bot · Petugas", url: `${BOT}/sso`,
    phases: [
      { from: { mark: "penuh-masuk" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Buka Darmawan" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Kembali" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Buka Fajar" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Kembali lagi" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Progress Sync" }, url: `${BOT}/sync-jobs` },
    ],
    callouts: [
      { at: { ev: "focus", label: "banner batas wajar" }, text: "Dibahas di Episode 3", ms: 2600 },
      { at: { ev: "focus", label: "filter masih Cocok" }, text: "Filter tetap tersimpan", ms: 2800 },
    ],
  },
};

const clipSeg = (c: string, id: string): SegSpec => ({ id, clip: c, from: { mark: id }, to: { mark: `${id}-akhir` } });
const ids = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => `e2-${String(from + i).padStart(2, "0")}`);
const ck = (...list: string[]) => list.map((id) => clipSeg("ep2-ckgbot", id));

const specs: SegSpec[] = [
  { id: "e2-00", motion: Intro },
  { id: "e2-01", motion: sitiScene(0, false), pad: 0.3 },
  { id: "e2-01b", motion: sitiScene(1, true), pad: 0.8 },
  // Login Siti: halaman dasbor SIMPUS lambat dimuat (±20 dtk); dipotong sesudah klik Login.
  { id: "e2-02", clip: "ep2-simpus", from: { mark: "e2-02" }, to: { ev: "click", label: "Login", shift: 1200 } },
  ...ids(3, 14).map((id) => clipSeg("ep2-simpus", id)),
  // Mark akhir e2-15 tercatat sesudah frame video terakhir (lib.mjs): sampai akhir video.
  { id: "e2-15", clip: "ep2-simpus", from: { mark: "e2-15" }, to: "end" },
  { id: "e2-16", motion: MontaseEmpat, screen: true, pad: 0.8 },
  { id: "e2-17", motion: montase([
    { from: "sumarni-tinggi", to: "sumarni-tinggi-akhir", nama: "Ibu Sumarni", hl: { label: "Tinggi", tone: C.primary, text: "Tinggi 158 cm" } },
    { from: "fajar-daftar", to: "fajar-ckg", nama: "Fajar" },
  ]), screen: true, pad: 0.6 },
  { id: "e2-18", motion: montase([
    { from: "lestari-berat", to: "lestari-berat-akhir", nama: "Ibu Lestari", hl: { label: "Berat", tone: C.destructive, text: "Berat 6 kg" } },
    { from: "hendra-berat", to: "hendra-berat-akhir", nama: "Bapak Hendra", hl: { label: "Berat", tone: C.destructive, text: "Berat 7 kg" } },
  ]), screen: true, pad: 1.2 },
  { id: "e2-19", motion: TanpaPeringatan, pad: 0.8 },
  ...ids(20, 26).map((id, i) => ({ id, motion: malamScene(i, i === 6), pad: i === 6 ? 1 : 0.3 })),
  clipSeg("ep2-rina", "e2-27"),
  ...ck(...ids(28, 31), "e2-31b", "e2-31c", "e2-31d", "e2-32", "e2-32b", ...ids(33, 43), "e2-43b", ...ids(44, 49), "e2-49b"),
  { id: "e2-50", motion: AlamatDefault, pad: 0.8 },
  ...ck("e2-51", "e2-52", "e2-52b", ...ids(53, 55)),
  { id: "e2-56", motion: watiScene(0, false), pad: 0.3 },
  { id: "e2-57", motion: watiScene(1, true), pad: 0.8 },
  ...ck(...ids(58, 64)),
  { id: "e2-65", motion: Outro, pad: 1.5 },
];

export const ep2 = buildTimeline(specs, D, narration);
export const Ep2: React.FC = () => <Episode episode={EP} segs={ep2.segs} narration={narration} durasi={D} meta={meta} />;
