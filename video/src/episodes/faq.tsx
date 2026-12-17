// Pelengkap — FAQ dan Troubleshooting (rancangan §2, ±5 menit, semua peran). Naskah: narasi/faq.json.
//
// RENCANA ADEGAN (Fase A). Setiap pertanyaan = kartu pertanyaan (motion) + blok jawaban.
// Jawaban versi sekarang seluruhnya motion: pesan aplikasi ditulis persis seperti di kode (sumber di
// komentar per pertanyaan). Tanda [KLIP] = di Fase B boleh diganti potongan rekaman episode lain, bila
// klip itu sudah direkam dan didaftarkan di src/lib/clips.ts (clip() melempar error untuk nama yang
// belum terdaftar, jadi jangan merujuk klip sebelum ada). Mark mengikuti pola ep1: "<id>" .. "<id>-akhir".
// SIMPUS dan ASIK tidak ditiru: pesan SIMPUS tampil sebagai kartu netral berlabel "Pesan di SIMPUS".
//
//  fq-00          Judul (TitleCard "Pelengkap").                                      [kartu fiktif otomatis]
//  fq-01          Peta 10 pertanyaan + tiga pihak yang memperbaiki.
//  Q1  fq-02..04  Menu CKG Bot tidak ada di SIMPUS.
//                 Kode: SIDAK-FE BaseLayout/menus.js `roles: [3]` (+ filter modul `source`). Allowlist TIDAK
//                 memengaruhi menu. Perbaikan: masuk sebagai admin puskesmas / tim teknis SIMPUS ubah peran.
//                 [KLIP] fq-03: ep1-simpus mark "e1-07" (menu CKG Bot di sidebar) sebagai contoh menu yang ada.
//  Q2  fq-05..07  Menu ada, klik → toast SIMPUS "Puskesmas Anda belum terdaftar di CKG Bot".
//                 Kode: SIDAK-BE controllers/ckgbot.php launch() 403 → SIDAK-FE cogoToast.error(message).
//                 Perbaikan: tim teknis SIMPUS menambah id_puskesmas di ckg_pull_users.php.
//  Q3  fq-08..11  Halaman CKG Bot "Gagal masuk dari SIMPUS" (frontend app/sso/page.tsx) dengan pesan backend
//                 routes/auth.py: "Token SIMPUS tidak valid atau kedaluwarsa." · "Token SIMPUS sudah dipakai." ·
//                 "Akses CKG Bot untuk puskesmas ini telah dicabut." · "Akses CKG Bot untuk akun ini telah
//                 dicabut." · "Puskesmas belum terhubung ke CKG Bot" (hanya SIDAK-BE lama tanpa klaim
//                 puskesmas_name). Tombol "Kembali ke SIMPUS". Tiruan layar aplikasi sendiri → screen: true.
//  Q4  fq-12..18  Kata sandi ASIK salah. scrapers/asik/helpers/auth.py: dialog "Email atau kata sandi Anda
//                 salah" → ASIK_LOGIN_EXHAUSTED seketika; breaker jeda di 2 (cron mengulang langkah ASIK
//                 60 dtk kemudian, MAX_ATTEMPTS 3 → biasanya dijeda malam itu juga).
//                 Banner Kredensial ASIK: "Sinkronisasi ke ASIK dijeda" / "Login ASIK gagal berulang —
//                 periksa kredensial" / "Simpan kredensial yang benar untuk melanjutkan."
//                 Admin: "Lanjutkan login ASIK" di detail puskesmas.
//                 [KLIP] fq-17: ep1-ckgbot mark "e1-25".."e1-26" (Ganti kredensial). fq-18: klip Ep. 5.4
//                 (Lanjutkan login, Puskesmas Cibening) bila sudah ada.
//  Q5  fq-19..24  Jadwal aktif, ASIK tidak terisi. jadwal-otomatis/page.tsx banner: "Kredensial ASIK belum
//                 diisi", "Login ASIK dijeda"; switch "Isi formulir ASIK otomatis"; "Terakhir berjalan".
//                 [KLIP] fq-21: ep1-ckgbot "e1-30" (peringatan kredensial). fq-22: ep1-ckgbot "e1-37".
//                 fq-23: klip Ep. 2 Progress Sync (blok e2-64, kolom Keterangan).
//  Q6  fq-25..28  Pasien tidak muncul. SIDAK-BE ckgpull.php: hanya `is_ckg = 1 AND is_terlayani = 1`
//                 (is_terlayani diisi saat Kirim, SubmitKunjungan.php); NIK kosong dilewati
//                 (crud/simpus_visit.ensure_patient_rows). [KLIP] fq-26: Ep. 2 "e2-05" (centang CKG).
//                 fq-27: Ep. 2 "e2-14" (Kirim).
//  Q7  fq-29..33  Hanya SIMPUS tidak didaftarkan. tasks/create_patient.py create_batch: create_new mati;
//                 tanpa asik_default_alamat seluruh batch dilewati; umur < 6 / bukan NIK sendiri → wali,
//                 dilewati tanpa job; gagal → Keterangan (sync_failure_reason.py: "NIK, nama, atau tanggal
//                 lahir tidak cocok dengan Dukcapil. …", "Pasien sudah tercatat menerima layanan di ASIK.").
//                 [KLIP] fq-31: ep1-ckgbot "e1-39" (peringatan alamat). fq-33: Ep. 2 "e2-64".
//  Q8  fq-34..36  Di luar batas wajar → rujuk Ep. 3. [KLIP] fq-34: Ep. 3 "e3-04" (banner). fq-35: Ep. 3 "e3-08".
//  Q9  fq-37..40  Koreksi belum di ASIK. tasks/simpus.py _reset_corrected (content_hash), lookback cron 3 hari,
//                 pull_due 7 hari; lebih lama → admin backfill di Jadwal Harian (Ep. 6.2).
//                 [KLIP] fq-40: klip Ep. 6.2 (Backfill) bila sudah ada.
//  Q10 fq-41..45  Sesi 8 jam (USER_SESSION_TTL_MINUTES = 480). Sesi kedaluwarsa dihapus readAuth() lalu
//                 RequireAuth → /login: petugas mendarat di halaman login ("Petugas puskesmas masuk dari
//                 SIMPUS lewat menu CKG Bot."), bukan ke SIMPUS. Narasi dibuat benar untuk kedua perilaku.
//  fq-46          Masih ada kendala → catat pesan, hubungi tim CKG Bot.
//  fq-47          Rangkuman (Recap).
import { AlertTriangle, ArrowRight, Check, CircleHelp, Info, MessageSquareWarning, ShieldAlert, Users, type LucideIcon } from "lucide-react";
import { AbsoluteFill } from "remotion";
import durasiJson from "../../public/narasi/faq/durasi.json";
import naskah from "../../narasi/faq.json";
import { BrandMark } from "../components/BrandMark";
import { BrowserFrame } from "../components/BrowserFrame";
import { Episode } from "../components/Episode";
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
type Msg = { id: string; word: string; source: string; tone: "destructive" | "warning" | "neutral"; title?: string; body: string[]; button?: string; app?: boolean };
type QA = { n: number; qid: string; q: string; short: string; lines: Line[]; msg?: Msg; fix: { id: string; word: string; who: Who }[] };

