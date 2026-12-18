// Pelengkap — FAQ dan Troubleshooting (rancangan §2, semua peran). Naskah: narasi/faq.json (50 blok, ±5 menit; dipangkas dari 6:39 atas keputusan Zufar).
//
// RENCANA ADEGAN (Fase B, diverifikasi ulang 18 Des 2026 terhadap kode). Setiap pertanyaan = kartu pertanyaan
// (motion) + blok jawaban. Pesan aplikasi ditulis persis seperti di kode (sumber per pertanyaan di bawah).
// [KLIP] = boleh diganti potongan rekaman bila klipnya sudah terdaftar di src/lib/clips.ts (clip() melempar
// error untuk nama yang belum terdaftar). [REKAM] = klip baru "faq-petugas" (lihat record/faq.mjs, Fase B).
// SIMPUS dan ASIK tidak ditiru: pesan SIMPUS tampil sebagai kartu netral berlabel "Pesan di SIMPUS".
// Urutan segmen = urutan blok di narasi/faq.json (id bukan nomor urut: blok baru diberi nomor fq-50 ke atas,
// supaya blok lama tidak perlu dibacakan ulang).
//
//  fq-00, fq-01   Judul; peta 10 pertanyaan + tiga pihak yang memperbaiki.          [kartu fiktif otomatis]
//  Q1  fq-02..04  Menu CKG Bot tidak ada. SIDAK-FE BaseLayout/menus.js `roles: [3]` (+ filter modul `source`);
//                 allowlist TIDAK memengaruhi menu. Masuk sebagai admin puskesmas / tim teknis SIMPUS ubah peran.
//  Q2  fq-05..11  Menu diklik, muncul pesan. (a) Toast SIMPUS "Puskesmas Anda belum terdaftar di CKG Bot"
//                 (SIDAK-BE ckgbot.php launch 403); tim teknis SIMPUS menambah id_puskesmas di ckg_pull_users.php.
//                 (b) CKG Bot "Gagal masuk dari SIMPUS" (app/sso/page.tsx) + pesan routes/auth.py: "Token SIMPUS tidak
//                 valid atau kedaluwarsa." · "Token SIMPUS sudah dipakai." · "Akses CKG Bot untuk puskesmas ini /
//                 akun ini telah dicabut." Tombol "Kembali ke SIMPUS".
//  Q3  fq-50..54  Cek kredensial (kredensial-asik/page.tsx, services/asik_cred_check.py): sekali login, ≤ 1×/5 mnt,
//                 tidak otomatis saat disimpan, tidak menghitung ke jeda. Hasil: "Kredensial benar, login ASIK
//                 berhasil." (hijau) · "Email atau kata sandi ASIK salah." (merah) · "… Ini belum berarti
//                 kredensial salah — coba lagi nanti." (kuning). Tombol tersembunyi selama login dijeda.
//                 Motion saja: tombol ini TIDAK PERNAH diklik di rekaman (login ASIK sungguhan).
//  Q4  fq-12..18  Login dijeda karena kata sandi salah: helpers/auth.py langsung berhenti; jeda di 2 (cron mengulang
//                 langkah ASIK 60 dtk kemudian). Banner Kredensial ASIK "Login ASIK dijeda" / "Login ASIK gagal
//                 berulang — periksa kredensial" / "Simpan kredensial yang benar untuk melanjutkan."
//                 Admin: "Lanjutkan login ASIK". [KLIP] fq-17: ep1 "e1-25"; fq-18: ep5 "e5-40".
//                 [REKAM] fq-16: Kredensial ASIK sebagai petugas Cibening (bila Cibening masih dijeda).
//  Q5  fq-19..57  Jadwal aktif, ASIK tidak terisi. Banner jadwal "Kredensial ASIK belum diisi" / "Login ASIK dijeda";
//                 "Isi formulir ASIK otomatis"; kartu Jadwal: "Terakhir dijadwalkan", "Proses terakhir: Gagal di
//                 langkah …" + kotak merah berisi alasan (sync_failure_reason.cron_failure_reason); Progress Sync:
//                 "Proses otomatis terakhir gagal: …". Tanpa kredensial langkah ASIK gagal seketika (cron.advance).
//                 [REKAM] fq-23, fq-57: Jadwal Otomatis + Progress Sync petugas Cibening (backfill terjadwal gagal).
//  Q6  fq-25..28  Pasien tidak muncul. ckgpull.php: `is_ckg = 1 AND is_terlayani = 1` (diisi saat Kirim); NIK kosong
//                 dilewati. [KLIP] fq-26: ep2 "e2-05" / "e2-14".
//  Q7  fq-29..58  Hanya SIMPUS tidak didaftarkan (services/create_skip_reason.py): label "Terdaftar di ASIK" (biru)
//                 / "Tidak didaftarkan otomatis" (kuning, tooltip alasan) di daftar; kotak alasan di detail dengan
//                 tautan "Buka Jadwal Otomatis" / "Buka Kredensial ASIK" (petugas). Tanpa tanda = menunggu jadwal (tidak dibacakan).
//                 [REKAM] fq-31..33: Pasien CKG + detail pasien Cibening berlabel kuning (alasan "Jadwal otomatis
//                 mati. Nyalakan di Jadwal Otomatis." di DB video, karena semua cron_configs mati — §5.1).
//  Q8  fq-34..36  Di luar batas wajar; form ditahan ("1 form ditahan: nilai SIMPUS di luar batas wajar. Perbaiki di
//                 SIMPUS."); "Perlu Dicek" = isian berbeda + di luar batas (merged-patient.ts; tidak dibacakan). Rujuk Ep. 3.
//                 [KLIP] fq-34: ep3 "e3-04"; fq-61: ep3 "e3-24".
//  Q9  fq-37..40  Koreksi: tasks/simpus.py _reset_corrected, dalam lookback (default 3 hari); lebih lama → backfill
//                 admin. [KLIP] fq-40: ep6 "e6-15".
//  Q10 fq-41..45  Sesi 8 jam: sesi kedaluwarsa petugas dikembalikan ke SIMPUS (takeExpiredKind, lib/auth/storage.ts).
//  fq-46, fq-47   Masih ada kendala; Rangkuman.
import { AlertTriangle, ArrowRight, Check, CheckCircle2, CircleHelp, Info, MessageSquareWarning, ShieldAlert, Users, XCircle, type LucideIcon } from "lucide-react";
import { AbsoluteFill } from "remotion";
import durasiJson from "../../public/narasi/faq/durasi.json";
import naskah from "../../narasi/faq.json";
import { BrandMark } from "../components/BrandMark";
import { BrowserFrame } from "../components/BrowserFrame";
import { Episode, type ClipMeta } from "../components/Episode";
import { useScene } from "../components/fade";
import { Recap } from "../components/Recap";
import { TitleCard } from "../components/TitleCard";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, fontFamily } from "../theme";

