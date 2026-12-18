// Ep. 4 — Memantau Seluruh Puskesmas (rancangan §2, case 4.1–4.4). Pemantau (akun prod: semua puskesmas, hanya baca).
// Rekaman: record/ep4.mjs (satu klip ep4-pemantau). Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir".
//
// RENCANA ADEGAN (blok narasi di narasi/ep4.json; M = motion, L = rekaman langsung)
//  e4-00            M  Kartu judul.                       (kartu + narasi "fiktif" disisipkan buildTimeline)
//  e4-01..03        M  Siapa Pemantau: dr. Agus Setiawan, Dinkes Kabupaten; semua puskesmas, hanya baca;
//                      bisa melihat vs tidak bisa mengubah/menjalankan.
//  e4-04..08        L  4.1 Login: halaman login (catatan "Petugas puskesmas masuk dari SIMPUS…"), pilih radio
//                      "Pemantau" (bawaan "Admin"), email + kata sandi (typeSecret), Masuk → /patients;
//                      sidebar: label "Pemantau", nama + email; menu tepat tiga (Pasien CKG, Jobs › Progress Sync,
//                      Analisis Konflik).
//  e4-09..11        L  4.2 Pasien CKG: filter tanggal bawaan = hari ini → klik × "Hapus filter tanggal";
//                      semua puskesmas, terbaru di atas, kolom Puskesmas (useIsAdmin); banner kuning batas wajar.
//  e4-12..19        L  Filter Puskesmas (AsyncCombobox, ketik untuk mencari) → Sukamaju; buka Darmawan:
//                      kanan atas "Puskesmas Sukamaju • tanggal", tanpa tombol aksi, tab Tergabung; Kembali
//                      (filter tetap, zustand).
//  e4-20..25        L  Mekarsari: lencana "Terkirim ke ASIK" / "Terdaftar di ASIK" di tanggal terbaru;
//                      e4-21b..d: lencana "Tidak didaftarkan otomatis" → Buka → alasan di atas (AsikStatusNotice,
//                      tanpa tautan perbaikan untuk Pemantau: "Pasien sudah tercatat menerima layanan di ASIK.") →
//                      Kembali; banner → "Lihat pasien" → lencana "Di luar batas wajar" → "Tampilkan semua pasien".
//  e4-26..28        L  Sindangsari: semuanya "Hanya ASIK" (belum tertaut SIMPUS) → tanyakan tim CKG Bot.
//  e4-29..32        L  Cibening: beberapa hari terakhir semuanya "Hanya SIMPUS" + "Tidak didaftarkan otomatis";
//                      gulir ke Cocok terakhir. Alasan per pasien TIDAK dibuka di Cibening: di DB video semua jadwal
//                      wajib mati (§5.1), jadi alasannya "Jadwal otomatis mati", bukan "Login ASIK dijeda".
//  e4-33..40        L  4.3 Progress Sync: kolom Puskesmas; e4-34b Keterangan "1 form ditahan: …" (Sukamaju);
//                      status "Gagal" → kolom Keterangan (kalimat Dukcapil);
//                      Semua status + Cibening → sync terakhir beberapa hari lalu; tanpa tautan detail (admin saja).
//  e4-41..46        L  Analisis Konflik: semua puskesmas; baris teratas; buka satu baris (ASIK vs SIMPUS);
//                      aturan klinis→SIMPUS, identitas→ASIK; pilih Mekarsari. (Label halaman ini masih bahasa
//                      Inggris sampai 4e64fb53; kini bahasa Indonesia.)
//  e4-47..48        L  4.4 Buka /dashboard lewat alamat → RoleGuard mengembalikan ke /patients tanpa pesan.
//  e4-49..52        M  Siapa yang dihubungi: data salah → petugas, perbaiki di SIMPUS; proses berhenti / belum
//                      terhubung / kredensial ASIK → tim CKG Bot; riwayat teknis (Jadwal Harian) hanya admin.
//  e4-53..54        L  Keluar → halaman login.
//  e4-55            M  Rangkuman, berikutnya Episode 5 (admin).
import { Check, Eye, Lock, MessageCircle, Stethoscope, User, Users, X, type LucideIcon } from "lucide-react";
import { AbsoluteFill } from "remotion";
import durasiJson from "../../public/narasi/ep4/durasi.json";
import naskah from "../../narasi/ep4.json";
import { Episode, type ClipMeta } from "../components/Episode";
import { useScene } from "../components/fade";
import { Recap } from "../components/Recap";
import { RoleBadge } from "../components/RoleBadge";
import { TitleCard } from "../components/TitleCard";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, fontFamily } from "../theme";