const QAS: QA[] = [
  {
    n: 1, qid: "fq-02", q: "Menu CKG Bot tidak ada di SIMPUS", short: "Menu CKG Bot tidak ada",
    lines: [
      { id: "fq-03", word: "admin puskesmas", text: "Menu hanya untuk akun admin puskesmas", icon: Info },
      { id: "fq-03", word: "Perawat", text: "Perawat dan dokter tidak melihatnya" },
      { id: "fq-04", word: "Masuk", text: "Masuk dengan akun admin puskesmas", icon: Check },
    ],
    fix: [{ id: "fq-04", word: "Masuk", who: "petugas" }, { id: "fq-04", word: "tim teknis", who: "simpus" }],
  },
  {
    n: 2, qid: "fq-05", q: "Menu ada, tapi saat diklik muncul pesan", short: "“Puskesmas Anda belum terdaftar”",
    msg: { id: "fq-05", word: "Puskesmas Anda", source: "Pesan di SIMPUS", tone: "neutral", body: ["Puskesmas Anda belum terdaftar di CKG Bot"] },
    lines: [
      { id: "fq-06", word: "belum diizinkan", text: "Puskesmas belum diizinkan memakai CKG Bot", icon: Info },
      { id: "fq-06", word: "Daftar puskesmas", text: "Daftar puskesmas yang ikut diatur di SIMPUS" },
      { id: "fq-07", word: "Hubungi", text: "Hubungi tim CKG Bot", icon: Check },
    ],
    fix: [{ id: "fq-07", word: "Hubungi", who: "tim" }, { id: "fq-07", word: "Tim teknis", who: "simpus" }],
  },
  {
    n: 3, qid: "fq-08", q: "CKG Bot menampilkan “Gagal masuk dari SIMPUS”", short: "“Gagal masuk dari SIMPUS”",
    msg: {
      id: "fq-08", word: "Gagal masuk", source: "CKG Bot", tone: "neutral", app: true, title: "Gagal masuk dari SIMPUS",
      body: ["Token SIMPUS tidak valid atau kedaluwarsa."], button: "Kembali ke SIMPUS",
    },
    lines: [
      { id: "fq-09", word: "satu menit", text: "Tautan masuk berlaku satu menit, sekali pakai", icon: Info },
      { id: "fq-10", word: "Kembali ke SIMPUS", text: "Klik Kembali ke SIMPUS, lalu menu CKG Bot lagi", icon: Check },
      { id: "fq-11", word: "dicabut", text: "“…telah dicabut” atau “Puskesmas belum terhubung…”", icon: ShieldAlert },
    ],
    fix: [{ id: "fq-10", word: "Klik", who: "petugas" }, { id: "fq-11", word: "hubungi", who: "tim" }],
  },
  {
    n: 4, qid: "fq-12", q: "Kata sandi ASIK salah, atau baru diganti di ASIK", short: "Kata sandi ASIK salah",
    msg: {
      id: "fq-16", word: "peringatan merah", source: "CKG Bot · Kredensial ASIK", tone: "destructive", app: true,
      title: "Sinkronisasi ke ASIK dijeda", body: ["Login ASIK gagal berulang — periksa kredensial", "Simpan kredensial yang benar untuk melanjutkan."],
    },
    lines: [
      { id: "fq-13", word: "tidak bisa mengecek", text: "Kata sandi tidak dicek saat disimpan", icon: Info },
      { id: "fq-14", word: "berhenti mencoba", text: "ASIK menolak → CKG Bot langsung berhenti mencoba" },
      { id: "fq-15", word: "dua kali", text: "Dua kali gagal → login ASIK dijeda", icon: AlertTriangle },
      { id: "fq-17", word: "Ganti kredensial", text: "Ganti kredensial → jeda langsung dibuka", icon: Check },
      { id: "fq-18", word: "admin", text: "Sandi ternyata benar? Admin: Lanjutkan login ASIK", icon: Check },
    ],
    fix: [{ id: "fq-17", word: "Ganti kredensial", who: "petugas" }, { id: "fq-18", word: "admin", who: "admin" }],
  },
  {
    n: 5, qid: "fq-19", q: "Jadwal sudah aktif, tapi ASIK tidak terisi", short: "Jadwal aktif, ASIK tidak terisi",
    msg: {
      id: "fq-21", word: "Kredensial ASIK", source: "CKG Bot · Jadwal Otomatis", tone: "warning", app: true,
      title: "Kredensial ASIK belum diisi", body: ["Pengisian otomatis belum bisa berjalan tanpa akun ASIK puskesmas."],
    },
    lines: [
      { id: "fq-20", word: "Jadwal Otomatis", text: "Buka Jadwal Otomatis, baca peringatan di atas", icon: Info },
      { id: "fq-22", word: "Isi formulir", text: "“Isi formulir ASIK otomatis” harus menyala", icon: Check },
      { id: "fq-23", word: "Terakhir berjalan", text: "Cek Terakhir berjalan, lalu Keterangan di Progress Sync", icon: Check },
      { id: "fq-24", word: "tidak pernah", text: "Tidak pernah berjalan? Hubungi tim CKG Bot", icon: AlertTriangle },
    ],
    fix: [{ id: "fq-21", word: "Selesaikan", who: "petugas" }, { id: "fq-24", word: "Hubungi", who: "tim" }],
  },
  {
    n: 6, qid: "fq-25", q: "Kunjungan sudah dicatat, tapi pasien tidak muncul di Pasien CKG", short: "Pasien tidak muncul",
    lines: [
      { id: "fq-26", word: "Cek Kesehatan Gratis", text: "Centang Cek Kesehatan Gratis saat pendaftaran", icon: Check },
      { id: "fq-27", word: "dikirim", text: "Kunjungan sudah dikirim di halaman Kunjungan", icon: Check },
      { id: "fq-27", word: "NIK", text: "Pasien punya NIK", icon: Check },
      { id: "fq-28", word: "jadwal berikutnya", text: "Muncul setelah jadwal berikutnya berjalan", icon: Info },
    ],
    fix: [{ id: "fq-26", word: "dicentang", who: "petugas" }],
  },
  {
    n: 7, qid: "fq-29", q: "Hanya SIMPUS, tapi tidak didaftarkan ke ASIK", short: "Hanya SIMPUS, tidak didaftarkan",
    msg: {
      id: "fq-31", word: "Alamat default", source: "CKG Bot · Jadwal Otomatis", tone: "warning", app: true,
      body: ["Pendaftaran pasien baru akan dilewati sampai alamat default pasien baru diisi."],
    },
    lines: [
      { id: "fq-30", word: "Daftarkan pasien", text: "“Daftarkan pasien yang belum ada di ASIK” menyala", icon: Check },
      { id: "fq-31", word: "Alamat default", text: "Alamat default pasien baru lengkap", icon: Check },
      { id: "fq-32", word: "enam tahun", text: "Di bawah 6 tahun: perlu wali, daftarkan manual di ASIK", icon: Info },
      { id: "fq-33", word: "Dukcapil", text: "Gagal (mis. Dukcapil): lihat kolom Keterangan", icon: Info },
    ],
    fix: [{ id: "fq-30", word: "Cek", who: "petugas" }],
  },
  {
    n: 8, qid: "fq-34", q: "Muncul peringatan: nilai di luar batas wajar", short: "Nilai di luar batas wajar",
    msg: {
      id: "fq-34", word: "peringatan kuning", source: "CKG Bot · Pasien CKG", tone: "warning", app: true,
      body: ["2 pasien punya nilai SIMPUS di luar batas wajar. Nilai itu tidak dikirim ke ASIK."],
    },
    lines: [
      { id: "fq-35", word: "mustahil", text: "Nilai mustahil tidak dikirim ke ASIK", icon: Info },
      { id: "fq-36", word: "Perbaiki", text: "Perbaiki di SIMPUS · lihat Episode 3", icon: Check },
    ],
    fix: [{ id: "fq-36", word: "Perbaiki", who: "petugas" }],
  },
  {
    n: 9, qid: "fq-37", q: "Sudah dikoreksi di SIMPUS, tapi ASIK belum berubah", short: "Koreksi belum sampai ASIK",
    lines: [
      { id: "fq-38", word: "beberapa hari", text: "Otomatis untuk kunjungan ±3 hari terakhir", icon: Info },
      { id: "fq-39", word: "Tunggu", text: "Tunggu jadwal berikutnya, lalu cek lagi", icon: Check },
      { id: "fq-40", word: "lebih lama", text: "Lebih lama: admin menjalankan backfill", icon: Check },
    ],
    fix: [{ id: "fq-39", word: "Tunggu", who: "petugas" }, { id: "fq-40", word: "admin", who: "admin" }],
  },
  {
    n: 10, qid: "fq-41", q: "Sesi habis setelah 8 jam", short: "Sesi habis setelah 8 jam",
    msg: { id: "fq-43", word: "halaman login", source: "CKG Bot · halaman login", tone: "neutral", app: true, body: ["Petugas puskesmas masuk dari SIMPUS lewat menu CKG Bot."] },
    lines: [
      { id: "fq-42", word: "delapan jam", text: "Sesi petugas berlaku 8 jam", icon: Info },
      { id: "fq-43", word: "jangan isi", text: "Halaman login? Jangan isi apa pun", icon: AlertTriangle },
      { id: "fq-44", word: "menu CKG Bot", text: "Buka SIMPUS → klik menu CKG Bot", icon: Check },
      { id: "fq-45", word: "Pemantau", text: "Pemantau dan admin: masuk lagi di halaman login", icon: Users },
    ],
    fix: [{ id: "fq-44", word: "Buka", who: "petugas" }],
  },
];