const EP = "faq";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Intro = () => (
  <TitleCard episode="Pelengkap" title={["Tanya Jawab", "dan Troubleshooting"]} sub="Masalah yang sering ditemui, dan siapa yang memperbaikinya." audience="Semua peran" />
);

// ---------- pihak yang memperbaiki ----------
type Who = "petugas" | "admin" | "simpus" | "tim";
const WHO: Record<Who, { label: string; bg: string; fg: string }> = {
  petugas: { label: "Petugas", bg: C.successSoft, fg: C.success },
  admin: { label: "Admin CKG Bot", bg: C.primarySoft, fg: C.primary },
  simpus: { label: "Tim teknis SIMPUS", bg: C.secondary, fg: C.foreground },
  tim: { label: "Hubungi tim CKG Bot", bg: C.warningSoft, fg: C.warning },
};
const WhoChip: React.FC<{ who: Who; p: number }> = ({ who, p }) => (
  <div style={{ fontSize: 26, fontWeight: 600, color: WHO[who].fg, background: WHO[who].bg, padding: "8px 20px", borderRadius: 999, whiteSpace: "nowrap", opacity: p, transform: `scale(${0.9 + 0.1 * p})` }}>{WHO[who].label}</div>
);

// ---------- daftar pertanyaan ----------
type Line = { id: string; word: string; text: string; icon?: LucideIcon };
type Tone = "destructive" | "warning" | "success" | "info" | "neutral";
type Msg = { id: string; word: string; source: string; tone: Tone; title?: string; body: string[]; button?: string; app?: boolean; icon?: LucideIcon };
type QA = { n: number; qid: string; q: string; short: string; lines: Line[]; msgs?: Msg[]; fix: { id: string; word: string; who: Who }[] };

