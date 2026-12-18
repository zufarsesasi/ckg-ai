// Ep. 5 — Admin: Mendaftarkan dan Mengelola Puskesmas (rancangan §2, case 5.1–5.5). Admin internal, ±6–7 menit.
// Rekaman: record/ep5.mjs (ep5-admin, ep5-lanjutkan). Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir".
// Keputusan §7 no. 5: episode admin, motion seminimal mungkin. Kartu + narasi "fiktif" dan label "Data fiktif"
// tetap dipasang oleh komponen Episode / buildTimeline seperti episode lain.
//
// RENCANA ADEGAN (L = klip, M = motion).
//
//  id      | jenis | isi layar
//  --------+-------+------------------------------------------------------------------------------------------
//  e5-00   | M     | TitleCard: "Episode 5" · ["Admin: Mendaftarkan", "dan Mengelola Puskesmas"] ·
//          |       | sub "Tautan SIMPUS, kredensial, jadwal, dan login ASIK yang dijeda." · audience "Admin"
//  fiktif  | M     | (otomatis)
//  e5-01   | M     | daftarIzinScene(0): dua kotak "SIMPUS" → "CKG Bot"; label di SIMPUS "Daftar izin puskesmas".
//  e5-02   | M     | daftarIzinScene(1): daftar fiktif di kotak SIMPUS (Puskesmas Sukamaju, Mekarsari, Cibening)
//          |       | + catatan "Diatur tim teknis". JANGAN tampilkan nama file/ID asli; cukup "daftar izin".
//  e5-03   | M     | daftarIzinScene(2): kartu toast netral bergaya SIMPUS-generik (tanpa logo/kop Demak):
//          |       | "Puskesmas Anda belum terdaftar di CKG Bot" (string persis dari SIDAK-BE ckgbot.php).
//  e5-04   | M     | daftarIzinScene(3): baris baru "Puskesmas Sukamaju" muncul di CKG Bot + badge "Jadwal: Nonaktif".
//  e5-05   | L     | ep5-admin: halaman login, klik pilihan "Admin".
//  e5-06   | L     | ketik email (tim.ckgbot@contoh.example) + kata sandi (typeSecret), klik "Masuk" → /dashboard.
//  e5-07   | L     | sidebar "Puskesmas" → daftar 4 puskesmas.
//  e5-08   | L     | sorot baris "Puskesmas Sindangsari".
//  e5-09   | L     | detail Sindangsari: sorot "Belum terhubung ke SIMPUS". Callout: "Belum tertaut".
//  e5-10   | M     | duaBarisScene(0): petugas Sindangsari masuk dari SIMPUS → CKG Bot tidak menemukan ID-nya →
//          |       | muncul baris kedua "Puskesmas Sindangsari" yang kosong (0 pasien, tanpa kredensial) di samping
//          |       | baris lama yang berisi riwayat. Tanda silang merah halus pada baris kedua (token --destructive).
//  e5-11   | M     | duaBarisScene(1): urutan benar: "1. Isi ID Puskesmas SIMPUS" → "2. Petugas masuk" → satu baris.
//  e5-12   | L     | Kembali → ikon pensil di baris Sindangsari → dialog "Edit Puskesmas".
//  e5-13   | L     | ketik 990101 di "ID Puskesmas SIMPUS" (sengaja nomor Mekarsari).
//  e5-14   | L     | sorot "Alamat Default (ASIK buat pasien)" (kosong untuk Sindangsari).
//  e5-15   | L     | klik "Simpan" → toast "ID SIMPUS ini sudah dipakai puskesmas lain". Callout: "Nomor ganda ditolak".
//  e5-16   | L     | kosongkan, ketik 990103, "Simpan" → toast "Puskesmas diperbarui".
//  e5-17   | L     | buka detail lagi: "ID SIMPUS: 990103". Callout: "Sudah tertaut".
//  e5-18   | L     | Kembali → detail Mekarsari.
//  e5-19   | L     | kartu ASIK: badge "Terisi", "Terakhir diubah … oleh Dewi Kartika, A.Md.Keb.". Callout: "Jejak audit".
//  e5-20   | L     | klik "Kredensial" → dialog "Kredensial ASIK".
//  e5-21   | L     | sorot "Tampilkan" (TIDAK diklik). Callout: "Hanya admin bisa melihat kata sandi".
//  e5-22   | L     | Escape → sorot kartu "Jadwal Cron".
//  e5-23   | L     | sorot "Jalankan sekarang" (TIDAK diklik). Callout: "Dibahas di Episode 6".
//  e5-24   | L     | klik "Edit" → dialog "Edit jadwal cron".
//  e5-25   | L     | sorot "Jam (0–23)" lalu "Tanggal target" (offset jadwal: Kemarin (D-1) / Hari ini (D)).
//  e5-26   | L     | sorot "Jendela lookback (hari)" (Mekarsari: 1; narasi tidak menyebut angka bawaan).
//  e5-27   | L     | sorot keterangan lookback. Callout: "Koreksi SIMPUS di luar jendela: perlu backfill".
//  e5-28   | L     | sorot "Mode merge".  (Keterangan di bawahnya masih menyebut LLM: lihat laporan Fase A.)
//  e5-29   | L     | sorot dua kotak centang ASIK.
//  e5-30   | L     | tahan dialog. Callout: "Khusus admin: tanggal target, lookback, mode merge".
//  e5-31   | L     | klik "Batal" (tidak disimpan).
//  e5-32   | L     | Kembali → detail Cibening.
//  e5-33   | L     | sorot banner "Login ASIK dijeda sejak …".
//  e5-34   | L     | sorot alasan "Login ASIK gagal berulang — periksa kredensial".
//  e5-35   | L     | tahan (callout: "Proses ASIK berhenti, ASIK tidak dibuka").
//  e5-36   | L     | sorot tombol "Kredensial".
//  e5-37   | L     | dialog Kredensial: ketik email + kata sandi baru (typeSecret), "Simpan" → "Kredensial ASIK disimpan".
//  e5-38   | L     | banner hilang; sorot audit baru "oleh tim.ckgbot@contoh.example". Callout: "Jeda ikut dibersihkan".
//  e5-39   | L     | ep5-lanjutkan: Cibening dijeda lagi (keadaan awal sama). Sorot banner.
//  e5-40   | L     | klik "Lanjutkan login ASIK" → toast "Login ASIK dilanjutkan", banner hilang.
//  e5-41   | L     | tahan. Callout: "2 kali gagal lagi → dijeda lagi".
//  e5-42   | L     | Kembali → sorot ikon tempat sampah baris Sindangsari (TIDAK diklik).
//  e5-43   | M     | aksesScene(0): baris puskesmas memudar dari daftar; panah ke SIMPUS dengan tanda larangan.
//  e5-44   | M     | aksesScene(1): "Tidak bisa dibatalkan dari layar ini" + "Hubungi tim teknis".
//  e5-45   | M     | aksesScene(2): replika kartu /sso CKG Bot: judul "Gagal masuk dari SIMPUS", teks
//          |       | "Akses CKG Bot untuk puskesmas ini telah dicabut.", tombol "Kembali ke SIMPUS" (persis app/sso/page.tsx).
//  e5-46   | M     | ringkasan 3 kolom: "Belum terdaftar" → ditolak di SIMPUS · "Dicabut" → ditolak di CKG Bot ·
//          |       | "Belum tertaut" → puskesmas kedua.
//  e5-47   | M     | Recap: ["Daftar izin diatur di SIMPUS oleh tim teknis", "Tautkan ID Puskesmas SIMPUS sebelum
//          |       | petugas masuk", "Kredensial, jadwal, dan alamat default per puskesmas", "Login dijeda: ganti
//          |       | kredensial atau Lanjutkan login ASIK", "Hapus puskesmas = cabut akses"] · next "Menjalankan dan
//          |       | Memantau Proses" · "Episode 6".
//
// meta (ClipMeta):
//   "ep5-admin":     role "CKG Bot · Admin", url "simpus.app/ckg-bot/login"; phases: dari mark "penuh-dashboard" →
//                    /dashboard, click "menu Puskesmas" → /puskesmas, click "buka Sindangsari"/"buka Mekarsari"/
//                    "buka Cibening" → /puskesmas/… , click "Kembali" → /puskesmas.
//   "ep5-lanjutkan": role "CKG Bot · Admin", url "simpus.app/ckg-bot/puskesmas/…"; click "Kembali" → /puskesmas.
//   Tidak ada logo instansi asli dan tidak ada NIK di klip ini: tidak perlu blur.
//
// specs (urutan): e5-00 Intro · e5-01..04 daftarIzinScene · e5-05..09 clip ep5-admin · e5-10..11 duaBarisScene ·
//   e5-12..38 clip ep5-admin · e5-39..42 clip ep5-lanjutkan · e5-43..45 aksesScene · e5-46 ringkasan · e5-47 Outro.
import { ArrowRight, Ban, Check, KeyRound, ListChecks, Server, Stethoscope, X, type LucideIcon } from "lucide-react";
import { AbsoluteFill } from "remotion";
import durasiJson from "../../public/narasi/ep5/durasi.json";
import naskah from "../../narasi/ep5.json";
import { BrandMark } from "../components/BrandMark";
import { Episode, type ClipMeta } from "../components/Episode";
import { useScene } from "../components/fade";
import { Recap } from "../components/Recap";
import { TitleCard } from "../components/TitleCard";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, fontFamily } from "../theme";