/** Id blok jawaban per pertanyaan, berurutan seperti naskah. */
/** Pesan yang dibacakan di blok pertanyaan (msg.id === qid) tampil di kartu pertanyaan, bukan segmen baru. */
const answerIds = (qa: QA) =>
  [...new Set([...qa.lines.map((l) => l.id), ...(qa.msg ? [qa.msg.id] : []), ...qa.fix.map((f) => f.id)])].filter((id) => id !== qa.qid).sort();
const order = (id: string) => Number(id.slice(3));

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
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 640px)", gap: "16px 32px", marginTop: 48 }}>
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
      {qa.msg?.id === qa.qid && <div style={{ marginTop: 56 }}><MessageCard msg={qa.msg} p={s(at(qa.qid, qa.msg.word))} /></div>}
    </AbsoluteFill>
  );
};

// ---------- pesan yang dilihat pengguna ----------
const TONE = {
  destructive: { bg: C.destructiveSoft, fg: C.destructive, Icon: AlertTriangle },
  warning: { bg: C.warningSoft, fg: C.warning, Icon: AlertTriangle },
  neutral: { bg: C.card, fg: C.mutedForeground, Icon: MessageSquareWarning },
};
/**
 * Pesan aplikasi CKG Bot (app: true) digambar dalam bingkai browser dengan pola banner aplikasi;
 * pesan SIMPUS hanya kartu netral berlabel, tanpa meniru tampilan SIMPUS (rancangan §5.1).
 */