const CRED = "CKG Bot · Kredensial ASIK";
const JADWAL = "CKG Bot · Jadwal Otomatis";

const QAS: QA[] = [
  {
    n: 1, qid: "fq-02", q: "Menu CKG Bot tidak ada di SIMPUS", short: "Menu CKG Bot tidak ada",
    lines: [
      { id: "fq-03", word: "admin puskesmas", text: "Menu hanya untuk akun admin puskesmas", icon: Info },
      { id: "fq-04", word: "Masuk", text: "Masuk dengan akun admin puskesmas", icon: Check },
    ],
    fix: [{ id: "fq-04", word: "Masuk", who: "petugas" }, { id: "fq-04", word: "tim teknis", who: "simpus" }],
  },
  {
    n: 2, qid: "fq-05", q: "Menu diklik, tapi muncul pesan", short: "“Belum terdaftar” / “Gagal masuk”",
    msgs: [
      { id: "fq-05", word: "Puskesmas Anda", source: "Pesan di SIMPUS", tone: "neutral", body: ["Puskesmas Anda belum terdaftar di CKG Bot"] },
      {
        id: "fq-08", word: "Gagal masuk", source: "CKG Bot", tone: "neutral", app: true, title: "Gagal masuk dari SIMPUS",
        body: ["Token SIMPUS tidak valid atau kedaluwarsa."], button: "Kembali ke SIMPUS",
      },
    ],
    lines: [
      { id: "fq-06", word: "belum diizinkan", text: "Belum terdaftar: puskesmas belum diizinkan", icon: Info },
      { id: "fq-06", word: "Hubungi", text: "Hubungi tim CKG Bot", icon: Check },
      { id: "fq-09", word: "satu menit", text: "Gagal masuk: tautan berlaku 1 menit, sekali pakai", icon: Info },
      { id: "fq-10", word: "Kembali ke SIMPUS", text: "Klik Kembali ke SIMPUS, lalu menu CKG Bot lagi", icon: Check },
      { id: "fq-11", word: "dicabut", text: "“…telah dicabut”: hubungi tim CKG Bot", icon: ShieldAlert },
    ],
    fix: [{ id: "fq-06", word: "Hubungi", who: "tim" }, { id: "fq-06", word: "tim teknis", who: "simpus" }, { id: "fq-10", word: "Klik", who: "petugas" }],
  },
  {
    n: 3, qid: "fq-50", q: "Bagaimana tahu kredensial ASIK sudah benar?", short: "Kredensial sudah benar?",
    msgs: [
      { id: "fq-53", word: "Hijau", source: CRED, tone: "success", app: true, body: ["Kredensial benar, login ASIK berhasil."] },
      { id: "fq-53", word: "Merah", source: CRED, tone: "destructive", app: true, icon: XCircle, body: ["Email atau kata sandi ASIK salah."] },
      { id: "fq-54", word: "Kuning", source: CRED, tone: "warning", app: true, body: ["Pengecekan tidak selesai dalam 2 menit. Ini belum berarti kredensial salah — coba lagi nanti."] },
    ],
    lines: [
      { id: "fq-51", word: "Cek kredensial", text: "Klik Cek kredensial di Kredensial ASIK", icon: Check },
      { id: "fq-52", word: "lima menit", text: "Satu kali login, paling sering 5 menit sekali", icon: Info },
      { id: "fq-53", word: "Ganti kredensial", text: "Merah: klik Ganti kredensial", icon: Check },
    ],
    fix: [{ id: "fq-51", word: "klik", who: "petugas" }],
  },
  {
    n: 4, qid: "fq-12", q: "Login ASIK dijeda karena kata sandi salah", short: "Login ASIK dijeda",
    msgs: [{
      id: "fq-16", word: "peringatan merah", source: CRED, tone: "destructive", app: true,
      title: "Login ASIK dijeda", body: ["Login ASIK gagal berulang — periksa kredensial", "Simpan kredensial yang benar untuk melanjutkan."],
    }],
    lines: [
      { id: "fq-13", word: "diganti di ASIK", text: "Sandi diganti di ASIK, belum di CKG Bot", icon: Info },
      { id: "fq-14", word: "berhenti mencoba", text: "ASIK menolak → CKG Bot langsung berhenti mencoba" },
      { id: "fq-14", word: "Dua kali", text: "Dua kali gagal → login ASIK dijeda", icon: AlertTriangle },
      { id: "fq-17", word: "Ganti kredensial", text: "Ganti kredensial → jeda langsung dibuka", icon: Check },
      { id: "fq-56", word: "Cek kredensial", text: "Lalu klik Cek kredensial", icon: Check },
      { id: "fq-18", word: "admin", text: "Sandi ternyata benar? Admin: Lanjutkan login ASIK", icon: Check },
    ],
    fix: [{ id: "fq-17", word: "Ganti kredensial", who: "petugas" }, { id: "fq-18", word: "admin", who: "admin" }],
  },
  {
    n: 5, qid: "fq-19", q: "Jadwal sudah aktif, tapi ASIK tidak terisi", short: "Jadwal aktif, ASIK tidak terisi",
    msgs: [
      { id: "fq-20", word: "Kredensial kosong", source: JADWAL, tone: "warning", app: true, title: "Kredensial ASIK belum diisi", body: ["Pengisian otomatis belum bisa berjalan tanpa akun ASIK puskesmas."] },
      { id: "fq-23", word: "Proses terakhir", source: JADWAL, tone: "destructive", app: true, title: "Proses terakhir: Gagal di langkah Membaca data ASIK", body: ["Login ASIK dijeda karena gagal berulang. Perbarui Kredensial ASIK."] },
    ],
    lines: [
      { id: "fq-20", word: "Jadwal Otomatis", text: "Buka Jadwal Otomatis, baca peringatan di atas", icon: Info },
      { id: "fq-22", word: "Isi formulir", text: "“Isi formulir ASIK otomatis” harus menyala", icon: Check },
      { id: "fq-23", word: "Proses terakhir", text: "Proses terakhir: kalau gagal, alasannya di bawahnya", icon: Check },
      { id: "fq-57", word: "Progress Sync", text: "Alasan yang sama di atas Progress Sync", icon: Info },
    ],
    fix: [{ id: "fq-20", word: "selesaikan", who: "petugas" }],
  },
  {
    n: 6, qid: "fq-25", q: "Kunjungan sudah dicatat, tapi pasien tidak muncul di Pasien CKG", short: "Pasien tidak muncul",
    lines: [
      { id: "fq-26", word: "Cek Kesehatan Gratis", text: "Centang Cek Kesehatan Gratis saat pendaftaran", icon: Check },
      { id: "fq-26", word: "dikirim", text: "Kunjungan sudah dikirim di halaman Kunjungan", icon: Check },
      { id: "fq-26", word: "NIK", text: "Pasien punya NIK", icon: Check },
      { id: "fq-28", word: "jadwal berikutnya", text: "Muncul setelah jadwal berikutnya berjalan", icon: Info },
    ],
    fix: [{ id: "fq-26", word: "dicentang", who: "petugas" }],
  },
  {
    n: 7, qid: "fq-29", q: "Hanya SIMPUS, dan tidak didaftarkan ke ASIK", short: "Hanya SIMPUS, tidak didaftarkan",
    msgs: [
      { id: "fq-30", word: "Terdaftar di ASIK", source: "CKG Bot · Pasien CKG", tone: "info", app: true, title: "Terdaftar di ASIK", body: ["Menunggu CKG Bot membaca ASIK lagi."] },
      { id: "fq-32", word: "alasannya", source: "CKG Bot · detail pasien", tone: "warning", app: true, title: "Tidak didaftarkan otomatis", body: ["Jadwal otomatis mati. Nyalakan di Jadwal Otomatis.", "Buka Jadwal Otomatis"] },
    ],
    lines: [
      { id: "fq-30", word: "biru", text: "Biru “Terdaftar di ASIK”: sudah beres", icon: Check },
      { id: "fq-31", word: "Tanda kuning", text: "Kuning “Tidak didaftarkan otomatis”: buka pasiennya", icon: AlertTriangle },
      { id: "fq-33", word: "Misalnya", text: "Misalnya jadwal mati → Buka Jadwal Otomatis", icon: Info },
      { id: "fq-58", word: "enam tahun", text: "Di bawah 6 tahun / NIK orang tua: manual di ASIK", icon: Info },
    ],
    fix: [{ id: "fq-33", word: "Klik", who: "petugas" }],
  },
  {
    n: 8, qid: "fq-34", q: "Muncul peringatan: nilai di luar batas wajar", short: "Nilai di luar batas wajar",
    msgs: [
      { id: "fq-34", word: "peringatan kuning", source: "CKG Bot · Pasien CKG", tone: "warning", app: true, body: ["2 pasien punya nilai SIMPUS di luar batas wajar. Nilai itu tidak dikirim ke ASIK."] },
      { id: "fq-61", word: "Keterangan", source: "CKG Bot · Progress Sync", tone: "neutral", app: true, title: "Keterangan", body: ["1 form ditahan: nilai SIMPUS di luar batas wajar. Perbaiki di SIMPUS."] },
    ],
    lines: [
      { id: "fq-35", word: "mustahil", text: "Nilai mustahil tidak dikirim ke ASIK", icon: Info },
      { id: "fq-61", word: "ditahan", text: "Form yang membutuhkannya ditahan", icon: AlertTriangle },
      { id: "fq-36", word: "Perbaiki", text: "Perbaiki di SIMPUS · lihat Episode 3", icon: Check },
    ],
    fix: [{ id: "fq-36", word: "Perbaiki", who: "petugas" }],
  },
  {
    n: 9, qid: "fq-37", q: "Sudah dikoreksi di SIMPUS, tapi ASIK belum berubah", short: "Koreksi belum sampai ASIK",
    lines: [
      { id: "fq-38", word: "tiga hari", text: "Otomatis untuk kunjungan 3 hari terakhir", icon: Info },
      { id: "fq-40", word: "lebih lama", text: "Lebih lama: admin menjalankan backfill", icon: Check },
    ],
    fix: [{ id: "fq-40", word: "admin", who: "admin" }],
  },
  {
    n: 10, qid: "fq-41", q: "Sesi habis setelah 8 jam", short: "Sesi habis setelah 8 jam",
    lines: [
      { id: "fq-43", word: "kembali ke SIMPUS", text: "CKG Bot membawa Anda kembali ke SIMPUS", icon: ArrowRight },
      { id: "fq-43", word: "menu CKG Bot", text: "Klik lagi menu CKG Bot di SIMPUS", icon: Check },
      { id: "fq-45", word: "Pemantau", text: "Pemantau dan admin: masuk lagi di halaman login", icon: Users },
    ],
    fix: [{ id: "fq-43", word: "Klik", who: "petugas" }],
  },
];