const EP = "ep5";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Intro = () => (
  <TitleCard episode="Episode 5" title={["Admin: Mendaftarkan", "dan Mengelola Puskesmas"]} sub="Tautan SIMPUS, kredensial, jadwal, dan login ASIK yang dijeda." audience="Admin" />
);

/** Adegan motion yang berlanjut melintasi beberapa blok narasi pendek (pola ep1/ep4). */
const useCue = (seg: number, last: boolean) => {
  const { frame, s, out } = useScene();
  const cue = (k: number, id: string, word: string, lead = 4) => (k < seg ? 1 : k > seg ? 0 : s(at(id, word) - lead));
  const enter = (delay = 0) => (seg === 0 ? s(delay) : 1);
  return { frame, s, cue, enter, out: last ? out : 1 };
};

const Heading: React.FC<{ children: React.ReactNode; p: number }> = ({ children, p }) => (
  <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, color: C.foreground, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{children}</div>
);

const Box: React.FC<{ title: string; icon?: LucideIcon; brand?: boolean; children?: React.ReactNode; w?: number }> = ({ title, icon: Icon, brand, children, w = 560 }) => (
  <div style={{ ...card, width: w, padding: "32px 36px", minHeight: 360 }}>
    <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
      {brand ? <BrandMark size={60} /> : Icon && (
        <div style={{ width: 60, height: 60, borderRadius: 18, background: C.primarySoft, display: "grid", placeItems: "center" }}><Icon size={32} color={C.primary} /></div>
      )}
      <div style={{ fontSize: 38, fontWeight: 700, letterSpacing: -0.6 }}>{title}</div>
    </div>
    <div style={{ marginTop: 26 }}>{children}</div>
  </div>
);