const EP = "ep4";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Intro = () => (
  <TitleCard episode="Episode 4" title={["Memantau", "Seluruh Puskesmas"]} sub="Pasien CKG, Progress Sync, dan Analisis Konflik, hanya baca." audience="Pemantau (dan Admin)" />
);

/** Adegan motion yang berlanjut melintasi beberapa blok narasi pendek (pola ep1). */
const useCue = (seg: number, last: boolean) => {
  const { frame, s, out } = useScene();
  const cue = (k: number, id: string, word: string, lead = 4) => (k < seg ? 1 : k > seg ? 0 : s(at(id, word) - lead));
  const enter = (delay = 0) => (seg === 0 ? s(delay) : 1);
  return { frame, s, cue, enter, out: last ? out : 1 };
};

const Heading: React.FC<{ children: React.ReactNode; p: number }> = ({ children, p }) => (
  <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, color: C.foreground, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{children}</div>
);

// ---------- siapa Pemantau (e4-01 .. e4-03) ----------
const PUSKESMAS = ["Sukamaju", "Mekarsari", "Cibening", "Sindangsari"];
const BISA = ["Pasien CKG", "Progress Sync", "Analisis Konflik"];
const TIDAK = ["Mengubah data", "Menjalankan proses"];
const agusScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const p = enter();
  const all = cue(1, "e4-02", "semua puskesmas");
  const ro = cue(1, "e4-02", "hanya untuk dibaca");
  const tidak = cue(2, "e4-03", "Tidak ada tombol");
  const bisa = cue(2, "e4-03", "Pemantau melihat");
  const List: React.FC<{ title: string; items: string[]; icon: LucideIcon; tone: "success" | "destructive"; q: number }> = ({ title, items, icon: Icon, tone, q }) => (
    <div style={{ ...card, width: 520, padding: "30px 36px", opacity: q, transform: `translateY(${(1 - q) * 24}px)` }}>
      <div style={{ fontSize: 26, fontWeight: 600, color: C.mutedForeground }}>{title}</div>
      {items.map((t) => (
        <div key={t} style={{ display: "flex", alignItems: "center", gap: 18, marginTop: 18 }}>
          <div style={{ width: 44, height: 44, borderRadius: 22, flex: "none", display: "grid", placeItems: "center", background: tone === "success" ? C.successSoft : C.destructiveSoft }}>
            <Icon size={26} color={tone === "success" ? C.success : C.destructive} strokeWidth={3} />
          </div>
          <div style={{ fontSize: 32, fontWeight: 600 }}>{t}</div>
        </div>
      ))}
    </div>
  );
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ ...card, display: "flex", alignItems: "center", gap: 36, padding: "36px 52px", opacity: p, transform: `translateY(${(1 - p) * 24}px)` }}>
        <div style={{ width: 120, height: 120, borderRadius: 60, background: C.muted, display: "grid", placeItems: "center" }}>
          <User size={62} color={C.mutedForeground} strokeWidth={1.8} />
        </div>
        <div>
          <div style={{ fontSize: 48, fontWeight: 700, letterSpacing: -1 }}>dr. Agus Setiawan</div>
          <div style={{ fontSize: 28, color: C.mutedForeground, marginTop: 6 }}>Dinas Kesehatan Kabupaten</div>
          <div style={{ display: "flex", marginTop: 16 }}><RoleBadge label="Pemantau" size={22} /></div>
        </div>
      </div>
      <div style={{ height: 300, marginTop: 48, display: "flex", alignItems: "center", justifyContent: "center", position: "relative", width: 1400 }}>
        {seg < 2 ? (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 30 }}>
            <div style={{ display: "flex", gap: 22 }}>
              {PUSKESMAS.map((n, i) => (
                <div key={n} style={{ ...card, borderRadius: 20, padding: "22px 28px", display: "flex", alignItems: "center", gap: 14, opacity: all, transform: `translateY(${(1 - all) * (20 + i * 6)}px)` }}>
                  <Stethoscope size={28} color={C.primary} />
                  <div style={{ fontSize: 30, fontWeight: 600 }}>{`Puskesmas ${n}`}</div>
                </div>
              ))}
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 14, fontSize: 30, fontWeight: 600, color: C.info, background: C.infoSoft, padding: "14px 28px", borderRadius: 18, opacity: ro }}>
              <Eye size={30} color={C.info} /> Hanya untuk dibaca
            </div>
          </div>
        ) : (
          <div style={{ display: "flex", gap: 40, alignItems: "flex-start" }}>
            <List title="Bisa melihat" items={BISA} icon={Check} tone="success" q={bisa} />
            <List title="Tidak bisa" items={TIDAK} icon={X} tone="destructive" q={tidak} />
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

// ---------- siapa yang dihubungi (e4-49 .. e4-52) ----------
const ROUTES: { k: number; id: string; word: string; problem: string[]; icon: LucideIcon; who: string; action: string }[] = [
  { k: 1, id: "e4-50", word: "Data pasien", problem: ["Data pasien salah", "Nilai di luar batas wajar"], icon: Users, who: "Petugas puskesmas", action: "Memperbaiki di SIMPUS" },
  { k: 2, id: "e4-51", word: "Proses puskesmas", problem: ["Proses puskesmas berhenti", "Belum terhubung ke SIMPUS", "Kredensial ASIK"], icon: MessageCircle, who: "Tim CKG Bot", action: "Admin memeriksa dan memperbaiki" },
];
const kontakScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const note = cue(3, "e4-52", "Riwayat teknis");
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={enter()}>Menemukan masalah? Sampaikan ke sini</Heading>
      <div style={{ display: "flex", flexDirection: "column", gap: 30, marginTop: 60 }}>
        {ROUTES.map((r) => {
          const q = cue(r.k, r.id, r.word);
          const Icon = r.icon;
          return (
            <div key={r.who} style={{ display: "flex", alignItems: "center", gap: 36, opacity: q, transform: `translateX(${(1 - q) * -24}px)` }}>
              <div style={{ width: 640, borderRadius: 22, background: C.warningSoft, padding: "26px 32px" }}>
                {r.problem.map((t) => <div key={t} style={{ fontSize: 30, fontWeight: 600, lineHeight: 1.45 }}>{t}</div>)}
              </div>
              <div style={{ fontSize: 46, color: C.mutedForeground }}>→</div>
              <div style={{ ...card, width: 600, padding: "26px 32px", display: "flex", alignItems: "center", gap: 24 }}>
                <div style={{ width: 72, height: 72, flex: "none", borderRadius: 20, background: C.primarySoft, display: "grid", placeItems: "center" }}>
                  <Icon size={38} color={C.primary} />
                </div>
                <div>
                  <div style={{ fontSize: 36, fontWeight: 700, letterSpacing: -0.5 }}>{r.who}</div>
                  <div style={{ fontSize: 26, color: C.mutedForeground, marginTop: 4 }}>{r.action}</div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 50, display: "flex", alignItems: "center", gap: 14, fontSize: 28, fontWeight: 600, color: C.mutedForeground, background: C.secondary, padding: "14px 28px", borderRadius: 18, opacity: note }}>
        <Lock size={26} color={C.mutedForeground} /> Riwayat teknis, seperti Jadwal Harian: hanya terlihat oleh admin
      </div>
    </AbsoluteFill>
  );
};

const Outro = () => (
  <Recap
    steps={[
      "Login: pilih Pemantau, lalu masuk",
      "Pasien CKG: hapus filter tanggal, pilih puskesmas",
      "Perhatikan banner batas wajar dan pola status",
      "Progress Sync: keterangan sync yang gagal",
      "Analisis Konflik lintas puskesmas",
      "Hanya baca: sampaikan temuan ke petugas atau tim CKG Bot",
    ]}
    nextTitle="Admin: Mendaftarkan dan Mengelola Puskesmas" nextSub="Episode 5" />
);

const BOT = "simpus.app/ckg-bot";
const meta: ClipMeta = {
  "ep4-pemantau": {
    role: "CKG Bot · Pemantau", url: `${BOT}/login`,
    phases: [
      { from: { mark: "masuk-klik", shift: 500 }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Buka Darmawan" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Kembali" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Buka pasien belum terdaftar" }, url: `${BOT}/patients/…` },
      { from: { ev: "click", label: "Kembali dari belum terdaftar" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "buka Progress Sync" }, url: `${BOT}/sync-jobs` },
      { from: { ev: "click", label: "buka Analisis Konflik" }, url: `${BOT}/merge-conflicts` },
      { from: { mark: "ke-dashboard" }, url: `${BOT}/dashboard` },
      { from: { mark: "dikembalikan" }, url: `${BOT}/patients` },
      { from: { mark: "keluar", shift: 300 }, url: `${BOT}/login` },
    ],
    callouts: [
      { at: { ev: "focus", label: "keterangan Pemantau" }, text: "Hanya baca", ms: 2400 },
      { at: { ev: "focus", label: "banner batas wajar" }, text: "Semua puskesmas", ms: 2600 },
      { at: { ev: "focus", label: "bilah atas tanpa aksi" }, text: "Tanpa tombol aksi", ms: 2600 },
      { at: { ev: "focus", label: "Cocok terakhir" }, text: "Cocok terakhir", ms: 2600 },
      { at: { ev: "focus", label: "alasan belum terdaftar" }, text: "Alasan dari CKG Bot", ms: 2600 },
      { at: { ev: "focus", label: "konflik teratas" }, text: "Paling sering berbeda", ms: 2400 },
      { at: { ev: "focus", label: "kembali ke Pasien CKG" }, text: "Dikembalikan dari /dashboard", ms: 2400 },
    ],
  },
};

const clipSeg = (id: string): SegSpec => ({ id, clip: "ep4-pemantau", from: { mark: id }, to: { mark: `${id}-akhir` } });
/** Blok narasi berurutan dari `from` sampai `to` (termasuk sisipan seperti e4-21b), sesuai urutan narasi/ep4.json. */
const ids = (from: string, to: string) => {
  const all = naskah.map((n) => n.id);
  return all.slice(all.indexOf(from), all.indexOf(to) + 1);
};

const specs: SegSpec[] = [
  { id: "e4-00", motion: Intro },
  // (kartu + narasi "fiktif" disisipkan otomatis oleh buildTimeline)
  { id: "e4-01", motion: agusScene(0, false), pad: 0.3 },
  { id: "e4-02", motion: agusScene(1, false), pad: 0.3 },
  { id: "e4-03", motion: agusScene(2, true), pad: 0.8 },
  ...ids("e4-04", "e4-48").map(clipSeg),
  { id: "e4-49", motion: kontakScene(0, false), pad: 0.3 },
  { id: "e4-50", motion: kontakScene(1, false), pad: 0.3 },
  { id: "e4-51", motion: kontakScene(2, false), pad: 0.3 },
  { id: "e4-52", motion: kontakScene(3, true), pad: 0.8 },
  ...ids("e4-53", "e4-54").map(clipSeg),
  { id: "e4-55", motion: Outro, pad: 1.5 },
];

// Klip ep4-pemantau harus terdaftar di src/lib/clips.ts (Phase B) sebelum komposisi ini dipasang di Root.tsx.
export const ep4 = buildTimeline(specs, D, narration);
export const Ep4: React.FC = () => <Episode episode={EP} segs={ep4.segs} narration={narration} durasi={D} meta={meta} />;