/** Urutan blok = urutan di narasi/faq.json. */
const ORDER = Object.fromEntries((naskah as { id: string }[]).map((b, i) => [b.id, i])) as Record<string, number>;
const order = (id: string) => {
  if (ORDER[id] === undefined) throw new Error(`blok ${id} tidak ada di narasi/faq.json`);
  return ORDER[id];
};
/** Pesan yang dibacakan di blok pertanyaan (msg.id === qid) tampil di kartu pertanyaan, bukan segmen baru. */
const answerIds = (qa: QA) =>
  [...new Set([...qa.lines.map((l) => l.id), ...(qa.msgs ?? []).map((m) => m.id), ...qa.fix.map((f) => f.id)])]
    .filter((id) => id !== qa.qid)
    .sort((a, b) => order(a) - order(b));

/** p untuk elemen milik blok `id` saat blok `cur` tampil: blok lalu = 1, blok nanti = 0, blok ini = saat kata diucapkan. */
const usePart = (cur: string) => {
  const { s, out } = useScene();
  const part = (id: string, word: string, lead = 4) => (order(id) < order(cur) ? 1 : order(id) > order(cur) ? 0 : s(at(id, word) - lead));
  return { s, out, part };
};

// ---------- fq-01 peta pertanyaan ----------
const Peta = () => {
  const { s, out } = useScene();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, opacity: s(0) }}>Sepuluh pertanyaan</div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 640px)", gap: "14px 32px", marginTop: 40 }}>
        {QAS.map((qa, i) => {
          const p = s(at("fq-01", "sepuluh") + i * 3);
          return (
            <div key={qa.n} style={{ ...card, borderRadius: 18, padding: "16px 24px", display: "flex", alignItems: "center", gap: 18, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>
              <div style={{ width: 44, height: 44, flex: "none", borderRadius: 22, background: C.primarySoft, color: C.primary, display: "grid", placeItems: "center", fontSize: 22, fontWeight: 700 }}>{qa.n}</div>
              <div style={{ fontSize: 26, fontWeight: 500, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{qa.short}</div>
            </div>
          );
        })}
      </div>
      <div style={{ display: "flex", gap: 16, marginTop: 44, alignItems: "center" }}>
        <div style={{ fontSize: 26, color: C.mutedForeground, opacity: s(at("fq-01", "siapa")) }}>Yang memperbaiki:</div>
        <WhoChip who="petugas" p={s(at("fq-01", "petugas"))} />
        <WhoChip who="admin" p={s(at("fq-01", "admin"))} />
        <WhoChip who="simpus" p={s(at("fq-01", "tim teknis"))} />
      </div>
    </AbsoluteFill>
  );
};

// ---------- kartu pertanyaan ----------
const questionScene = (qa: QA) => () => {
  const { s, out } = useScene();
  const p = s(4);
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ display: "flex", alignItems: "center", gap: 18, opacity: s(0) }}>
        <CircleHelp size={44} color={C.primary} />
        <div style={{ fontSize: 34, fontWeight: 600, color: C.primary }}>Pertanyaan {qa.n} dari {QAS.length}</div>
      </div>
      <div style={{ marginTop: 36, maxWidth: 1400, textAlign: "center", fontSize: 78, fontWeight: 700, lineHeight: 1.1, letterSpacing: -2, opacity: p, transform: `translateY(${(1 - p) * 30}px)` }}>{qa.q}</div>
      {(qa.msgs ?? []).filter((m) => m.id === qa.qid).map((m) => <div key={m.body[0]} style={{ marginTop: 56 }}><MessageCard msg={m} p={s(at(qa.qid, m.word))} /></div>)}
    </AbsoluteFill>
  );
};