const Row: React.FC<{ text: string; q: number; tone?: "normal" | "muted" | "bad"; sub?: string }> = ({ text, q, tone = "normal", sub }) => (
  <div style={{ display: "flex", alignItems: "center", gap: 14, padding: "14px 18px", marginTop: 12, borderRadius: 14, opacity: q, transform: `translateY(${(1 - q) * 14}px)`,
    background: tone === "bad" ? C.destructiveSoft : C.muted }}>
    <Stethoscope size={26} color={tone === "bad" ? C.destructive : C.primary} />
    <div style={{ fontSize: 28, fontWeight: 600, color: tone === "muted" ? C.mutedForeground : C.foreground }}>{text}</div>
    {sub && <div style={{ marginLeft: "auto", fontSize: 22, color: tone === "bad" ? C.destructive : C.mutedForeground }}>{sub}</div>}
  </div>
);

// ---------- 5.1 daftar izin di SIMPUS (e5-01 .. e5-04) ----------
const daftarIzinScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const p = enter();
  const list = cue(1, "e5-02", "daftar izin");
  const tim = cue(1, "e5-02", "Tim teknis");
  const toast = cue(2, "e5-03", "mendapat pesan");
  const baru = cue(3, "e5-04", "dibuat otomatis");
  const mati = cue(3, "e5-04", "jadwal masih mati");
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={p}>Siapa yang boleh memakai CKG Bot?</Heading>
      <div style={{ display: "flex", alignItems: "center", gap: 40, marginTop: 70, opacity: p }}>
        <Box title="SIMPUS" icon={Server}>
          <div style={{ fontSize: 24, color: C.mutedForeground, opacity: list }}>Daftar izin puskesmas</div>
          {["Puskesmas Sukamaju", "Puskesmas Mekarsari", "Puskesmas Cibening"].map((n, i) => <Row key={n} text={n} q={cue(1, "e5-02", "daftar izin", 4 - i * 5)} />)}
          <div style={{ marginTop: 18, fontSize: 24, fontWeight: 600, color: C.info, opacity: tim }}>Diatur tim teknis</div>
        </Box>
        <ArrowRight size={54} color={C.mutedForeground} />
        <Box title="CKG Bot" brand>
          <div style={{ fontSize: 24, color: C.mutedForeground }}>Daftar Puskesmas</div>
          <Row text="Puskesmas Sukamaju" q={baru} sub="baru" />
          <div style={{ marginTop: 16, display: "inline-flex", alignItems: "center", gap: 10, fontSize: 24, fontWeight: 600, color: C.mutedForeground, background: C.secondary, padding: "8px 18px", borderRadius: 12, opacity: mati }}>
            Jadwal: Nonaktif
          </div>
        </Box>
      </div>
      <div style={{ position: "absolute", top: 120, right: 120, ...card, borderRadius: 16, padding: "20px 28px", display: "flex", alignItems: "center", gap: 16, opacity: seg === 2 ? toast : 0, transform: `translateY(${(1 - toast) * -20}px)` }}>
        <div style={{ width: 36, height: 36, borderRadius: 18, background: C.destructiveSoft, display: "grid", placeItems: "center" }}><X size={22} color={C.destructive} strokeWidth={3} /></div>
        <div>
          <div style={{ fontSize: 20, color: C.mutedForeground }}>Pesan di SIMPUS</div>
          <div style={{ fontSize: 28, fontWeight: 600 }}>Puskesmas Anda belum terdaftar di CKG Bot</div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ---------- 5.2 puskesmas kedua yang kosong (e5-10, e5-11) ----------
const duaBarisScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const p = enter();
  const kedua = cue(0, "e5-10", "puskesmas kedua");
  const benar = cue(1, "e5-11", "tautkan dulu");
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={p}>{seg === 0 ? "Belum tertaut, lalu petugas masuk" : "Urutan yang benar"}</Heading>
      {seg === 0 ? (
        <div style={{ ...card, width: 1100, padding: "34px 40px", marginTop: 70, opacity: p }}>
          <div style={{ fontSize: 26, color: C.mutedForeground }}>Daftar Puskesmas di CKG Bot</div>
          <Row text="Puskesmas Sindangsari" q={1} sub="lama · riwayat lengkap · belum tertaut" />
          <Row text="Puskesmas Sindangsari" q={kedua} tone="bad" sub="baru · kosong · tanpa kredensial" />
        </div>
      ) : (
        <div style={{ display: "flex", alignItems: "center", gap: 28, marginTop: 70 }}>
          {[
            { t: "1. Isi ID Puskesmas SIMPUS", s: "Admin, di form puskesmas", icon: ListChecks },
            { t: "2. Petugas masuk", s: "Dari menu CKG Bot di SIMPUS", icon: KeyRound },
            { t: "3. Satu puskesmas", s: "Riwayat lama tetap terpakai", icon: Check },
          ].map((x, i) => {
            const q = i === 0 ? benar : cue(1, "e5-11", "sebelum petugasnya", 4 - i * 6);
            const Icon = x.icon;
            return (
              <div key={x.t} style={{ display: "flex", alignItems: "center", gap: 28 }}>
                {i > 0 && <ArrowRight size={40} color={C.mutedForeground} style={{ opacity: q }} />}
                <div style={{ ...card, width: 420, padding: "30px 30px", opacity: q, transform: `translateY(${(1 - q) * 24}px)` }}>
                  <div style={{ width: 64, height: 64, borderRadius: 18, background: i === 2 ? C.successSoft : C.primarySoft, display: "grid", placeItems: "center" }}>
                    <Icon size={34} color={i === 2 ? C.success : C.primary} />
                  </div>
                  <div style={{ fontSize: 32, fontWeight: 700, marginTop: 18, letterSpacing: -0.5 }}>{x.t}</div>
                  <div style={{ fontSize: 24, color: C.mutedForeground, marginTop: 6 }}>{x.s}</div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </AbsoluteFill>
  );
};

// ---------- 5.5 mencabut akses (e5-43 .. e5-45) ----------
const aksesScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const p = enter();
  const fade = cue(0, "e5-43", "hilang dari daftar");
  const blok = cue(0, "e5-43", "tidak bisa masuk");
  const tim = cue(1, "e5-44", "tim teknis");
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      {seg < 2 ? (
        <>
          <Heading p={p}>Hapus puskesmas = cabut akses</Heading>
          <div style={{ display: "flex", alignItems: "center", gap: 40, marginTop: 70 }}>
            <div style={{ ...card, width: 620, padding: "30px 36px" }}>
              <div style={{ fontSize: 26, color: C.mutedForeground }}>Daftar Puskesmas</div>
              <Row text="Puskesmas Mekarsari" q={1} />
              <div style={{ opacity: 1 - fade * 0.85, textDecoration: fade > 0.5 ? "line-through" : "none" }}><Row text="Puskesmas Sindangsari" q={1} /></div>
              <Row text="Puskesmas Cibening" q={1} />
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 20, opacity: blok }}>
              <ArrowRight size={48} color={C.mutedForeground} />
              <div style={{ ...card, padding: "30px 36px", display: "flex", alignItems: "center", gap: 18 }}>
                <Ban size={44} color={C.destructive} />
                <div style={{ fontSize: 32, fontWeight: 700 }}>Masuk dari SIMPUS ditolak</div>
              </div>
            </div>
          </div>
          <div style={{ marginTop: 56, fontSize: 30, fontWeight: 600, color: C.warning, background: C.warningSoft, padding: "16px 30px", borderRadius: 18, opacity: seg === 1 ? tim : 0 }}>
            Tidak bisa dibatalkan dari aplikasi. Buka akses lagi lewat tim teknis.
          </div>
        </>
      ) : (
        // Tiruan halaman /sso CKG Bot saat akses dicabut (frontend-internal/app/sso/page.tsx + pesan dari routes/auth.py).
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 36, opacity: p }}>
          <BrandMark size={84} />
          <div style={{ ...card, width: 640, padding: "40px 44px" }}>
            <div style={{ fontSize: 36, fontWeight: 700, letterSpacing: -0.5 }}>Gagal masuk dari SIMPUS</div>
            <div style={{ fontSize: 28, color: C.mutedForeground, marginTop: 12, lineHeight: 1.35 }}>Akses CKG Bot untuk puskesmas ini telah dicabut.</div>
            <div style={{ marginTop: 32, background: C.primary, color: "white", fontSize: 28, fontWeight: 600, textAlign: "center", padding: "18px 0", borderRadius: 16 }}>Kembali ke SIMPUS</div>
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};

// ---------- ringkasan tiga kasus (e5-46) ----------
const KASUS = [
  { t: "Belum terdaftar", s: "Ditolak di SIMPUS", word: "belum terdaftar", tone: C.destructive },
  { t: "Dicabut", s: "Ditolak di CKG Bot", word: "dicabut", tone: C.destructive },
  { t: "Belum tertaut", s: "Puskesmas kedua yang kosong", word: "belum tertaut", tone: C.warning },
];
const ringkasScene = () => {
  const { s, out } = useScene();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={s(0)}>Saat petugas masuk dari SIMPUS</Heading>
      <div style={{ display: "flex", gap: 32, marginTop: 70 }}>
        {KASUS.map((k) => {
          const q = s(at("e5-46", k.word) - 4);
          return (
            <div key={k.t} style={{ ...card, width: 470, padding: "34px 36px", opacity: q, transform: `translateY(${(1 - q) * 24}px)` }}>
              <div style={{ fontSize: 36, fontWeight: 700, letterSpacing: -0.5 }}>{k.t}</div>
              <div style={{ fontSize: 28, fontWeight: 600, color: k.tone, marginTop: 12 }}>{k.s}</div>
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
      "Daftar izin diatur di SIMPUS oleh tim teknis",
      "Tautkan ID Puskesmas SIMPUS sebelum petugas masuk",
      "Detail puskesmas: kredensial ASIK dan jadwal",
      "Login dijeda: ganti kredensial, atau Lanjutkan login ASIK",
      "Hapus puskesmas berarti mencabut akses",
    ]}
    nextTitle="Admin: Menjalankan dan Memantau Proses" nextSub="Episode 6" />
);

const BOT = "simpus.app/ckg-bot";
const meta: ClipMeta = {
  "ep5-admin": {
    role: "CKG Bot · Admin", url: `${BOT}/login`,
    phases: [
      { from: { mark: "penuh-dashboard" }, url: `${BOT}/dashboard` },
      { from: { ev: "click", label: "menu Puskesmas" }, url: `${BOT}/puskesmas` },
      { from: { ev: "click", label: "buka Sindangsari" }, url: `${BOT}/puskesmas/…` },
      { from: { ev: "click", label: "Kembali" }, url: `${BOT}/puskesmas` },
      { from: { ev: "click", label: "buka Sindangsari lagi" }, url: `${BOT}/puskesmas/…` },
      { from: { ev: "click", label: "Kembali", nth: 1 }, url: `${BOT}/puskesmas` },
      { from: { ev: "click", label: "buka Mekarsari" }, url: `${BOT}/puskesmas/…` },
      { from: { ev: "click", label: "Kembali", nth: 2 }, url: `${BOT}/puskesmas` },
      { from: { ev: "click", label: "buka Cibening" }, url: `${BOT}/puskesmas/…` },
    ],
    callouts: [
      { at: { ev: "focus", label: "Belum terhubung ke SIMPUS" }, text: "Belum tertaut", ms: 2400 },
      { at: { ev: "focus", label: "toast nomor dipakai" }, text: "Nomor ganda ditolak", ms: 2400 },
      { at: { ev: "focus", label: "ID SIMPUS" }, text: "Sudah tertaut", ms: 2400 },
      { at: { ev: "focus", label: "audit kredensial" }, text: "Jejak audit", ms: 2400 },
      { at: { ev: "focus", label: "Tampilkan (tidak diklik)" }, text: "Hanya admin bisa melihat kata sandi", ms: 2600 },
      { at: { ev: "focus", label: "Jalankan sekarang (tidak diklik)" }, text: "Dibahas di Episode 6", ms: 2400 },
      { at: { ev: "focus", label: "keterangan lookback" }, text: "Koreksi lebih lama: perlu backfill", ms: 2600 },
      { at: { ev: "focus", label: "buat pasien baru" }, text: "Khusus admin: tanggal target, lookback, mode merge", ms: 4200 },
      { at: { ev: "focus", label: "banner dijeda" }, text: "Login ASIK dihentikan", ms: 2600 },
      { at: { ev: "focus", label: "audit baru" }, text: "Jeda ikut dibersihkan", ms: 2400 },
    ],
  },
  "ep5-lanjutkan": {
    role: "CKG Bot · Admin", url: `${BOT}/puskesmas/…`,
    phases: [{ from: { ev: "click", label: "Kembali" }, url: `${BOT}/puskesmas` }],
    callouts: [
      { at: { mark: "penuh-dilanjutkan" }, text: "Tanpa kredensial baru", ms: 2400 },
      { at: { ev: "focus", label: "ikon hapus (tidak diklik)" }, text: "Mencabut akses", ms: 2400 },
    ],
  },
};

const clipSeg = (clip: string) => (id: string): SegSpec => ({ id, clip, from: { mark: id }, to: { mark: `${id}-akhir` } });
const ids = (from: string, to: string) => {
  const all = naskah.map((n) => n.id);
  return all.slice(all.indexOf(from), all.indexOf(to) + 1);
};

const specs: SegSpec[] = [
  { id: "e5-00", motion: Intro },
  // (kartu + narasi "fiktif" disisipkan otomatis oleh buildTimeline)
  { id: "e5-01", motion: daftarIzinScene(0, false), pad: 0.3 },
  { id: "e5-02", motion: daftarIzinScene(1, false), pad: 0.3 },
  { id: "e5-03", motion: daftarIzinScene(2, false), pad: 0.5 },
  { id: "e5-04", motion: daftarIzinScene(3, true), pad: 0.8 },
  ...ids("e5-05", "e5-09").map(clipSeg("ep5-admin")),
  { id: "e5-10", motion: duaBarisScene(0, false), pad: 0.5 },
  { id: "e5-11", motion: duaBarisScene(1, true), pad: 0.8 },
  ...ids("e5-12", "e5-38").map(clipSeg("ep5-admin")),
  ...ids("e5-39", "e5-42").map(clipSeg("ep5-lanjutkan")),
  { id: "e5-43", motion: aksesScene(0, false), pad: 0.3 },
  { id: "e5-44", motion: aksesScene(1, true), pad: 0.6 },
  { id: "e5-45", motion: aksesScene(2, true), pad: 0.8, screen: true },
  { id: "e5-46", motion: ringkasScene, pad: 0.8 },
  { id: "e5-47", motion: Outro, pad: 1.5 },
];

export const ep5 = buildTimeline(specs, D, narration);
export const Ep5: React.FC = () => <Episode episode={EP} segs={ep5.segs} narration={narration} durasi={D} meta={meta} />;
