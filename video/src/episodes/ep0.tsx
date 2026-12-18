// Video Pengantar — Pengenalan CKG Bot (dulu "Ep. 0") (rancangan §2, case 0.0–0.4). Seluruhnya motion graphic.
// Case 0.3 memakai tiruan sidebar bergaya (label menu asli dari app-sidebar.tsx + lib/auth/roles.ts),
// sampai rekaman tiga peran tersedia. Portal ASIK tidak ditiru (§5.1 no. 4): hanya kartu netral.
import {
  ArrowRight, BookOpen, Calculator, CalendarClock, Check, Clock, Cpu, GitCompareArrows, GitMerge, HeartPulse,
  KeyRound, LayoutDashboard, PlayCircle, Receipt, RefreshCw, Stethoscope, User, type LucideIcon,
} from "lucide-react";
import { AbsoluteFill, interpolate } from "remotion";
import durasiJson from "../../public/narasi/ep0/durasi.json";
import naskah from "../../narasi/ep0.json";
import { BrandMark } from "../components/BrandMark";
import { BrowserFrame } from "../components/BrowserFrame";
import { Episode } from "../components/Episode";
import { useScene } from "../components/fade";
import { FlowDiagram } from "../components/FlowDiagram";
import { Recap } from "../components/Recap";
import { TitleCard } from "../components/TitleCard";
import { buildTimeline, narrationMap, spokenAt, type SegSpec } from "../lib/timeline";
import { C, card, fontFamily } from "../theme";

const EP = "ep0";
const narration = narrationMap(naskah);
const D = durasiJson as Record<string, number>;
const at = (id: string, word: string) => spokenAt(narration, D, id, word);

const Heading: React.FC<{ children: React.ReactNode; p: number }> = ({ children, p }) => (
  <div style={{ fontSize: 58, fontWeight: 700, letterSpacing: -1.4, color: C.foreground, opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>{children}</div>
);

// ---------- 0.0 judul ----------
const Intro = () => (
  <TitleCard episode="Video Pengantar" title={["Pengenalan", "CKG Bot"]} sub="Catat sekali di SIMPUS, ASIK terisi otomatis." audience="Semua peran" />
);

// ---------- 0.1 masalah lama dan solusi ----------
/** Kartu sistem netral: judul dan garis isian abu. Bukan tiruan tampilan SIMPUS atau ASIK. */
const SystemCard: React.FC<{ name: string; p: number; tag?: React.ReactNode; dim?: boolean }> = ({ name, p, tag, dim }) => (
  <div style={{ ...card, width: 380, padding: 36, opacity: p * (dim ? 0.5 : 1), transform: `translateY(${(1 - p) * 30}px)` }}>
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
      <div style={{ fontSize: 40, fontWeight: 700, letterSpacing: -0.8 }}>{name}</div>
      {tag}
    </div>
    <div style={{ marginTop: 28, display: "flex", flexDirection: "column", gap: 16 }}>
      {[0.9, 0.7, 0.8, 0.55].map((w, i) => (
        <div key={i} style={{ display: "flex", gap: 14, alignItems: "center" }}>
          <div style={{ width: 90, height: 14, borderRadius: 7, background: C.secondary }} />
          <div style={{ height: 30, flex: w, borderRadius: 8, background: C.muted, boxShadow: `inset 0 0 0 1px ${C.border}` }} />
        </div>
      ))}
    </div>
  </div>
);

const Pill: React.FC<{ text: string; tone: "warning" | "success" | "secondary" | "primary"; size?: number }> = ({ text, tone, size = 24 }) => {
  const map = { warning: [C.warningSoft, C.warning], success: [C.successSoft, C.success], secondary: [C.secondary, C.foreground], primary: [C.primarySoft, C.primary] };
  const [bg, fg] = map[tone];
  return <div style={{ fontSize: size, fontWeight: 600, color: fg, background: bg, padding: `${size * 0.25}px ${size * 0.65}px`, borderRadius: 999, whiteSpace: "nowrap" }}>{text}</div>;
};

const Person: React.FC<{ p: number; label: string }> = ({ p, label }) => (
  <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, opacity: p }}>
    <div style={{ width: 120, height: 120, borderRadius: 60, background: C.card, boxShadow: card.boxShadow, display: "grid", placeItems: "center" }}>
      <User size={60} color={C.mutedForeground} strokeWidth={1.8} />
    </div>
    <div style={{ fontSize: 26, fontWeight: 600, color: C.mutedForeground }}>{label}</div>
  </div>
);