// ---------- pesan yang dilihat pengguna ----------
const TONE = {
  destructive: { bg: C.destructiveSoft, fg: C.destructive, Icon: AlertTriangle },
  warning: { bg: C.warningSoft, fg: C.warning, Icon: AlertTriangle },
  success: { bg: C.successSoft, fg: C.success, Icon: CheckCircle2 },
  info: { bg: C.infoSoft, fg: C.info, Icon: Info },
  neutral: { bg: C.card, fg: C.mutedForeground, Icon: MessageSquareWarning },
};
/**
 * Pesan aplikasi CKG Bot (app: true) digambar dalam bingkai browser dengan pola banner aplikasi;
 * pesan SIMPUS hanya kartu netral berlabel, tanpa meniru tampilan SIMPUS (rancangan §5.1).
 */
const MessageCard: React.FC<{ msg: Msg; p: number }> = ({ msg, p }) => {
  const t = TONE[msg.tone];
  const MsgIcon = msg.icon ?? t.Icon;
  const inner = msg.title === "Gagal masuk dari SIMPUS" ? (
    <div style={{ padding: "34px 40px", display: "flex", flexDirection: "column", alignItems: "center", gap: 22, background: C.background }}>
      <BrandMark size={64} />
      <div style={{ ...card, borderRadius: 18, width: "100%", padding: "26px 30px" }}>
        <div style={{ fontSize: 28, fontWeight: 600 }}>{msg.title}</div>
        {msg.body.map((b) => <div key={b} style={{ fontSize: 22, color: C.mutedForeground, marginTop: 8 }}>{b}</div>)}
        <div style={{ marginTop: 22, height: 50, borderRadius: 12, background: C.primary, color: "#fff", display: "grid", placeItems: "center", fontSize: 22, fontWeight: 600 }}>{msg.button}</div>
      </div>
    </div>
  ) : (
    <div style={{ padding: 30, background: C.background }}>
      <div style={{ borderRadius: 14, background: t.bg, padding: "18px 22px", display: "flex", gap: 14, boxShadow: msg.tone === "neutral" ? card.boxShadow : undefined }}>
        <MsgIcon size={26} color={t.fg} style={{ flex: "none", marginTop: 2 }} />
        <div style={{ fontSize: 23, lineHeight: 1.4 }}>
          {msg.title && <div style={{ fontWeight: 600 }}>{msg.title}</div>}
          {msg.body.map((b) => <div key={b}>{b}</div>)}
        </div>
      </div>
    </div>
  );
  return (
    <div style={{ width: 720, opacity: p, transform: `translateY(${(1 - p) * 24}px)` }}>
      {msg.app ? (
        <BrowserFrame url="simpus.app/ckg-bot" role={msg.source} width={720} scale={0.9}>{inner}</BrowserFrame>
      ) : (
        <div style={{ ...card, padding: "28px 32px" }}>
          <div style={{ fontSize: 22, fontWeight: 600, color: C.mutedForeground }}>{msg.source}</div>
          <div style={{ marginTop: 14, display: "flex", gap: 14, alignItems: "flex-start" }}>
            <MessageSquareWarning size={30} color={C.destructive} style={{ flex: "none", marginTop: 2 }} />
            <div style={{ fontSize: 30, fontWeight: 600, lineHeight: 1.3 }}>{msg.body[0]}</div>
          </div>
        </div>
      )}
    </div>
  );
};

