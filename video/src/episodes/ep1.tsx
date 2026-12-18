// Ep. 1 — Masuk dari SIMPUS dan Menyiapkan Puskesmas (rancangan §2, case 1.1–1.7). Petugas.
// Rekaman: record/ep1.mjs (ep1-simpus, ep1-ckgbot). Segmen klip dipotong dengan mark "<id>" .. "<id>-akhir".
// Logo Kabupaten Demak di SIMPUS selalu disamarkan (rancangan §5.4) lewat region yang dicatat perekam.
import { AlertTriangle, ArrowRight, CalendarClock, Check, KeyRound, MapPin, MousePointerClick, ShieldCheck, User, type LucideIcon } from "lucide-react";
import { AbsoluteFill } from "remotion";
import { BrandMark } from "../components/BrandMark";
import durasiJson from "../../public/narasi/ep1/durasi.json";
import naskah from "../../narasi/ep1.json";
import { Episode, type ClipMeta } from "../components/Episode";
import { FlowDiagram, FLOW_STEPS } from "../components/FlowDiagram";
import { useScene } from "../components/fade";
import { Recap } from "../components/Recap";
import { RoleBadge } from "../components/RoleBadge";
import { TitleCard } from "../components/TitleCard";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, fontFamily } from "../theme";

const EP = "ep1";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Intro = () => (
  <TitleCard episode="Episode 1" title={["Masuk dari SIMPUS", "dan Menyiapkan Puskesmas"]} sub="Kredensial ASIK, jadwal otomatis, dan alamat default." audience="Petugas Puskesmas" />
);

/**
 * Adegan motion yang berlanjut melintasi beberapa blok narasi pendek. `seg` = bagian yang sedang tampil.
 * cue(k, id, kata): elemen yang diucapkan di bagian k muncul saat katanya diucapkan; di bagian sesudahnya sudah tampil.
 */
const useCue = (seg: number, last: boolean) => {
  const { frame, s, out } = useScene();
  const cue = (k: number, id: string, word: string, lead = 4) => (k < seg ? 1 : k > seg ? 0 : s(at(id, word) - lead));
  const enter = (delay = 0) => (seg === 0 ? s(delay) : 1);
  return { frame, s, cue, enter, out: last ? out : 1 };
};

const Heading: React.FC<{ children: React.ReactNode; p: number }> = ({ children, p }) => (
  <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, color: C.foreground, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{children}</div>
);