const Arrow: React.FC<{ p: number }> = ({ p }) => (
  <div style={{ opacity: p, transform: `translateX(${(1 - p) * -16}px)` }}><ArrowRight size={48} color={C.mutedForeground} /></div>
);

const Banner: React.FC<{ tone: "warning" | "success"; p: number; children: React.ReactNode }> = ({ tone, p, children }) => (
  <div style={{
    marginTop: 64, borderRadius: 18, padding: "18px 30px", fontSize: 32, fontWeight: 600,
    background: tone === "warning" ? C.warningSoft : C.successSoft, color: tone === "warning" ? C.warning : C.success,
    opacity: p, transform: `translateY(${(1 - p) * 16}px)`,
  }}>{children}</div>
);

const Masalah = () => {
  const { s, out } = useScene();
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={s(0)}>Sebelumnya: dicatat dua kali</Heading>
      <div style={{ display: "flex", alignItems: "center", gap: 40, marginTop: 70 }}>
        <Person p={s(4)} label="Petugas" />
        <Arrow p={s(at("e0-01", "SIMPUS") - 6)} />
        <SystemCard name="SIMPUS" p={s(at("e0-01", "SIMPUS"))} tag={<Pill text="Catat 1" tone="secondary" />} />
        <Arrow p={s(at("e0-01", "ASIK") - 6)} />
        <SystemCard name="ASIK" p={s(at("e0-01", "ASIK"))} tag={<Pill text="Catat 2" tone="warning" />} />
      </div>
      <Banner tone="warning" p={s(at("e0-01", "dobel"))}>Pekerjaan dobel, mudah salah ketik</Banner>
    </AbsoluteFill>
  );
};

const Solusi = () => {
  const { s, out } = useScene();
  const bot = s(at("e0-02", "CKG Bot yang"), 14);
  return (
    <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: out }}>
      <Heading p={s(0)}>Dengan CKG Bot: catat sekali</Heading>
      <div style={{ display: "flex", alignItems: "center", gap: 36, marginTop: 70 }}>
        <Person p={s(4)} label="Petugas" />
        <Arrow p={s(at("e0-02", "SIMPUS") - 6)} />
        <SystemCard name="SIMPUS" p={s(at("e0-02", "SIMPUS"))} tag={<Pill text="Catat 1" tone="secondary" />} />
        <Arrow p={bot} />
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, opacity: bot, transform: `scale(${0.8 + 0.2 * bot})` }}>
          <BrandMark size={120} />
          <div style={{ fontSize: 26, fontWeight: 600 }}>CKG Bot</div>
        </div>
        <Arrow p={s(at("e0-02", "mengisi ASIK"))} />
        <SystemCard name="ASIK" p={s(at("e0-02", "mengisi ASIK"))} tag={<Pill text="Otomatis" tone="success" />} />
      </div>
      <Banner tone="success" p={s(at("e0-02", "terjadwal"))}>Otomatis dan terjadwal, setiap hari</Banner>
    </AbsoluteFill>
  );
};