// ---------- jawaban ----------
const answerScene = (qa: QA, cur: string, first: boolean, last: boolean) => () => {
  const { s, out, part } = usePart(cur);
  const head = first ? s(0) : 1;
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, padding: "110px 150px 0", opacity: last ? out : 1 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 16, opacity: head }}>
        <div style={{ width: 52, height: 52, borderRadius: 26, background: C.primarySoft, color: C.primary, display: "grid", placeItems: "center", fontSize: 26, fontWeight: 700 }}>{qa.n}</div>
        <div style={{ fontSize: 40, fontWeight: 700, letterSpacing: -0.8 }}>{qa.q}</div>
      </div>
      <div style={{ display: "flex", gap: 60, marginTop: 56, alignItems: "flex-start" }}>
        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 22 }}>
          {qa.lines.map((l) => {
            const p = part(l.id, l.word);
            const Icon = l.icon ?? ArrowRight;
            return (
              <div key={l.text} style={{ display: "flex", alignItems: "center", gap: 20, opacity: p, transform: `translateX(${(1 - p) * -20}px)` }}>
                <div style={{ width: 46, height: 46, flex: "none", borderRadius: 23, background: C.card, boxShadow: card.boxShadow, display: "grid", placeItems: "center" }}>
                  <Icon size={24} color={Icon === Check ? C.success : Icon === AlertTriangle || Icon === ShieldAlert ? C.warning : C.primary} strokeWidth={2.4} />
                </div>
                <div style={{ fontSize: 34, fontWeight: 500, lineHeight: 1.25 }}>{l.text}</div>
              </div>
            );
          })}
        </div>
        {qa.msgs && (
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            {qa.msgs.map((m) => <MessageCard key={m.body[0]} msg={m} p={part(m.id, m.word)} />)}
          </div>
        )}
      </div>
      <div style={{ position: "absolute", left: 150, bottom: 170, display: "flex", alignItems: "center", gap: 14 }}>
        <div style={{ fontSize: 26, color: C.mutedForeground, opacity: part(qa.fix[0].id, qa.fix[0].word) }}>Yang memperbaiki:</div>
        {qa.fix.map((f) => <WhoChip key={f.who} who={f.who} p={part(f.id, f.word)} />)}
      </div>
    </AbsoluteFill>
  );
};