const MessageCard: React.FC<{ msg: Msg; p: number }> = ({ msg, p }) => {
  const t = TONE[msg.tone];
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
        <t.Icon size={26} color={t.fg} style={{ flex: "none", marginTop: 2 }} />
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
        {qa.msg && <MessageCard msg={qa.msg} p={part(qa.msg.id, qa.msg.word)} />}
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
    steps={["Menu dan akses diatur di SIMPUS", "Kredensial, jadwal, dan alamat: cek prasyaratnya", "Perbaiki data selalu di SIMPUS", "Sesi habis: buka lagi dari menu CKG Bot"]}
    nextTitle="Tonton episode sesuai peran Anda" nextSub="Seri Tutorial CKG Bot" />
);

// App-message mocks are tiruan layar aplikasi → screen: true (label "Data fiktif" ikut tampil).
const qaSpecs = (qa: QA): SegSpec[] => {
  const ids = answerIds(qa);
  return [
    { id: qa.qid, motion: questionScene(qa), pad: 0.4, screen: qa.msg?.id === qa.qid && !!qa.msg.app },
    ...ids.map((id, i) => ({ id, motion: answerScene(qa, id, i === 0, i === ids.length - 1), pad: i === ids.length - 1 ? 0.9 : 0.3, screen: !!qa.msg?.app })),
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
export const Faq: React.FC = () => <Episode episode={EP} segs={faq.segs} narration={narration} durasi={D} />;