// ---------- 0.2 alur lima langkah ----------
/** Satu adegan per langkah dengan tata letak yang sama, jadi pergantian segmen terlihat menyambung. */
const flowScene = (step: number, first: boolean, last: boolean) => {
  const Scene = () => {
    const { frame, s, out } = useScene();
    return (
      <AbsoluteFill style={{ fontFamily, alignItems: "center", justifyContent: "center", opacity: last ? out : 1 }}>
        <Heading p={first ? s(0) : 1}>Lima langkah, otomatis sesuai jadwal</Heading>
        <div style={{ marginTop: 80 }}>
          <FlowDiagram active={step} hl={s(2, 14)} enter={first ? (i) => s(at("e0-03", "lima") + i * 5) : undefined} />
        </div>
        <div style={{ marginTop: 56, display: "flex", alignItems: "center", gap: 18, fontSize: 28, color: C.mutedForeground, opacity: first ? interpolate(frame, [40, 60], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 1 }}>
          <span style={{ fontWeight: 600, color: C.foreground }}>SIMPUS</span>
          <ArrowRight size={28} />
          <span>CKG Bot</span>
          <ArrowRight size={28} />
          <span style={{ fontWeight: 600, color: C.foreground }}>ASIK</span>
        </div>
      </AbsoluteFill>
    );
  };
  return Scene;
};

// ---------- status pasien ----------
const STATUSES = [
  { label: "Cocok", tone: "success" as const, word: "Cocok", text: "Ada di SIMPUS dan di ASIK" },
  { label: "Hanya SIMPUS", tone: "secondary" as const, word: "Hanya SIMPUS", text: "Belum ada di ASIK" },
  { label: "Hanya ASIK", tone: "warning" as const, word: "Hanya ASIK", text: "Belum dicatat di SIMPUS" },
];
/** Satu blok narasi per status (blok pendek, seperti sidahub); kartu sebelumnya tetap tampil. */
const STATUS_IDS = ["e0-09b", "e0-09c", "e0-09d"];
const statusScene = (upto: number, first: boolean, last: boolean) => {
  const Scene = () => {
    const { s, out } = useScene();
    return (
      <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: last ? out : 1 }}>
        <Heading p={first ? s(0) : 1}>Status di menu Pasien CKG</Heading>
        <div style={{ display: "flex", gap: 36, marginTop: 72 }}>
          {STATUSES.map((st, i) => {
            const p = i < upto ? 1 : i === upto ? s(at(STATUS_IDS[i], st.word)) : 0;
            return (
              <div key={st.label} style={{ ...card, width: 440, padding: "40px 40px 44px", opacity: p, transform: `translateY(${(1 - p) * 30}px)` }}>
                <div style={{ display: "flex" }}><Pill text={st.label} tone={st.tone} size={30} /></div>
                <div style={{ fontSize: 34, fontWeight: 600, marginTop: 30, lineHeight: 1.3, letterSpacing: -0.4 }}>{st.text}</div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    );
  };
  return Scene;
};

// ---------- 0.3 tiga peran ----------
type Item = { label: string; icon: LucideIcon; child?: boolean };
const group = (label: string, icon: LucideIcon): Item => ({ label, icon });
const child = (label: string, icon: LucideIcon): Item => ({ label, icon, child: true });
const ROLES: { name: string; sub: string; user: string; email: string; signIn: string; scope: string; extra?: string; nav: Item[] }[] = [
  {
    name: "Petugas Puskesmas", sub: "Petugas Puskesmas", user: "Rina Marlina", email: "Puskesmas Sukamaju",
    signIn: "Masuk dari menu CKG Bot di SIMPUS", scope: "Puskesmas sendiri",
    extra: "Mengatur kredensial ASIK, jadwal, alamat",
    nav: [
      { label: "Pasien CKG", icon: HeartPulse }, group("Jobs", PlayCircle), child("Progress Sync", RefreshCw),
      { label: "Analisis Konflik", icon: GitCompareArrows }, { label: "Kredensial ASIK", icon: KeyRound }, { label: "Jadwal Otomatis", icon: CalendarClock },
    ],
  },
  {
    name: "Pemantau", sub: "Pemantau", user: "dr. Agus Setiawan", email: "agus.setiawan@contoh.example",
    signIn: "Halaman login, pilih Pemantau", scope: "Semua puskesmas, hanya baca",
    nav: [{ label: "Pasien CKG", icon: HeartPulse }, group("Jobs", PlayCircle), child("Progress Sync", RefreshCw), { label: "Analisis Konflik", icon: GitCompareArrows }],
  },
  {
    name: "Admin", sub: "Admin", user: "Tim CKG Bot", email: "tim.ckgbot@contoh.example",
    signIn: "Halaman login, pilih Admin", scope: "Semua puskesmas, semua menu",
    nav: [
      { label: "Dashboard", icon: LayoutDashboard }, { label: "Pasien CKG", icon: HeartPulse }, { label: "Puskesmas", icon: Stethoscope },
      group("LLM", Cpu), child("Konfigurasi LLM", Cpu), child("Log LLM", Receipt),
      group("Referensi", BookOpen), child("Kalkulator", Calculator),
      group("Jobs", PlayCircle), child("Baca ASIK", PlayCircle), child("Progress Sync", RefreshCw), child("Penggabungan Data", GitMerge),
      { label: "Analisis Konflik", icon: GitCompareArrows }, { label: "Jadwal Harian", icon: Clock },
    ],
  },
];

const FRAME_W = 520;
const SCREEN_H = 570;
const S = 1.2; // skala teks sidebar agar terbaca di video

/** Tiruan sidebar aplikasi (bukan rekaman): warna dan label sama dengan app-sidebar.tsx. */
const SidebarMock: React.FC<{ role: (typeof ROLES)[number] }> = ({ role }) => (
  <div style={{ display: "flex", height: SCREEN_H, background: C.background }}>
    <div style={{ width: 290, background: "rgba(245,245,247,.82)", borderRight: "1px solid rgba(0,0,0,.06)", display: "flex", flexDirection: "column" }}>
      <div style={{ height: 60, display: "flex", alignItems: "center", gap: 12, padding: "0 20px" }}>
        <BrandMark size={34} />
        <div style={{ lineHeight: 1.2 }}>
          <div style={{ fontSize: 15 * S, fontWeight: 600, letterSpacing: -0.3 }}>CKG Bot</div>
          <div style={{ fontSize: 11 * S, color: C.mutedForeground }}>{role.sub}</div>
        </div>
      </div>
      <div style={{ flex: 1, padding: "4px 12px", display: "flex", flexDirection: "column", gap: 2 }}>
        {role.nav.map((it, i) => {
          const Icon = it.icon;
          const active = i === 0;
          return (
            <div key={`${it.label}-${i}`} style={{
              height: it.child ? 28 : 31, display: "flex", alignItems: "center", gap: 11, padding: "0 12px", marginLeft: it.child ? 16 : 0, borderRadius: 8,
              fontSize: 13 * S, background: active ? "rgba(0,0,0,.06)" : "transparent", fontWeight: active ? 600 : 400, color: C.foreground,
            }}>
              <Icon size={it.child ? 15 : 17} color={active ? C.primary : C.mutedForeground} />
              <span style={{ whiteSpace: "nowrap" }}>{it.label}</span>
            </div>
          );
        })}
      </div>
      <div style={{ borderTop: "1px solid rgba(0,0,0,.06)", padding: 12, display: "flex", alignItems: "center", gap: 10 }}>
        <div style={{ width: 32, height: 32, borderRadius: 16, background: C.secondary, display: "grid", placeItems: "center", fontSize: 12, fontWeight: 600, color: C.mutedForeground }}>
          {role.user.replace("dr. ", "").split(" ").map((w) => w[0]).slice(0, 2).join("")}
        </div>
        <div style={{ lineHeight: 1.25, minWidth: 0 }}>
          <div style={{ fontSize: 13 * S, fontWeight: 500, whiteSpace: "nowrap" }}>{role.user}</div>
          <div style={{ fontSize: 11 * S, color: C.mutedForeground, whiteSpace: "nowrap" }}>{role.email}</div>
        </div>
      </div>
    </div>
    <div style={{ flex: 1, padding: 18, display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ height: 22, width: "70%", borderRadius: 6, background: C.secondary }} />
      {[110, 70, 150].map((h, i) => <div key={i} style={{ height: h, borderRadius: 14, background: C.card, boxShadow: "0 0 0 1px rgba(0,0,0,.04)" }} />)}
    </div>
  </div>
);

/** held: the same role is still in focus from the previous block — no re-highlight. */
const rolesScene = (focus: number, first: boolean, last: boolean, held = false) => {
  const Scene = () => {
    const { s, out } = useScene();
    const hl = held ? 1 : s(4, 200);
    return (
      <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", paddingTop: 36, opacity: last ? out : 1 }}>
        <Heading p={first ? s(0) : 1}>Tiga peran, tiga tampilan menu</Heading>
        <div style={{ display: "flex", gap: 44, marginTop: 28, alignItems: "flex-start" }}>
          {ROLES.map((r, i) => {
            const p = first ? s(6 + i * 6) : 1;
            const on = focus === i;
            const wasOn = focus === -1;
            const dim = on ? 1 : wasOn ? 1 : interpolate(hl, [0, 1], [1, 0.4]);
            const lift = on ? hl * -12 : 0;
            return (
              <div key={r.name} style={{ width: FRAME_W, opacity: p * dim, transform: `translateY(${(1 - p) * 40 + lift}px)` }}>
                <BrowserFrame url="simpus.app/ckg-bot/patients" role={`CKG Bot · ${r.name === "Petugas Puskesmas" ? "Petugas" : r.name}`} width={FRAME_W} scale={0.82}
                  style={{ boxShadow: on ? `0 0 0 ${3 * hl}px ${C.primary}, 0 18px 50px rgba(0,0,0,.10)` : undefined }}>
                  <SidebarMock role={r} />
                </BrowserFrame>
                <div style={{ marginTop: 16, padding: "0 6px" }}>
                  <div style={{ fontSize: 32, fontWeight: 700, letterSpacing: -0.6 }}>{r.name}</div>
                  <div style={{ fontSize: 21, color: C.mutedForeground, marginTop: 4, lineHeight: 1.3 }}>{r.signIn}</div>
                  <div style={{ fontSize: 21, color: C.foreground, marginTop: 2, lineHeight: 1.3, fontWeight: 500 }}>{r.scope}</div>
                  {r.extra && <div style={{ fontSize: 21, color: C.foreground, marginTop: 2, lineHeight: 1.3, fontWeight: 500 }}>{r.extra}</div>}
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    );
  };
  return Scene;
};

// ---------- 0.4 peta tonton ----------
const EPISODES = [
  { n: "Pengantar", t: "CKG Bot" }, { n: "1", t: "Masuk dan persiapan" }, { n: "2", t: "Catat sekali" }, { n: "3", t: "Konflik dan batas wajar" },
  { n: "4", t: "Memantau" }, { n: "5", t: "Kelola puskesmas" }, { n: "6", t: "Jalankan proses" }, { n: "FAQ", t: "Tanya jawab" },
];
const WATCH: { role: string; word: string; eps: string[] }[] = [
  { role: "Petugas", word: "Petugas", eps: ["Pengantar", "1", "2", "3", "FAQ"] },
  { role: "Pemantau", word: "Pemantau", eps: ["Pengantar", "4", "FAQ"] },
  { role: "Admin", word: "Admin", eps: ["Pengantar", "1", "2", "3", "4", "5", "6", "FAQ"] },
];
const COL = 168;
/** Satu blok narasi per peran; baris sebelumnya tetap tampil. row -1 = tabel tanpa centang. */
const WATCH_IDS = ["e0-14b", "e0-14c", "e0-14d"];
const tontonScene = (row: number, first: boolean, last: boolean) => {
  const Scene = () => {
    const { s, out } = useScene();
    const tbl = first ? s(4) : 1;
    return (
      <AbsoluteFill style={{ fontFamily, color: C.foreground, alignItems: "center", justifyContent: "center", opacity: last ? out : 1 }}>
        <Heading p={first ? s(0) : 1}>Episode yang perlu ditonton</Heading>
        <div style={{ ...card, marginTop: 60, padding: "28px 36px", opacity: tbl, transform: `translateY(${(1 - tbl) * 24}px)` }}>
          <div style={{ display: "flex", borderBottom: `1px solid ${C.border}`, paddingBottom: 18 }}>
            <div style={{ width: 200 }} />
            {EPISODES.map((e) => (
              <div key={e.n} style={{ width: COL, textAlign: "center" }}>
                <div style={{ fontSize: /^\d+$/.test(e.n) ? 30 : 25, fontWeight: 700, lineHeight: "36px" }}>{/^\d+$/.test(e.n) ? `Ep. ${e.n}` : e.n}</div>
                <div style={{ fontSize: 19, color: C.mutedForeground, marginTop: 4, padding: "0 8px", lineHeight: 1.25 }}>{e.t}</div>
              </div>
            ))}
          </div>
          {WATCH.map((w, r) => {
            const start = r === row ? at(WATCH_IDS[r], w.word) : 0;
            const p = r < row ? 1 : r === row ? s(start) : 0;
            return (
              <div key={w.role} style={{ display: "flex", alignItems: "center", height: 96, borderBottom: r < WATCH.length - 1 ? `1px solid ${C.border}` : undefined }}>
                <div style={{ width: 200, fontSize: 32, fontWeight: 600, opacity: r <= row ? 1 : 0.35 }}>{w.role}</div>
                {EPISODES.map((e, i) => {
                  const yes = w.eps.includes(e.n);
                  const q = r < row ? 1 : r === row ? s(start + i * 2, 14) : 0;
                  return (
                    <div key={e.n} style={{ width: COL, display: "grid", placeItems: "center" }}>
                      {yes
                        ? <div style={{ width: 50, height: 50, borderRadius: 25, background: C.primarySoft, display: "grid", placeItems: "center", opacity: p, transform: `scale(${q})` }}><Check size={30} color={C.primary} strokeWidth={3} /></div>
                        : <div style={{ width: 18, height: 3, borderRadius: 2, background: C.secondary, opacity: p }} />}
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    );
  };
  return Scene;
};

// ---------- penutup ----------
const Outro = () => (
  <Recap
    steps={["Catat kunjungan CKG sekali, di SIMPUS", "CKG Bot mengisi ASIK otomatis", "Lima langkah: tarik, baca, gabung, isi, daftarkan", "Tiga peran: Petugas, Pemantau, Admin"]}
    nextTitle="Masuk dari SIMPUS dan Menyiapkan Puskesmas" nextSub="Episode 1" />
);

const specs: SegSpec[] = [
  { id: "e0-00", motion: Intro },
  // (kartu + narasi "fiktif" disisipkan otomatis oleh buildTimeline)
  { id: "e0-01", motion: Masalah, pad: 0.8 },
  { id: "e0-02", motion: Solusi, pad: 0.8 },
  { id: "e0-03", motion: flowScene(-1, true, false), pad: 0.3 },
  { id: "e0-04", motion: flowScene(0, false, false), pad: 0.3 },
  { id: "e0-05", motion: flowScene(1, false, false), pad: 0.3 },
  { id: "e0-06", motion: flowScene(2, false, false), pad: 0.3 },
  { id: "e0-07", motion: flowScene(3, false, false), pad: 0.3 },
  { id: "e0-08", motion: flowScene(4, false, true), pad: 0.8 },
  { id: "e0-09", motion: statusScene(-1, true, false), pad: 0.3 },
  { id: "e0-09b", motion: statusScene(0, false, false), pad: 0.3 },
  { id: "e0-09c", motion: statusScene(1, false, false), pad: 0.3 },
  { id: "e0-09d", motion: statusScene(2, false, true), pad: 0.8 },
  { id: "e0-10", motion: rolesScene(-1, true, false), pad: 0.3, screen: true },
  { id: "e0-11", motion: rolesScene(0, false, false), pad: 0.3, screen: true },
  { id: "e0-11b", motion: rolesScene(0, false, false, true), pad: 0.3, screen: true },
  { id: "e0-11c", motion: rolesScene(0, false, false, true), pad: 0.3, screen: true },
  { id: "e0-12", motion: rolesScene(1, false, false), pad: 0.3, screen: true },
  { id: "e0-13", motion: rolesScene(2, false, true), pad: 0.8, screen: true },
  { id: "e0-14", motion: tontonScene(-1, true, false), pad: 0.3 },
  { id: "e0-14b", motion: tontonScene(0, false, false), pad: 0.3 },
  { id: "e0-14c", motion: tontonScene(1, false, false), pad: 0.3 },
  { id: "e0-14d", motion: tontonScene(2, false, true), pad: 1 },
  { id: "e0-15", motion: Outro, pad: 1.5 },
];

export const ep0 = buildTimeline(specs, D, narration);
export const Ep0: React.FC = () => <Episode episode={EP} segs={ep0.segs} narration={narration} durasi={D} />;