// ---------- Rina dan tiga hal yang disiapkan (e1-01, e1-02) ----------
const PREP: { icon: LucideIcon; title: string; sub: string; word: string }[] = [
  { icon: KeyRound, title: "Kredensial ASIK", sub: "Akun ASIK puskesmas", word: "kredensial ASIK" },
  { icon: CalendarClock, title: "Jadwal Otomatis", sub: "Kapan ASIK diisi", word: "jadwal otomatis" },
  { icon: MapPin, title: "Alamat default", sub: "Untuk pasien baru", word: "alamat default" },
];
const rinaScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const p = enter();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <div style={{ ...card, display: "flex", alignItems: "center", gap: 36, padding: "40px 56px", opacity: p, transform: `translateY(${(1 - p) * 24}px)` }}>
        <div style={{ width: 132, height: 132, borderRadius: 66, background: C.muted, display: "grid", placeItems: "center" }}>
          <User size={68} color={C.mutedForeground} strokeWidth={1.8} />
        </div>
        <div>
          <div style={{ fontSize: 50, fontWeight: 700, letterSpacing: -1 }}>Rina Marlina, A.Md.Keb.</div>
          <div style={{ fontSize: 30, color: C.mutedForeground, marginTop: 8 }}>Bidan · Puskesmas Sukamaju</div>
          <div style={{ display: "flex", marginTop: 18 }}><RoleBadge label="Petugas Puskesmas" size={22} /></div>
        </div>
      </div>
      <div style={{ display: "flex", gap: 32, marginTop: 56 }}>
        {PREP.map((it, i) => {
          const q = cue(1, "e1-02", it.word);
          const Icon = it.icon;
          return (
            <div key={it.title} style={{ ...card, width: 400, padding: "34px 36px", display: "flex", gap: 22, alignItems: "center", opacity: q, transform: `translateY(${(1 - q) * 28}px)` }}>
              <div style={{ width: 64, height: 64, flex: "none", borderRadius: 18, background: C.primarySoft, display: "grid", placeItems: "center" }}>
                <Icon size={34} color={C.primary} />
              </div>
              <div>
                <div style={{ fontSize: 32, fontWeight: 700, letterSpacing: -0.5 }}>{`${i + 1}. ${it.title}`}</div>
                <div style={{ fontSize: 24, color: C.mutedForeground, marginTop: 4 }}>{it.sub}</div>
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- cara masuk: SIMPUS -> menu CKG Bot -> CKG Bot (e1-03, e1-04) ----------
const STEPS: { icon?: LucideIcon; title: string; sub: string; k: number; id: string; word: string }[] = [
  { icon: User, title: "Buka SIMPUS", sub: "Login seperti biasa", k: 0, id: "e1-03", word: "Buka SIMPUS" },
  { icon: MousePointerClick, title: "Menu CKG Bot", sub: "Di menu samping SIMPUS", k: 0, id: "e1-03", word: "menu CKG Bot" },
  { icon: ShieldCheck, title: "SIMPUS memastikan", sub: "Siapa Anda dan puskesmasnya", k: 1, id: "e1-04", word: "memastikan" },
  { title: "CKG Bot terbuka", sub: "Langsung masuk", k: 1, id: "e1-04", word: "langsung terbuka" },
];
const caraMasukScene = (seg: number, last: boolean) => () => {
  const { cue, enter, out } = useCue(seg, last);
  const banner = cue(1, "e1-04", "Tidak ada password");
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={enter()}>Masuk lewat SIMPUS</Heading>
      <div style={{ display: "flex", alignItems: "center", gap: 22, marginTop: 80 }}>
        {STEPS.map((st, i) => {
          const q = cue(st.k, st.id, st.word);
          const Icon = st.icon;
          return (
            <div key={st.title} style={{ display: "flex", alignItems: "center", gap: 22 }}>
              {i > 0 && <div style={{ opacity: q }}><ArrowRight size={40} color={C.mutedForeground} /></div>}
              <div style={{ ...card, width: 330, padding: "36px 28px", display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", opacity: q, transform: `translateY(${(1 - q) * 28}px)` }}>
                {Icon ? (
                  <div style={{ width: 84, height: 84, borderRadius: 24, background: C.primarySoft, display: "grid", placeItems: "center" }}>
                    <Icon size={44} color={C.primary} />
                  </div>
                ) : <BrandMark size={84} />}
                <div style={{ fontSize: 32, fontWeight: 700, marginTop: 24, letterSpacing: -0.5 }}>{st.title}</div>
                <div style={{ fontSize: 24, color: C.mutedForeground, marginTop: 8, lineHeight: 1.3 }}>{st.sub}</div>
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 64, fontSize: 30, fontWeight: 600, color: C.success, background: C.successSoft, padding: "16px 30px", borderRadius: 18, opacity: banner }}>
        Tidak ada password baru
      </div>
    </AbsoluteFill>
  );
};

// ---------- puskesmas belum terdaftar (e1-13) ----------
// Menu CKG Bot tampil untuk semua akun admin puskesmas (role 3); puskesmas di luar daftar ditolak ckgbot/launch
// dan SIMPUS menampilkan toast "Puskesmas Anda belum terdaftar di CKG Bot".
const BelumTerhubung = () => {
  const { s, out } = useScene();
  const q = s(at("e1-13", "Muncul") - 2);
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={s(0)}>Puskesmas belum terdaftar?</Heading>
      <div style={{ marginTop: 70, width: 900, borderRadius: 22, background: C.warningSoft, padding: "30px 36px", display: "flex", gap: 22, alignItems: "center", opacity: q, transform: `translateY(${(1 - q) * 24}px)` }}>
        <AlertTriangle size={38} color={C.warning} style={{ flex: "none" }} />
        <div>
          <div style={{ fontSize: 22, color: C.mutedForeground }}>Pesan di SIMPUS setelah klik CKG Bot</div>
          <div style={{ fontSize: 34, fontWeight: 600, marginTop: 6 }}>“Puskesmas Anda belum terdaftar di CKG Bot”</div>
        </div>
      </div>
      <div style={{ ...card, marginTop: 50, padding: "26px 40px", fontSize: 32, fontWeight: 500, opacity: s(at("e1-13", "Hubungi") - 4) }}>
        <span style={{ fontWeight: 700, color: C.primary }}>Hubungi tim CKG Bot</span> untuk mendaftarkan puskesmas
      </div>
    </AbsoluteFill>
  );
};

// ---------- tiga prasyarat jadwal (e1-53, e1-54) ----------
const PRASYARAT = [
  { t: "Kredensial ASIK sudah diisi", k: 0, id: "e1-53", w: "Kredensial ASIK" },
  { t: "Login ASIK tidak sedang dijeda", k: 0, id: "e1-53", w: "tidak sedang" },
  { t: "Alamat default pasien baru lengkap", k: 1, id: "e1-54", w: "alamat default" },
];
const prasyaratScene = (seg: number, last: boolean) => () => {
  const { s, cue, enter, out } = useCue(seg, last);
  const okAt = seg === 1 ? at("e1-54", "Ketiganya") : 1e6;
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={enter()}>Prasyarat jadwal otomatis</Heading>
      <div style={{ ...card, marginTop: 60, padding: "26px 44px", width: 980, opacity: enter(4) }}>
        {PRASYARAT.map((x, i) => {
          const q = cue(x.k, x.id, x.w);
          const ok = s(okAt + i * 4, 14);
          return (
            <div key={x.t} style={{ display: "flex", alignItems: "center", gap: 26, height: 110, borderBottom: i < 2 ? `1px solid ${C.border}` : undefined, opacity: q, transform: `translateX(${(1 - q) * -20}px)` }}>
              <div style={{ width: 56, height: 56, borderRadius: 28, background: ok > 0.01 ? C.successSoft : C.muted, display: "grid", placeItems: "center" }}>
                <Check size={32} color={C.success} strokeWidth={3} style={{ transform: `scale(${ok})` }} />
              </div>
              <div style={{ fontSize: 38, fontWeight: 600 }}>{x.t}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- malam ini (e1-55 .. e1-57) ----------
const STEP_WORDS = ["menarik", "membaca", "menggabungkan", "mengisi", "mendaftarkan"];
const malamScene = (seg: number, last: boolean) => () => {
  const { frame, s, enter, out } = useCue(seg, last);
  let active = -1;
  if (seg === 1) STEP_WORDS.forEach((w, i) => { if (frame >= at("e1-56", w) - 4) active = i; });
  if (seg === 2) active = FLOW_STEPS.length;
  const since = seg === 1 && active >= 0 ? at("e1-56", STEP_WORDS[active]) - 4 : 0;
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={enter()}>Malam ini, pukul 21.00</Heading>
      <div style={{ marginTop: 80 }}>
        <FlowDiagram active={active} hl={seg === 1 ? s(since, 14) : 1} enter={(i) => enter(6 + i * 5)} />
      </div>
      <div style={{ marginTop: 60, fontSize: 30, fontWeight: 600, color: C.success, background: C.successSoft, padding: "16px 30px", borderRadius: 18, opacity: seg === 2 ? s(4) : 0 }}>
        Otomatis, tanpa perlu membuka CKG Bot
      </div>
    </AbsoluteFill>
  );
};

const Outro = () => (
  <Recap
    steps={[
      "Masuk dari menu CKG Bot di SIMPUS, tanpa password lagi",
      "Kredensial ASIK: hanya bisa diisi, diganti, atau dihapus",
      "Jadwal Otomatis: jam, isi formulir, daftarkan pasien baru",
      "Alamat default pasien baru: lengkapi sampai kelurahan",
      "Keluar kembali ke SIMPUS",
    ]}
    nextTitle="Satu Kali Catat di SIMPUS, Terisi di ASIK" nextSub="Episode 2" />
);

const BOT = "simpus.app/ckg-bot";
const meta: ClipMeta = {
  "ep1-simpus": {
    role: "SIMPUS · Petugas", url: "simpus.app",
    blur: [
      { region: "logo-login", to: { mark: "dashboard" } },
      { region: "footer-login", to: { mark: "dashboard" } },
      { region: "logo-header", from: { mark: "login-klik" } },
    ],
  },
  "ep1-ckgbot": {
    role: "CKG Bot · Petugas", url: `${BOT}/sso`,
    phases: [
      { from: { mark: "penuh-masuk" }, url: `${BOT}/patients` },
      { from: { ev: "click", label: "buka Kredensial ASIK" }, url: `${BOT}/kredensial-asik` },
      { from: { ev: "click", label: "buka Jadwal Otomatis" }, url: `${BOT}/jadwal-otomatis` },
      { from: { ev: "click", label: "tautan Isi kredensial ASIK" }, url: `${BOT}/kredensial-asik` },
      { from: { ev: "click", label: "kembali ke Jadwal Otomatis" }, url: `${BOT}/jadwal-otomatis` },
      { from: { mark: "keluar", shift: 400 }, role: "SIMPUS · Petugas", url: "simpus.app" },
    ],
    blur: [
      { region: "logo-akhir", from: { mark: "keluar" } },
      { region: "footer-akhir", from: { mark: "keluar" } },
    ],
    callouts: [
      { at: { ev: "focus", label: "Puskesmas Sukamaju" }, text: "Dibuat otomatis saat masuk pertama", ms: 2600 },
      { at: { ev: "focus", label: "catatan password" }, text: "Hanya bisa ditulis, tidak bisa dilihat", ms: 2800 },
      { at: { ev: "focus", label: "jejak audit" }, text: "Jejak audit", ms: 2800 },
    ],
  },
};

const clipSeg = (clip: string, id: string): SegSpec => ({ id, clip, from: { mark: id }, to: { mark: `${id}-akhir` } });

const ids = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => `e1-${String(from + i).padStart(2, "0")}`);

const specs: SegSpec[] = [
  { id: "e1-00", motion: Intro },
  // (kartu + narasi "fiktif" disisipkan otomatis oleh buildTimeline)
  { id: "e1-01", motion: rinaScene(0, false), pad: 0.3 },
  { id: "e1-02", motion: rinaScene(1, true), pad: 0.8 },
  { id: "e1-03", motion: caraMasukScene(0, false), pad: 0.3 },
  { id: "e1-04", motion: caraMasukScene(1, true), pad: 0.8 },
  ...ids(5, 8).map((id) => clipSeg("ep1-simpus", id)),
  ...ids(9, 12).map((id) => clipSeg("ep1-ckgbot", id)),
  { id: "e1-13", motion: BelumTerhubung, pad: 0.8 },
  ...[...ids(14, 24), "e1-24b", ...ids(25, 52)].map((id) => clipSeg("ep1-ckgbot", id)),
  { id: "e1-53", motion: prasyaratScene(0, false), pad: 0.3 },
  { id: "e1-54", motion: prasyaratScene(1, true), pad: 0.8 },
  { id: "e1-55", motion: malamScene(0, false), pad: 0.3 },
  { id: "e1-56", motion: malamScene(1, false), pad: 0.3 },
  { id: "e1-57", motion: malamScene(2, true), pad: 1 },
  { id: "e1-58", motion: Outro, pad: 1.5 },
];

export const ep1 = buildTimeline(specs, D, narration);
export const Ep1: React.FC = () => <Episode episode={EP} segs={ep1.segs} narration={narration} durasi={D} meta={meta} />;