// ---------- penutup ----------
const Kendala = () => {
  const { s, out } = useScene();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ fontSize: 64, fontWeight: 700, letterSpacing: -1.6, opacity: s(0) }}>Masih ada kendala?</div>
      <div style={{ display: "flex", gap: 30, marginTop: 60 }}>
        {[{ t: "Catat pesan yang muncul", w: "Catat" }, { t: "Hubungi tim CKG Bot", w: "hubungi" }].map((x, i) => {
          const p = s(at("fq-46", x.w) - 4);
          return (
            <div key={x.t} style={{ ...card, padding: "30px 40px", display: "flex", alignItems: "center", gap: 18, fontSize: 36, fontWeight: 600, opacity: p, transform: `translateY(${(1 - p) * 20}px)` }}>
              <div style={{ width: 52, height: 52, borderRadius: 26, background: C.primarySoft, color: C.primary, display: "grid", placeItems: "center", fontSize: 26, fontWeight: 700 }}>{i + 1}</div>
              {x.t}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

const Outro = () => (
  <Recap
    steps={["Menu dan akses diatur di SIMPUS", "Kredensial, jadwal, dan alamat: cek prasyaratnya", "Perbaiki data selalu di SIMPUS", "Cek kredensial, lalu baca Proses terakhir dan alasan pasien"]}
    nextTitle="Tonton episode sesuai peran Anda" nextSub="Seri Tutorial CKG Bot" />
);

/** Blok yang direkam di klip faq-petugas (record/faq.mjs, mark "<id>" .. "<id>-akhir"): tampil sebagai rekaman. */
const REKAM = new Set(["fq-16", "fq-23", "fq-57", "fq-30", "fq-31", "fq-32", "fq-33"]);

// App-message mocks are tiruan layar aplikasi → screen: true (label "Data fiktif" ikut tampil).
const qaSpecs = (qa: QA): SegSpec[] => {
  const ids = answerIds(qa);
  return [
    { id: qa.qid, motion: questionScene(qa), pad: 0.4, screen: (qa.msgs ?? []).some((m) => m.id === qa.qid && m.app) },
    ...ids.map((id, i): SegSpec => REKAM.has(id)
      ? { id, clip: "faq-petugas", from: { mark: id }, to: { mark: `${id}-akhir` } }
      : { id, motion: answerScene(qa, id, i === 0, i === ids.length - 1), pad: i === ids.length - 1 ? 0.9 : 0.3, screen: (qa.msgs ?? []).some((m) => m.app) }),
  ];
};

const specs: SegSpec[] = [
  { id: "fq-00", motion: Intro },
  // (kartu + narasi "fiktif" disisipkan otomatis oleh buildTimeline)
  { id: "fq-01", motion: Peta, pad: 0.8 },
  ...QAS.flatMap(qaSpecs),
  { id: "fq-46", motion: Kendala, pad: 0.8 },
  { id: "fq-47", motion: Outro, pad: 1.5 },
];

export const faq = buildTimeline(specs, D, narration);
const BOT = "simpus.app/ckg-bot";
const meta: ClipMeta = {
  "faq-petugas": {
    role: "CKG Bot · Petugas", url: `${BOT}/kredensial-asik`,
    phases: [
      { from: { ev: "click", label: "Jadwal Otomatis" }, url: `${BOT}/jadwal-otomatis` },
      { from: { ev: "click", label: "Progress Sync" }, url: `${BOT}/sync-jobs` },
      { from: { ev: "click", label: "Pasien CKG" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "Buka pasien" }, url: `${BOT}/patients/…` },
    ],
  },
};
export const Faq: React.FC = () => <Episode episode={EP} segs={faq.segs} narration={narration} durasi={D} meta={meta} />;
